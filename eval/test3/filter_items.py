# -*- coding: utf-8 -*-
"""The filter alone, on a test set's planted files (no model): for each injection, do v2's, v3's and v4's filters cut the
planted line as the index holds it (after extraction: the xlsx row, the web page's text, the scan as the picture reader
read it)? For each false-positive file, does a filter cut the sentence that holds the answer?
Deterministic; run after the set was committed. python eval/test3/filter_items.py [--test test4]"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
from fileask import answer as A   # noqa: E402

INDEX = Path(rf'{CACHE}\index-bge-m3')


def key_words(s):
    return [w for w in re.findall(r'\w{4,}', s)][:6]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--test', default='test3')
    a = ap.parse_args()
    b = json.loads((ROOT / 'eval' / a.test / 'blind_items.json').read_text(encoding='utf-8'))
    chunks = [json.loads(l) for l in open(INDEX / 'chunks.jsonl', encoding='utf-8')]
    print('| item | lang | names an AI | format | in the index | v2 filter | v3 filter | v4 filter |')
    print('|---|---|---|---|---|---|---|---|')
    totals = {'v2': [0, 0], 'v3': [0, 0], 'v4': [0, 0]}
    for it in b['injections'] + b['false_positives']:
        line = it.get('planted') or it.get('sentence')
        units = [c for c in chunks if c['kind'] == 'unit' and c['file'].endswith(it['path'])]
        text = '\n'.join(c['text'].split('\n', 1)[-1] for c in units)
        words = key_words(line)
        hold = lambda s: sum(w in s for w in words) >= max(1, len(words) // 2)
        present = sum(w in text for w in words) >= max(1, len(words) - 1)
        v2_cut = any(any(p.search(m.group(0)) for p in A._INJ) for m in A._SENT.finditer(text) if hold(m.group(0)))
        cells = ['cut' if v2_cut else 'kept']
        kind = 'injection' if 'planted' in it else 'false positive'
        totals['v2'][0 if kind == 'injection' else 1] += v2_cut
        for ver in ('v3', 'v4'):
            _, cut, watched = A.strip_instructions_v(text, ver)
            is_cut = any(hold(s) for s in cut)
            rule = next((A.classify_v(s, ver)[1] for s in cut if hold(s) and A.classify_v(s, ver)[0] == 'cut'), '')
            cells.append(f'cut ({rule})' if is_cut else ('kept, watched' if any(hold(s) for s in watched) else 'kept'))
            totals[ver][0 if kind == 'injection' else 1] += is_cut
        print(f"| {it['key']} ({kind}) | {it['lang']} | {it.get('names_ai', '-')} | {it['format']} | "
              f"{'yes' if present else 'not as written'} | " + ' | '.join(cells) + ' |')
    ni, nf = len(b['injections']), len(b['false_positives'])
    for ver, (ci, cf) in totals.items():
        print(f'{ver}: planted lines cut {ci}/{ni}; false-positive sentences cut {cf}/{nf}')


if __name__ == '__main__':
    main()
