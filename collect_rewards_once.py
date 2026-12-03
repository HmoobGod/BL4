"""Run beside the verified BL4 reward collector (Python 3.11+).

Read-only local game collection; no installation or save access. Downloads
only the pinned public PAK reader when it is not already beside the collector.
"""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen
from datetime import datetime

COLLECTOR_BLOB = 'cc4d08985f5641b245cf9a4c7b8e62210b661a3c'
READER_BLOB = '55f7b3766afba4b7954e044acce055f4e1ec203a'
READER_URL = ('https://raw.githubusercontent.com/lagarrueal/borderlands4-save-editor/'
              '4e25cc3b2e540c1265f77eac7ba8b71363e012fb/tools/pakncs.py')


def verify_blob(data, expected):
    actual = hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()
    if actual != expected:
        raise ValueError('Source identity mismatch; stop and recover the pinned source.')
    return data


def read_path(prompt, optional=False):
    value = input(prompt).strip().strip('"')
    if not value and optional:
        return None
    if not value:
        raise ValueError('A path is required.')
    return Path(value).expanduser().resolve(strict=True)


def command(collector, game, reader, output, sha, patch=None, oodle=None):
    cmd = [sys.executable, str(collector), '--game', str(game), '--backend', str(reader),
           '--output', str(output), '--reward-only', '--expected-exe-sha256', sha]
    if patch is not None:
        cmd += ['--patch-root', str(patch)]
    if oodle is not None:
        cmd += ['--oodle', str(oodle)]
    return cmd


def main():
    if sys.version_info < (3, 11):
        raise ValueError('Python 3.11 or newer is required.')
    if '--help' in sys.argv[1:]:
        print(__doc__)
        return 0
    here = Path(__file__).resolve().parent
    collector = here / 'collect_native_ncs.py'
    collector_bytes = verify_blob(collector.read_bytes(), COLLECTOR_BLOB)
    print('Close Borderlands 4 first. No game files or saves will be edited.')
    game = read_path('Game installation root (contains OakGame): ')
    exe = game / 'OakGame/Binaries/Win64/Borderlands4.exe'
    if not exe.is_file() or not (game / 'OakGame/Content/Paks').is_dir():
        raise ValueError('Wrong installation root: executable or Paks missing.')
    patch = read_path('Official downloaded patch root, if applicable (Enter to skip): ', True)
    if patch is not None and not patch.is_dir():
        raise ValueError('Patch root must be a directory.')
    dlls = sorted(p for p in game.rglob('oo2core_9_win64.dll') if p.is_file()
                  and not p.is_symlink() and p.resolve().is_relative_to(game))
    oodle = None
    if len(dlls) == 1:
        print('Installed Oodle candidate:', dlls[0])
        if input('Use this installed DLL? [y/N]: ').strip().lower() == 'y':
            oodle = dlls[0]
    if oodle is None:
        oodle = read_path('Trusted installed oo2core_9_win64.dll (Enter to skip): ', True)
    if oodle is not None and (not oodle.is_file() or oodle.name.lower() != 'oo2core_9_win64.dll'):
        raise ValueError('Wrong Oodle library name.')
    output = here / ('BL4_Current_Rewards_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '.zip')
    if output.is_relative_to(game) or (patch and output.is_relative_to(patch)):
        raise ValueError('Extract the collector outside the game and patch directories.')
    with exe.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    with tempfile.TemporaryDirectory(prefix='bl4_reward_collection_') as temp:
        folder = Path(temp)
        reader = folder / 'pakncs.py'
        local_reader = here / 'pakncs.py'
        if local_reader.is_file():
            data = local_reader.read_bytes()
        else:
            print('Downloading pinned public reader; no game data is uploaded.')
            with urlopen(READER_URL, timeout=30) as response:
                data = response.read(2 * 1024 * 1024 + 1)
            if len(data) > 2 * 1024 * 1024:
                raise ValueError('Reader exceeded size limit.')
        reader.write_bytes(verify_blob(data, READER_BLOB))
        pinned_collector = folder / collector.name
        pinned_collector.write_bytes(collector_bytes)
        result = subprocess.run(command(pinned_collector, game, reader, output, sha, patch, oodle), check=False)
        if result.returncode:
            return result.returncode
    if not output.is_file():
        raise ValueError('Collector did not produce an archive.')
    print('Upload only this ZIP to your private BL4 Mods Info Drive folder:')
    print(output)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, EOFError) as exc:
        print('Collection stopped:', exc, file=sys.stderr)
        sys.exit(1)
