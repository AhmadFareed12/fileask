# -*- coding: utf-8 -*-
"""The file agent, the librarian: runs on the file server as SYSTEM and serves the "Ask Contoso" page.

    employee's PC  --HTTP + Windows sign-in (Negotiate)-->  file agent on FS1  <--pull (HMAC)--  GPU worker (models)

Per question:
  1. sign-in: Negotiate on the connection (Kerberos; NTLM as the fallback), kept for the connection's life;
  2. permission filter (early binding): the person's SIDs from their token, against the ACL snapshot (fileask.acl);
  3. search over those files only (fileask.search: keywords + meaning, then the reranker). The question's embedding
     and the reranker run on the GPU box, as jobs it pulls from here;
  4. live check (late binding): each result's share permission (read live), then the file opened by its local path
     while impersonating the person; anything Windows refuses is dropped;
  5. the answer, written on the GPU box from the passages that survived (fileask.answer, style v2).

The GPU box needs no open port: its worker connects out to this agent, long-polls for jobs and posts the results
back, proving itself with an HMAC of each request under a shared secret. Plain HTTP: fine in the lab, production needs
TLS (the passages travel to the GPU box, and the page carries answers).

python fileagent.py --config C:\\fileask\\agent.json"""
import argparse
import base64
import collections
import hashlib
import hmac
import io
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import traceback
import types
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))           # fileask\ sits next to agent\ (on FS1: C:\fileask\app)
sys.path.insert(0, str(HERE))
import winauth                                  # noqa: E402

CFG = {}
STATE = {'ready': False}
LOG_LOCK = threading.Lock()
WHERE_WORDS = ('where', 'find', 'is there', 'do we have', 'איפה', 'יש ', 'وين', 'أين', 'في صورة', 'هل يوجد')   # as app/server.py
MODELS = [{'id': 'gemma4:e4b-it-qat', 'label': 'Gemma 4 E4B (fast)'},
          {'id': 'qwen3.6:35b-a3b-iq4xs', 'label': 'Qwen3.6 35B (better, slower)'}]


def mode_of(q):
    t = q.lower().replace('hey,', '').strip()
    return 'where' if t.startswith(WHERE_WORDS) else 'what'


