# -*- coding: utf-8 -*-
"""The "after" half: the same six questions, asked of the tool as the same people, and timed.

Asks the playground's API (run .\\play.ps1 first; http://localhost:8765), which answers like the endpoint app does,
with permissions from FS1's exported ACLs. One warm-up question first, not counted. Writes runs/after.json.

python demo/newcomer/after.py"""
import json
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = 'http://127.0.0.1:8765/api/ask'      # not localhost: on Windows, Python tries IPv6 first and waits ~2 s


def ask(question, person):
    body = json.dumps({'question': question, 'people': [person]}).encode('utf-8')
    req = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json; charset=utf-8'})
    t0 = time.perf_counter()
    res = json.loads(urllib.request.urlopen(req, timeout=300).read())
    return res['results'][0], time.perf_counter() - t0


def main():
    tasks = json.loads((HERE / 'tasks.json').read_text(encoding='utf-8'))
    targets = json.loads((HERE / 'targets.json').read_text(encoding='utf-8'))
    ask('Where is the travel policy?', 'avi.mizrahi')                      # warm-up: loads the models
    out = {}
    for tid, t in tasks.items():
        res, secs = ask(t['question'], t['person'])
        files = [c['file'] for c in res.get('cited', [])]
        key = targets[tid]
        if key.get('file'):
            right = res['found'] and key['file'] in files and ('answer' not in key or tid != 'T4' or key['answer'] in res['answer'])
        else:
            right = not res['found']
        out[tid] = {'person': t['person'], 'question': t['question'], 'seconds': round(secs, 2), 'found': res['found'],
                    'answer': res['answer'], 'cited': files, 'right': right}
        print(f"{tid} {t['person']:<14} {secs:5.2f} s  {'right' if right else 'WRONG'}  {res['answer'][:110]}")
    (HERE / 'runs').mkdir(exist_ok=True)
    (HERE / 'runs' / 'after.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main())
