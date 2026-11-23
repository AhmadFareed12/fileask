# -*- coding: utf-8 -*-
"""Step 1 of the frozen test set: draw the questions that come from outside sources, with a fixed seed, so anyone can
redraw the same ones.
  - LegalBench-RAG (CUAD): 40 questions, one per contract, among the 655 that point only at contracts in the lab.
    Each gold span is located on its page of the lab's PDF.
  - Kol-Zchut (Webiks Hebrew RAGbot QA set, real visitor questions, CC BY 4.0): 45 of the 80 that point at the
    lab's Hebrew pages, spread over the pages. 25 stay Hebrew; 20 are to be translated into Arabic.
Writes eval/test/sampled.json. Needs the downloads in G:\\Lab\\cache\\fileask\\sources (see eval/test/README.md)."""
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
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[2]))
from fileask.config import CACHE, ROOT  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SRC = Path(rf'{CACHE}\sources')
CORPUS = Path(rf'{CACHE}\corpus')
SEED = 20261123
csv.field_size_limit(10 ** 9)


def norm(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())


def page_of(pdf_pages, snippet):
    """The page of the lab's PDF that holds the snippet (from CUAD's text version), by matching normalised text."""
    s = norm(snippet)
    if len(s) < 20:
        return 0
    for size in (80, 50, 30):
        for start in (0, max(0, len(s) // 2 - size // 2), max(0, len(s) - size)):
            probe = s[start:start + size]
            hits = [i for i, t in enumerate(pdf_pages, 1) if probe in t]
            if len(hits) == 1:
                return hits[0]
    return 0


def contracts(rows, folder):
    z = zipfile.ZipFile(SRC / 'legalbenchrag' / 'LegalBench-RAG.zip')
    tests = json.loads(z.read('benchmarks/cuad.json'))['tests']
    ours = {norm(r['origin'].split('/')[-1].rsplit('.', 1)[0]): r for r in rows if r['source'] == 'cuad'}
    by_file = defaultdict(list)
    for i, t in enumerate(tests):
        fs = {norm(s['file_path'].split('/')[-1].rsplit('.', 1)[0]) for s in t['snippets']}
        if len(fs) == 1 and next(iter(fs)) in ours:
            by_file[next(iter(fs))].append((i, t))
    rng = random.Random(SEED)
    files = sorted(by_file)
    rng.shuffle(files)
    out, pages_cache = [], {}
    for f in files:
        if len(out) == 40:
            break
        r = ours[f]
        if f not in pages_cache:
            pdf = CORPUS / folder[r['share']] / r['path']
            pages_cache[f] = [norm(p.extract_text() or '') for p in PdfReader(str(pdf)).pages]
        cands = by_file[f][:]
        rng.shuffle(cands)
        for i, t in cands:
            txt = z.read('corpus/' + t['snippets'][0]['file_path']).decode('utf-8', 'replace')
            pages = sorted({page_of(pages_cache[f], txt[s['span'][0]:s['span'][1]]) for s in t['snippets']})
            if 0 in pages:
                continue                                  # a snippet that can't be placed on a page is not gradeable
            out.append({'source': f'LegalBench-RAG cuad.json test {i}', 'q': t['query'], 'file': f"{r['share']}\\{r['path']}",
                        'pages': pages, 'gold': [txt[s['span'][0]:s['span'][1]][:600] for s in t['snippets']]})
            break
    return out


def kolzchut(rows):
    qa = list(csv.DictReader(open(SRC / 'kolzchut-qa' / 'kz-qa.csv', encoding='utf-8-sig')))

    def title(url):
        return re.sub(r'\s+', ' ', urllib.parse.unquote(url).split('/he/')[-1].split('#')[0].replace('_', ' ')).strip()
    he = {title(r['origin']): r for r in rows if r['source'] == 'kolzchut' and r['lang'] == 'he'}
    by_page, seen = defaultdict(list), set()
    for q in qa:
        t, text = title(q['link']), q['question'].strip()
        if t in he and text not in seen:
            seen.add(text)
            by_page[t].append(text)
    rng = random.Random(SEED + 1)
    pick = []
    for t in sorted(by_page):
        qs = by_page[t][:]
        rng.shuffle(qs)
        pick += [(t, q) for q in qs]
    rng.shuffle(pick)
    # spread over pages: round-robin until 45
    per = defaultdict(list)
    for t, q in pick:
        per[t].append(q)
    out, k = [], 0
    while len(out) < 45 and any(per.values()):
        for t in sorted(per):
            if per[t] and len(out) < 45:
                out.append({'source': 'Webiks Hebrew RAGbot KolZchut QA v0.1', 'q': per[t].pop(0), 'page': t,
                            'file': f"{he[t]['share']}\\{he[t]['path']}"})
        k += 1
    return out


def main():
    company = json.loads((ROOT / 'lab' / 'company.json').read_text(encoding='utf-8'))
    folder = {s['name']: s['folder'] for s in company['shares']}
    rows = list(csv.DictReader(open(ROOT / 'lab' / 'manifest' / 'files.csv', encoding='utf-8')))
    c = contracts(rows, folder)
    k = kolzchut(rows)
    out = {'seed': SEED, 'contracts': c, 'kolzchut_he': k[:25], 'kolzchut_for_arabic': k[25:]}
    (ROOT / 'eval' / 'test' / 'sampled.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(len(c), 'contract questions;', len(k[:25]), 'Hebrew;', len(k[25:]), 'to translate into Arabic')
    for i, x in enumerate(k[25:], 1):
        print(f'{i:2d}. [{x["page"]}] {x["q"]}')


if __name__ == '__main__':
    sys.exit(main())
