# -*- coding: utf-8 -*-
"""The permission layer's early binding: decide who may read which file from the ACLs Windows stores, using the SIDs
of the person's real token (as the file server builds it), the way Windows' own access check works:

- The DACL is walked in its stored order (explicit entries first, then inherited ones, nearest parent first).
- A deny entry that covers a right not yet granted refuses access; allow entries add rights until all are granted.
- Only the read rights count (what opening a file for reading asks for).
- The share's own permission is checked the same way, and access needs both.

Inherit-only entries don't apply to the file itself. Not handled, because the lab doesn't use them: conditional ACEs
(Dynamic Access Control), owner rights, mandatory labels. Anything this layer gets wrong is caught by the live check
at the end (opening the file as the person), and the referee measures how often that would happen."""
import json

READ_CONTROL, SYNCHRONIZE = 0x20000, 0x100000
FILE_READ_DATA, FILE_READ_EA, FILE_READ_ATTRIBUTES = 0x1, 0x8, 0x80
GENERIC_READ_FILE = READ_CONTROL | SYNCHRONIZE | FILE_READ_DATA | FILE_READ_EA | FILE_READ_ATTRIBUTES   # 0x120089
GENERIC_ALL = 0x10000000
GENERIC_READ = 0x80000000


def _mask(m):
    """Map generic bits (seen in share descriptors) to the file rights they stand for."""
    out = m & 0x0FFFFFFF
    if m & GENERIC_ALL:
        out |= 0x1F01FF
    if m & GENERIC_READ:
        out |= GENERIC_READ_FILE
    return out


def access(aces, sids, desired=GENERIC_READ_FILE):
    granted = 0
    for typ, sid, mask, _inherited, inherit_only in aces:
        if inherit_only or sid not in sids:
            continue
        m = _mask(mask)
        if typ == 'deny':
            if m & desired & ~granted:
                return False
        else:
            granted |= m & desired
            if granted == desired:
                return True
    return False


def readable_from_snapshot(snapshot_path):
    """{person: set('Share\\path')} computed from the exported ACLs and tokens."""
    snap = json.loads(open(snapshot_path, encoding='utf-8-sig').read())
    out = {}
    for person, sids in snap['tokens'].items():
        sidset = set(sids)
        ok = set()
        share_ok = {name: access(s['aces'], sidset) for name, s in snap['shares'].items()}
        for f in snap['files']:
            if share_ok.get(f['share']) and access(f['aces'], sidset):
                ok.add(f"{f['share']}\\{f['path']}")
        out[person] = ok
    return out