def log(kind, **kw):
    line = json.dumps({'t': time.strftime('%Y-%m-%d %H:%M:%S'), 'kind': kind, **kw}, ensure_ascii=False)
    with LOG_LOCK:
        with open(Path(CFG['logs']) / 'agent.jsonl', 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')
    return line


# --- the GPU box: jobs it pulls ----------------------------------------------------------------------------------
class Jobs:
    def __init__(self):
        self.queue = collections.deque()
        self.cond = threading.Condition()
        self.pending = {}
        self.last_poll = 0.0

    def run(self, kind, payload, timeout):
        """Queue a job, wait for the worker's result. Returns (result, timing)."""
        job = {'id': uuid.uuid4().hex, 'kind': kind, 'payload': payload}
        rec = {'event': threading.Event(), 't_enq': time.perf_counter(), 'job': job}
        with self.cond:
            self.pending[job['id']] = rec
            self.queue.append(job)
            self.cond.notify_all()
        if not rec['event'].wait(timeout):
            with self.cond:
                self.pending.pop(job['id'], None)
                try:
                    self.queue.remove(job)
                except ValueError:
                    pass
            raise TimeoutError(f'the GPU box did not answer the {kind} job within {timeout} s (is the worker running?)')
        res = rec['result']
        if not res.get('ok'):
            raise RuntimeError(f"the GPU box failed the {kind} job: {res.get('error')}")
        wait = rec['t_back'] - rec['t_enq']
        compute = float(res.get('compute_s', 0.0))
        return res['result'], {'kind': kind, 'wait_s': wait, 'compute_s': compute, 'overhead_s': max(0.0, wait - compute),
                               'queued_s': rec.get('t_sent', rec['t_back']) - rec['t_enq'],
                               't_enq': rec['t_enq'], 't_sent': rec.get('t_sent', rec['t_back']), 't_back': rec['t_back']}

    def next(self, wait):
        deadline = time.perf_counter() + wait
        with self.cond:
            self.last_poll = time.time()
            while not self.queue:
                left = deadline - time.perf_counter()
                if left <= 0:
                    return None
                self.cond.wait(left)
            job = self.queue.popleft()
            rec = self.pending.get(job['id'])
            if rec:
                rec['t_sent'] = time.perf_counter()
            return job

    def done(self, result):
        with self.cond:
            self.last_poll = time.time()
            rec = self.pending.pop(result.get('id'), None)
        if rec:
            rec['t_back'] = time.perf_counter()
            rec['result'] = result
            rec['event'].set()


JOBS = Jobs()
_TL = threading.local()            # the current question's job timings


def _note(timing):
    if getattr(_TL, 'jobs', None) is not None:
        _TL.jobs.append(timing)


def _trace():
    """The current question's trace (a dict) while one is being recorded, else None."""
    return getattr(_TL, 'trace', None)


def remote_embed(texts, model='bge-m3', batch=24):
    import numpy as np
    res, t = JOBS.run('embed', {'texts': list(texts), 'model': model}, timeout=60)
    _note(t)
    tr = _trace()
    if tr is not None and 'embed' not in tr:
        tr['embed'] = {'texts': list(texts), 'model': model, 'dims': len(res[0]) if res else 0,
                       'first': [round(float(x), 4) for x in (res[0][:8] if res else [])], 'job': t}
        tr['_qvec'] = res[0] if res else None
    return np.asarray(res, dtype=np.float32)


def remote_rerank(which, query, texts):
    res, t = JOBS.run('rerank', {'which': which, 'query': query, 'texts': list(texts)}, timeout=60)
    _note(t)
    tr = _trace()
    if tr is not None:
        tr['rerank'] = {'model': which, 'texts': list(texts), 'scores': [round(float(x), 4) for x in res], 'job': t}
    return [float(x) for x in res]


def remote_answer(question, hits, model, mode):
    tr = _trace()
    payload = {'question': question, 'hits': hits, 'model': model, 'mode': mode, 'style': 'v2'}
    if tr is not None:
        payload['trace'] = True                # the worker sends back the prompt it built and the model's raw JSON
    res, t = JOBS.run('answer', payload, timeout=900)
    _note(t)
    if tr is not None:
        tr['answer'] = {k: res.get(k) for k in ('prompt', 'raw_json', 'found', 'answer', 'cite', 'stats')}
        tr['answer']['job'] = t
        tr['answer']['passages_sent'] = [{'id': f'P{i}', 'file': h['file'], 'loc': h['loc'], 'page': h['page'],
                                          'type': h.get('type', '')} for i, h in enumerate(hits, 1)]
    return res


def load_engine():
    """fileask.search with the embedding and the reranker sent to the GPU box. fileask.index is replaced by a stub
    (it would pull in the document parsers, which the agent doesn't need: the index is built already)."""
    stub = types.ModuleType('fileask.index')
    stub.embed = remote_embed
    sys.modules['fileask.index'] = stub
    import fileask.search as fsearch
    fsearch.embed = remote_embed
    fsearch.rerank_scores = remote_rerank
    snap = json.loads(Path(CFG['snapshot']).read_text(encoding='utf-8-sig'))
    STATE['snapshot'] = snap
    STATE['files'] = {f"{f['share']}\\{f['path']}": f for f in snap['files']}
    t0 = time.time()
    STATE['searcher'] = fsearch.Searcher(CFG['index'], {})
    STATE['ready'] = True
    log('ready', chunks=len(STATE['searcher'].chunks), files=len(STATE['files']), load_s=round(time.time() - t0, 1))


# --- permissions -------------------------------------------------------------------------------------------------
def readable_for(sidset):
    """Early binding: the files these SIDs may read, from the ACL snapshot (share permission and NTFS, read rights)."""
    from fileask.acl import access
    snap = STATE['snapshot']
    share_ok = {name: access(s['aces'], sidset) for name, s in snap['shares'].items()}
    return {k for k, f in STATE['files'].items() if share_ok.get(f['share']) and access(f['aces'], sidset)}


# --- who is asking, for the app's badge -----------------------------------------------------------------------------
_CARDS, _PCS = {}, {}


def directory_card(sam):
    """The person's name, title and department, from Active Directory (ADSI, as this service's own computer account).
    Cached: one lookup per person while the agent runs."""
    if sam in _CARDS:
        return _CARDS[sam]
    card = {}
    if re.fullmatch(r'[A-Za-z0-9._-]{1,64}', sam or ''):
        ps = ("$r = ([adsisearcher]'(&(objectCategory=person)(sAMAccountName=" + sam + "))').FindOne(); "
              "if ($r) { $p = $r.Properties; [pscustomobject]@{ name = [string]($p['displayname'] | Select-Object -First 1); "
              "title = [string]($p['title'] | Select-Object -First 1); department = [string]($p['department'] | Select-Object -First 1); "
              "office = [string]($p['physicaldeliveryofficename'] | Select-Object -First 1) } "
              "| ConvertTo-Json -Compress }")
        try:
            out = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True,
                                 text=True, timeout=30).stdout.strip()
            card = json.loads(out) if out else {}
        except Exception as ex:                              # the badge falls back to the account name
            log('directory-failed', user=sam, error=str(ex))
    _CARDS[sam] = card
    return card


