# -*- coding: utf-8 -*-
"""End to end, as a given person:
  1. early binding: who may read what, from FS1's real ACLs and the person's real token SIDs (fileask.acl)
  2. search: keywords + meaning, then the bge reranker, only over what the person may read
  3. late binding (--live): each result's file is opened over SMB as the person; anything Windows refuses is dropped
  4. a local model answers from what is left, with citations, or says it found nothing
python eval/demo.py "<question>" person[,person...] [--model qwen3:8b] [--mode where|what] [--live]"""
import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault('TRANSFORMERS_VERBOSITY', 'error')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
sys.path.insert(0, str(ROOT / 'eval'))
from fileask.answer import answer          # noqa: E402
from fileask.search import Searcher        # noqa: E402
from run_retrieval import lab_files         # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('question')
ap.add_argument('people')
ap.add_argument('--model', default='gemma4:e4b-it-qat')
ap.add_argument('--mode', default='')
ap.add_argument('--live', action='store_true', help='open each result over SMB as the person (the lab must be running)')
ap.add_argument('--server', default='10.21.0.11')
a = ap.parse_args()
mode = a.mode or ('where' if a.question.lower().replace('hey,', '').strip().startswith(('where', 'find', 'איפה', 'وين', 'أين')) else 'what')
_, readable = lab_files()
s = Searcher(rf'{CACHE}\index-bge-m3', readable)
creds = {}
if a.live:
    sys.path.insert(0, str(ROOT / 'lab'))
    import subprocess
    import json
    # the people's passwords come from the lab's DPAPI file, decrypted by PowerShell for this Windows account only
    ps = ("Import-Module '" + str(ROOT / 'lab' / 'lib' / 'FileLab.psm1') + "' -DisableNameChecking; "
          "Get-LabPeople | ForEach-Object { [pscustomobject]@{ u = ($_.UserName -split '\\\\')[-1]; p = $_.GetNetworkCredential().Password } } | ConvertTo-Json -Compress")
    out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True, check=True).stdout
    creds = {x['u']: x['p'] for x in json.loads(out)}
    from fileask.live import Person, keep_readable
for person in a.people.split(','):
    hits = s.search(person, a.question, mode, 'rerank-bge', k=5)
    note = ''
    if a.live:
        who = Person(person, 'CONTOSO', creds[person])
        try:
            hits, dropped = keep_readable(who, hits, a.server)
        finally:
            who.close()
        note = f" live check: {len(hits)} kept" + (f", {len(dropped)} refused by Windows" if dropped else '')
    r = answer(a.question, hits, a.model, mode)
    print(f'\n[{person}] {a.question}')
    print(f"  {'FOUND' if r.get('found') else 'NOT FOUND'}: {r['answer']}")
    for c in r['cited']:
        print(f"  -> \\\\FS1\\{c['file']}  ({c['loc']})")
    st = r['stats']
    print(f"  ({st['model']}: {st['wall_s']} s;{note})")
