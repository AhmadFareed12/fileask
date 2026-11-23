# -*- coding: utf-8 -*-
"""The oversharing report, to run before search is switched on: files that every employee can open, and that look
sensitive. Search makes these trivially easy to find, so they are fixed first.

"Every employee" is the set of SIDs all the people's tokens share (Everyone, Authenticated Users, Domain Users, the
server's local Users group...): a file is open to everyone when that minimal token can read it through both the share
and NTFS. "Looks sensitive" comes from the file's text in the index: pay figures next to the word salary, Israeli ID
numbers, bank account numbers, passwords, confidentiality markings. It is a list for a person to review, not a verdict.

python -m fileask.oversharing <acl-snapshot.json> <index dir>"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from .acl import access

PAY_WORD = re.compile(r'salar|payroll|monthly gross|\bwage|bonus|שכר|משכורת|راتب|رواتب', re.I)
AMOUNT = re.compile(r'(?<![\d.,])(?:[4-9]\d{3}|[1-9]\d{4})(?![\d.,])|(?<![\d.,])\d{1,3},\d{3}(?![\d,])')
MARKED = re.compile(r'strictly confidential|\bconfidential\b|\bprivileged\b|\bסודי(?:ת)?\b|\bחסוי(?:ה)?\b|\bسرّ?ي(?:ة)?\b', re.I)
# A row naming a person next to an amount ("Dana Levi | HR | HR Manager | 24000"): what a salary or bonus list looks like.
PERSON_AMOUNT = re.compile(r'^[A-Z][a-z]+ [A-Z][a-z\-]+\b.*?(?<![\d.,])(?:\d{1,3},\d{3}|\d{4,6})(?:\.\d+)?\s*(?:\||$)', re.M)
SECRET = re.compile(r'(password|passwd|סיסמה|سيسمة|كلمة (?:ال)?(?:سر|مرور))\s*[:=]', re.I)
BANK = re.compile(r'\bIL\d{2}\s?\d{3}\s?\d{3}\s?\d{13}\b|account (?:no|number)\.?\s*[:#]?\s*\d{5,}|מספר חשבון\s*:?\s*\d{5,}', re.I)
ID9 = re.compile(r'(?<!\d)\d{9}(?!\d)')


def _israeli_id(s):
    """The check digit of an Israeli ID number (Luhn-like): filters out most random 9-digit numbers."""
    total = 0
    for i, ch in enumerate(s):
        d = int(ch) * (1 if i % 2 == 0 else 2)
        total += d - 9 if d > 9 else d
    return total % 10 == 0 and s != '000000000'


def signals(text):
    out = {}
    amounts = [a for a in AMOUNT.findall(text)]
    if PAY_WORD.search(text) and len(amounts) >= 5:
        out['pay figures'] = len(amounts)
        rows = PERSON_AMOUNT.findall(text)
        if len(rows) >= 5:
            out['pay per person'] = len(rows)
    ids = [x for x in ID9.findall(text) if _israeli_id(x)]
    if len(ids) >= 3:
        out['ID numbers'] = len(ids)
    if BANK.search(text):
        out['bank account'] = len(BANK.findall(text))
    if SECRET.search(text):
        out['password'] = len(SECRET.findall(text))
    if MARKED.search(text):
        out['marked confidential'] = len(MARKED.findall(text))
    return out


def report(snapshot_path, index_dir):
    snap = json.loads(open(snapshot_path, encoding='utf-8-sig').read())
    tokens = [set(s) for s in snap['tokens'].values()]
    everyone = set.intersection(*tokens) if tokens else set()
    shares_open = {n for n, s in snap['shares'].items() if access(s['aces'], everyone)}
    open_files = {f"{f['share']}\\{f['path']}" for f in snap['files'] if f['share'] in shares_open and access(f['aces'], everyone)}
    text = defaultdict(list)
    for line in open(Path(index_dir) / 'chunks.jsonl', encoding='utf-8'):
        c = json.loads(line)
        if c['file'] in open_files and c['kind'] == 'unit':
            text[c['file']].append(c['text'].split('\n', 1)[-1])
    rows = []
    for f in sorted(open_files):
        s = signals('\n'.join(text.get(f, [])))
        weight = 5 * ('pay per person' in s) + 3 * ('ID numbers' in s) + 3 * ('password' in s) + 2 * ('bank account' in s) + ('pay figures' in s) + ('marked confidential' in s)
        if s:
            rows.append((weight, f, s))
    rows.sort(key=lambda r: (-r[0], r[1]))
    return {'everyone_sids': sorted(everyone), 'open_shares': sorted(shares_open), 'open_files': len(open_files),
            'flagged': [{'file': f, 'weight': w, 'signals': s} for w, f, s in rows]}


if __name__ == '__main__':
    r = report(sys.argv[1], sys.argv[2])
    print(f"Open to every employee: {r['open_files']} files, on shares {', '.join(r['open_shares'])}.")
    print(f"Every employee's token shares these SIDs: {', '.join(r['everyone_sids'])}")
    print(f"{len(r['flagged'])} of them look sensitive (review these first):")
    for x in r['flagged']:
        print(f"  [{x['weight']}] {x['file']}: " + ', '.join(f'{k} ({v})' for k, v in x['signals'].items()))
