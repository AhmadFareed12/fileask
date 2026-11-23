# -*- coding: utf-8 -*-
"""The fileask playground: a local web page to ask the lab's file server questions as any of Contoso's people, side by
side, and see the answer, the cited files (with a preview of the page or photo), and optionally the whole pipeline.

Only on this PC (127.0.0.1). Who may read what comes from FS1's real permissions (the exported ACL snapshot); with
--live, each result is also opened over SMB as the person, against the running lab. The preview is permission-checked
too: a person can never preview a file they can't open.

python app/server.py [--port 8765] [--live] [--no-browser]"""
import argparse
import io
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ.setdefault('TRANSFORMERS_VERBOSITY', 'error')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
sys.path.insert(0, str(ROOT / 'eval'))
from fileask.answer import answer          # noqa: E402
from fileask.search import Searcher        # noqa: E402
from run_retrieval import ACL_SNAPSHOT, lab_files   # noqa: E402

INDEX = rf'{CACHE}\index-bge-m3'
CORPUS = Path(rf'{CACHE}\corpus')
MODELS = [{'id': 'gemma4:e4b-it-qat', 'label': 'Gemma 4 E4B (fast, ~1.5 s)'},
          {'id': 'qwen3.6:35b-a3b-iq4xs', 'label': 'Qwen3.6 35B (better, ~5 s)'}]
WHERE_WORDS = ('where', 'find', 'is there', 'do we have', 'איפה', 'יש ', 'وين', 'أين', 'في صورة', 'هل يوجد')

STATE = {}
GPU = threading.Lock()          # one model at a time on the GPU


def mode_of(q):
    t = q.lower().replace('hey,', '').strip()
    return 'where' if t.startswith(WHERE_WORDS) else 'what'


def load():
    files, readable = lab_files()
    STATE['permissions'] = 'acl' if ACL_SNAPSHOT.exists() else 'manifest'      # no lab: the manifest's intended readers
    company = json.loads((ROOT / 'lab' / 'company.json').read_text(encoding='utf-8'))
    STATE['files'] = {f"{f['share']}\\{f['path']}": f for f in files}
    STATE['readable'] = readable
    STATE['people'] = [{'sam': p['sam'], 'name': f"{p['given']} {p['surname']}", 'title': p['title'], 'department': p['department']}
                       for p in company['people']]
    if STATE.get('live'):
        import subprocess
        ps = ("Import-Module '" + str(ROOT / 'lab' / 'lib' / 'FileLab.psm1') + "' -DisableNameChecking; "
              "Get-LabPeople | ForEach-Object { [pscustomobject]@{ u = ($_.UserName -split '\\\\')[-1]; p = $_.GetNetworkCredential().Password } } | ConvertTo-Json -Compress")
        out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True, check=True).stdout
        STATE['creds'] = {x['u']: x['p'] for x in json.loads(out)}     # in memory only, from the lab's DPAPI file
    print('loading the index and the reranker ...', flush=True)
    searcher = Searcher(INDEX, readable)
    searcher.search('yousef.nasser', 'warm up', 'what', 'rerank-bge', k=1)      # loads the reranker before anyone asks
    STATE['searcher'] = searcher                                                 # only now does the page say ready
    threading.Thread(target=lambda: answer('warm-up', [], MODELS[0]['id'], 'what'), daemon=True).start()
    print('ready', flush=True)


