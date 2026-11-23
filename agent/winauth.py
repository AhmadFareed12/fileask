# -*- coding: utf-8 -*-
"""Windows sign-in and impersonation for the file agent, with ctypes only (no pywin32).

- Sign-in: HTTP Negotiate (Kerberos, NTLM as the fallback) through SSPI's AcceptSecurityContext, with the agent's own
  inbound credentials. The agent runs as SYSTEM, so Kerberos tickets for HTTP/fs1 (an alias of the computer account's
  HOST SPN) are decrypted with the computer account's key. No passwords anywhere.
- Who: QuerySecurityContextToken gives the person's token, as Windows built it on this server for this sign-in (a
  network logon). Its SIDs (the user and the enabled groups, without the logon SID or deny-only groups, as .NET's
  WindowsIdentity reports them) feed the early binding, fileask.acl.
- Live check: the agent impersonates that token and opens files by their local path; Windows decides.
- Shares: a local open skips the share permission, so the share's own security descriptor is read live from the
  registry (where the Server service keeps it) and evaluated with the same SIDs."""
import ctypes
import struct
import winreg
from ctypes import wintypes

_secur32 = ctypes.WinDLL('secur32', use_last_error=True)
_advapi = ctypes.WinDLL('advapi32', use_last_error=True)
_kernel = ctypes.WinDLL('kernel32', use_last_error=True)


class SecHandle(ctypes.Structure):
    _fields_ = [('dwLower', ctypes.c_size_t), ('dwUpper', ctypes.c_size_t)]


class TimeStamp(ctypes.Structure):
    _fields_ = [('LowPart', wintypes.DWORD), ('HighPart', wintypes.LONG)]


class SecBuffer(ctypes.Structure):
    _fields_ = [('cbBuffer', wintypes.ULONG), ('BufferType', wintypes.ULONG), ('pvBuffer', ctypes.c_void_p)]


class SecBufferDesc(ctypes.Structure):
    _fields_ = [('ulVersion', wintypes.ULONG), ('cBuffers', wintypes.ULONG), ('pBuffers', ctypes.POINTER(SecBuffer))]


class SecPkgInfoW(ctypes.Structure):
    _fields_ = [('fCapabilities', wintypes.ULONG), ('wVersion', wintypes.USHORT), ('wRPCID', wintypes.USHORT),
                ('cbMaxToken', wintypes.ULONG), ('Name', wintypes.LPWSTR), ('Comment', wintypes.LPWSTR)]


class NegotiationInfoW(ctypes.Structure):
    _fields_ = [('PackageInfo', ctypes.POINTER(SecPkgInfoW)), ('NegotiationState', wintypes.ULONG)]


class NamesW(ctypes.Structure):
    # c_void_p, not LPWSTR: ctypes turns an LPWSTR field into a Python str on access, and freeing that copy instead of
    # SSPI's own buffer corrupts the heap (it crashed the first agent, 0xC0000374)
    _fields_ = [('sUserName', ctypes.c_void_p)]


class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [('Sid', ctypes.c_void_p), ('Attributes', wintypes.DWORD)]


class TOKEN_GROUPS1(ctypes.Structure):
    _fields_ = [('GroupCount', wintypes.DWORD), ('Groups', SID_AND_ATTRIBUTES * 1)]


PH = ctypes.POINTER(SecHandle)
_secur32.AcquireCredentialsHandleW.argtypes = [wintypes.LPWSTR, wintypes.LPWSTR, wintypes.ULONG, ctypes.c_void_p, ctypes.c_void_p,
                                               ctypes.c_void_p, ctypes.c_void_p, PH, ctypes.POINTER(TimeStamp)]
_secur32.AcquireCredentialsHandleW.restype = ctypes.c_long
_secur32.AcceptSecurityContext.argtypes = [PH, PH, ctypes.POINTER(SecBufferDesc), wintypes.ULONG, wintypes.ULONG, PH,
                                           ctypes.POINTER(SecBufferDesc), ctypes.POINTER(wintypes.ULONG), ctypes.POINTER(TimeStamp)]
_secur32.AcceptSecurityContext.restype = ctypes.c_long
_secur32.CompleteAuthToken.argtypes = [PH, ctypes.POINTER(SecBufferDesc)]
_secur32.CompleteAuthToken.restype = ctypes.c_long
_secur32.QuerySecurityContextToken.argtypes = [PH, ctypes.POINTER(wintypes.HANDLE)]
_secur32.QuerySecurityContextToken.restype = ctypes.c_long
_secur32.QueryContextAttributesW.argtypes = [PH, wintypes.ULONG, ctypes.c_void_p]
_secur32.QueryContextAttributesW.restype = ctypes.c_long
_secur32.FreeContextBuffer.argtypes = [ctypes.c_void_p]
_secur32.DeleteSecurityContext.argtypes = [PH]
_secur32.FreeCredentialsHandle.argtypes = [PH]
_advapi.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
_advapi.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_advapi.ImpersonateLoggedOnUser.argtypes = [wintypes.HANDLE]
_kernel.LocalFree.argtypes = [ctypes.c_void_p]
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_kernel.CreateFileW.restype = wintypes.HANDLE

