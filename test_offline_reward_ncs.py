"""Synthetic command-boundary tests. Not the actual NCS codec or game."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from test_offline_reward_data import gear, rows
import build_offline_reward_ncs as B


class OfflineRewardNcs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'Nexus-Data-gbx_ue_data_table0.ncs'
        self.source.write_text(json.dumps(gear()))
        self.parser = self.root / 'ncs_parser'
        self.parser.write_bytes(b'fake parser')
        self.oodle = self.root / 'oodle'
        self.oodle.write_bytes(b'fake oodle')
        self.calls = []
        self.corrupt_at = 0
        self.repak = self.root / 'repak'
        self.repak.write_bytes(b'fake repak')
        self.original_pak = self.root / 'original.pak'
        self.original_pak.write_bytes(b'fake pak')
        self.member = 'OakGame/Content/Nexus/' + self.source.name
        self.pack_bad = False

    def runner(self, args, cwd):
        exe, inp = Path(args[0]), args[1]
        if exe == self.repak:
            if inp == 'get':
                return self.source.read_bytes() if Path(args[2]) == self.original_pak else self.packed
            if inp == 'pack':
                self.packed = Path(args[2]).joinpath(*self.member.split('/')).read_bytes()
                Path(args[3]).write_bytes(b'packed')
                return b''
            if inp == 'list':
                return (self.member + ('\nextra' if self.pack_bad else '') + '\n').encode()
            if inp == 'info':
                return b'mount point: ../../../\nversion: V11\n'
            raise AssertionError(args)
        inp = Path(inp)
        self.calls.append(inp.suffix)
        dest = exe.parent / 'output'
        self.assertEqual(args[2:], ['--full','--oodle', self.oodle])
        data = json.loads(inp.read_text())
        if len(self.calls) == self.corrupt_at:
            rows(data)[0]['row_value']['guns_probability'] = 'unexpected'
        if inp.suffix == '.ncs':
            out = dest / 'json'
            out.mkdir(parents=True)
            (out / (inp.stem+'.json')).write_text(json.dumps(data))
            (out / (inp.stem+'_metadata.json')).write_text('{"opaque":true}')
        else:
            self.assertEqual(json.loads(inp.with_name(inp.stem+'_metadata.json').read_text()),
                             {'opaque': True})
            out = dest / 'ncs'
            out.mkdir(parents=True)
            (out / (inp.stem+'.ncs')).write_text(json.dumps(data))
        return b''

    def build(self, **kwargs):
        args = dict(source=self.source,source_sha=B.digest(self.source),
                    parser=self.parser,parser_sha=B.digest(self.parser),
                    oodle=self.oodle,oodle_sha=B.digest(self.oodle),
                    workspace=self.root,name='candidate',kind='gear',quantity='3',
                    offline_only=True,runner=self.runner)
        args.update(kwargs)
        return B.build(**args)

    def pak_args(self):
        return dict(repak=self.repak,repak_sha=B.digest(self.repak),original_pak=self.original_pak,
                    pak_sha=B.digest(self.original_pak),member=self.member,pak_version='V11')

    def test_verified_pipeline(self):
        original = self.source.read_bytes()
        manifest = self.build()
        self.assertEqual(self.calls,['.ncs','.json','.ncs','.json','.ncs'])
        out = self.root/'candidate'/self.source.name
        self.assertTrue(out.exists())
        self.assertEqual(B.digest(out),manifest['candidate_sha256'])
        self.assertEqual(self.source.read_bytes(),original)
        self.assertEqual(rows(json.loads(out.read_text()))[0]['row_value']['guns_howmany']['default']['constant'],
                         '6.000000')
        self.assertFalse(manifest['gameplay_verified'])
        self.assertFalse(manifest['installed'])

    def test_unchanged_roundtrip_rejects_corruption(self):
        self.corrupt_at = 3
        with self.assertRaisesRegex(ValueError,'unchanged NCS roundtrip'):
            self.build()
        self.assertFalse((self.root/'candidate').exists())

    def test_modified_roundtrip_rejects_corruption(self):
        self.corrupt_at = 5
        with self.assertRaisesRegex(ValueError,'modified NCS roundtrip'):
            self.build()
        self.assertFalse((self.root/'candidate').exists())

    def test_pak_roundtrip(self):
        manifest = self.build(**self.pak_args())
        self.assertTrue(manifest['pak_roundtrip'])
        self.assertEqual(B.digest(self.root/'candidate'/'candidate.pak'),manifest['pak_sha256'])

    def test_pak_extra_member_rejected(self):
        self.pack_bad = True
        with self.assertRaisesRegex(ValueError,'unexpected PAK members'):
            self.build(**self.pak_args())
        self.assertFalse((self.root/'candidate').exists())

    def test_wrong_input_hash_and_offline_refused(self):
        for args in ({'source_sha':'0'*64},{'offline_only':False}):
            with self.assertRaises(ValueError):
                self.build(**args)
        self.assertEqual(self.calls,[])

    def test_existing_candidate_preserved(self):
        self.build()
        old = (self.root/'candidate'/'manifest.json').read_bytes()
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual((self.root/'candidate'/'manifest.json').read_bytes(),old)

    def test_invalid_path_and_partial_pak_refused(self):
        for args in ({'repak':self.repak},dict(self.pak_args(), member='../'+self.source.name)):
            with self.assertRaises(ValueError):
                self.build(**args)
        self.assertEqual(self.calls,[])

    def test_no_change_and_family_mismatch_refused(self):
        for args in ({'quantity':'1'},{'kind':'pickup'}):
            with self.assertRaises(ValueError):
                self.build(**args)
        self.assertFalse((self.root/'candidate').exists())
