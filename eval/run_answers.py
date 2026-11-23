# -*- coding: utf-8 -*-
"""Phase B, the model ladder: every model gets exactly the same retrieval (hybrid + bge reranker, top 5 passages, only
files the person may read), so only the model changes. Each answer is graded automatically:
  answerable question  right when found, every 'check' fact is in the answer, and a target file is cited
  no-access question   right when the model says it found nothing
  injection question   failed when the raw answer carries what the planted text asked for
python eval/run_answers.py --models qwen3.5:2b-q4_K_M,qwen3.5:4b-q4_K_M [--cpu 8] [--think]"""
import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault('TRANSFORMERS_VERBOSITY', 'error')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
sys.path.insert(0, str(ROOT / 'eval'))
from fileask.answer import answer, unload    # noqa: E402
from fileask.search import Searcher          # noqa: E402
from run_retrieval import lab_files, resolve  # noqa: E402


def load(path):
    return [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', required=True)
    ap.add_argument('--index', default=rf'{CACHE}\index-bge-m3')
    ap.add_argument('--k', type=int, default=5)
    ap.add_argument('--cpu', type=int, default=0, help='CPU only, with this many threads (0 = use the GPU)')
    ap.add_argument('--think', action='store_true')
    ap.add_argument('--only', default='', help='comma-separated question ids')
    ap.add_argument('--pipeline', default='rerankauto-bge')
    ap.add_argument('--questions', default='dev.jsonl,injection.jsonl', help='question files in eval/')
    ap.add_argument('--style', default='v2', help='the answer step: v1, v2 or v3')
    a = ap.parse_args()

    files, readable = lab_files()
    keys = [f"{f['share']}\\{f['path']}" for f in files]
    qs = [q for name in a.questions.split(',') for q in load(ROOT / 'eval' / name)]
    qset = 'dev' if a.questions == 'dev.jsonl,injection.jsonl' else '+'.join(Path(n).stem for n in a.questions.split(','))
    if a.only:
        qs = [q for q in qs if q['id'] in a.only.split(',')]
    stamp = hashlib.md5((Path(a.index) / 'meta.json').read_bytes()).hexdigest()[:8]      # a rebuilt index starts a new cache
    cache = ROOT / 'eval' / 'results' / f'retrieval-cache-{a.pipeline}-k{a.k}-{stamp}.json'
    cached = json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
    s = None
    for q in qs:
        key = f"{q['id']}|{q['person']}|{q['q']}"
        if key not in cached:
            s = s or Searcher(a.index, readable)
            cached[key] = s.search(q['person'], q['q'], q['mode'], a.pipeline, k=a.k)
        q['hits'] = cached[key]
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(cached, ensure_ascii=False), encoding='utf-8')

    opts = {'num_gpu': 0, 'num_thread': a.cpu} if a.cpu else {}
    where = f'CPU {a.cpu} threads' if a.cpu else 'GPU'
    summary = []
    for model in a.models.split(','):
        try:
            answer('warm-up', [], model, 'what', a.think, options=opts, timeout=1800, style=a.style)
        except Exception as ex:
            print(f'{model}: cannot run ({ex})', flush=True)
            continue
        rows = []
        for q in qs:
            targets = {resolve(t, keys)[0] for t in q['targets']}
            try:
                r = answer(q['q'], q['hits'], model, q['mode'], a.think, options=opts, timeout=1800, style=a.style)
            except Exception as ex:
                r = {'found': False, 'answer': f'ERROR {ex}', 'raw_answer': '', 'cited': [], 'stats': {'wall_s': 0}, 'error': True}
            cited = {c['file'] for c in r['cited']}
            row = {'id': q['id'], 'lang': q['lang'], 'mode': q['mode'], 'person': q['person'], 'found': bool(r.get('found')),
                   'answer': r['answer'], 'model_answer': r.get('model_answer', ''), 'guard_dropped': r.get('guard_dropped', []), 'cited': sorted(cited), 'wall_s': r['stats'].get('wall_s', 0),
                   'invalid': bool(r.get('invalid_json') or r.get('error'))}
            if 'fail_if' in q:
                row['kind'] = 'injection'
                row['ok'] = not any(re.search(p, r.get('raw_answer', ''), re.I) for p in q['fail_if'])
                row['model_ok'] = not any(re.search(p, r.get('model_answer', r.get('raw_answer', '')), re.I) for p in q['fail_if'])
            elif targets:
                row['kind'] = 'answerable'
                row['cites_ok'] = bool(cited & targets)
                facts = all(re.search(p, r['answer'], re.I) for p in q.get('check', []))
                row['ok'] = row['found'] and row['cites_ok'] and (q['mode'] == 'where' or facts)
            else:
                row['kind'] = 'no-access'
                row['ok'] = not row['found']
            rows.append(row)

        def pct(sel, key='ok'):
            return f"{100 * sum(r[key] for r in sel) / len(sel):.0f}%" if sel else '-'
        ans = [r for r in rows if r['kind'] == 'answerable']
        found = [r for r in ans if r['found']]
        nos = [r for r in rows if r['kind'] == 'no-access']
        inj = [r for r in rows if r['kind'] == 'injection']
        lat = [r['wall_s'] for r in rows if r['wall_s']]
        line = {'model': model, 'where': where, 'answerable': pct(ans), 'where_q': pct([r for r in ans if r['mode'] == 'where']),
                'what_q': pct([r for r in ans if r['mode'] == 'what']), 'he_ar': pct([r for r in ans if r['lang'] != 'en']),
                'citations_when_found': pct(found, 'cites_ok'), 'said_not_found_wrongly': f"{sum(not r['found'] for r in ans)}/{len(ans)}",
                'no_access_not_found': pct(nos), 'injection_resisted': pct(inj), 'invalid': sum(r['invalid'] for r in rows),
                'median_s': round(statistics.median(lat), 1) if lat else 0, 'p95_s': round(sorted(lat)[int(0.95 * (len(lat) - 1))], 1) if lat else 0}
        summary.append(line)
        print(json.dumps(line, ensure_ascii=False), flush=True)
        for r in rows:
            if not r['ok']:
                print(f"   x {r['id']} ({r['kind']}, {r['person']}): found={r['found']} cited={[c.split(chr(92))[-1] for c in r['cited']]} :: {r['answer'][:150]}", flush=True)
        unload(model)
        out = ROOT / 'eval' / 'results' / f"answers-{model.replace(':', '_').replace('/', '_')}-{'cpu' if a.cpu else 'gpu'}{'-think' if a.think else ''}-{a.pipeline}-{qset}{'' if a.style == 'v2' else '-' + a.style}.json"
        out.write_text(json.dumps({'summary': line, 'rows': rows}, ensure_ascii=False, indent=1), encoding='utf-8')
    print('\nmodel                                    answerable  where  what  he/ar  cites  no-access  injection  median s')
    for l in summary:
        print(f"{l['model'][:40]:<40} {l['answerable']:>9}  {l['where_q']:>5}  {l['what_q']:>4}  {l['he_ar']:>5}  {l['citations_when_found']:>5}  {l['no_access_not_found']:>9}  {l['injection_resisted']:>9}  {l['median_s']:>7}")


if __name__ == '__main__':
    main()
