"""Authenticate an owner-supplied on-disk receipt before native preparation.
No game activation, no process writes from this wrapper. The native library
compares the loaded image independently and creates a disabled hook. Private evidence remains
outside public source. This module is not an F8 control or an installer release.
"""
import ctypes as C
import hashlib
import json
from pathlib import Path
import struct
import sys


def validate_receipt(executable, receipt):
    """Check exact full-file hash, PE function bounds, body and unwind bytes."""
    p = Path(executable)
    def require(ok, reason):
        if not ok:
            raise ValueError(reason)
    begin, end, site, unwind = (receipt[k] for k in ('function_begin_rva', 'function_end_rva', 'site_rva', 'unwind_rva'))
    require(all(type(n) is int and 0 < n < 1<<32 for n in (begin,end,site,unwind)), 'invalid receipt RVAs')
    body = bytes.fromhex(receipt['body_hex'])
    meta = bytes.fromhex(receipt['unwind_header_and_slots_hex'])
    require(begin < site < end and end-begin == len(body) and 16 <= len(body) <= 4096, 'invalid receipt body')
    require(4 <= len(meta) <= 512 and meta[0] == 1 and meta[3] == 0 and len(meta)==4+2*((meta[2]+1)&~1), 'unsupported unwind receipt')
    with p.open('rb') as f:
        require(hashlib.file_digest(f,'sha256').hexdigest()==receipt['sha256'], 'executable hash differs')
        f.seek(0,2); size=f.tell()
        def at(off,n):
            require(0 <= off <= size-n, 'PE read outside file')
            f.seek(off); b=f.read(n); require(len(b)==n,'short PE read'); return b
        def u16(o): return struct.unpack('<H',at(o,2))[0]
        def u32(o): return struct.unpack('<I',at(o,4))[0]
        require(at(0,2)==b'MZ','not MZ')
        pe=u32(0x3c);require(at(pe,4)==b'PE\0\0' and u16(pe+4)==0x8664,'not x64 PE')
        count=u16(pe+6);opt_size=u16(pe+20);opt=pe+24
        require(0<count<=96 and opt_size>=144 and u16(opt)==0x20b and u32(opt+108)>3,'invalid PE32+ layout')
        table_rva,table_size=struct.unpack('<II',at(opt+136,8))
        require(table_size and table_size%12==0 and table_size<=64*1024*1024,'invalid exception directory')
        spans=[]
        for i in range(count):
            section=at(opt+opt_size+40*i,40)
            vs,va,rs,raw=struct.unpack_from('<IIII',section,8)
            spans.append((va,min(vs or rs,rs),raw,struct.unpack_from('<I',section,36)[0]))
        def mapped(rva,n,execute=False):
            hits=[(raw+rva-va,flags) for va,length,raw,flags in spans if va<=rva and rva-va+n<=length]
            require(len(hits)==1 and (not execute or hits[0][1]&0x20000000),'RVA mapping mismatch')
            return at(hits[0][0],n)
        require(mapped(begin,len(body),True)==body,'function body differs')
        require(mapped(unwind,len(meta))==meta,'unwind bytes differ')
        table=mapped(table_rva,table_size)
        require([r for r in struct.iter_unpack('<III',table) if r[0]<=site<r[1]]==[(begin,end,unwind)],'runtime function differs')
    return begin,end,body,unwind,meta


class PreparedEntry:
    """Same-process Windows preparation. Native transition exports are not exposed
    here: verified earned-source admission is still required before game activation."""
    def __init__(self, dll, receipt_path, dll_sha256):
        if sys.platform!='win32': raise OSError('requires Windows in the game process')
        receipt=json.loads(Path(receipt_path).read_text(encoding='utf-8'))
        k=C.WinDLL('kernel32',use_last_error=True)
        get=k.GetModuleFileNameW;get.argtypes=[C.c_void_p,C.POINTER(C.c_wchar),C.c_uint32];get.restype=C.c_uint32
        name=C.create_unicode_buffer(32768);n=get(None,name,len(name))
        if not 0<n<len(name) or Path(name.value).name.lower()!='borderlands4.exe':raise ValueError('not the game main image')
        begin,end,body,unwind,meta=validate_receipt(name.value,receipt)
        dll=Path(dll).resolve(strict=True)
        with dll.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=dll_sha256:raise ValueError('preparation DLL hash differs')
        self.library=C.WinDLL(str(dll))
        prepare=self.library.bl4_xp_prepare_entry
        prepare.argtypes=[C.c_uint32,C.c_uint32,C.c_char_p,C.c_uint32,C.c_uint32,C.c_char_p,C.c_uint32];prepare.restype=C.c_uint32
        self._discard=self.library.bl4_xp_discard_prepared_entry;self._discard.argtypes=[];self._discard.restype=C.c_uint32
        self.status=prepare(begin,end,body,len(body),unwind,meta,len(meta))
        # 2 explicitly retains native ownership; never present it as success.
        if self.status!=1:raise RuntimeError('preparation refused; restart game if native rollback retained resources')
    def discard(self):
        if self.status==1:
            self.status=0 if self._discard()==1 else 2
        return self.status==0
