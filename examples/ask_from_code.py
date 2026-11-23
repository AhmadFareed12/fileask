# -*- coding: utf-8 -*-
"""The smallest way to use fileask from your own code: search as a person, then let a local model answer.

    python examples/ask_from_code.py "where is the blueprint about speakers?" yousef.nasser
    python examples/ask_from_code.py "where is the blueprint about speakers?" lina.saleh

Needs setup.ps1 to have run once (the documents, the index and the models)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'eval'))
from fileask.answer import answer          # noqa: E402  the reader: a small local model writes the answer
from fileask.config import INDEX           # noqa: E402  where the index lives (FILEASK_CACHE)
from fileask.search import Searcher        # noqa: E402  the librarian: words + meaning + reranker
from run_retrieval import lab_files         # noqa: E402  who may read what

question = sys.argv[1] if len(sys.argv) > 1 else 'Where is that blueprint that was referring to speakers?'
person = sys.argv[2] if len(sys.argv) > 2 else 'yousef.nasser'

files, readable = lab_files()               # from FS1's real ACLs if the lab was built, else from the manifest
librarian = Searcher(str(INDEX), readable)
mode = 'where' if question.lower().startswith(('where', 'find', 'is there')) else 'what'

passages = librarian.search(person, question, mode, 'rerank-bge', k=5)    # only files this person can open
reply = answer(question, passages, 'gemma4:e4b-it-qat', mode)            # found / answer / cited

print(f"{person}: {reply['answer']}")
for c in reply['cited']:
    print(f"  -> \\\\FS1\\{c['file']}  ({c['loc']})")