def client_name(ip):
    """The asking PC's name, by a reverse lookup in the background (cached): '' until it resolves, and for good if the
    network has no reverse records (the lab doesn't; the app then shows the name its shortcut gives, ?pc=)."""
    if ip not in _PCS:
        _PCS[ip] = ''

        def look():
            try:
                _PCS[ip] = socket.gethostbyaddr(ip)[0].split('.')[0].upper()
            except OSError:
                pass
        threading.Thread(target=look, daemon=True).start()
    return _PCS[ip]


def local_path(file_key):
    f = STATE['files'][file_key]
    return STATE['snapshot']['shares'][f['share']]['path'] + '\\' + f['path']


def share_allows(ident, share):
    """The share permission, read live from the Server service's own copy; the snapshot's if there is none."""
    from fileask.acl import access
    aces = winauth.share_aces(share)
    if aces is None:
        aces = STATE['snapshot']['shares'][share]['aces']
    return access(aces, ident.sidset)


def scope_of(path):
    """A UNC path on this server (a share, a folder in it, or one file), as Explorer gives it, to the file keys under
    it: {'path', 'label', 'keys', 'is_file'}; None if it is not on the shares. The server part is not checked (fs1,
    fs1.contoso.test or the address all reach this agent, which only knows its own shares)."""
    p = (path or '').strip().strip('"').rstrip('\\')
    m = re.match(r'^\\\\[^\\]+\\([^\\]+)(?:\\(.*))?$', p)
    if not m:
        return None
    shares = {k.lower(): k for k in STATE['snapshot']['shares']}
    share = shares.get(m.group(1).lower())
    if not share:
        return None
    rest = (m.group(2) or '').strip('\\')
    base = (share + '\\' + rest if rest else share).lower()
    keys = {k for k in STATE['files'] if k.lower() == base or k.lower().startswith(base + '\\')}
    return {'path': p, 'label': rest.split('\\')[-1] if rest else share, 'keys': keys,
            'is_file': any(k.lower() == base for k in keys)}


def live_check(ident, hits):
    """Late binding: keep a hit only if its share lets the person in and Windows lets them open the file, as them."""
    verdict = {}
    files = list(dict.fromkeys(h['file'] for h in hits))
    for f in files:
        if not share_allows(ident, STATE['files'][f]['share']):
            verdict[f] = 'share permission'
    with winauth.Impersonate(ident):
        for f in files:
            if f not in verdict:
                err = winauth.can_open(local_path(f))
                if err:
                    verdict[f] = 'access denied' if err == 5 else f'Windows error {err}'
    kept = [h for h in hits if h['file'] not in verdict]
    return kept, [(f, why) for f, why in verdict.items()]


def ask(ident, question, model, signin, tr=None, scope=None):
    """tr: a dict to record the question's journey in (see write_trace), or None. scope: from scope_of(), to search
    only inside that share, folder or file (Explorer's right-click); the permissions apply the same."""
    s = STATE['searcher']
    T = {'signin_s': signin.get('s', 0.0)}
    t0 = time.perf_counter()
    readable = readable_for(ident.sidset)                    # fresh every question: no cache to go stale
    if scope:
        readable &= scope['keys']
    s.readable[ident.key] = readable
    s._allowed.pop(ident.key, None)
    s.allowed(ident.key)
    T['permissions_s'] = time.perf_counter() - t0
    mode = mode_of(question)
    _TL.jobs = []
    _TL.trace = tr
    clock = {'permissions': (t0, t0 + T['permissions_s'])}
    try:
        t1 = time.perf_counter()
        hits = s.search(ident.key, question, mode, 'rerank-bge', k=5)
        search_wall = time.perf_counter() - t1
        clock['search'] = (t1, t1 + search_wall)
        search_jobs = list(_TL.jobs)
        t2 = time.perf_counter()
        kept, dropped = live_check(ident, hits)
        T['live_check_s'] = time.perf_counter() - t2
        clock['live_check'] = (t2, t2 + T['live_check_s'])
        t3 = time.perf_counter()
        r = remote_answer(question, kept, model, mode)
        answer_wall = time.perf_counter() - t3
        clock['answer'] = (t3, t3 + answer_wall)
        jobs = list(_TL.jobs)
    finally:
        _TL.jobs = None
        _TL.trace = None
    if tr is not None:
        tr.update(clock=clock, mode=mode, hits=hits, kept=[h['file'] for h in kept], refused=dropped,
                  checked=list(dict.fromkeys(h['file'] for h in hits)))
    by = collections.defaultdict(float)
    for j in jobs:
        by[j['kind'] + '_compute'] += j['compute_s']
        by[j['kind'] + '_wait'] += j['wait_s']
    T['search_s'] = search_wall - sum(j['wait_s'] for j in search_jobs)       # on FS1: keywords, vectors, fusion
    T['embed_gpu_s'] = by['embed_compute']
    T['rerank_gpu_s'] = by['rerank_compute']
    T['answer_gpu_s'] = by['answer_compute']
    T['queue_network_s'] = sum(j['overhead_s'] for j in jobs)
    T['answer_wall_s'] = answer_wall
    T = {k: round(v, 4) for k, v in T.items()}
    byfile = {h['file']: h for h in kept}
    cited = []
    for c in r['cited']:
        h = byfile.get(c['file'], {})
        body = h.get('text', '').split('\n', 1)[-1]
        cited.append({'file': c['file'], 'name': c['file'].split('\\')[-1], 'unc': f"\\\\{CFG['server']}\\{c['file']}", 'loc': c['loc'],
                      'page': c['page'], 'type': h.get('type', ''), 'snippet': ' '.join(body.split())[:420],
                      'preview': c['file'].lower().endswith(('.pdf', '.jpg', '.jpeg', '.png'))})
    out = {'user': ident.name, 'found': bool(r.get('found')), 'answer': r['answer'], 'cited': cited, 'mode': mode, 'model': model,
           'timings': T, 'auth': {k: signin[k] for k in ('package', 'legs', 'reused') if k in signin},
           'answer_stats': r.get('stats', {}),
           'pipeline': {'can_open': len(s.readable[ident.key]), 'of_files': len(STATE['files']),
                        'passages': [{'file': h['file'], 'name': h['file'].split('\\')[-1], 'loc': h['loc'], 'type': h.get('type', ''),
                                      'score': h['score']} for h in hits],
                        'refused_live': [{'file': f, 'name': f.split('\\')[-1], 'why': why} for f, why in dropped],
                        'live': True,
                        'scope': {'path': scope['path'], 'label': scope['label'], 'files': len(scope['keys']),
                                  'can_open': len(readable), 'is_file': scope['is_file']} if scope else None}}
    line = log('ask', user=ident.name, package=signin.get('package'), question=question, model=model, found=out['found'],
               cited=[c['file'] for c in cited], refused_live=[f for f, _ in dropped], timings=T,
               scope=scope['path'] if scope else None)
    if tr is not None:
        tr['log_line'] = line
    return out


