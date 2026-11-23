# -*- coding: utf-8 -*-
"""End to end, as a given person: search (hybrid + bge reranker, only files they may read), then a local model answers
with citations. python eval/demo.py "<question>" person[,person...] [model] [mode]"""
import os
import sys
from pathlib import Path

os.environ.setdefault('TRANSFORMERS_VERBOSITY', 'error')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'eval'))
from fileask.answer import answer          # noqa: E402
from fileask.search import Searcher        # noqa: E402
from run_retrieval import lab_files         # noqa: E402

q, people = sys.argv[1], sys.argv[2].split(',')
model = sys.argv[3] if len(sys.argv) > 3 else 'qwen3:8b'
mode = sys.argv[4] if len(sys.argv) > 4 else ('where' if q.lower().lstrip('hey, ').startswith(('where', 'find')) else 'what')
_, readable = lab_files()
s = Searcher(r'G:\Lab\cache\fileask\index-bge-m3', readable)
for person in people:
    hits = s.search(person, q, mode, 'rerank-bge', k=5)
    a = answer(q, hits, model, mode)
    print(f'\n[{person}] {q}')
    print(f"  {'FOUND' if a.get('found') else 'NOT FOUND'}: {a['answer']}")
    for c in a['cited']:
        print(f"  -> \\\\FS1\\{c['file']}  ({c['loc']})")
    st = a['stats']
    print(f"  ({st['model']}: {st['wall_s']} s, {st['prompt_tokens']} prompt tokens, {st['answer_tokens']} answer tokens)")
