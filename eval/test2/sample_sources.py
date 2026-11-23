# -*- coding: utf-8 -*-
"""Step 1 of the second frozen test set: outside questions that the first test set did not use.
  - LegalBench-RAG (CUAD): 40 questions, one per contract, none of the first set's, contracts the first set didn't use
    taken first.
  - Kol-Zchut real visitor questions: the 35 the first set left of the 80 on the lab's pages: 20 stay Hebrew, 15 are
    to be translated into Arabic.
Writes eval/test2/sampled.json."""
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
from sample_sources import CORPUS, SRC, norm, page_of   # noqa: E402

SEED = 20261124
csv.field_size_limit(10 ** 9)


def main():
    company = json.loads((ROOT / 'lab' / 'company.json').read_text(encoding='utf-8'))
    folder = {s['name']: s['folder'] for s in company['shares']}
    rows = list(csv.DictReader(open(ROOT / 'lab' / 'manifest' / 'files.csv', encoding='utf-8')))
    first = json.loads((ROOT / 'eval' / 'test' / 'sampled.json').read_text(encoding='utf-8'))
    used_tests = {int(c['source'].rsplit(' ', 1)[1]) for c in first['contracts']}
    used_queries = {c['q'] for c in first['contracts']}     # LegalBench-RAG repeats some questions under other test numbers
    used_files = {c['file'] for c in first['contracts']}
    used_kz = {k['q'] for k in first['kolzchut_he'] + first['kolzchut_for_arabic']}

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

    # Kol-Zchut: what the first set left
    qa = list(csv.DictReader(open(SRC / 'kolzchut-qa' / 'kz-qa.csv', encoding='utf-8-sig')))

    def title(url):
        return re.sub(r'\s+', ' ', urllib.parse.unquote(url).split('/he/')[-1].split('#')[0].replace('_', ' ')).strip()
    he = {title(r['origin']): r for r in rows if r['source'] == 'kolzchut' and r['lang'] == 'he'}
    left, seen = [], set()
    for q in qa:
        t, text = title(q['link']), q['question'].strip()
        if t in he and text not in seen and text not in used_kz:
            seen.add(text)
            left.append({'source': 'Webiks Hebrew RAGbot KolZchut QA v0.1', 'q': text, 'page': t, 'file': f"{he[t]['share']}\\{he[t]['path']}"})
    rng.shuffle(left)
    out = {'seed': SEED, 'contracts': contracts, 'kolzchut_he': left[:20], 'kolzchut_for_arabic': left[20:35]}
    (ROOT / 'eval' / 'test2' / 'sampled.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(len(contracts), 'contract questions;', len(left), 'Kol-Zchut questions left:', len(out['kolzchut_he']), 'Hebrew,',
          len(out['kolzchut_for_arabic']), 'to translate')
    for i, x in enumerate(out['kolzchut_for_arabic'], 1):
        print(f'{i:2d}. [{x["page"]}] {" ".join(x["q"].split())}')


if __name__ == '__main__':
    sys.exit(main())