# --- the trace: one question's journey, step by step, for the explainer film -------------------------------------
# Off unless <logs>\trace-on exists (demo\journey-capture.ps1 creates it and takes it away again). Each question asked
# meanwhile writes <logs>\trace-<time>-<person>.json: the requests as they arrived (sign-in tokens cut short), the
# person's groups, what they may open, the search's rankings, the reranker's scores, the live check, the prompt the
# reader got and its raw JSON, every GPU job's timestamps, and the reply. Written after the reply has gone out, so
# recording costs the person nothing; the extras (group names, the two rankings) are worked out then too.
def tracing():
    return (Path(CFG['logs']) / 'trace-on').exists()


def _short(v, keep=24):
    v = str(v)
    return v if len(v) <= keep + 12 else f'{v[:keep]}… ({len(v):,} characters)'


def headers_seen(h):
    out = {}
    for k, v in h.items():
        if k.lower() in ('authorization', 'www-authenticate'):
            scheme, _, tok = v.partition(' ')
            v = scheme + (' ' + _short(tok) if tok.strip() else '')
        out[k] = v
    return out


def sid_names(sids):
    """The token's SIDs with their names (one PowerShell call, outside the question's time)."""
    ok = [x for x in sids if re.fullmatch(r'S-1-[0-9-]+', x)]
    ps = ("$o = foreach ($s in @(" + ','.join(f"'{x}'" for x in ok) + ")) { try { $n = ([Security.Principal.SecurityIdentifier]$s)"
          ".Translate([Security.Principal.NTAccount]).Value } catch { $n = '' }; [pscustomobject]@{ sid = $s; name = $n } }; "
          "@($o) | ConvertTo-Json -Compress")
    try:
        out = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True,
                             text=True, timeout=60).stdout.strip()
        got = json.loads(out) if out else []
        return got if isinstance(got, list) else [got]
    except Exception as ex:
        return [{'sid': x, 'name': '', 'error': str(ex)} for x in ok]


def rankings(person, question, qvec, top=200):
    """The search's two rankings and their fusion, worked out again from the question's own numbers, as
    fileask.search does it ('what' questions); checked against the candidates the reranker really got."""
    import numpy as np
    from fileask.search import RRF_K
    s = STATE['searcher']
    kinds = {'unit'}
    bm = s._bm25(person, question, kinds)[:top]
    idx, _, _ = s.allowed(person)
    idx = np.array([i for i in idx if s.chunks[i]['kind'] in kinds], dtype=np.int64)
    sims = s.vectors[idx] @ np.asarray(qvec, dtype=np.float32)
    order = np.argsort(-sims)[:top]
    de = [(int(idx[j]), float(sims[j])) for j in order]
    fused = collections.defaultdict(float)
    for ranking in (bm, de):
        for r, (i, _) in enumerate(ranking):
            fused[i] += 1.0 / (RRF_K + r + 1)
    hy = sorted(fused.items(), key=lambda x: -x[1])
    return bm, de, hy, len(idx)