SECPKG_CRED_INBOUND, SECBUFFER_TOKEN, SECURITY_NATIVE_DREP = 1, 2, 0x10
ASC_REQ_ALLOCATE_MEMORY, ASC_REQ_CONNECTION = 0x100, 0x800
SEC_E_OK, SEC_I_CONTINUE_NEEDED, SEC_I_COMPLETE_NEEDED, SEC_I_COMPLETE_AND_CONTINUE = 0, 0x00090312, 0x00090313, 0x00090314
SECPKG_ATTR_NAMES, SECPKG_ATTR_NEGOTIATION_INFO = 1, 12
SE_GROUP_ENABLED, SE_GROUP_USE_FOR_DENY_ONLY, SE_GROUP_LOGON_ID = 0x4, 0x10, 0xC0000000
GENERIC_READ, SHARE_ALL, OPEN_EXISTING = 0x80000000, 0x7, 3
INVALID_HANDLE = wintypes.HANDLE(-1).value


def _check(status, what):
    if status & 0x80000000:
        raise OSError(f'{what} failed: 0x{status & 0xFFFFFFFF:08X}')


class Credentials:
    """The agent's own inbound Negotiate credentials (as SYSTEM: the computer account)."""

    def __init__(self, package='Negotiate'):
        self.handle = SecHandle()
        exp = TimeStamp()
        _check(_secur32.AcquireCredentialsHandleW(None, package, SECPKG_CRED_INBOUND, None, None, None, None,
                                                  ctypes.byref(self.handle), ctypes.byref(exp)), 'AcquireCredentialsHandle')

    def close(self):
        if self.handle:
            _secur32.FreeCredentialsHandle(ctypes.byref(self.handle))
            self.handle = None


