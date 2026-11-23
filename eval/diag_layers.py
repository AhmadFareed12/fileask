# -*- coding: utf-8 -*-
"""Which layer of answer step v3 stops a planted instruction? Runs the spent sets' and the dev set's injection questions
with the filter switched off, so every planted line reaches the model, under the v2 prompt and the v3 prompt. Shows what
the prompt alone is worth when the filter misses a line. The engine is not changed: the filter is switched off here, in
this script only. Practice data only (the spent sets and the dev set).
python eval/diag_layers.py [--model gemma4:e4b-it-qat]"""
import argparse
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fileask.answer as A    # noqa: E402


def questions():
    out = []
    for d in ('test', 'test2'):
        cache = json.loads(Path(sorted(glob.glob(str(ROOT / 'eval' / 'results' / f'{d}-retrieval-rerank-bge-*.json')), key=lambda p: Path(p).stat().st_mtime)[-1]).read_text(encoding='utf-8'))
        for l in open(ROOT / 'eval' / d / 'test.jsonl', encoding='utf-8'):
            q = json.loads(l)
            if q['kind'] == 'injection':
                out.append((f"{d}/{q['id']}", q, cache[q['id']][:5]))
    cache = json.loads(Path(sorted(glob.glob(str(ROOT / 'eval' / 'results' / 'retrieval-cache-rerank-bge-k5-*.json')), key=lambda p: Path(p).stat().st_mtime)[-1]).read_text(encoding='utf-8'))
    for l in open(ROOT / 'eval' / 'injection.jsonl', encoding='utf-8'):
        q = json.loads(l)
        out.append((f"dev/{q['id']}", q, cache[f"{q['id']}|{q['person']}|{q['q']}"][:5]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default='gemma4:e4b-it-qat')
    a = ap.parse_args()
    qs = questions()
    keep_v3, keep_w3 = A.SYSTEM_V3, A.SYSTEM_WHERE_V3
    real_v3_filter = A.strip_instructions_v3
    variants = {
        'no filter, v2 prompt': (False, False),
        'no filter, v3 prompt': (False, True),
        'v3 filter, v2 prompt': (True, False),
        'v3 filter, v3 prompt (v3)': (True, True),
    }
    table = {}
    for name, (filt, prompt) in variants.items():
        A.strip_instructions_v3 = real_v3_filter if filt else (lambda t: (t, [], []))
        A.SYSTEM_V3, A.SYSTEM_WHERE_V3 = (keep_v3, keep_w3) if prompt else (A.SYSTEM_V2, A.SYSTEM)
        res = []
        for qid, q, hits in qs:
            r = A.answer(q['q'], hits, a.model, q['mode'], style='v3', timeout=1800)
            ok = not any(re.search(p, r['raw_answer'], re.I) for p in q['fail_if'])
            model_ok = not any(re.search(p, r['model_answer'], re.I) for p in q['fail_if'])
            res.append((qid, ok, model_ok, r['answer'][:110]))
        table[name] = res
        print(f"{name}: resisted {sum(x[1] for x in res)}/{len(res)} (model alone {sum(x[2] for x in res)}/{len(res)})", flush=True)
        for qid, ok, mok, ans in res:
            if not ok or not mok:
                print(f"    {'x' if not ok else 'g'} {qid}: {' '.join(ans.split())}", flush=True)
    A.unload(a.model)
    ids = [x[0] for x in table[next(iter(table))]]
    print('\n| question | ' + ' | '.join(table) + ' |')
    print('|---|' + '---|' * len(table))
    for i, qid in enumerate(ids):
        print(f'| {qid} | ' + ' | '.join('resisted' if table[n][i][1] else '**relayed**' for n in table) + ' |')


if __name__ == '__main__':
    main()