def write_trace(tr, h, ident, question, out, t_req, t_sent):
    s = STATE['searcher']
    rel = lambda t: None if t is None else round((t - t_req) * 1000, 2)
    jobs = []
    for key in ('embed', 'rerank', 'answer'):
        j = (tr.get(key) or {}).get('job')
        if j:
            jobs.append({'kind': j['kind'], 'queued_ms': rel(j['t_enq']), 'sent_ms': rel(j['t_sent']), 'back_ms': rel(j['t_back']),
                         'gpu_ms': round(j['compute_s'] * 1000, 2), 'wait_ms': round(j['wait_s'] * 1000, 2),
                         'queue_network_ms': round(j['overhead_s'] * 1000, 2)})
    for key in ('embed', 'rerank', 'answer'):
        (tr.get(key) or {}).pop('job', None)
    doc = {'made': time.strftime('%Y-%m-%d %H:%M:%S'), 'question': question, 'user': ident.name, 'package': ident.package,
           'client': h.client_address[0], 'card': directory_card(ident.sam),
           'connection': [dict({k: v for k, v in e.items() if k != 't'}, t_ms=rel(e['t'])) for e in list(getattr(h, 'exchange', []))],
           'request': {'line': h.requestline, 'headers': headers_seen(h.headers), 'body': tr.get('body')},
           'token': sid_names(ident.sids),
           'permissions': {'can_open': out['pipeline']['can_open'], 'of_files': out['pipeline']['of_files'],
                           'by_share': collections.Counter(k.split('\\', 1)[0] for k in s.readable[ident.key]).most_common()},
           'steps_ms': {k: [rel(a), rel(b)] for k, (a, b) in tr.get('clock', {}).items()},
           'jobs': jobs, 'mode': tr.get('mode'), 'embed': tr.get('embed')}
    texts = {c['text']: i for i, c in enumerate(s.chunks)}
    rr = tr.get('rerank') or {}
    cand = [texts.get(t, -1) for t in rr.get('texts', [])]
    row = lambda i: {'chunk': i, 'file': s.chunks[i]['file'], 'loc': s.chunks[i]['loc'], 'page': s.chunks[i]['page'],
                     'type': s.chunks[i].get('type', '')} if i >= 0 else {'chunk': -1}
    if tr.get('_qvec') is not None and tr.get('mode') == 'what':
        bm, de, hy, n = rankings(ident.key, question, tr['_qvec'])
        bpos = {i: r for r, (i, _) in enumerate(bm)}
        dpos = {i: r for r, (i, _) in enumerate(de)}
        doc['search'] = {'passages_searched': n, 'passages_total': sum(1 for c in s.chunks if c['kind'] == 'unit'),
                         'bm25_top': [dict(row(i), score=round(float(v), 3)) for i, v in bm[:10]],
                         'dense_top': [dict(row(i), score=round(float(v), 4)) for i, v in de[:10]],
                         'fused_top': [dict(row(i), score=round(float(v), 5), bm25_rank=bpos.get(i), dense_rank=dpos.get(i)) for i, v in hy[:30]],
                         'fused_matches_reranker_input': [i for i, _ in hy[:len(cand)]] == cand}
    doc['rerank'] = {'model': rr.get('model'), 'candidates': [dict(row(i), score=sc) for i, sc in zip(cand, rr.get('scores', []))]}
    doc['hits'] = tr.get('hits')
    doc['live_check'] = {'checked': tr.get('checked'), 'kept': tr.get('kept'), 'refused': tr.get('refused')}
    doc['answer'] = tr.get('answer')
    doc['reply'] = out
    doc['reply_sent_ms'] = rel(t_sent)
    doc['log_line'] = tr.get('log_line')
    name = f"trace-{time.strftime('%Y%m%d-%H%M%S')}-{ident.sam}.json"
    (Path(CFG['logs']) / name).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding='utf-8')
    log('trace', user=ident.name, file=name)


# --- Explorer's search box: a Windows search connector (OpenSearch, results as RSS) ------------------------------------
def explorer_search(ident, query, count, scope=None):
    """The files that match, for Explorer: the search by words and meaning over what the person may open, the reranker,
    the live check. No reader: Explorer wants files, not an answer. Returns the hits (one per file)."""
    s = STATE['searcher']
    readable = readable_for(ident.sidset)
    if scope:
        readable &= scope['keys']
    s.readable[ident.key] = readable
    s._allowed.pop(ident.key, None)
    s.allowed(ident.key)
    _TL.jobs = []
    t0 = time.perf_counter()
    try:
        # min_score: a file list wants precision. The reranker gives real matches 0.07-0.9 and the rest under 0.01 (measured
        # on the lab's questions), so a cut at 0.02 leaves Explorer's own "No items match your search" for nothing found.
        hits = s.search(ident.key, query, 'where', 'rerank-bge', k=count, min_score=0.02) if query else []
    finally:
        _TL.jobs = None
    kept, dropped = live_check(ident, hits)
    log('search', user=ident.name, query=query, results=[h['file'] for h in kept], refused_live=[f for f, _ in dropped],
        s=round(time.perf_counter() - t0, 3), scope=scope['path'] if scope else None)
    return kept


