# -*- coding: utf-8 -*-
"""The GPU worker: runs on the GPU box (in the lab, this PC), connects OUT to the file agent, long-polls for jobs, runs
them on the GPU and posts the results back. Nothing listens here, so the GPU box needs no open port and no firewall
rule: the only connection is the one it makes.

Jobs: the question's embedding (bge-m3 in Ollama), the reranker (bge-reranker-v2-m3, sentence-transformers on the GPU)
and the answer (fileask.answer, style v2, Gemma 4 E4B by default) from the passages the agent sends, which are already
limited to what the person may open. The worker keeps nothing.

It proves itself to the agent with an HMAC-SHA256 of every request (method, path, time, body hash) under a shared random
secret. Here the secret lives only in a DPAPI file (Export-Clixml, readable only by this Windows account); on FS1 in a
file only SYSTEM and Administrators may read. Plain HTTP: the lab's choice; production needs TLS.

python agent/worker.py --agent http://10.21.0.11:8080 --key C:\\Lab\\vm\\fileask-agent\\worker-key.xml"""
import argparse
import ctypes
import hashlib
import hmac
import http.client
import json
import os
import re
import socket
import sys
import time
import traceback
import urllib.parse
from ctypes import wintypes
from pathlib import Path

os.environ.setdefault('TRANSFORMERS_VERBOSITY', 'error')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]


def dpapi_secret(path):
    """The password of a PSCredential saved with Export-Clixml (DPAPI, this Windows account), in memory only."""
    raw = Path(path).read_bytes()
    text = raw.decode('utf-16') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('utf-8-sig')
    m = re.search(r'<SS N="Password">([0-9a-fA-F]+)</SS>', text)
    if not m:
        raise SystemExit(f'no DPAPI secret in {path}')
    enc = bytes.fromhex(m.group(1))
    buf = ctypes.create_string_buffer(enc, len(enc))
    blob_in, blob_out = _Blob(len(enc), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData).decode('utf-16-le').encode()
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


class Agent:
    """One kept-alive HTTP connection to the file agent, every request signed."""

    def __init__(self, base, secret):
        u = urllib.parse.urlparse(base)
        self.host, self.port, self.secret, self.conn = u.hostname, u.port or 80, secret, None

    def call(self, method, path, body=b'', timeout=60):
        ts = str(int(time.time()))
        sig = hmac.new(self.secret, f"{method}\n{path}\n{ts}\n{hashlib.sha256(body).hexdigest()}".encode(), hashlib.sha256).hexdigest()
        headers = {'X-Fileask-Time': ts, 'X-Fileask-Sig': sig, 'Content-Type': 'application/json', 'Content-Length': str(len(body))}
        for attempt in (1, 2):
            try:
                if self.conn is None:
                    self.conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
                    self.conn.connect()
                    self.conn.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # no Nagle stalls
                self.conn.timeout = timeout
                if self.conn.sock:
                    self.conn.sock.settimeout(timeout)
                self.conn.request(method, path, body=body, headers=headers)
                r = self.conn.getresponse()
                return r.status, r.read()
            except (OSError, http.client.HTTPException):
                if self.conn:
                    self.conn.close()
                self.conn = None
                if attempt == 2:
                    raise


def run(job):
    p = job['payload']
    if job['kind'] == 'embed':
        from fileask.index import embed
        return embed(p['texts'], p.get('model', 'bge-m3')).tolist()
    if job['kind'] == 'rerank':
        from fileask.search import rerank_scores
        return rerank_scores(p['which'], p['query'], p['texts'])
    if job['kind'] == 'answer':
        from fileask.answer import answer
        return answer(p['question'], p['hits'], p['model'], p['mode'], timeout=900, style=p.get('style', 'v2'),
                      keep_prompt=bool(p.get('trace')))       # a traced question: the prompt and the raw JSON go back too
    raise ValueError(f"unknown job kind {job['kind']!r}")


def say(msg):
    print(time.strftime('%H:%M:%S'), msg, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--agent', default='http://10.21.0.11:8080')
    ap.add_argument('--key', default=os.path.join(os.environ.get('FILELAB_SECRETS', r'C:\Lab\vm'), 'fileask-agent', 'worker-key.xml'))
    ap.add_argument('--model', default='gemma4:e4b-it-qat', help='warmed up at start')
    a = ap.parse_args()
    agent = Agent(a.agent, dpapi_secret(a.key))
    say('warming up: the reranker on the GPU, bge-m3 and the answer model in Ollama ...')
    t0 = time.time()
    from fileask.search import rerank_scores
    from fileask.index import embed
    from fileask.answer import answer, OLLAMA
    import urllib.request
    # The reranker goes onto the card first. On an 8 GB card shared with a desktop, if Ollama's models are resident
    # when it loads, its memory falls back to system RAM and every rerank takes 1-4 s instead of 0.2-0.6 s (the lab's
    # first two full runs). So Ollama's two models are unloaded first and loaded again after it.
    for m, api in ((a.model, 'generate'), ('bge-m3', 'embed')):
        try:
            urllib.request.urlopen(urllib.request.Request(f'{OLLAMA}/api/{api}', data=json.dumps({'model': m, 'keep_alive': 0}).encode(),
                                                          headers={'Content-Type': 'application/json'}), timeout=60).read()
        except Exception:
            pass
    rerank_scores('bge', 'warm up', ['warm up'])
    embed(['warm up'])
    answer('warm-up', [], a.model, 'what')
    say(f'warm in {time.time() - t0:.1f} s; pulling jobs from {a.agent}')
    connected = False
    while True:
        try:   # the first poll returns at once: it proves the agent accepts this worker's HMAC
            st, data = agent.call('GET', '/worker/next?wait=20' if connected else '/worker/next?wait=0', timeout=40)
        except Exception as ex:
            if connected:
                say(f'lost the agent ({ex}); retrying')
            connected = False
            time.sleep(3)
            continue
        if st in (200, 204) and not connected:
            say('connected to the agent')
            connected = True
        if st == 204:
            continue
        if st != 200:
            say(f'agent said {st}: {data[:200]!r}')
            time.sleep(3)
            continue
        job = json.loads(data)
        t = time.perf_counter()
        try:
            res, ok, err = run(job), True, None
        except Exception as ex:
            res, ok, err = None, False, f'{type(ex).__name__}: {ex}'
            traceback.print_exc()
        compute = time.perf_counter() - t
        say(f"{job['kind']:6s} {compute * 1000:7.1f} ms{'' if ok else '  FAILED ' + err}")
        body = json.dumps({'id': job['id'], 'ok': ok, 'result': res, 'error': err, 'compute_s': round(compute, 4)}, ensure_ascii=False).encode('utf-8')
        try:
            agent.call('POST', '/worker/result', body)
        except Exception as ex:
            say(f'could not post the result: {ex}')


if __name__ == '__main__':
    main()
