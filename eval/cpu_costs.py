# -*- coding: utf-8 -*-
"""What each part costs without a GPU, at 4 threads (a small file server) and 8 threads (an office PC), against the
GPU: the search with the reranker (per question), reading a picture (per photo or scanned page), embedding chunks for
the index (per 100 chunks). The answer model's CPU times are measured by run_answers.py --cpu.
python eval/cpu_costs.py [--threads 4,8]"""
import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault('TRANSFORMERS_VERBOSITY', 'error')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
sys.path.insert(0, str(ROOT / 'eval'))

CORPUS = Path(rf'{CACHE}\corpus')
INDEX = rf'{CACHE}\index-bge-m3'
PICTURES = [CORPUS / 'Projects' / 'PRJ-2052 Haifa Warehouse Fit-Out' / 'Site Photos' / 'IMG_2214.jpg',
            (CORPUS / 'HR' / 'Employee-Records' / 'Scans' / 'Scan_2026-08-17_1102.pdf', 0),
            (CORPUS / 'Projects' / 'PRJ-2052 Haifa Warehouse Fit-Out' / 'Drawings' / 'Scans' / 'Scan_0042.pdf', 0)]


def unload(model):
    import urllib.request
    body = json.dumps({'model': model, 'keep_alive': 0}).encode()
    urllib.request.urlopen(urllib.request.Request('http://localhost:11434/api/generate', data=body, headers={'Content-Type': 'application/json'}), timeout=120).read()


def run(where, threads):
    """One setting in a fresh process (torch's thread count and device are fixed once loaded)."""
    import subprocess
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    if where == 'cpu':
        env.update(FILEASK_DEVICE='cpu', FILEASK_THREADS=str(threads))
    out = subprocess.run([sys.executable, __file__, '--one', where, '--threads', str(threads)], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if out.returncode:
        print(out.stderr[-2000:])
    return json.loads(out.stdout.strip().splitlines()[-1])


def one(where, threads):
    from fileask.index import embed
    from fileask.search import Searcher
    from fileask.vision import Reader
    from run_retrieval import lab_files
    res = {'where': where, 'threads': threads}
    # 1. search: hybrid + bge reranker, 10 questions (after one warm-up)
    _, readable = lab_files()
    s = Searcher(INDEX, readable)
    qs = [json.loads(l) for l in open(ROOT / 'eval' / 'dev.jsonl', encoding='utf-8') if l.strip()][:11]
    s.search(qs[0]['person'], qs[0]['q'], qs[0]['mode'], 'rerank-bge', k=5)
    t = []
    for q in qs[1:]:
        t0 = time.time()
        s.search(q['person'], q['q'], q['mode'], 'rerank-bge', k=5)
        t.append(time.time() - t0)
    res['search_s'] = round(statistics.median(t), 2)
    # 2. embedding for the index: 120 real chunks
    texts = [c['text'] for c in s.chunks[:120]]
    embed(texts[:4])
    t0 = time.time()
    embed(texts)
    res['embed_100_chunks_s'] = round((time.time() - t0) / len(texts) * 100, 1)
    unload('bge-m3')
    # 3. reading pictures (no cache: the time to read each one)
    opts = {'num_gpu': 0, 'num_thread': threads} if where == 'cpu' else {}
    rd = Reader('qwen3.5:2b-q4_K_M', None, options=opts, photo_model='gemma4:e4b-it-qat')
    rd.read(PICTURES[0].read_bytes())                    # load
    for name, p in (('photo_s', PICTURES[0]), ('scanned_letter_s', PICTURES[1]), ('scanned_A3_drawing_s', PICTURES[2])):
        t0 = time.time()
        if isinstance(p, tuple):
            rd.read_page(*p)
        else:
            rd.read(p.read_bytes())
        res[name] = round(time.time() - t0, 1)
    rd.unload()
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--threads', default='4,8')
    ap.add_argument('--one', default='')
    a = ap.parse_args()
    if a.one:
        print(json.dumps(one(a.one, int(a.threads))))
        sys.exit(0)
    rows = [run('gpu', 0)] + [run('cpu', int(n)) for n in a.threads.split(',')]
    print('\nwhere      search+rerank /question   embed /100 chunks   photo   scanned letter   scanned A3 drawing')
    for r in rows:
        label = 'GPU' if r['where'] == 'gpu' else f"CPU {r['threads']} thr"
        print(f"{label:<10} {r['search_s']:>22} s {r['embed_100_chunks_s']:>17} s {r['photo_s']:>6} s {r['scanned_letter_s']:>14} s {r['scanned_A3_drawing_s']:>18} s")
    out = ROOT / 'eval' / 'results'
    (out / f"cpu-costs-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(rows, indent=1), encoding='utf-8')