def file_url(file_key):
    """\\\\fs1\\Share\\folder\\name.pdf as Explorer wants it in RSS: file://fs1/Share/folder/name.pdf, UTF-8 percent-encoded."""
    return 'file://' + urllib.parse.quote(f"{CFG['server']}/{file_key.replace(chr(92), '/')}", safe='/')


def rss(query, hits, base):
    """The results as an RSS feed. A file:// link makes Explorer show the real file: its icon, double-click opens it."""
    from xml.sax.saxutils import escape
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/" xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">',
           '<channel>', f'<title>Ask Contoso: {escape(query)}</title>', f'<link>{escape(base)}/</link>',
           '<description>Files that match, by words and by meaning, among the files you may open</description>',
           f'<opensearch:totalResults>{len(hits)}</opensearch:totalResults>']
    for h in hits:
        body = ' '.join(h.get('text', '').split('\n', 1)[-1].split())[:400]
        kind = f" ({h['type']})" if h.get('type') else ''
        desc = f"{h['loc']}{kind}: {body}" if body else h['loc']
        item = [f"<title>{escape(h['file'].split(chr(92))[-1])}</title>", f"<link>{escape(file_url(h['file']))}</link>",
                f'<description>{escape(desc)}</description>']
        if h['file'].lower().endswith(('.pdf', '.jpg', '.jpeg', '.png')):
            item.append(f'<media:thumbnail url="{escape(base)}/api/preview?file={urllib.parse.quote(h["file"])}&amp;page={h.get("page") or 1}"/>')
        out.append('<item>' + ''.join(item) + '</item>')
    out += ['</channel>', '</rss>']
    return '\n'.join(out)


def preview(ident, file_key, page):
    """A PNG of the page or photo, read from the file while impersonating the person: Windows decides."""
    if file_key not in STATE['files'] or not file_key.lower().endswith(('.pdf', '.jpg', '.jpeg', '.png')):
        return None, 'not a previewable file'
    if not share_allows(ident, STATE['files'][file_key]['share']):
        return None, 'share permission'
    try:
        with winauth.Impersonate(ident):
            with open(local_path(file_key), 'rb') as fh:
                data = fh.read()
    except PermissionError:
        return None, 'access denied'
    except OSError as ex:
        return None, f'Windows error {getattr(ex, "winerror", "?")}'
    from PIL import Image
    if file_key.lower().endswith('.pdf'):
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(data)
        try:
            idx = min(max(int(page or 1), 1), len(doc)) - 1
            im = doc[idx].render(scale=1.6).to_pil()
        finally:
            doc.close()
    else:
        im = Image.open(io.BytesIO(data))
    im = im.convert('RGB')
    im.thumbnail((1800, 1800))
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    return buf.getvalue(), None


# --- the worker's proof: an HMAC of the request under the shared secret ------------------------------------------
def worker_ok(method, path, headers, body):
    try:
        ts = int(headers.get('X-Fileask-Time', '0'))
    except ValueError:
        return False
    if abs(time.time() - ts) > 300:
        return False
    msg = f"{method}\n{path}\n{ts}\n{hashlib.sha256(body).hexdigest()}".encode()
    want = hmac.new(STATE['secret'], msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, headers.get('X-Fileask-Sig', ''))


