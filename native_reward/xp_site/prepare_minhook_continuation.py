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
previous_patch = text.encode('utf-8')
# The verified single-hook route must report failed cache/protection restoration.
# Keep the upstream behavior for other hooks. Once patch bytes were written,
# keep the actual enabled state even if cleanup fails.
replace("    VirtualProtect(pPatchTarget, patchSize, oldProtect, &oldProtect);\n\n    // Just-in-case measure.\n    FlushInstructionCache(GetCurrentProcess(), pPatchTarget, patchSize);", """    BOOL restored = VirtualProtect(pPatchTarget, patchSize, oldProtect, &oldProtect);
    BOOL flushed = FlushInstructionCache(GetCurrentProcess(), pPatchTarget, patchSize);""")
replace("    pHook->queueEnable = enable;\n\n    return MH_OK;", """    pHook->queueEnable = enable;

    if (pHook->pVerifiedContinuation && (!restored || !flushed))
        return MH_ERROR_MEMORY_PROTECT;
    return MH_OK;""")
replace('MH_STATUS WINAPI MH_CreateHook(LPVOID pTarget, LPVOID pDetour, LPVOID *ppOriginal)',r'''// Strict single-hook transition for the independently owned continuation.
// 0 = refusal before patch; 1 = success; 2 = uncertain transition/cleanup.
// Caller retains the hook entry, relay, continuation, unwind and gateway
// for process lifetime after ANY attempted activation. No thread handles are
// reopened by ID. No patch on an inaccessible thread or changed thread set.
// Two snapshots do not prevent externally created threads after the final
// snapshot; this is not a general stop-the-world primitive.
static BOOL BL4_MH_MatchesTransitionBytes(PHOOK_ENTRY hook, BOOL enabled)
{
    JMP_REL expected;
    if (!enabled)
        return memcmp(hook->pTarget, hook->backup, sizeof(JMP_REL)) == 0;
    expected.opcode = 0xE9;
    expected.operand = (UINT32)((LPBYTE)hook->pDetour - ((LPBYTE)hook->pTarget + sizeof(JMP_REL)));
    return memcmp(hook->pTarget, &expected, sizeof(expected)) == 0;
}

UINT WINAPI BL4_MH_TransitionVerified(LPVOID target, BOOL enable)
{
    UINT result = 0, pos, i, j;
    FROZEN_THREADS first = {0}, second = {0};
    HANDLE *handles = NULL;
    PHOOK_ENTRY hook = NULL;
    BOOL relocated = FALSE;
    EnterSpinLock();
    if (!g_hHeap || g_hooks.size != 1) goto done;
    pos = FindHookEntry(target);
    if (pos == INVALID_HOOK_POS) goto done;
    hook = &g_hooks.pItems[pos];
    if (!hook->pVerifiedContinuation || hook->patchAbove || hook->isEnabled == enable ||
        hook->queueEnable != hook->isEnabled || !BL4_MH_MatchesTransitionBytes(hook, hook->isEnabled)) goto done;
    if (!EnumerateThreads(&first) || first.size > 4096) goto done;
    if (first.size)
    {
        handles = (HANDLE*)HeapAlloc(g_hHeap, HEAP_ZERO_MEMORY, first.size * sizeof(HANDLE));
        if (!handles) goto done;
    }
    for (i = 0; i < first.size; ++i)
    {
        HANDLE h = OpenThread(THREAD_ACCESS, FALSE, first.pItems[i]);
        if (!h) goto done;
        if (GetProcessIdOfThread(h) != GetCurrentProcessId() || GetThreadId(h) != first.pItems[i] ||
            SuspendThread(h) == (DWORD)-1)
        {
            CloseHandle(h);
            goto done;
        }
        handles[i] = h;
    }
    if (!EnumerateThreads(&second) || first.size != second.size) goto done;
    for (i = 0; i < second.size; ++i)
    {
        for (j = 0; j < first.size && first.pItems[j] != second.pItems[i]; ++j) {}
        if (j == first.size) goto done;
    }
    for (i = 0; i < first.size; ++i)
    {
        CONTEXT c;
        DWORD_PTR ip, next;
        c.ContextFlags = CONTEXT_CONTROL;
        if (!GetThreadContext(handles[i], &c)) goto done;
#if defined(_M_X64) || defined(__x86_64__)
        ip = c.Rip;
#else
        ip = c.Eip;
#endif
        // Only original instruction boundaries inside the actual overwrite
        // need relocation. During disable leave all live gateway/relay/owned
        // instructions where they are; all those allocations stay alive.
        if (!enable || ip < (DWORD_PTR)target || ip - (DWORD_PTR)target >= sizeof(JMP_REL)) continue;
        next = FindNewIP(hook, ip);
        if (!next) goto done;
#if defined(_M_X64) || defined(__x86_64__)
        c.Rip = next;
#else
        c.Eip = next;
#endif
        relocated = TRUE;
        if (!SetThreadContext(handles[i], &c)) goto done;
    }
    if (!BL4_MH_MatchesTransitionBytes(hook, hook->isEnabled)) goto done;
    result = 2; // any patch attempt must retain all executable resources
    if (EnableHookLL(pos, enable) == MH_OK && hook->isEnabled == enable &&
        BL4_MH_MatchesTransitionBytes(hook, enable)) result = 1;
done:
    if (relocated && result == 0) result = 2;
    if (handles)
    {
        for (i = 0; i < first.size; ++i)
        {
            if (handles[i])
            {
                if (ResumeThread(handles[i]) == (DWORD)-1) result = 2;
                CloseHandle(handles[i]);
            }
        }
        HeapFree(g_hHeap, 0, handles);
    }
    if (first.pItems) HeapFree(g_hHeap, 0, first.pItems);
    if (second.pItems) HeapFree(g_hHeap, 0, second.pItems);
    LeaveSpinLock();
    return result;
}

MH_STATUS WINAPI MH_CreateHook(LPVOID pTarget, LPVOID pDetour, LPVOID *ppOriginal)''')
patched = text.encode('utf-8')
current = p.read_bytes()
# Git may check out CRLF on Windows; compare normalized content only.
if current.replace(b'\r\n',b'\n') not in tuple(x.replace(b'\r\n',b'\n') for x in (original,previous_patch,patched)):
    raise RuntimeError('unexpected MinHook source drift')
p.write_bytes(patched)