def _sid_str(psid):
    s = ctypes.c_void_p()
    if not _advapi.ConvertSidToStringSidW(psid, ctypes.byref(s)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.wstring_at(s.value)
    finally:
        _kernel.LocalFree(s.value)


def _token_info(token, cls):
    n = wintypes.DWORD()
    _advapi.GetTokenInformation(token, cls, None, 0, ctypes.byref(n))
    buf = ctypes.create_string_buffer(n.value)
    if not _advapi.GetTokenInformation(token, cls, buf, n, ctypes.byref(n)):
        raise ctypes.WinError(ctypes.get_last_error())
    return buf


def token_sids(token):
    """The user's SID, then the enabled groups (no logon SID, no deny-only groups): what WindowsIdentity reports, and
    what the ACL snapshot's tokens were exported as."""
    user = SID_AND_ATTRIBUTES.from_buffer(_token_info(token, 1))          # TokenUser
    out = [_sid_str(user.Sid)]
    buf = _token_info(token, 2)                                            # TokenGroups
    count = TOKEN_GROUPS1.from_buffer(buf).GroupCount
    groups = (SID_AND_ATTRIBUTES * count).from_address(ctypes.addressof(buf) + TOKEN_GROUPS1.Groups.offset)
    for g in groups:
        if (g.Attributes & (SE_GROUP_ENABLED | SE_GROUP_USE_FOR_DENY_ONLY | SE_GROUP_LOGON_ID)) == SE_GROUP_ENABLED:
            out.append(_sid_str(g.Sid))
    return out


class Identity:
    """A signed-in person: their token (from SSPI), name, SIDs and the package that signed them in."""

    def __init__(self, token, name, package):
        self.token, self.name, self.package = token, name, package
        self.sids = token_sids(token)
        self.sidset = frozenset(self.sids)
        self.key = name.lower()

    @property
    def sam(self):
        return self.name.split('\\')[-1].lower()

    def close(self):
        if self.token:
            _kernel.CloseHandle(self.token)
            self.token = None


class Impersonate:
    """with Impersonate(identity): ... runs as the person on this thread (Windows decides every open)."""

    def __init__(self, ident):
        self.ident = ident

    def __enter__(self):
        if not _advapi.ImpersonateLoggedOnUser(self.ident.token):
            raise ctypes.WinError(ctypes.get_last_error())
        return self

    def __exit__(self, *a):
        if not _advapi.RevertToSelf():
            raise SystemExit('RevertToSelf failed: stopping rather than going on as someone else')


def can_open(path):
    """0 if the current thread's token may open the file for reading, else the Windows error (5 = access denied)."""
    h = _kernel.CreateFileW(path, GENERIC_READ, SHARE_ALL, None, OPEN_EXISTING, 0, None)
    if h in (INVALID_HANDLE, None, 0):
        return ctypes.get_last_error() or 5
    _kernel.CloseHandle(h)
    return 0


class ServerContext:
    """One Negotiate exchange on one HTTP connection (Kerberos: one leg; NTLM: two)."""

    def __init__(self, creds):
        self.creds = creds
        self.handle = SecHandle()
        self.started = False
        self.legs = 0

    def step(self, token_in):
        """-> ('ok' | 'continue', token_out bytes)."""
        self.legs += 1
        ibuf = ctypes.create_string_buffer(token_in, len(token_in))
        isec = SecBuffer(len(token_in), SECBUFFER_TOKEN, ctypes.cast(ibuf, ctypes.c_void_p))
        idesc = SecBufferDesc(0, 1, ctypes.pointer(isec))
        osec = SecBuffer(0, SECBUFFER_TOKEN, None)
        odesc = SecBufferDesc(0, 1, ctypes.pointer(osec))
        attrs, exp = wintypes.ULONG(), TimeStamp()
        status = _secur32.AcceptSecurityContext(ctypes.byref(self.creds.handle), ctypes.byref(self.handle) if self.started else None,
                                                ctypes.byref(idesc), ASC_REQ_ALLOCATE_MEMORY | ASC_REQ_CONNECTION, SECURITY_NATIVE_DREP,
                                                ctypes.byref(self.handle), ctypes.byref(odesc), ctypes.byref(attrs), ctypes.byref(exp))
        self.started = True
        out = b''
        if osec.pvBuffer:
            out = ctypes.string_at(osec.pvBuffer, osec.cbBuffer)
            _secur32.FreeContextBuffer(osec.pvBuffer)
        _check(status, 'AcceptSecurityContext')
        if status in (SEC_I_COMPLETE_NEEDED, SEC_I_COMPLETE_AND_CONTINUE):
            _check(_secur32.CompleteAuthToken(ctypes.byref(self.handle), ctypes.byref(odesc)), 'CompleteAuthToken')
        return ('continue' if status in (SEC_I_CONTINUE_NEEDED, SEC_I_COMPLETE_AND_CONTINUE) else 'ok'), out

    def identity(self):
        tok = wintypes.HANDLE()
        _check(_secur32.QuerySecurityContextToken(ctypes.byref(self.handle), ctypes.byref(tok)), 'QuerySecurityContextToken')
        names = NamesW()
        _check(_secur32.QueryContextAttributesW(ctypes.byref(self.handle), SECPKG_ATTR_NAMES, ctypes.byref(names)), 'QueryContextAttributes(names)')
        name = ctypes.wstring_at(names.sUserName)
        _secur32.FreeContextBuffer(names.sUserName)
        package = '?'
        neg = NegotiationInfoW()
        if _secur32.QueryContextAttributesW(ctypes.byref(self.handle), SECPKG_ATTR_NEGOTIATION_INFO, ctypes.byref(neg)) == SEC_E_OK and neg.PackageInfo:
            package = neg.PackageInfo.contents.Name
            _secur32.FreeContextBuffer(ctypes.cast(neg.PackageInfo, ctypes.c_void_p))
        return Identity(tok.value, name, package)

    def close(self):
        if self.started:
            _secur32.DeleteSecurityContext(ctypes.byref(self.handle))
            self.started = False


# --- the share's own permission, live ----------------------------------------------------------------------------
def _parse_sid(b, o):
    rev, n = b[o], b[o + 1]
    auth = int.from_bytes(b[o + 2:o + 8], 'big')
    subs = struct.unpack_from(f'<{n}I', b, o + 8)
    return 'S-%d-%d' % (rev, auth) + ''.join(f'-{s}' for s in subs)


def parse_sd(b):
    """A self-relative security descriptor's DACL as fileask.acl's ACE tuples: (type, sid, mask, inherited, inherit_only)."""
    off_dacl = struct.unpack_from('<I', b, 16)[0]
    if not off_dacl:
        return None                                     # no DACL: everyone
    count = struct.unpack_from('<H', b, off_dacl + 4)[0]
    o, aces = off_dacl + 8, []
    for _ in range(count):
        typ, flags, size = struct.unpack_from('<BBH', b, o)
        if typ in (0, 1):                               # ACCESS_ALLOWED_ACE, ACCESS_DENIED_ACE
            mask = struct.unpack_from('<I', b, o + 4)[0]
            aces.append(('allow' if typ == 0 else 'deny', _parse_sid(b, o + 8), mask, bool(flags & 0x10), bool(flags & 0x08)))
        o += size
    return aces


def share_aces(name):
    """The share permission as the Server service enforces it now, or None if the share has no stored descriptor."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Services\LanmanServer\Shares\Security') as k:
            sd, _ = winreg.QueryValueEx(k, name)
    except OSError:
        return None
    return parse_sd(bytes(sd))
