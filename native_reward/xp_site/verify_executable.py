"""Read-only executable preflight for an independently reviewed candidate descriptor.
Never opens the process, scans memory, installs a hook, or infers a signature.
A match establishes on-disk identity and one interior instruction boundary only.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path


def check(path, desc):
    def require(ok, reason):
        if not ok:
            raise ValueError(reason)
    require(path.stat().st_size == desc['game_bytes'], 'executable length differs')
    with path.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
        require(digest == desc['game_sha256'], 'executable SHA256 differs')
        def at(offset, size):
            require(0 <= offset <= desc['game_bytes']-size, 'PE offset outside file')
            f.seek(offset); data=f.read(size)
            require(len(data)==size, 'short PE read')
            return data
        def u16(offset): return struct.unpack('<H', at(offset,2))[0]
        def u32(offset): return struct.unpack('<I', at(offset,4))[0]
        require(at(0,2)==b'MZ', 'not a PE executable')
        pe=u32(0x3c); require(at(pe,4)==b'PE\0\0', 'missing PE signature')
        require(u16(pe+4)==0x8664, 'not AMD64')
        sections=u16(pe+6); opt_size=u16(pe+20); opt=pe+24
        require(0<sections<=96 and opt_size>=144 and u16(opt)==0x20b, 'invalid PE32+ layout')
        require(u32(opt+108)>3, 'missing exception directory')
        pdata_rva,pdata_size=struct.unpack('<II',at(opt+112+3*8,8))
        require(pdata_rva and pdata_size and pdata_size%12==0 and pdata_size<=64*1024*1024,'invalid runtime function table')
        spans=[]
        for i in range(sections):
            s=at(opt+opt_size+i*40,40)
            virtual_size,va,raw_size,raw_ptr=struct.unpack_from('<IIII',s,8)
            flags=struct.unpack_from('<I',s,36)[0]
            spans.append((va,virtual_size,raw_ptr,raw_size,flags))
        def map_rva(rva,size,executable=False):
            candidates=[(raw+(rva-va),flags) for va,vs,raw,rs,flags in spans
                        if va<=rva and rva-va+size<=min(vs or rs,rs)]
            require(len(candidates)==1,'RVA not uniquely file backed')
            off,flags=candidates[0]
            require(not executable or (flags&0x20000000)!=0,'candidate is not executable')
            return off
        site=desc['xp_rva']; signature=bytes.fromhex(desc['expected_prefix'])
        begin,end=desc['function_range']
        require(begin<site<end and signature and site+len(signature)<=end,'not an interior candidate')
        require(at(map_rva(site,len(signature),True),len(signature))==signature,'candidate prefix differs')
        table=at(map_rva(pdata_rva,pdata_size),pdata_size)
        matches=[(b,e,u) for b,e,u in struct.iter_unpack('<III',table) if b<=site<e]
        require(len(matches)==1 and matches[0][:2]==(begin,end),'enclosing runtime function differs')
        require(matches[0][2]!=0,'missing unwind record')
        # Only check that the recorded unwind data is mapped; no claim about
        # gateway unwind safety or full register provenance.
        map_rva(matches[0][2],4)
        return {'sha256':digest,'site_rva':site,'function_range':[begin,end],
                'classification':'historical interior candidate; NOT installation approval'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('executable',type=Path);p.add_argument('descriptor',type=Path)
    a=p.parse_args()
    try: print(json.dumps(check(a.executable,json.loads(a.descriptor.read_text())),indent=2))
    except (OSError,ValueError,KeyError,struct.error,TypeError) as exc: p.exit(1,f'HOLD: {exc}\n')
