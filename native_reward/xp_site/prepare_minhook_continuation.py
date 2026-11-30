"""Opt-in patch of pinned BSD-2-Clause MinHook in the off-game build tree.
Never modifies the upstream repository, a game executable or allocated code.
"""
import hashlib
from pathlib import Path
import subprocess
import sys

PIN = 'c3fcafdc10146beb5919319d0683e44e3c30d537'
BLOB = '68a006a768c884372a34ee34043e20db079deba6'
root = Path(sys.argv[1])
p = root / 'src/hook.c'
original = subprocess.check_output(['git', '-C', str(root), 'show', PIN + ':src/hook.c'])
assert hashlib.sha1(b'blob '+str(len(original)).encode()+b'\0'+original).hexdigest() == BLOB
text = original.decode('utf-8')

def replace(a,b):
    global text
    if text.count(a) != 1:
        raise RuntimeError('unexpected pinned MinHook structure')
    text = text.replace(a,b)

replace('    UINT8  backup[8];', '    LPVOID pVerifiedContinuation; // Caller-owned registered continuation.\n    UINT8  backup[8];')
replace('return (DWORD_PTR)pHook->pTrampoline + pHook->newIPs[i];',
        'return (DWORD_PTR)(pHook->pVerifiedContinuation ? pHook->pVerifiedContinuation : pHook->pTrampoline) + pHook->newIPs[i];')
replace('                            pHook->pTrampoline = ct.pTrampoline;',
        '                            pHook->pTrampoline = ct.pTrampoline;\n                            pHook->pVerifiedContinuation = NULL;')
# Keep the owned route alive through disable, and do not remap its IP to a
# potentially still-patched original on a partial failure. No freeing here.
replace('MH_STATUS WINAPI MH_CreateHook(LPVOID pTarget, LPVOID pDetour, LPVOID *ppOriginal)',r'''// BL4 extension: only for an already validated, same-offset, push-only
// continuation. Caller owns its unwind table and lifetime through all calls.
// This does not make MinHook's thread enumeration/freeze atomic.
BOOL WINAPI BL4_MH_SetVerifiedContinuation(LPVOID target, LPVOID continuation, UINT prefixLength)
{
    BOOL ok = FALSE;
    EnterSpinLock();
    if (g_hHeap != NULL && continuation != NULL && prefixLength >= 5 && prefixLength <= 8 &&
        IsExecutableAddress(continuation))
    {
        UINT pos = FindHookEntry(target);
        if (pos != INVALID_HOOK_POS)
        {
            PHOOK_ENTRY h = &g_hooks.pItems[pos];
            UINT i;
            if (!h->isEnabled && !h->queueEnable && !h->patchAbove && !h->pVerifiedContinuation &&
                continuation != h->pTrampoline && continuation != h->pTarget && h->nIP >= 2 &&
                h->oldIPs[0] == 0 && h->oldIPs[h->nIP-1] == prefixLength &&
                memcmp(h->pTarget, continuation, prefixLength) == 0)
            {
                ok = TRUE;
                for (i = 0; i < h->nIP; ++i)
                    if (h->oldIPs[i] != h->newIPs[i] ||
                        (i && h->oldIPs[i] <= h->oldIPs[i-1])) ok = FALSE;
                if (ok)
                {
                    h->pVerifiedContinuation = continuation;
                    // Exercise the exact mapper used by ProcessThreadIPs.
                    for (i = 0; i < h->nIP; ++i)
                        if (FindNewIP(h, (DWORD_PTR)target + h->oldIPs[i]) !=
                            (DWORD_PTR)continuation + h->newIPs[i] ||
                            FindOldIP(h, (DWORD_PTR)continuation + h->newIPs[i]) != 0) ok = FALSE;
                    if (!ok) h->pVerifiedContinuation = NULL;
                }
            }
        }
    }
    LeaveSpinLock();
    return ok;
}

MH_STATUS WINAPI MH_CreateHook(LPVOID pTarget, LPVOID pDetour, LPVOID *ppOriginal)''')
patched = text.encode('utf-8')
current = p.read_bytes()
# Git may check out CRLF on Windows; compare normalized content only.
if current.replace(b'\r\n',b'\n') not in (original.replace(b'\r\n',b'\n'),patched.replace(b'\r\n',b'\n')):
    raise RuntimeError('unexpected MinHook source drift')
p.write_bytes(patched)
