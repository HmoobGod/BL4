"""Private NCS/PAK candidate builder using separately installed NcsParser and repak.

No game launch, installation, network, saves or deployment. Build only in a
dedicated private workspace outside the game tree. Source NCS and tool hashes
must be supplied from the owner's verified extraction/tool inventory.
"""
import argparse
import hashlib
import json
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

from prepare_offline_reward_data import prepare, no_duplicate_keys

MAX_BYTES = 64 * 1024 * 1024


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked(path, expected):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('regular input file required')
    path = path.resolve()
    if not re.fullmatch(r'[0-9a-fA-F]{64}', expected or '') or digest(path) != expected.lower():
        raise ValueError('input hash mismatch: ' + path.name)
    return path


def verify_raw_ncs(path):
    # NcsParser supports uncompressed outer frames (flags == 0).
    # Do not infer compression from failed Oodle loading or accept a
    # renamed decompressed blob. The declared sizes must match exactly.
    size=path.stat().st_size
    if not 16 < size <= MAX_BYTES:
        raise ValueError('invalid raw NCS size')
    with path.open('rb') as f:
        magic,flags,raw,body=struct.unpack('<4sIII',f.read(16))
    if magic[1:]!=b'NCS' or magic[0]!=1 or flags!=0 or raw!=body or body!=size-16:
        raise ValueError('not a supported uncompressed NCS frame')


def convert_raw_ncs(original, target, decoder):
    # Reuse the existing pinned, bounded decoder. No guessed raw blocks,
    # no proprietary Oodle library, and no failed-decode fallback.
    from tools.ncs_decoder.decode_ncs import decode
    data=original.read_bytes()
    if len(data)<16 or data[:4]!=b'\x01NCS':
        raise ValueError('invalid original NCS frame')
    flags,declared,stored=struct.unpack_from('<III',data,4)
    if flags==0:
        raise ValueError('compressed source required for decoder conversion')
    payload=decode(data,decoder)
    if len(payload)!=declared:
        raise ValueError('decoder payload size mismatch')
    with target.open('xb') as f:
        f.write(struct.pack('<4sIII',data[:4],0,len(payload),len(payload)))
        f.write(payload)
    verify_raw_ncs(target)


