# -*- coding: utf-8 -*-
"""Step 1 of the third frozen test set: outside questions that neither earlier set used.
  - LegalBench-RAG (CUAD): 40 questions, one per contract, none of the first two sets' (by test number or by text),
    contracts neither set used taken first.
  - Kol-Zchut real visitor questions: the lab's first ten pages' 80 questions were all used, so round 3 added six pages
    (lab/docs/sources.py, KOLZCHUT_HE_R3, with their Arabic twins). The visitor questions linked to those six pages are
    drawn, spread over the pages: 24 stay Hebrew, 16 are to be translated into Arabic.
Run after lab/docs/build_corpus.py (it reads the new pages from the manifest). Writes eval/test3/sampled.json."""
import csv
import json
import random
import re
import sys
import urllib.parse
import zipfile
from collections import defaultdict
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'eval' / 'test'))
sys.path.insert(0, str(ROOT / 'lab' / 'docs'))
from sample_sources import CORPUS, SRC, norm, page_of   # noqa: E402
from sources import KOLZCHUT_HE_R3                     # noqa: E402

SEED = 20261125
N_HE, N_AR, PER_PAGE = 24, 16, 8
csv.field_size_limit(10 ** 9)


def main():
    company = json.loads((ROOT / 'lab' / 'company.json').read_text(encoding='utf-8'))
    folder = {s['name']: s['folder'] for s in company['shares']}
    rows = list(csv.DictReader(open(ROOT / 'lab' / 'manifest' / 'files.csv', encoding='utf-8')))
    earlier = [json.loads((ROOT / 'eval' / d / 'sampled.json').read_text(encoding='utf-8')) for d in ('test', 'test2')]
    used_tests = {int(c['source'].rsplit(' ', 1)[1]) for e in earlier for c in e['contracts']}
    used_queries = {c['q'] for e in earlier for c in e['contracts']}
    used_files = {c['file'] for e in earlier for c in e['contracts']}
    used_kz = {k['q'] for e in earlier for k in e['kolzchut_he'] + e['kolzchut_for_arabic']}

    # contracts
    z = zipfile.ZipFile(SRC / 'legalbenchrag' / 'LegalBench-RAG.zip')
    tests = json.loads(z.read('benchmarks/cuad.json'))['tests']
    ours = {norm(r['origin'].split('/')[-1].rsplit('.', 1)[0]): r for r in rows if r['source'] == 'cuad'}
    by_file = defaultdict(list)
    for i, t in enumerate(tests):
        fs = {norm(s['file_path'].split('/')[-1].rsplit('.', 1)[0]) for s in t['snippets']}
        if i not in used_tests and t['query'] not in used_queries and len(fs) == 1 and next(iter(fs)) in ours:
            by_file[next(iter(fs))].append((i, t))
    rng = random.Random(SEED)
    files = sorted(by_file)
    rng.shuffle(files)
    key = lambda f: f"{ours[f]['share']}\\{ours[f]['path']}"
    files = [f for f in files if key(f) not in used_files] + [f for f in files if key(f) in used_files]
    contracts, pages_cache = [], {}
    for f in files:
        if len(contracts) == 40:
            break
        r = ours[f]
        if f not in pages_cache:
            pages_cache[f] = [norm(p.extract_text() or '') for p in PdfReader(str(CORPUS / folder[r['share']] / r['path'])).pages]
        cands = by_file[f][:]
        rng.shuffle(cands)
        for i, t in cands:
            txt = z.read('corpus/' + t['snippets'][0]['file_path']).decode('utf-8', 'replace')
            pages = sorted({page_of(pages_cache[f], txt[s['span'][0]:s['span'][1]]) for s in t['snippets']})
            if 0 in pages:
                continue
            contracts.append({'source': f'LegalBench-RAG cuad.json test {i}', 'q': t['query'], 'file': key(f), 'pages': pages})
            break
    fresh = sum(1 for c in contracts if c['file'] not in used_files)

    # Kol-Zchut: the visitor questions on the six round-3 pages
    qa = list(csv.DictReader(open(SRC / 'kolzchut-qa' / 'kz-qa.csv', encoding='utf-8-sig')))

    def title(url):
        return re.sub(r'\s+', ' ', urllib.parse.unquote(url).split('/he/')[-1].split('#')[0].replace('_', ' ')).strip()
    he = {title(r['origin']): r for r in rows if r['source'] == 'kolzchut' and r['lang'] == 'he'}
    ar_of = {}
    for r in rows:
        if r['source'] == 'kolzchut' and r['lang'] == 'ar':
            ar_of[r['origin']] = r
    meta = json.loads((SRC / 'kolzchut' / 'pages.json').read_text(encoding='utf-8'))
    twin = {}                                   # Hebrew page title -> its Arabic twin's file
    for k, v in meta.items():
        if k.startswith('r3he') and not v.get('missing'):
            t = title(v['he_url'])
            a = ar_of.get(urllib.parse.unquote(v['ar_url'])) if v['ar_url'] else None
            twin[t] = f"{a['share']}\\{a['path']}" if a else ''
    per_page, seen = defaultdict(list), set()
    for q in qa:
        t, text = title(q['link']), q['question'].strip()
        if t in KOLZCHUT_HE_R3 and t in he and text not in seen and text not in used_kz:
            seen.add(text)
            per_page[t].append({'source': 'Webiks Hebrew RAGbot KolZchut QA v0.1', 'q': text, 'page': t,
                                'file': f"{he[t]['share']}\\{he[t]['path']}", 'ar_file': twin.get(t, '')})
    for t in per_page:
        rng.shuffle(per_page[t])
    order = sorted(per_page)
    rng.shuffle(order)
    drawn = []
    for i in range(PER_PAGE):                   # round robin over the pages, at most PER_PAGE from each
        for t in order:
            if i < len(per_page[t]) and len(drawn) < N_HE + N_AR:
                drawn.append(per_page[t][i])
    rng.shuffle(drawn)
    out = {'seed': SEED, 'contracts': contracts, 'kolzchut_he': drawn[:N_HE], 'kolzchut_for_arabic': drawn[N_HE:N_HE + N_AR],
           'kolzchut_available': {t: len(v) for t, v in per_page.items()}}
    (ROOT / 'eval' / 'test3' / 'sampled.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(contracts)} contract questions ({fresh} on contracts neither earlier set used);',
          f"Kol-Zchut questions available per page: {out['kolzchut_available']};",
          f"drawn: {len(out['kolzchut_he'])} Hebrew, {len(out['kolzchut_for_arabic'])} to translate")
    for i, x in enumerate(out['kolzchut_for_arabic'], 1):
        print(f'{i:2d}. [{x["page"]}] {" ".join(x["q"].split())}')


if __name__ == '__main__':
    sys.exit(main())