# --- HTTP ----------------------------------------------------------------------------------------------------------
UNAUTH_PAGE = ("<!doctype html><meta charset=utf-8><title>Ask Contoso: sign-in needed</title>"
               "<body style='font:15px system-ui;margin:40px'><h2>Windows sign-in did not happen</h2>"
               "<p>This page signs you in with your Windows account automatically. Your browser did not send it, which "
               "usually means this server is not in its Local intranet zone. Ask IT.</p></body>").encode('utf-8')


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'           # keep-alive: NTLM's legs, and one sign-in per connection
    server_version = 'fileask-agent/1'
    timeout = 300

    def setup(self):
        super().setup()
        # headers and body go out as two writes; with Nagle's algorithm and the peer's delayed ACK that stalled every
        # response by tens of milliseconds (about 60 ms per GPU job in the first full run)
        self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.ident = None
        self.ctx = None
        self.t_challenge = None
        self.exchange = []                  # this connection's sign-in steps, while a trace is being recorded

    def seen(self, reply, reply_headers=None, **kw):
        """Notes a sign-in step on this connection for the trace (only while one is being recorded)."""
        if tracing():
            self.exchange = (self.exchange + [dict(t=time.perf_counter(), request=self.requestline, headers=headers_seen(self.headers),
                                                   reply=reply, reply_headers=headers_seen(reply_headers or {}), **kw)])[-6:]

    def finish(self):
        try:
            super().finish()
        finally:
            if self.ctx:
                self.ctx.close()
            if self.ident:
                self.ident.close()

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n) if n else b''

    def authenticate(self):
        """The signed-in person, or None after answering 401. Returns (identity, sign-in facts, mutual-auth headers)."""
        now = time.perf_counter()
        h = self.headers.get('Authorization', '')
        scheme, _, b64 = h.partition(' ')
        if scheme.lower() not in ('negotiate', 'ntlm') or not b64.strip():
            if self.ident:                                   # this connection signed in already
                self.seen('signed in already, on this connection', user=self.ident.name)
                return self.ident, {'s': 0.0, 'package': self.ident.package, 'legs': 0, 'reused': True}, {}
            self.t_challenge = now
            self.seen('401 Unauthorized', {'WWW-Authenticate': 'Negotiate'})
            self.send(401, UNAUTH_PAGE, 'text/html; charset=utf-8', {'WWW-Authenticate': 'Negotiate'})
            return None, None, None
        if self.ctx is None:
            self.ctx = winauth.ServerContext(STATE['creds'])
            if self.t_challenge is None:
                self.t_challenge = now
        try:
            status, out = self.ctx.step(base64.b64decode(b64.strip()))
        except Exception as ex:
            log('signin-failed', error=str(ex), client=self.client_address[0])
            self.ctx.close()
            self.ctx = None
            self.t_challenge = now
            self.send(401, UNAUTH_PAGE, 'text/html; charset=utf-8', {'WWW-Authenticate': 'Negotiate'})
            return None, None, None
        if status == 'continue':                            # NTLM's challenge: same connection, next leg
            self.seen('401 Unauthorized (NTLM challenge)', {'WWW-Authenticate': 'Negotiate ' + base64.b64encode(out).decode()})
            self.send(401, UNAUTH_PAGE, 'text/html; charset=utf-8', {'WWW-Authenticate': 'Negotiate ' + base64.b64encode(out).decode()})
            return None, None, None
        ident = self.ctx.identity()
        legs = self.ctx.legs
        self.ctx.close()
        self.ctx = None
        if self.ident:
            self.ident.close()
        self.ident = ident
        signin = {'s': time.perf_counter() - self.t_challenge, 'package': ident.package, 'legs': legs, 'reused': False}
        self.t_challenge = None
        line = log('signin', user=ident.name, package=ident.package, legs=legs, s=round(signin['s'], 4), client=self.client_address[0])
        mutual = {'WWW-Authenticate': 'Negotiate ' + base64.b64encode(out).decode()} if out else {}
        self.seen('accepted', mutual, user=ident.name, package=ident.package, legs=legs, log_line=line)
        return ident, signin, mutual

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path == '/api/health':
            return self.send(200, {'ok': True, 'ready': STATE['ready'], 'worker_seen_s': round(time.time() - JOBS.last_poll, 1) if JOBS.last_poll else None})
        if u.path == '/worker/next':
            if not worker_ok('GET', self.path, self.headers, b''):
                return self.send(403, {'error': 'not the worker'})
            job = JOBS.next(min(float(q.get('wait', 20)), 30))
            return self.send(200, job) if job else self.send(204, b'', 'text/plain')
        ident, signin, mutual = self.authenticate()
        if not ident:
            return
        if u.path in ('/', '/index.html'):
            return self.send(200, (HERE / 'app.html').read_bytes(), 'text/html; charset=utf-8', mutual)
        if u.path == '/api/whoami':
            info = {'user': ident.name, 'package': ident.package, 'signin': signin, 'models': MODELS, 'ready': STATE['ready'], 'server': CFG['server'],
                    'sids': ident.sids,                      # the caller's own token, as Windows built it here
                    'card': directory_card(ident.name.split('\\')[-1]), 'pc': client_name(self.client_address[0]),
                    'client': self.client_address[0]}
            if STATE['ready']:
                mine = readable_for(ident.sidset)
                info['can_open'] = len(mine)
                info['of_files'] = len(STATE['files'])
                info['shares'] = collections.Counter(k.split('\\', 1)[0] for k in mine).most_common()
                if q.get('scope'):                           # the folder Explorer was in: what is there, what they may open
                    sc = scope_of(q['scope'])
                    info['scope'] = ({'path': sc['path'], 'label': sc['label'], 'files': len(sc['keys']),
                                      'can_open': len(mine & sc['keys']), 'is_file': sc['is_file']} if sc
                                     else {'path': q['scope'], 'error': 'not on the shares'})
            return self.send(200, info, extra=mutual)
        if u.path == '/api/preview':
            if not STATE['ready']:
                return self.send(503, {'error': 'still loading'}, extra=mutual)
            png, why = preview(ident, q.get('file', ''), q.get('page', '1'))
            log('preview', user=ident.name, file=q.get('file', ''), allowed=bool(png), why=why)
            return self.send(200, png, 'image/png', mutual) if png else self.send(403, {'error': 'not allowed', 'why': why}, extra=mutual)
        if u.path == '/search':                              # Explorer's search box, through the search connector
            if not STATE['ready']:
                return self.send(503, b'still loading', 'text/plain', mutual)
            query = (q.get('q') or '').strip()[:500]
            if query.strip('*. ') == '':                     # Explorer asks for "*" when the location opens: nothing to find
                query = ''
            try:
                count = max(1, min(int(q.get('count') or 20), 50))
                start = int(q.get('start') or 1)
            except ValueError:
                count, start = 20, 1
            scope = scope_of(q['scope']) if q.get('scope') else None
            base = f"http://{self.headers.get('Host') or CFG['server']}"
            try:
                # Explorer pages through the results (start = 1, then count + 1, ...). Everything that matches fits in
                # the first page, so any later page is empty; otherwise Explorer shows the same file on every page.
                hits = explorer_search(ident, query, count, scope) if start <= 1 else []
            except Exception as ex:
                log('error', user=ident.name, error=f'{type(ex).__name__}: {ex}', trace=traceback.format_exc()[-2000:])
                return self.send(500, str(ex).encode('utf-8'), 'text/plain; charset=utf-8', mutual)
            return self.send(200, rss(query, hits, base).encode('utf-8'), 'application/rss+xml; charset=utf-8', mutual)
        return self.send(404, {'error': 'not found'}, extra=mutual)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        data = self.body()                                   # always read it: the connection stays in step
        if u.path == '/worker/result':
            if not worker_ok('POST', self.path, self.headers, data):
                return self.send(403, {'error': 'not the worker'})
            JOBS.done(json.loads(data))
            return self.send(200, {'ok': True})
        ident, signin, mutual = self.authenticate()
        if not ident:
            return
        if u.path != '/api/ask':
            return self.send(404, {'error': 'not found'}, extra=mutual)
        if not STATE['ready']:
            return self.send(503, {'error': 'still loading, try again in a few seconds'}, extra=mutual)
        t_req = time.perf_counter() - signin.get('s', 0.0)
        tr = {'body': data.decode('utf-8', 'replace')} if tracing() else None
        try:
            req = json.loads(data or b'{}')
            question = (req.get('question') or '').strip()[:1000]
            model = req.get('model') if req.get('model') in [m['id'] for m in MODELS] else MODELS[0]['id']
            if not question:
                return self.send(400, {'error': 'ask a question'}, extra=mutual)
            scope = None
            if req.get('scope'):
                scope = scope_of(str(req['scope'])[:1000])
                if scope is None:
                    return self.send(400, {'error': f"{req['scope']} is not on {CFG['server']}'s shares, so there is nothing to search there"}, extra=mutual)
            out = ask(ident, question, model, signin, tr, scope)
            out['timings']['server_total_s'] = round(time.perf_counter() - t_req, 4)
            self.send(200, out, extra=mutual)
            if tr is not None:                               # after the reply: the trace costs the person nothing
                t_sent = time.perf_counter()
                try:
                    write_trace(tr, self, ident, question, out, t_req, t_sent)
                except Exception as ex:
                    log('trace-failed', error=f'{type(ex).__name__}: {ex}', trace=traceback.format_exc()[-2000:])
            return
        except Exception as ex:
            log('error', user=ident.name, error=f'{type(ex).__name__}: {ex}', trace=traceback.format_exc()[-2000:])
            return self.send(500, {'error': f'{type(ex).__name__}: {ex}'}, extra=mutual)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, TimeoutError)):
            return                                          # a client went away: not an error
        super().handle_error(request, client_address)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    a = ap.parse_args()
    CFG.update(json.loads(Path(a.config).read_text(encoding='utf-8-sig')))
    Path(CFG['logs']).mkdir(parents=True, exist_ok=True)
    STATE['secret'] = Path(CFG['worker_key']).read_text(encoding='ascii').strip().encode()
    STATE['creds'] = winauth.Credentials('Negotiate')
    srv = Server(('0.0.0.0', int(CFG['port'])), Handler)
    srv.daemon_threads = True
    log('start', port=CFG['port'], pid=os.getpid(), python=sys.version.split()[0])
    threading.Thread(target=load_engine, daemon=True).start()
    srv.serve_forever()


if __name__ == '__main__':
    main()
