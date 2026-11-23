# -*- coding: utf-8 -*-
"""Is the permission layer right? Compares who may read what, computed by fileask.acl from FS1's exported ACLs and
the people's real token SIDs, with the referee's truth (every person opened every file over SMB). Must be 0 differences."""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
from fileask.acl import readable_from_snapshot   # noqa: E402

snap = sys.argv[1] if len(sys.argv) > 1 else rf'{CACHE}\acl-snapshot.json'
truth_path = sys.argv[2] if len(sys.argv) > 2 else str(ROOT / 'lab' / 'referee' / 'truth.csv')
pred = readable_from_snapshot(snap)
checks, diff = 0, []
for r in csv.DictReader(open(truth_path, encoding='utf-8')):
    key = f"{r['share']}\\{r['path']}"
    got = key in pred.get(r['person'], set())
    checks += 1
    if got != (r['can_read'] == '1'):
        diff.append(f"{r['person']}: {key}: ACL layer says {'read' if got else 'no'}, Windows said {'read' if r['can_read'] == '1' else 'no'}")
print(f'{checks} checks, {len(diff)} differences between the ACL layer and the referee')
for d in diff[:30]:
    print('  ', d)
sys.exit(1 if diff else 0)
