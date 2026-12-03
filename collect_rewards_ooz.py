"""Read-only BL4 reward collection with an independently built Oozextract decoder.

Run from the tested Windows CI archive. Requires Python 3.11+, no Oodle DLL.
The game must be closed. Only the private reward ZIP leaves your computer
if you choose to upload it. No game files, saves or installed mods are edited.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import types
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen

COLLECTOR_BLOB = 'cc4d08985f5641b245cf9a4c7b8e62210b661a3c'
READER_BLOB = '55f7b3766afba4b7954e044acce055f4e1ec203a'
READER_URL = ('https://raw.githubusercontent.com/lagarrueal/borderlands4-save-editor/'
              '4e25cc3b2e540c1265f77eac7ba8b71363e012fb/tools/pakncs.py')
MAX = 128 * 1024 * 1024
MAX_COMP = MAX + 1024 * 1024


def verify_blob(data, expected):
    sha = hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()
    if sha != expected:
        raise ValueError('Pinned source identity mismatch.')
    return data


def file_sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def decoder_from_bundle(here):
    exe = here / ('bl4_ooz.exe' if sys.platform == 'win32' else 'bl4_ooz')
    digest = (here / 'decoder.sha256').read_text(encoding='ascii').strip()
    if (not re.fullmatch(r'[0-9a-f]{64}', digest) or not exe.is_file()
            or exe.is_symlink() or file_sha(exe) != digest):
        raise ValueError('Decoder missing or SHA256 mismatch; use the tested CI archive.')
    return exe, digest


def decode_block(exe, comp, n):
    if type(comp) is not bytes or not 0 < len(comp) <= MAX_COMP or type(n) is not int or not 0 < n <= MAX:
        raise ValueError('Invalid or oversized compressed block.')
    try:
        r = subprocess.run([str(exe), 'decompress', str(n)], input=comp,
                           capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError('Open-source decoder could not run or timed out.') from exc
    if r.returncode or len(r.stdout) != n:
        raise ValueError('Open-source decoder rejected block (exit %s, output %s/%s): %s'
                         % (r.returncode, len(r.stdout), n, r.stderr[:400].decode('utf-8', 'replace')))
    return r.stdout


def load_collector(here):
    path = here / 'collect_native_ncs.py'
    data = verify_blob(path.read_bytes(), COLLECTOR_BLOB)
    module = types.ModuleType('bl4_pinned_collector')
    module.__file__ = str(path)
    exec(compile(data, str(path), 'exec'), module.__dict__)
    return module


def reader_bytes(here):
    path = here / 'pakncs.py'
    if path.is_file():
        return verify_blob(path.read_bytes(), READER_BLOB)
    print('Downloading pinned public PAK reader; no game data is uploaded.')
    with urlopen(READER_URL, timeout=30) as response:
        data = response.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise ValueError('Reader exceeded size limit.')
    return verify_blob(data, READER_BLOB)


def self_test(exe):
    # Kraken quantum memset encoding: restart+type 6, special quantum,
    # repeated byte. Also verify an uncompressed Oodle stream and rejection.
    assert decode_block(exe, bytes.fromhex('8c0607ffff41'), 4096) == b'A' * 4096
    assert decode_block(exe, bytes.fromhex('4c06') + b'BL4', 3) == b'BL4'
    for invalid, size in [(b'bad', 3), (bytes.fromhex('4c06') + b'BL4!', 3),
                          (bytes.fromhex('4c06') + b'BL', 3)]:
        try:
            decode_block(exe, invalid, size)
        except ValueError:
            continue
        raise ValueError('Decoder incorrectly accepted invalid fixture.')
    print('5 decoder integration checks passed.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--self-test', action='store_true')
    args = p.parse_args()
    if sys.version_info < (3, 11):
        raise ValueError('Python 3.11+ required.')
    here = Path(__file__).resolve().parent
    exe, digest = decoder_from_bundle(here)
    self_test(exe)
    if args.self_test:
        return
    collector = load_collector(here)
    print('Close Borderlands 4 before continuing. No Oodle DLL is needed.')
    game = Path(input('Game installation root (contains OakGame): ').strip().strip('"')).resolve(strict=True)
    game_exe = game / 'OakGame/Binaries/Win64/Borderlands4.exe'
    if not game_exe.is_file() or not (game / 'OakGame/Content/Paks').is_dir():
        raise ValueError('Wrong installation root: executable or Paks missing.')
    possible = Path.home() / 'Documents/My Games/Borderlands 4/Saved/PersistentDownloadDir/Gearbox/Patch'
    if possible.is_dir():
        print('Possible official patch root:', possible)
        prompt = 'Official patch root (Enter for detected path, - to omit): '
    else:
        prompt = 'Official patch root, if applicable (Enter to omit): '
    value = input(prompt).strip().strip('"')
    patch = (possible.resolve() if not value and possible.is_dir() else
             Path(value).resolve(strict=True) if value and value != '-' else None)
    if patch is not None and not patch.is_dir():
        raise ValueError('Patch root must be a directory.')
    output = here / ('BL4_Current_Rewards_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '.zip')
    if output.is_relative_to(game) or (patch and output.is_relative_to(patch)):
        raise ValueError('Extract this bundle outside game and patch directories.')
    exe_sha = file_sha(game_exe)
    with tempfile.TemporaryDirectory(prefix='bl4_reward_reader_') as temp:
        reader = Path(temp) / 'pakncs.py'
        reader.write_bytes(reader_bytes(here))
        backend = collector.load_backend(reader)
        backend.oodle = lambda comp, n: decode_block(exe, comp, n)
        print('Collecting current reward data; reading game archives only.')
        report = collector.collect(game, patch, output, backend, reward_only=True,
                                   expected_exe_sha256=exe_sha)
    print('Collected:', len(report['files']), 'NCS files')
    print('Coverage:', json.dumps(report['coverage'], sort_keys=True))
    print('Decoder SHA256:', digest)
    print('Private output:', output)
    print('Upload only this ZIP to your private BL4 Mods Info Drive folder.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, EOFError, AssertionError) as exc:
        print('Collection stopped:', exc, file=sys.stderr)
        sys.exit(1)
