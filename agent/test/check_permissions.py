# -*- coding: utf-8 -*-
"""Checks Test-Permissions.ps1's results against the ACL snapshot (proved equal to Windows by eval/check_acl.py):
- the SIDs in each person's token on FS1 (from the agent's Windows sign-in) equal the SIDs exported for them;
- the number of files the agent's early binding lets them open equals the permission layer's;
- every preview was served exactly when the person may open the file, and refused otherwise.

python agent/test/check_permissions.py agent/results/permissions-<stamp>.json"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from fileask.acl import readable_from_snapshot   # noqa: E402

from fileask.config import ACL_SNAPSHOT        # noqa: E402

SNAP = str(ACL_SNAPSHOT)


def main():
    res = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
    snap = json.loads(Path(SNAP).read_text(encoding='utf-8-sig'))
    readable = readable_from_snapshot(SNAP)
    bad, rows, previews = 0, [], []
    for sam, r in res.items():
        w = r['whoami']
        same_sids = set(w['sids']) == set(snap['tokens'][sam])
        same_count = w['can_open'] == len(readable[sam])
        bad += (not same_sids) + (not same_count) + (r['whoami_status'] != 200) + (w['user'].lower() != f'contoso\\{sam}')
        rows.append(f"| {sam} | {w['user']} | {w['package']} | {len(w['sids'])} | {'same' if same_sids else 'DIFFERENT'} | {w['can_open']} | {len(readable[sam])} |")
        for p in r['previews']:
            may = p['file'] in readable[sam]
            ok = (p['status'] == 200 and p['png']) if may else (p['status'] == 403)
            bad += not ok
            why = json.loads(p['body']).get('why', '') if p['body'] else ''
            previews.append(f"| {sam} | {p['file'].split(chr(92))[-1]} | {'yes' if may else 'no'} | {p['status']}{' PNG' if p['png'] else ''}{' (' + why + ')' if why else ''} | {'right' if ok else 'WRONG'} |")
    print('| Person | Signed in as | Package | SIDs in token | vs the snapshot | Can open (agent) | Can open (permission layer) |')
    print('|---|---|---|---|---|---|---|')
    print('\n'.join(rows))
    print()
    print('| Person | Preview of | May open (snapshot) | Agent answered | |')
    print('|---|---|---|---|---|')
    print('\n'.join(previews))
    print(f'\n{bad} problem(s)')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
