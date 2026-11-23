# -*- coding: utf-8 -*-
"""Latency tables from an end-to-end run (Invoke-EndToEnd.ps1): per question, and the median and range per step.

Steps, in the order a question goes through them:
  sign-in            Negotiate on a fresh connection, from the 401 to the accepted token (seen on FS1)
  permissions        the person's SIDs against the ACL snapshot (early binding), on FS1
  search             keywords, vectors and fusion over the person's files, on FS1 (the GPU box's parts excluded)
  embedding          the question's vector, computed on the GPU box (Ollama bge-m3)
  reranker           bge-reranker-v2-m3 on the GPU box
  live check         the share permission read live, and each result opened as the person, on FS1
  answer             Gemma 4 E4B on the GPU box
  queue and network  for the three GPU jobs: time waiting in the agent's queue and on the wire
  HTTP to the PC     the endpoint's total minus the agent's own total (connection, the 401 round trip, transfer)
  total              measured on CLIENT1 around the request

python agent/test/report.py agent/results/e2e-<stamp>.jsonl"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STEPS = [('signin_s', 'sign-in'), ('permissions_s', 'permissions'), ('search_s', 'search'), ('embed_gpu_s', 'embedding (GPU box)'),
         ('rerank_gpu_s', 'reranker (GPU box)'), ('live_check_s', 'live check'), ('answer_gpu_s', 'answer (GPU box)'),
         ('queue_network_s', 'queue and network (GPU jobs)'), ('http_s', 'HTTP to the PC'), ('client_total_s', 'total on CLIENT1')]


def ms(x):
    return f'{x * 1000:.0f} ms' if x < 1 else f'{x:.2f} s'


def main():
    f = Path(sys.argv[1])
    qs = {json.loads(l)['id']: json.loads(l) for l in open(ROOT / 'agent' / 'test' / 'questions.jsonl', encoding='utf-8') if l.strip()}
    rows = [json.loads(l) for l in open(f, encoding='utf-8-sig') if l.strip()]
    meta = f.with_name(f.stem + '-meta.json')
    print(f'Run {f.name}' + (f": {json.loads(meta.read_text(encoding='utf-8-sig'))}" if meta.exists() else ''))
    vals = {k: [] for k, _ in STEPS}
    print('\n| # | Person | Question | Result | Sign-in | Perms | Search | Embed | Rerank | Live | Answer | Queue+net | HTTP | **Total** |')
    print('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|')
    for r in rows:
        t = dict(r['response']['timings'])
        t['client_total_s'] = r['client_total_s']
        t['http_s'] = max(0.0, r['client_total_s'] - t['server_total_s'])
        for k, _ in STEPS:
            vals[k].append(t[k])
        q = qs[r['id']]
        res = r['response']
        got = ', '.join(c['name'] for c in res['cited']) if res['found'] else 'not found'
        print(f"| {r['id']} | {q['person'].split('.')[0].title()} ({r['response']['auth']['package']}) | {q['q']} | {got} | " +
              ' | '.join(ms(t[k]) for k, _ in STEPS[:-1]) + f" | **{ms(t['client_total_s'])}** |")
    print('\n| Step | Median | Min | Max | Where |')
    print('|---|---|---|---|---|')
    where = {'signin_s': 'PC and FS1 (and DC1 for the ticket)', 'permissions_s': 'FS1', 'search_s': 'FS1', 'embed_gpu_s': 'GPU box',
             'rerank_gpu_s': 'GPU box', 'live_check_s': 'FS1', 'answer_gpu_s': 'GPU box', 'queue_network_s': 'FS1 and GPU box',
             'http_s': 'PC and FS1', 'client_total_s': 'seen on the PC'}
    for k, name in STEPS:
        v = vals[k]
        print(f'| {name} | {ms(statistics.median(v))} | {ms(min(v))} | {ms(max(v))} | {where[k]} |')
    gpu = [a + b + c for a, b, c in zip(vals['embed_gpu_s'], vals['rerank_gpu_s'], vals['answer_gpu_s'])]
    rest = [tot - g for tot, g in zip(vals['client_total_s'], gpu)]
    print(f'\nGPU box compute, median {ms(statistics.median(gpu))}; everything else (sign-in, FS1, queue, network), median {ms(statistics.median(rest))}.')
    print(f"Packages: {sorted({r['response']['auth']['package'] for r in rows})}; questions {len(rows)}; people {sorted({qs[r['id']]['person'] for r in rows})}")


if __name__ == '__main__':
    main()