def read_json(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError('missing or oversized codec output')
    def reject_constant(value):
        raise ValueError('nonfinite JSON value')
    return json.loads(path.read_bytes(), object_pairs_hook=no_duplicate_keys,
                      parse_constant=reject_constant)


def equal_json(a, b):
    # Type-sensitive equality, including dependencies, arrays and opaque fields.
    return json.dumps(a, sort_keys=True, ensure_ascii=False, allow_nan=False) == json.dumps(
        b, sort_keys=True, ensure_ascii=False, allow_nan=False)


def is_type_wrapper(node):
    if type(node) is not dict or '__typeFlags' not in node:
        return False
    if (set(node) != {'__typeFlags', 'value'} or type(node['__typeFlags']) is not int
            or not 0 <= node['__typeFlags'] <= 0xffffffff):
        raise ValueError('unrecognized codec type wrapper')
    return True


def flatten_typed(node):
    """Project a codec tree to the existing reviewed transformer schema."""
    if is_type_wrapper(node):
        return flatten_typed(node['value'])
    if type(node) is dict:
        return {key: flatten_typed(value) for key, value in node.items()}
    if type(node) is list:
        return [flatten_typed(value) for value in node]
    return node


def apply_typed_edits(node, before, after):
    """Restore scalar-only edits to the original tree without losing flags."""
    if equal_json(before, after):
        return node
    if is_type_wrapper(node):
        return {'__typeFlags': node['__typeFlags'],
                'value': apply_typed_edits(node['value'], before, after)}
    if type(node) is dict and type(before) is dict and type(after) is dict:
        if set(node) != set(before) or set(before) != set(after):
            raise ValueError('reward edit changed object shape')
        return {k: apply_typed_edits(v, before[k], after[k]) for k, v in node.items()}
    if type(node) is list and type(before) is list and type(after) is list:
        if len(node) != len(before) or len(before) != len(after):
            raise ValueError('reward edit changed array shape')
        return [apply_typed_edits(n, b, a) for n, b, a in zip(node, before, after)]
    if (type(node) is str and type(before) is str and type(after) is str
            and node == before and re.fullmatch(r'(?:0|[1-9][0-9]{0,5})\.[0-9]{6}', before)
            and re.fullmatch(r'(?:0|[1-9][0-9]{0,5})\.[0-9]{6}', after)):
        return after
    raise ValueError('reward edit was not a reviewed numeric leaf replacement')


def write_json(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def invoke(args, cwd):
    # Do not include private codec logs or data in terminal output.
    result = subprocess.run([str(x) for x in args], cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=300, check=False)
    if result.returncode:
        raise ValueError('external codec failed: ' + Path(args[0]).name)
    return result.stdout


class Codec:
    def __init__(self, parser, oodle, work, runner=invoke):
        self.work = Path(work)
        self.work.mkdir()
        self.binary = self.work / parser.name
        shutil.copy2(parser, self.binary)
        self.oodle = oodle
        self.runner = runner

    def call(self, path):
        output = self.work / 'output'
        if output.exists():
            shutil.rmtree(output)
        args=[self.binary, path, '--full']
        if self.oodle is not None:
            args+=['--oodle',self.oodle]
        self.runner(args, self.work)
        return output

    def decode(self, ncs, target):
        out = self.call(ncs)
        target.mkdir()
        for suffix in ('.json', '_metadata.json'):
            name = ncs.stem + suffix
            source = out / 'json' / name
            read_json(source)
            shutil.copy2(source, target / name)
        return target / (ncs.stem + '.json'), target / (ncs.stem + '_metadata.json')

    def encode(self, data, target):
        out = self.call(data)
        encoded = out / 'ncs' / (data.stem + '.ncs')
        if encoded.is_symlink() or not encoded.is_file() or not 0 < encoded.stat().st_size <= MAX_BYTES:
            raise ValueError('missing or invalid encoded NCS')
        target.mkdir()
        dest = target / encoded.name
        shutil.copy2(encoded, dest)
        return dest


def member_path(value, basename):
    # PAK names are case-sensitive and relative to the canonical UE mount.
    path = PurePosixPath(value)
    if (not value or '\\' in value or ':' in value or path.is_absolute()
            or str(path) != value or any(p in ('..', '.') for p in path.parts)
            or path.name != basename or len(path.parts) < 2):
        raise ValueError('invalid original PAK member path')
    return path


def pack_candidate(repak, original_pak, member, version, original, candidate, work, runner=invoke):
    if not re.fullmatch(r'V(?:[1-9][0-9]*[A-Z]?)', version):
        raise ValueError('explicit verified PAK version required')
    member = member_path(member, original.name)
    # Verify the exact original member against the extracted source.
    original_info = runner([repak, 'info', original_pak], work).decode('utf-8').splitlines()
    if 'mount point: ../../../' not in original_info or 'version: '+version not in original_info:
        raise ValueError('original PAK mount/version mismatch')
    extracted = runner([repak, 'get', original_pak, str(member)], work)
    if hashlib.sha256(extracted).hexdigest() != digest(original):
        raise ValueError('original PAK member mismatch')
    tree = work / 'pack_input'
    target = tree.joinpath(*member.parts)
    target.parent.mkdir(parents=True)
    shutil.copy2(candidate, target)
    # Deliberately not a deployable patch-suffix name.
    pak = work / 'candidate.pak'
    runner([repak, 'pack', tree, pak, '--version', version, '--mount-point', '../../../'], work)
    listed = runner([repak, 'list', pak], work).decode('utf-8').splitlines()
    if listed != [str(member)]:
        raise ValueError('unexpected PAK members')
    info = runner([repak, 'info', pak], work).decode('utf-8').splitlines()
    if 'mount point: ../../../' not in info or 'version: '+version not in info:
        raise ValueError('PAK mount/version mismatch')
    extracted = runner([repak, 'get', pak, str(member)], work)
    if extracted != candidate.read_bytes():
        raise ValueError('packed NCS bytes mismatch')
    return pak


def cash_pool_metadata(metadata, changes):
    """Append exactly one new numeric value, without reindexing old strings.

    The reviewed itempool encoder indexes valueStrings directly when its
    remap is inactive. Refuse index-width changes and all other metadata edits.
    """
    if len(changes)!=1 or changes[0][0]!='itempool_trait_loot_cash':
        raise ValueError('unsupported cash pool metadata change')
    _,old,new=changes[0]
    if not re.fullmatch(r'(?:[2-3][0-9]|40)\.000000',new) or old!='20.000000':
        raise ValueError('unexpected cash pool string')
    strings=metadata.get('valueStrings'); count=metadata.get('valueStringsDeclaredCount')
    remaps=metadata.get('tableRemaps')
    if (type(strings) is not list or any(type(v) is not str for v in strings)
            or type(count) is not int or count!=len(strings) or count<2
            or old not in strings or type(remaps) is not dict or set(remaps)!={'itempool'}
            or remaps['itempool'].get('valueStrings')!={'count':0,'valueBitWidth':0,'values':[]}):
        raise ValueError('cash pool string table cannot be safely extended')
    if new in strings:return metadata
    if (count-1).bit_length()!=count.bit_length():
        raise ValueError('cash pool string index width would change')
    result=dict(metadata)
    result['valueStrings']=strings+[new]
    result['valueStringsDeclaredCount']=count+1
    return result


def build(source, source_sha, parser, parser_sha, oodle, oodle_sha, workspace,
          name, kind, quantity='1', cash='1', eridium='1', *, offline_only=False,
          repak=None, repak_sha=None, original_pak=None, pak_sha=None,
          member=None, pak_version=None, raw_ncs=False, decoder=None, decoder_sha=None,
          runner=invoke):
    if offline_only is not True:
        raise ValueError('private offline-only acknowledgement required')
    if kind in ('cash-pool','cash-child','cash-eridium') and raw_ncs is not True:
        raise ValueError('cash pool/child string extension requires raw NCS mode')
    source = checked(source, source_sha)
    parser = checked(parser, parser_sha)
    if raw_ncs is True:
        if oodle is not None or oodle_sha is not None:
            raise ValueError('raw NCS mode must not load Oodle')
        if decoder is not None or decoder_sha is not None:
            decoder=checked(decoder,decoder_sha)
        else:
            verify_raw_ncs(source)
    else:
        if decoder is not None or decoder_sha is not None:
            raise ValueError('decoder conversion requires raw NCS mode')
        oodle = checked(oodle, oodle_sha)
    if source.stat().st_size > MAX_BYTES or not re.fullmatch(
            r'Nexus-Data-(?:gbx_ue_data_table|inv|inv_aspect|itempool)[0-9]+\.ncs', source.name):
        raise ValueError('unsupported source NCS filename or size')
    if (kind == 'gear' and not source.name.startswith('Nexus-Data-gbx_ue_data_table')) or (
            kind == 'pickup' and not re.fullmatch(r'Nexus-Data-inv[0-9]+\.ncs', source.name)) or (
            kind == 'cash-aspect' and not re.fullmatch(r'Nexus-Data-inv_aspect[0-9]+\.ncs', source.name)) or (
            kind == 'cash-pool' and not re.fullmatch(r'Nexus-Data-itempool[0-9]+\.ncs', source.name)) or (
            kind in ('cash-child','cash-eridium') and source.name not in ('Nexus-Data-inv0.ncs','Nexus-Data-inv4.ncs')):
        raise ValueError('source family mismatch')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}', name):
        raise ValueError('invalid candidate name')
    workspace = Path(workspace)
    if workspace.is_symlink() or not workspace.is_dir():
        raise ValueError('existing dedicated private workspace required')
    workspace = workspace.resolve()
    if any(p.lower() in ('oakgame', 'paks', 'saved', 'savegames') for p in workspace.parts):
        raise ValueError('workspace must be outside installed game and saves')
    destination = workspace / name
    if destination.exists() or destination.is_symlink():
        raise ValueError('candidate already exists')
    pak_args = (repak, repak_sha, original_pak, pak_sha, member, pak_version)
    if any(x is not None for x in pak_args):
        if not all(x is not None for x in pak_args):
            raise ValueError('all PAK provenance parameters required')
        repak = checked(repak, repak_sha)
        original_pak = checked(original_pak, pak_sha)
        member_path(member, source.name)
    with tempfile.TemporaryDirectory(prefix='.reward-build-', dir=workspace) as temp:
        work = Path(temp)
        codec = Codec(parser, oodle, work / 'codec', runner)
        # Decode an isolated copy, never the original file.
        original = work / source.name
        shutil.copy2(source, original)
        if digest(original) != source_sha.lower():
            raise ValueError('source changed while copying')
        codec_source=original
        if decoder is not None:
            raw_dir=work/'raw_source';raw_dir.mkdir()
            codec_source=raw_dir/original.name
            convert_raw_ncs(original,codec_source,decoder)
        decoded, metadata = codec.decode(codec_source, work / 'decoded')
        baseline = read_json(decoded)
        # An unchanged encode/decode must succeed before modifying data.
        roundtrip = codec.encode(decoded, work / 'noop')
        if raw_ncs:
            verify_raw_ncs(roundtrip)
        check, check_metadata = codec.decode(roundtrip, work / 'noop_decoded')
        if not equal_json(read_json(check), baseline):
            raise ValueError('unchanged NCS roundtrip changed decoded fields')
        if raw_ncs and (not equal_json(read_json(metadata),read_json(check_metadata))
                        or digest(roundtrip)!=digest(codec_source)):
            raise ValueError('raw NCS unchanged roundtrip not byte exact')
        edits = work / 'edits'
        edits.mkdir()
        patched = edits / decoded.name
        shutil.copy2(metadata, edits / metadata.name)
        # Full NcsParser outputs may contain per-node __typeFlags wrappers.
        # Preserve original flags and metadata; only edit reviewed leaf values.
        intended_metadata=read_json(metadata)
        child_record=None
        if kind=='cash-eridium':
            from cash_child_experiment import edit_cash_eridium
            from prepare_offline_reward_data import factor
            if factor(quantity,5)!=1:
                raise ValueError('separate gear file required')
            typed,intended_metadata,changes,child_record=edit_cash_eridium(
                baseline,intended_metadata,source.name,cash,eridium)
        elif kind=='cash-child':
            from cash_child_experiment import edit_cash_child
            from prepare_offline_reward_data import factor
            if factor(quantity,5)!=1 or factor(eridium,10)!=1:
                raise ValueError('ordinary cash child experiment must remain independent')
            typed,intended_metadata,changes,child_record=edit_cash_child(
                baseline,intended_metadata,source.name,cash)
        else:
            projected = flatten_typed(baseline)
            projection_path = work / 'projection.json'
            projection_out = work / 'projection_edited.json'
            write_json(projection_path, projected)
            changes, _ = prepare(projection_path, projection_out, digest(projection_path),
                                 kind, quantity, cash, eridium)
            if not changes:
                raise ValueError('no actual reward change requested')
            transformed = read_json(projection_out)
            typed = apply_typed_edits(baseline, projected, transformed)
            if not equal_json(flatten_typed(typed), transformed):
                raise ValueError('typed edit did not preserve projected result')
            if kind=='cash-pool':
                intended_metadata=cash_pool_metadata(intended_metadata,changes)
        write_json(patched, typed)
        if kind in ('cash-pool','cash-child','cash-eridium'):
            (edits/metadata.name).unlink()
            write_json(edits/metadata.name,intended_metadata)
        candidate = codec.encode(patched, work / 'encoded')
        if raw_ncs:
            verify_raw_ncs(candidate)
        redecoded, candidate_metadata = codec.decode(candidate, work / 'encoded_decoded')
        if not equal_json(read_json(redecoded), read_json(patched)):
            raise ValueError('modified NCS roundtrip changed intended or untouched fields')
        if raw_ncs and kind=='cash-pool':
            # Raw frame size changes with an appended string; all other
            # header fields and metadata must still match exactly.
            size=candidate.stat().st_size-16
            intended_metadata=dict(intended_metadata)
            intended_metadata['ncsHeader']=dict(intended_metadata['ncsHeader'],
                                              uncompressedSize=size,bodySize=size)
        if raw_ncs and kind in ('cash-child','cash-eridium'):
            from cash_child_experiment import expected_child_metadata
            intended_metadata=expected_child_metadata(intended_metadata,read_json(candidate_metadata),
                                                      child_record,candidate.stat().st_size-16)
        if raw_ncs and not equal_json(intended_metadata,read_json(candidate_metadata)):
            raise ValueError('raw NCS modified roundtrip changed metadata')
        if digest(candidate) == digest(codec_source):
            raise ValueError('encoded candidate unexpectedly identical to source')
        pak = None
        if repak is not None:
            pak = pack_candidate(repak, original_pak, member, pak_version,
                                 original, candidate, work, runner)
        # Check all pinned external inputs again before publishing any files.
        for path, sha in ((source,source_sha),(parser,parser_sha)):
            checked(path, sha)
        if oodle is not None:
            checked(oodle,oodle_sha)
        if decoder is not None:
            checked(decoder,decoder_sha)
        if repak is not None:
            checked(repak, repak_sha)
            checked(original_pak, pak_sha)
        manifest = {'source_name': source.name, 'source_sha256': source_sha.lower(),
                    'parser_sha256': parser_sha.lower(), 'oodle_sha256': oodle_sha.lower() if oodle_sha else None,
                    'raw_ncs': raw_ncs, 'byte_exact_baseline': raw_ncs,
                    'decoded_source_sha256': digest(codec_source),
                    'decoder_sha256': decoder_sha.lower() if decoder_sha else None,
                    'kind': kind, 'quantity': str(quantity), 'cash': str(cash),
                    'eridium': str(eridium), 'changes': changes,
                    'baseline_roundtrip': True, 'modified_roundtrip': True,
                    'candidate_sha256': digest(candidate), 'offline_only': True,
                    'installed': False, 'gameplay_verified': False}
        if kind in ('cash-child','cash-eridium'):
            manifest.update(structural_child_override=True,inheritance_verified=False,
                            conflicts_with_separate_inventory_reward_paks=True,
                            composed_from_same_original=kind=='cash-eridium')
        if pak is not None:
            manifest.update(pak_sha256=digest(pak), original_pak_sha256=pak_sha.lower(),
                            repak_sha256=repak_sha.lower(), pak_version=pak_version,
                            member=member, pak_roundtrip=True)
        # Publish into a new directory only, with rollback on partial writes.
        destination.mkdir()
        try:
            shutil.copy2(candidate, destination / candidate.name)
            if pak is not None:
                shutil.copy2(pak, destination / 'candidate.pak')
            (destination / 'manifest.json').write_text(
                json.dumps(manifest, indent=2, allow_nan=False)+'\n', encoding='utf-8')
        except BaseException:
            shutil.rmtree(destination)
            raise
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('source','source-sha','parser','parser-sha','workspace','name','kind'):
        p.add_argument('--'+key, required=True)
    for key in ('quantity','cash','eridium'):
        p.add_argument('--'+key, default='1')
    for key in ('oodle','oodle-sha','decoder','decoder-sha','repak','repak-sha','original-pak','pak-sha','member','pak-version'):
        p.add_argument('--'+key)
    p.add_argument('--raw-ncs', action='store_true', help='Explicit uncompressed source frame; no Oodle')
    p.add_argument('--offline-only', action='store_true', required=True)
    args = vars(p.parse_args())
    print(json.dumps(build(**args), indent=2))


if __name__ == '__main__':
    main()
