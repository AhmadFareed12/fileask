# -*- coding: utf-8 -*-
"""Phase A, the retrieval contest: build the index from the lab's documents, run every question through each
pipeline as the person asking, and score where the right file (and page) lands: hit@1, hit@5, MRR@10.

Permissions here come from the manifest's expected readers, which the referee confirmed match Windows exactly.
The crawler that reads the real ACLs from the file server replaces that next."""
import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
from fileask.index import build                     # noqa: E402
from fileask.search import Searcher                 # noqa: E402

LAB = ROOT / 'lab'


ACL_SNAPSHOT = Path(rf'{CACHE}\acl-snapshot.json')


def lab_files(source='acl'):
    """The lab's files, and who may read each one. source 'acl' (default when the snapshot exists): the permission
    layer, from FS1's real ACLs and the people's real token SIDs (eval/check_acl.py: 0 differences from the referee).
    source 'manifest': the manifest's expected readers."""
    company = json.loads((LAB / 'company.json').read_text(encoding='utf-8'))
    folder = {s['name']: s['folder'] for s in company['shares']}
    rows = list(csv.DictReader(open(LAB / 'manifest' / 'files.csv', encoding='utf-8')))
    files = [{'share': r['share'], 'path': r['path'], 'folder': folder[r['share']]} for r in rows]
    if source == 'acl' and ACL_SNAPSHOT.exists():
        from fileask.acl import readable_from_snapshot
        return files, readable_from_snapshot(ACL_SNAPSHOT)
    readable = defaultdict(set)
    for r in rows:
        for p in r['expected_readers'].split(';'):
            if p:
                readable[p].add(f"{r['share']}\\{r['path']}")
    return files, dict(readable)


def resolve(target, keys):
    name, _, page = target.rpartition('#')          # 'file#page'; a file name may itself contain '#'
    if not name or not page.isdigit():
        name, page = target, ''
    hits = [k for k in keys if name.lower() in k.lower()]
    if len(hits) != 1:
        raise ValueError(f'target {target!r} matches {len(hits)} files: {hits[:5]}')
    return hits[0], int(page) if page else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', default=rf'{CACHE}\corpus')
    ap.add_argument('--index', default=rf'{CACHE}\index-bge-m3')
    ap.add_argument('--model', default='bge-m3')
    ap.add_argument('--questions', default=str(ROOT / 'eval' / 'dev.jsonl'))
    ap.add_argument('--pipelines', default='bm25,dense,hybrid')
    ap.add_argument('--rebuild', action='store_true')
    ap.add_argument('--vision', default='qwen3.5:2b-q4_K_M', help="reader for photos and scans; 'none' to skip them")
    ap.add_argument('--vision-cache', default=rf'{CACHE}\vision-cache')
    ap.add_argument('--photo-model', default='gemma4:e4b-it-qat', help="describes photos (objects); 'none' to leave it to the reader")
    a = ap.parse_args()

    files, readable = lab_files()
    if a.rebuild or not (Path(a.index) / 'meta.json').exists():
        print('indexing', len(files), 'files ...', flush=True)
        reader = None
        if a.vision != 'none':
            from fileask.vision import Reader
            reader = Reader(a.vision, a.vision_cache, photo_model=None if a.photo_model == 'none' else a.photo_model)
        print(json.dumps(build(a.corpus, files, a.index, a.model, reader)), flush=True)
    s = Searcher(a.index, readable)
    keys = [f"{f['share']}\\{f['path']}" for f in files]
    qs = [json.loads(l) for l in open(a.questions, encoding='utf-8') if l.strip()]
    pipelines = a.pipelines.split(',')
    rows = []
    for q in qs:
        targets = [resolve(t, keys) for t in q['targets']]
        for p in pipelines:
            t0 = time.time()
            res = s.search(q['person'], q['q'], q['mode'], p, k=10)
            ms = (time.time() - t0) * 1000
            rank = 0
            for i, r in enumerate(res, 1):
                if any(r['file'] == f and (not pg or r['page'] == pg) for f, pg in targets):
                    rank = i
                    break
            file_rank = next((i for i, r in enumerate(res, 1) if any(r['file'] == f for f, _ in targets)), 0)
            rows.append(dict(id=q['id'], lang=q['lang'], mode=q['mode'], person=q['person'], pipeline=p, has_target=bool(targets),
                             rank=rank, file_rank=file_rank, ms=round(ms), top=res[0]['file'] if res else '',
                             top_score=float(res[0]['score']) if res else 0.0, hit_score=float(res[rank - 1]['score']) if rank else 0.0))

    def score(sel):
        sel = [r for r in sel if r['has_target']]
        if not sel:
            return None
        n = len(sel)
        return {'n': n, 'hit@1': round(sum(r['rank'] == 1 for r in sel) / n, 3), 'hit@5': round(sum(1 <= r['rank'] <= 5 for r in sel) / n, 3),
                'mrr@10': round(sum(1 / r['rank'] for r in sel if r['rank']) / n, 3)}
    print('\npipeline  slice           n   hit@1  hit@5  MRR@10')
    report = {}
    for p in pipelines:
        for name, f in [('all', lambda r: True), ('where', lambda r: r['mode'] == 'where'), ('what', lambda r: r['mode'] == 'what'),
                        ('English', lambda r: r['lang'] == 'en'), ('Hebrew', lambda r: r['lang'] == 'he'), ('Arabic', lambda r: r['lang'] == 'ar')]:
            m = score([r for r in rows if r['pipeline'] == p and f(r)])
            if m:
                report[f'{p}/{name}'] = m
                print(f"{p:<9} {name:<12} {m['n']:>4}   {m['hit@1']:.3f}  {m['hit@5']:.3f}  {m['mrr@10']:.3f}")
        print()
    for p in [x for x in pipelines if x.startswith('rerank')]:
        print(f'{p}: cutting results below a relevance score ("nothing found" when nothing is left)')
        print('  cut    answerable still found in top 5    no-access questions answered "nothing"')
        ans = [r for r in rows if r['pipeline'] == p and r['has_target']]
        none = [r for r in rows if r['pipeline'] == p and not r['has_target']]
        for t in (0.01, 0.05, 0.1, 0.2, 0.3, 0.5):
            kept = sum(1 <= r['rank'] <= 5 and r['hit_score'] >= t for r in ans)
            empty = sum(r['top_score'] < t for r in none)
            print(f'  {t:<5}  {kept:>3} of {len(ans):<3}                          {empty} of {len(none)}')
        print('  no-access top scores:', ', '.join(f"{r['id']} {r['top_score']:.3f}" for r in none))
        print('  weakest right answers:', ', '.join(f"{r['id']} {r['hit_score']:.3f}" for r in sorted(ans, key=lambda r: r['hit_score'] if r['rank'] else -1)[:6]))
        print()
    print('misses (no right answer in the top 5):')
    for r in rows:
        if r['has_target'] and not (1 <= r['rank'] <= 5):
            print(f"  {r['pipeline']:<7} {r['id']} {r['person']:<14} rank {r['rank'] or '-'} (file rank {r['file_rank'] or '-'}), top: {r['top']}")
    out = ROOT / 'eval' / 'results'
    out.mkdir(exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    (out / f'retrieval-{stamp}.json').write_text(json.dumps({'report': report, 'rows': rows}, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
