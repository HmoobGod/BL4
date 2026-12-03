"""Real repak integration test using only synthetic payloads, not BL4 assets."""
import hashlib
import struct
import sys
import tempfile
from pathlib import Path
from build_offline_reward_ncs import pack_candidate, invoke, digest

def run(repak):
    with tempfile.TemporaryDirectory() as temp:
        work=Path(temp)
        member='Engine/Content/_NCS/Nexus-Data-gbx_ue_data_table0.ncs'
        # Frame-shaped synthetic bytes only: not a decodable game table.
        def frame(payload):
            return struct.pack('<4sIII',b'\x01NCS',0,len(payload),len(payload))+payload
        original=work/Path(member).name
        original.write_bytes(frame(b'synthetic baseline'))
        changed=work/'changed.ncs'
        changed.write_bytes(frame(b'synthetic replacement'))
        tree=work/'original_input'
        path=tree/member
        path.parent.mkdir(parents=True)
        path.write_bytes(original.read_bytes())
        (tree/'unrelated.txt').write_text('do not include')
        base=work/'original.pak'
        invoke([repak,'pack',tree,base,'--version','V11','--mount-point','../../../'],work)
        before=digest(base)
        candidate=pack_candidate(repak,base,member,'V11',original,changed,work)
        assert digest(base)==before
        assert invoke([repak,'get',base,member],work)==original.read_bytes()
        assert invoke([repak,'get',candidate,member],work)==changed.read_bytes()
        assert invoke([repak,'list',candidate],work).decode().splitlines()==[member]
        print('Real repak V11 pack/info/list/get: PASS')
        print('Source unchanged and unrelated member excluded: PASS')
        print('repak SHA256:',digest(repak))
        print('Synthetic candidate SHA256:',digest(candidate))
        print('No actual NCS semantics, game mount, or gameplay tested.')

if __name__=='__main__':
    run(Path(sys.argv[1]).resolve(strict=True))