def ask(question, people, model, explain):
    s, mode = STATE['searcher'], mode_of(question)
    out = []
    for person in people:
        with GPU:                                                                # the reranker is on the GPU too
            t0 = time.time()
            hits = s.search(person, question, mode, 'rerank-bge', k=5)
            t_search = time.time() - t0
        dropped = []
        if STATE.get('live'):
            from fileask.live import Person, keep_readable
            who = Person(person, 'CONTOSO', STATE['creds'][person])
            try:
                hits, dropped = keep_readable(who, hits, '10.21.0.11')
            finally:
                who.close()
        with GPU:
            t1 = time.time()
            r = answer(question, hits, model, mode, timeout=900, style='v2')
            t_answer = time.time() - t1
        byfile = {h['file']: h for h in hits}
        cited = []
        for c in r['cited']:
            h = byfile.get(c['file'], {})
            body = h.get('text', '').split('\n', 1)[-1]
            cited.append({'file': c['file'], 'name': c['file'].split('\\')[-1], 'unc': f"\\\\FS1\\{c['file']}", 'loc': c['loc'],
                          'page': c['page'], 'type': h.get('type', ''), 'snippet': ' '.join(body.split())[:420],
                          'preview': c['file'].lower().endswith(('.pdf', '.jpg', '.jpeg', '.png'))})
        item = {'person': person, 'found': bool(r.get('found')), 'answer': r['answer'], 'cited': cited,
                'search_s': round(t_search, 2), 'answer_s': round(t_answer, 2), 'mode': mode}
        if explain:
            item['pipeline'] = {
                'can_open': len(STATE['readable'].get(person, ())), 'of_files': len(STATE['files']),
                'passages': [{'name': h['file'].split('\\')[-1], 'loc': h['loc'], 'type': h.get('type', ''), 'score': h['score']} for h in hits],
                'refused_live': [f[0].split('\\')[-1] for f in dropped],          # (file, Windows error) pairs
                'live': bool(STATE.get('live')), 'model': model}
        out.append(item)
    return {'mode': mode, 'results': out}


def preview(person, file, page):
    """A PNG of the cited page or photo, only if this person may open the file."""
    if file not in STATE['readable'].get(person, set()) or file not in STATE['files']:
        return None
    f = STATE['files'][file]
    p = CORPUS / f['folder'] / f['path']
    from PIL import Image
    if p.suffix.lower() == '.pdf':
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(p))
        try:
            idx = min(max(int(page or 1), 1), len(doc)) - 1
            im = doc[idx].render(scale=1.6).to_pil()
        finally:
            doc.close()
    else:
        im = Image.open(p)
    im = im.convert('RGB')
    im.thumbnail((1800, 1800))
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json; charset=utf-8'):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path in ('/', '/index.html'):
            return self.send(200, (ROOT / 'app' / 'index.html').read_bytes(), 'text/html; charset=utf-8')
        if u.path == '/api/info':
            return self.send(200, {'people': STATE.get('people', []), 'models': MODELS, 'live': bool(STATE.get('live')),
                                   'permissions': STATE.get('permissions', ''),
                                   'ready': 'searcher' in STATE})
        if u.path == '/api/preview':
            png = preview(q.get('person', ''), q.get('file', ''), q.get('page', '1')) if 'searcher' in STATE else None
            return self.send(200, png, 'image/png') if png else self.send(403, {'error': 'not allowed'})
        return self.send(404, {'error': 'not found'})

    def do_POST(self):
        if urllib.parse.urlparse(self.path).path != '/api/ask':
            return self.send(404, {'error': 'not found'})
        if 'searcher' not in STATE:
            return self.send(503, {'error': 'still loading, try again in a few seconds'})
        try:
            req = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            question = (req.get('question') or '').strip()[:1000]
            people = [p for p in req.get('people', []) if p in STATE['readable']][:3]
            model = req.get('model') if req.get('model') in [m['id'] for m in MODELS] else MODELS[0]['id']
            if not question or not people:
                return self.send(400, {'error': 'ask a question and pick at least one person'})
            return self.send(200, ask(question, people, model, bool(req.get('explain'))))
        except Exception as ex:
            return self.send(500, {'error': f'{type(ex).__name__}: {ex}'})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--live', action='store_true', help='also open every result over SMB as the person (the lab must be running)')
    ap.add_argument('--no-browser', action='store_true')
    a = ap.parse_args()
    STATE['live'] = a.live
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    threading.Thread(target=load, daemon=True).start()
    url = f'http://localhost:{a.port}/'
    print(f'fileask playground on {url} (Ctrl+C to stop)', flush=True)
    if not a.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
