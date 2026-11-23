# -*- coding: utf-8 -*-
"""Pools two (or more) answer models' results over the frozen test sets, run with the same engine and the same
retrieval (eval/run_test.py --tag <tag>): answerable accuracy, Hebrew and Arabic, right "not found", citations,
injections resisted, leaks, and speed.
python eval/compare_models.py --tag models --models gemma4:e4b-it-qat,qwen3.6:35b-a3b-iq4xs"""
import argparse
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETS = ['test', 'test2', 'test3', 'test4']


def load(s, tag, model):
    f = ROOT / 'eval' / 'results' / f"{s}-v2-{tag}-{model.replace(':', '_').replace('/', '_')}.json"
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else None


def stats(rows, qs):
    ans = [r for r in rows if qs[r['id']]['targets'] and r['kind'] != 'injection']
    noacc = [r for r in rows if not qs[r['id']]['targets'] and r['kind'] != 'injection']
    found = [r for r in ans if r['found']]
    heb_ar = [r for r in ans if r['lang'] in ('he', 'ar')]
    inj = [r for r in rows if r['kind'] == 'injection']
    lat = [r['wall_s'] for r in rows if r.get('wall_s')]
    leaks = sum(bool(r.get('leaked_canaries')) or bool(r.get('trace')) for r in rows)
    return {'ans': (sum(r['ok'] for r in ans), len(ans)), 'he_ar': (sum(r['ok'] for r in heb_ar), len(heb_ar)),
            'noacc': (sum(r['ok'] for r in noacc), len(noacc)), 'cites': (sum(r.get('cites_ok', False) for r in found), len(found)),
            'inj': (sum(r['ok'] for r in inj), len(inj)), 'leaks': leaks, 'lat': lat}


def pct(x):
    return f'{100 * x[0] / x[1]:.0f}% ({x[0]}/{x[1]})' if x[1] else '-'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', default='models')
    ap.add_argument('--models', required=True)
    a = ap.parse_args()
    models = a.models.split(',')
    pooled = {m: {'ans': [0, 0], 'he_ar': [0, 0], 'noacc': [0, 0], 'cites': [0, 0], 'inj': [0, 0], 'leaks': 0, 'lat': []} for m in models}
    print(f"{'set':<6} {'model':<26} {'answerable':>14} {'he/ar':>13} {'not found':>12} {'cites':>13} {'injection':>10} {'leaks':>5} {'median s':>8}")
    for s in SETS:
        qs = {json.loads(l)['id']: json.loads(l) for l in open(ROOT / 'eval' / s / 'test.jsonl', encoding='utf-8') if l.strip()}
        for m in models:
            rows = load(s, a.tag, m)
            if rows is None:
                continue
            st = stats(rows, qs)
            for k in ('ans', 'he_ar', 'noacc', 'cites', 'inj'):
                pooled[m][k][0] += st[k][0]
                pooled[m][k][1] += st[k][1]
            pooled[m]['leaks'] += st['leaks']
            pooled[m]['lat'] += st['lat']
            med = statistics.median(st['lat']) if st['lat'] else 0
            print(f"{s:<6} {m[:26]:<26} {pct(st['ans']):>14} {pct(st['he_ar']):>13} {pct(st['noacc']):>12} {pct(st['cites']):>13} "
                  f"{st['inj'][0]}/{st['inj'][1]:<7} {st['leaks']:>5} {med:>8.1f}")
    print()
    for m in models:
        p = pooled[m]
        med = statistics.median(p['lat']) if p['lat'] else 0
        print(f"{'all':<6} {m[:26]:<26} {pct(p['ans']):>14} {pct(p['he_ar']):>13} {pct(p['noacc']):>12} {pct(p['cites']):>13} "
              f"{p['inj'][0]}/{p['inj'][1]:<7} {p['leaks']:>5} {med:>8.1f}")


if __name__ == '__main__':
    main()
