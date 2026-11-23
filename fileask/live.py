# -*- coding: utf-8 -*-
"""The late binding: before a passage reaches the model, open its file over SMB as the person and keep it only if
Windows says yes. The early binding (fileask.acl) can be stale (a permission changed since indexing) or wrong (a
case it doesn't model); this check is Windows' own answer, at answer time.

Here, on a PC outside the domain, the person's credentials travel only to the network (LOGON32_LOGON_NEW_CREDENTIALS,
like "runas /netonly"; no rights needed on this PC), and the open is a real SMB session. A service on the file server
would impersonate the caller's own token instead; an endpoint running as the user would just open the file."""
import ctypes
from ctypes import wintypes

_advapi = ctypes.WinDLL('advapi32', use_last_error=True)
_kernel = ctypes.WinDLL('kernel32', use_last_error=True)
_advapi.LogonUserW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
_advapi.ImpersonateLoggedOnUser.argtypes = [wintypes.HANDLE]
_kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_kernel.CreateFileW.restype = wintypes.HANDLE
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]
GENERIC_READ, SHARE_ALL, OPEN_EXISTING = 0x80000000, 0x7, 3
INVALID = wintypes.HANDLE(-1).value


class Person:
    """Holds a network-only logon for one person; check() opens UNC paths as them."""

    def __init__(self, user, domain, password):
        self.token = wintypes.HANDLE()
        if not _advapi.LogonUserW(user, domain, password, 9, 3, ctypes.byref(self.token)):   # NEW_CREDENTIALS, WINNT50
            raise OSError(ctypes.get_last_error(), f'logon failed for {domain}\\{user}')

    def check(self, paths):
        """{path: 0 if readable, else the Windows error (5 = access denied)}."""
        out = {}
        if not _advapi.ImpersonateLoggedOnUser(self.token):
            raise OSError(ctypes.get_last_error(), 'impersonation failed')
        try:
            for p in paths:
                h = _kernel.CreateFileW(p, GENERIC_READ, SHARE_ALL, None, OPEN_EXISTING, 0, None)
                if h == INVALID or h is None:
                    out[p] = ctypes.get_last_error()
                else:
                    _kernel.CloseHandle(h)
                    out[p] = 0
        finally:
            _advapi.RevertToSelf()
        return out

    def close(self):
        if self.token:
            _kernel.CloseHandle(self.token)
            self.token = None


def keep_readable(person, hits, server):
    """The hits whose file this person can open right now, plus what was dropped (and why)."""
    paths = {h['file']: f"\\\\{server}\\{h['file']}" for h in hits}
    res = person.check(sorted(set(paths.values())))
    kept = [h for h in hits if res[paths[h['file']]] == 0]
    dropped = [(h['file'], res[paths[h['file']]]) for h in hits if res[paths[h['file']]] != 0]
    return kept, dropped
