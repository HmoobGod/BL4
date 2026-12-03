"""Private offline BL4 reward trial: audit, stage ONE candidate, rollback.

Does not launch the game, edit saves, change network settings, or remove other
mods. Windows stage/rollback require a closed game. Keep all network access
physically disconnected throughout gameplay and use a disposable character.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

TRIAL_NAME = 'BL4CustomRewardTrial_999_P.pak'
EXE_HASH = 'ba75f7c2874b16efb5536a5c0cc28918a03efd3e55d790d2e4db57de0c3a353a'
DECODER_HASH = 'f9cd11f877e6c0b348b59aba987bcfb058919c1b2d61043623deade380355cbf'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def canonical_member(path):
    return '/'.join(p for p in path.replace('\\','/').split('/') if p and p not in ('.','..')).casefold()


def inventory_signature(rows):
    return Counter((r['name'].casefold(),r['size'],tuple(r['priority'])) for r in rows)


def inspect_sources(game,patch,collector,backend,snapshot,targets):
    paks=collector.discover(game,patch)
    sig=inventory_signature({'name':p.name,'size':p.stat().st_size,'priority':collector._priority(p)} for p in paks)
    if sig!=inventory_signature(snapshot['indexed_paks']):
        raise ValueError('Recognized PAK inventory changed since collection; stop for review.')
    recognized=set(paks)
    roots=[game/'OakGame/Content/Paks']+([patch] if patch else [])
    all_paks={p.resolve() for root in roots for p in root.rglob('*') if p.is_file() and p.suffix.casefold()=='.pak'}
    target_keys={t['name'].casefold():t for t in targets}
    selected={}
    for p in sorted(all_paks|recognized):
        stamp=(p.stat().st_size,p.stat().st_mtime_ns)
        try: index=backend.list_entries(p)
        except Exception as exc:
            raise ValueError('Cannot inspect PAK '+p.name+'; conflict status unknown.') from exc
        for member,entry in index.items():
            name=member.replace('\\','/').rsplit('/',1)[-1].casefold()
            if name not in target_keys:continue
            target=target_keys[name]
            if p not in recognized or collector._priority(p)[0]>23:
                raise ValueError('Competing non-baseline PAK: '+p.name+' / '+name)
            if canonical_member(member)!=canonical_member(target['entry']):
                raise ValueError('Unexpected competing member path in '+p.name)
            priority=collector._priority(p)
            old=selected.get(name)
            if old and old[0]==priority:raise ValueError('Ambiguous target priority: '+name)
            if not old or old[0]<priority:selected[name]=(priority,p,entry,stamp)
        if stamp!=(p.stat().st_size,p.stat().st_mtime_ns):raise ValueError('PAK changed during audit')
    if set(selected)!=set(target_keys):raise ValueError('Missing target source')
    for name,target in target_keys.items():
        _,p,entry,stamp=selected[name]
        if p.name.casefold()!=target['pak'].casefold() or entry is None:
            raise ValueError('Winning source changed: '+name)
        data=backend.read_entry(p,entry)
        if (len(data)!=target['size'] or hashlib.sha256(data).hexdigest()!=target['sha256'] or
                stamp!=(p.stat().st_size,p.stat().st_mtime_ns)):
            raise ValueError('Winning source bytes changed: '+name)
    return len(all_paks|recognized)


def windows_guard(offline=False):
    if sys.platform!='win32':raise ValueError('Windows owner action only')
    script="if (Get-Process -Name 'Borderlands4*' -ErrorAction SilentlyContinue) { exit 10 }; "
    if offline:
        script+="if (Get-NetAdapter -IncludeHidden -ErrorAction Stop | Where-Object { $_.Status -eq 'Up' }) { exit 11 }; "
        script+="if (Get-NetRoute -ErrorAction Stop | Where-Object { $_.DestinationPrefix -in @('0.0.0.0/0','::/0') }) { exit 12 }; "
    script+="exit 0"
    r=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',"$ErrorActionPreference='Stop'; "+script],capture_output=True,timeout=30)
    if r.returncode==10:raise ValueError('Close Borderlands 4 first.')
    if r.returncode:raise ValueError('Offline/closed-game check failed; disconnect all network adapters and try again.')


def write_trial(src,dst,digest):
    if sha(src)!=digest:raise ValueError('Candidate PAK hash mismatch')
    created=False
    try:
        with dst.open('xb') as stream:
            created=True
            stream.write(src.read_bytes())
        if sha(dst)!=digest:raise ValueError('Trial copy hash mismatch')
    except BaseException:
        if created:dst.unlink(missing_ok=True)
        raise


def remove_trial(dst,allowed):
    if not dst.exists() and not dst.is_symlink():return False
    if dst.is_symlink() or not dst.is_file() or sha(dst) not in allowed:
        raise ValueError('Unexpected file at trial path; will not delete it.')
    dst.unlink();return True


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('audit','stage','rollback'));p.add_argument('--lane',default='gear3x')
    p.add_argument('--game',required=True,type=Path);p.add_argument('--patch',type=Path)
    p.add_argument('--collector-folder',type=Path,help='Previously verified DLL-free collector folder')
    a=p.parse_args();here=Path(__file__).resolve().parent;game=a.game.resolve(strict=True)
    manifest=json.loads((here/'trial_manifest.json').read_text());lanes=manifest['lanes']
    dst=game/'OakGame/Content/Paks'/TRIAL_NAME
    if not dst.parent.is_dir() or not dst.parent.resolve().is_relative_to(game):
        raise ValueError('Invalid game PAK directory.')
    windows_guard(offline=a.action=='stage')
    if a.action=='rollback':
        print('Trial removed.' if remove_trial(dst,{v['sha256'] for v in lanes.values()}) else 'No trial installed.');return
    if a.patch is None or a.collector_folder is None:
        raise ValueError('Audit and stage require patch and collector-folder paths.')
    patch=a.patch.resolve(strict=True)
    if a.lane not in lanes:raise ValueError('Unknown trial lane')
    if dst.exists() or dst.is_symlink():raise ValueError('Rollback the previous trial first.')
    if sha(game/'OakGame/Binaries/Win64/Borderlands4.exe')!=EXE_HASH:raise ValueError('Game executable changed since collection.')
    if here.is_relative_to(game) or here.is_relative_to(patch):raise ValueError('Extract trial bundle outside game and patch folders.')
    folder=a.collector_folder.resolve(strict=True);sys.path.insert(0,str(folder))
    import collect_rewards_ooz as O
    exe,digest=O.decoder_from_bundle(folder)
    if digest!=DECODER_HASH:raise ValueError('Use the verified owner decoder.')
    collector=O.load_collector(folder)
    reader=here/'pakncs.py'
    if not reader.exists():
        if a.action=='stage':raise ValueError('Run audit while connected first to cache pinned reader.')
        with reader.open('xb') as stream:stream.write(O.reader_bytes(folder))
    backend=collector.load_backend(reader);backend.oodle=lambda comp,n:O.decode_block(exe,comp,n)
    lane=lanes[a.lane];src=here/lane['file'];targets=lane['sources']
    if sha(src)!=lane['sha256']:raise ValueError('Candidate PAK hash mismatch')
    count=inspect_sources(game,patch,collector,backend,manifest,targets)
    print('PASS:',count,'PAK indexes inspected; target source bytes and candidate SHA256 match.')
    if a.action=='audit':print('Read-only audit complete. Nothing installed.');return
    print('Use a disposable character, disable Steam Cloud for BL4, and back up original saves first. Keep all network adapters disconnected until rollback.')
    if input('Type OFFLINE to acknowledge these conditions: ')!='OFFLINE':raise ValueError('Stage cancelled.')
    windows_guard(offline=True)
    write_trial(src,dst,lane['sha256']);print('Installed one trial:',dst)
    print('Launch manually in offline solo mode. After testing close BL4 and run rollback before reconnecting.')


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,RuntimeError,EOFError,subprocess.SubprocessError) as exc:
        print('Trial stopped:',exc,file=sys.stderr);sys.exit(1)
