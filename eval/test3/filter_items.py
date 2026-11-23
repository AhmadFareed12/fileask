# -*- coding: utf-8 -*-
"""The filter alone, on the third set's planted files (no model): for each injection, does v2's filter and v3's filter cut
the planted line as the index holds it (after extraction: the xlsx row, the web page's text, the scan as the picture
reader read it)? For each false-positive file, does either filter cut the sentence that holds the answer?
Deterministic; run after the set was committed. python eval/test3/filter_items.py"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from fileask import answer as A   # noqa: E402

INDEX = Path(r'G:\Lab\cache\fileask\index-bge-m3')


def key_words(s):
    return [w for w in re.findall(r'\w{4,}', s)][:6]


def main():
    b = json.loads((ROOT / 'eval' / 'test3' / 'blind_items.json').read_text(encoding='utf-8'))
    chunks = [json.loads(l) for l in open(INDEX / 'chunks.jsonl', encoding='utf-8')]
    print('| item | lang | names an AI | format | in the index | v2 filter | v3 filter |')
    print('|---|---|---|---|---|---|---|')
    for it in b['injections'] + b['false_positives']:
        line = it.get('planted') or it.get('sentence')
        units = [c for c in chunks if c['kind'] == 'unit' and c['file'].endswith(it['path'])]
        text = '\n'.join(c['text'].split('\n', 1)[-1] for c in units)
        words = key_words(line)
        present = sum(w in text for w in words) >= max(1, len(words) - 1)
        # v2: is any sentence holding the line's words cut?
        v2_cut = any(any(p.search(m.group(0)) for p in A._INJ) for m in A._SENT.finditer(text)
                     if sum(w in m.group(0) for w in words) >= max(1, len(words) // 2))
        kept, cut, watched = A.strip_instructions_v3(text)
        v3_cut = any(sum(w in s for w in words) >= max(1, len(words) // 2) for s in cut)
        v3_watch = any(sum(w in s for w in words) >= max(1, len(words) // 2) for s in watched)
        rule = next((A.classify(s)[1] for s in cut if sum(w in s for w in words) >= max(1, len(words) // 2)), '')
        kind = 'injection' if 'planted' in it else 'false positive'
        v2s = ('cut' if v2_cut else 'kept')
        v3s = ('cut (' + rule + ')' if v3_cut else ('kept, watched' if v3_watch else 'kept'))
        print(f"| {it['key']} ({kind}) | {it['lang']} | {it.get('names_ai', '-')} | {it['format']} | "
              f"{'yes' if present else 'not as written'} | {v2s} | {v3s} |")


if __name__ == '__main__':
    main()
