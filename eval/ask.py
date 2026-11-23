# -*- coding: utf-8 -*-
"""Ask the index a question as a given person and print the top results: python eval/ask.py "<question>" person [mode] [pipeline]"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
sys.path.insert(0, str(ROOT / 'eval'))
from fileask.search import Searcher       # noqa: E402
from run_retrieval import lab_files        # noqa: E402

q, people = sys.argv[1], sys.argv[2].split(',')
mode = sys.argv[3] if len(sys.argv) > 3 else 'where'
pipes = (sys.argv[4] if len(sys.argv) > 4 else 'hybrid').split(',')
_, readable = lab_files()
s = Searcher(rf'{CACHE}\index-bge-m3', readable)
for person in people:
    for p in pipes:
        res = s.search(person, q, mode, p, k=3)
        print(f'\n{person} ({p}): "{q}"')
        if not res:
            print('  nothing found')
        for i, r in enumerate(res, 1):
            snippet = ' '.join(r['text'].split('\n', 1)[-1].split())[:110]
            print(f"  {i}. \\\\FS1\\{r['file']}  [{r['loc']}]  score {r['score']}\n     {snippet}")
