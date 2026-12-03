"""Synthetic command-boundary tests. Not the actual NCS codec or game."""
import copy
import json
import tempfile
import struct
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

    def test_typed_codec_preserves_wrappers_and_dependencies(self):
        data = gear()
        cell = rows(data)[0]['row_value']['guns_howmany']
        cell['default'] = {'__typeFlags':515,'value':{
            'constant':{'__typeFlags':513,'value':'2.000000'}}}
        cell['defaultchance'] = {'__typeFlags':515,'value':cell['defaultchance']}
        entry = data['gbx_ue_data_table']['records'][0]['entries'][0]
        entry['__dep_entries'] = [{'opaque':{'__typeFlags':999,'value':'unknown'}}]
        self.source.write_text(json.dumps(data))
        manifest = self.build()
        result = json.loads((self.root/'candidate'/self.source.name).read_text())
        updated = rows(result)[0]['row_value']['guns_howmany']
        self.assertEqual(updated['default'], {'__typeFlags':515,'value':{
            'constant':{'__typeFlags':513,'value':'6.000000'}}})
        self.assertEqual(updated['defaultchance'], cell['defaultchance'])
        self.assertEqual(result['gbx_ue_data_table']['records'][0]['entries'][0]['__dep_entries'],
                         entry['__dep_entries'])
        self.assertTrue(manifest['modified_roundtrip'])

    def test_full_nested_typed_projection(self):
        flat = {'a':[{'constant':'2.000000'}], 'untouched':{'value':True}}
        node = {'__typeFlags':515,'value':{
            'a':{'__typeFlags':514,'value':[{'__typeFlags':515,'value':{
                'constant':{'__typeFlags':513,'value':'2.000000'}}}]},
            'untouched':{'__typeFlags':515,'value':{'value':True}}}}
        self.assertEqual(B.flatten_typed(node), flat)
        changed = copy.deepcopy(flat)
        changed['a'][0]['constant'] = '6.000000'
        result = B.apply_typed_edits(node, flat, changed)
        self.assertEqual(B.flatten_typed(result), changed)
        self.assertEqual(result['__typeFlags'], 515)
        self.assertEqual(result['value']['untouched'], node['value']['untouched'])

    def test_unknown_wrapper_refused(self):
        for node in ({'__typeFlags':True,'value':'1.000000'},
                     {'__typeFlags':513,'value':'1.000000','extra':2}):
            with self.assertRaisesRegex(ValueError,'unrecognized codec type wrapper'):
                B.flatten_typed(node)

    def test_type_or_shape_change_refused(self):
        for before, after in (({'x':'1.000000'},{'x':'2.000000','y':1}),
                              (['1.000000'],['1.000000','2.000000']),
                              ('1.000000','other'),(1,2)):
            with self.assertRaises(ValueError):
                B.apply_typed_edits(before,before,after)

    def test_changed_type_flag_roundtrip_refused(self):
        data = gear()
        cell = rows(data)[0]['row_value']['guns_howmany']
        cell['default'] = {'__typeFlags':515,'value':{'constant':'2.000000'}}
        self.source.write_text(json.dumps(data))
        def corrupt(args,cwd):
            result = self.runner(args,cwd)
            if len(self.calls)==5:
                inp = Path(args[1])
                out = Path(args[0]).parent/'output'/'json'/(inp.stem+'.json')
                changed = json.loads(out.read_text())
                rows(changed)[0]['row_value']['guns_howmany']['default']['__typeFlags'] = 516
                out.write_text(json.dumps(changed))
            return result
        with self.assertRaisesRegex(ValueError,'modified NCS roundtrip'):
            self.build(runner=corrupt)
        self.assertFalse((self.root/'candidate').exists())

    def test_raw_frame_validation(self):
        raw=b'payload'
        self.source.write_bytes(struct.pack('<4sIII',b'\x01NCS',0,len(raw),len(raw))+raw)
        B.verify_raw_ncs(self.source)
        for header in ((b'\x01NCS',3,7,7),(b'\x02NCS',0,7,7),(b'\x01NCS',0,8,7),
                       (b'\x01NCS',0,8,8),(b'bad!',0,7,7)):
            self.source.write_bytes(struct.pack('<4sIII',*header)+raw)
            with self.assertRaises(ValueError):B.verify_raw_ncs(self.source)

    def test_raw_mode_rejects_oodle_and_nonframe(self):
        with self.assertRaisesRegex(ValueError,'must not load Oodle'):
            self.build(raw_ncs=True)
        with self.assertRaisesRegex(ValueError,'not a supported uncompressed'):
            self.build(raw_ncs=True,oodle=None,oodle_sha=None)
        self.assertEqual(self.calls,[])

    def test_raw_mode_codec_pipeline(self):
        def frame(data):
            payload=json.dumps(data,sort_keys=True).encode()
            return struct.pack('<4sIII',b'\x01NCS',0,len(payload),len(payload))+payload
        self.source.write_bytes(frame(gear()))
        def raw_runner(args,cwd):
            exe, inp = Path(args[0]), Path(args[1])
            self.assertEqual(args[2:],['--full'])
            self.calls.append(inp.suffix)
            dest=exe.parent/'output'
            if inp.suffix=='.ncs':
                B.verify_raw_ncs(inp)
                data=json.loads(inp.read_bytes()[16:])
                out=dest/'json';out.mkdir(parents=True)
                (out/(inp.stem+'.json')).write_text(json.dumps(data))
                (out/(inp.stem+'_metadata.json')).write_text('{"opaque":true}')
            else:
                out=dest/'ncs';out.mkdir(parents=True)
                (out/(inp.stem+'.ncs')).write_bytes(frame(json.loads(inp.read_text())))
            return b''
        manifest=self.build(raw_ncs=True,oodle=None,oodle_sha=None,runner=raw_runner)
        self.assertTrue(manifest['byte_exact_baseline'])
        self.assertIsNone(manifest['oodle_sha256'])
        self.assertEqual(self.calls,['.ncs','.json','.ncs','.json','.ncs'])
        B.verify_raw_ncs(self.root/'candidate'/self.source.name)

    def test_raw_conversion_requires_pinned_decoder(self):
        with self.assertRaises(ValueError):
            self.build(raw_ncs=True,oodle=None,oodle_sha=None,decoder=self.parser,
                       decoder_sha='0'*64)
        with self.assertRaisesRegex(ValueError,'decoder conversion requires'):
            self.build(decoder=self.parser,decoder_sha=B.digest(self.parser))
        self.assertEqual(self.calls,[])

    def test_convert_compressed_source_reuses_bounded_decoder(self):
        from unittest.mock import patch
        payload=b'decoded native payload'
        original=self.source
        original.write_bytes(struct.pack('<4sIII',b'\x01NCS',3,len(payload),64)+b'x'*64)
        initial=original.read_bytes()
        out=self.root/'converted.ncs'
        with patch('tools.ncs_decoder.decode_ncs.decode',return_value=payload) as decode:
            B.convert_raw_ncs(original,out,self.parser)
            decode.assert_called_once_with(initial,self.parser)
        B.verify_raw_ncs(out)
        self.assertEqual(out.read_bytes()[16:],payload)
        self.assertEqual(original.read_bytes(),initial)
        bad=self.root/'bad.ncs'
        with patch('tools.ncs_decoder.decode_ncs.decode',return_value=b'short'):
            with self.assertRaisesRegex(ValueError,'decoder payload size mismatch'):
                B.convert_raw_ncs(original,bad,self.parser)
        self.assertFalse(bad.exists())

    def test_ordinary_cash_aspect_typed_codec(self):
        from test_offline_reward_data import cash_aspects, cash_value
        self.source=self.root/'Nexus-Data-inv_aspect0.ncs'
        data=cash_aspects()
        cash_value(data)['postscale']={'__typeFlags':513,'value':'1.000000'}
        self.source.write_text(json.dumps(data))
        manifest=self.build(kind='cash-aspect',quantity='1',cash='3.5')
        result=json.loads((self.root/'candidate'/self.source.name).read_text())
        expected=copy.deepcopy(data)
        cash_value(expected)['postscale']['value']='3.500000'
        self.assertEqual(result,expected)
        self.assertEqual(manifest['changes'],[('pickup_cash_aspect','1.000000','3.500000')])
        self.assertFalse(manifest['gameplay_verified'])


class CashPoolMetadata(unittest.TestCase):
    def fixture(self):
        return {'valueStrings':['a','20.000000','b','c','d'], 'valueStringsDeclaredCount':5,
                'tableRemaps':{'itempool':{'valueStrings':{'count':0,'valueBitWidth':0,'values':[]}}},
                'opaque':{'unchanged':True}}

    def test_append_only_keeps_old_indices(self):
        src=self.fixture();before=copy.deepcopy(src)
        out=B.cash_pool_metadata(src,[('itempool_trait_loot_cash','20.000000','40.000000')])
        self.assertEqual(src,before)
        self.assertEqual(out,dict(src,valueStrings=src['valueStrings']+['40.000000'],valueStringsDeclaredCount=6))
        self.assertEqual(B.cash_pool_metadata(out,[('itempool_trait_loot_cash','20.000000','40.000000')]),out)

    def test_refuses_remap_and_index_width_growth(self):
        for kind in ('remap','width','count'):
            src=self.fixture()
            if kind=='remap':src['tableRemaps']['itempool']['valueStrings']['count']=1
            if kind=='width':src['valueStrings']=src['valueStrings'][:4];src['valueStringsDeclaredCount']=4
            if kind=='count':src['valueStringsDeclaredCount']=6
            with self.assertRaises(ValueError):B.cash_pool_metadata(src,[('itempool_trait_loot_cash','20.000000','40.000000')])


class CashChildExperiment(unittest.TestCase):
    def fixture(self,source):
        import cash_child_experiment as C
        target,donor=C.TARGETS[source]
        kind,name,count,body=C.PICKUPS[donor]
        w=C.w
        d={'inv':{'records':[{'entries':[
            {'__op':2,target:w(515,{'inv':w(513,target),'basetype':w(513,"inv'currency_money'"),
                'body':w(769,C.PICKUPS['currency_money_smallamount'][3]),
                'aspects':w(514,[w(515,{'parent':w(513,C.PARENT)})])})},
            {'__op':2,donor:w(515,{'inv':w(513,name),
                'basetype':w(513,"inv'currency_"+('money' if kind=='cash' else 'eridium')+"'"),
                'body':w(769,body),'aspects':C.donor_aspects(kind,count)})}]}]}}
        m={'valueStrings':['a','b','c','d','e','f','g','h','i','j','k'],
           'valueStringsDeclaredCount':11,'tableRemaps':{'inv':{'valueStrings':dict(C.INACTIVE),
           'pairVec':dict(C.INACTIVE)}},'ncsHeader':{'uncompressedSize':100,'bodySize':100},
           'recordTails':{'inv':{'0':{'bitCount':4,'hex':'00'},'1':{'bitCount':5,'hex':'00'}}}}
        return d,m

    def test_only_ordinary_cash_target_changes_in_both_shards(self):
        import cash_child_experiment as C
        for source,(target,donor) in C.TARGETS.items():
            d,m=self.fixture(source);before=copy.deepcopy(d);mb=copy.deepcopy(m)
            out,meta,changes,index=C.edit_cash_child(d,m,source,'3')
            self.assertEqual(d,before);self.assertEqual(m,mb);self.assertEqual(index,0)
            _,edited=C.definition(out,target)
            effect=edited['aspects']['value'][0]['value'].pop('attributeeffects')
            self.assertEqual(out,d);self.assertEqual(effect['__typeFlags'],530)
            v=effect['value'][0]['value'];self.assertEqual(v['attributetomodify']['value'],"attribute'cash_held'")
            self.assertEqual(v['modifiervalue']['value']['attribute']['value'],"attribute'calc_cash_pickup'")
            self.assertEqual(v['modifiervalue']['value']['postscale']['value'],'3.000000')
            self.assertEqual(meta['valueStrings'][:11],m['valueStrings']);self.assertEqual(len(changes),1)

    def test_unknown_target_or_donor_shape_and_multiplier_rejected(self):
        import cash_child_experiment as C
        source='Nexus-Data-inv0.ncs';d,m=self.fixture(source)
        with self.assertRaises(ValueError):C.edit_cash_child(d,m,source,'4')
        _,donor=C.definition(d,C.TARGETS[source][1]);donor['aspects']['value'][0]['value']['attributeeffects']['__typeFlags']=514
        with self.assertRaises(ValueError):C.edit_cash_child(d,m,source,'3')

    def test_index_width_and_remap_rejected(self):
        import cash_child_experiment as C
        source='Nexus-Data-inv0.ncs';d,m=self.fixture(source)
        m['tableRemaps']['inv']['pairVec']['count']=1
        with self.assertRaises(ValueError):C.edit_cash_child(d,m,source,'3')
        d,m=self.fixture(source);m['valueStrings']+=['l','m','n'];m['valueStringsDeclaredCount']=14
        with self.assertRaises(ValueError):C.edit_cash_child(d,m,source,'3')

    def test_only_edited_record_zero_padding_can_change(self):
        import cash_child_experiment as C
        _,m=self.fixture('Nexus-Data-inv0.ncs');actual=copy.deepcopy(m)
        actual['recordTails']['inv']['0']['bitCount']=2
        expected=C.expected_child_metadata(m,actual,0,110)
        self.assertEqual(expected['recordTails'],actual['recordTails'])
        self.assertEqual(expected['ncsHeader']['bodySize'],110)
        actual['recordTails']['inv']['1']['bitCount']=3
        with self.assertRaises(ValueError):C.expected_child_metadata(m,actual,0,110)



class CashEridiumComposition(unittest.TestCase):
    def fixture(self, source):
        import cash_child_experiment as C
        d,m=CashChildExperiment().fixture(source)
        if source.endswith('inv4.ncs'):
            key='currency_eridium_multistack'
            kind,name,count,body=C.PICKUPS[key];w=C.w
            d['inv']['records'][0]['entries'].append({'__op':2,key:w(515,{
                'inv':w(513,name),'basetype':w(513,"inv'currency_eridium'"),
                'body':w(769,body),'aspects':C.donor_aspects(kind,count)})})
        m['valueStrings']+=['3.000000','15.000000'];m['valueStringsDeclaredCount']+=2
        # Wider original index range to exercise append-only behavior.
        m['valueStrings'] += [f'padding-{i}' for i in range(5)]
        m['valueStringsDeclaredCount']=len(m['valueStrings'])
        return d,m

    def test_composed_equals_disjoint_independent_edits(self):
        import cash_child_experiment as C
        import prepare_offline_reward_data as R
        for src,(target,_) in C.TARGETS.items():
            d,m=self.fixture(src);before=copy.deepcopy(d);mb=copy.deepcopy(m)
            child,_,_,_=C.edit_cash_child(d,m,src,'3')
            flat=B.flatten_typed(d);picked,ec=R.pickup_patch(flat,'1','3')
            independent=B.apply_typed_edits(d,flat,picked)
            out,meta,changes,index=C.edit_cash_eridium(d,m,src,'3','3')
            key=ec[0][0];self.assertEqual(C.definition(out,target),C.definition(child,target))
            self.assertEqual(C.definition(out,key),C.definition(independent,key))
            _,out_target=C.definition(out,target);out_target.pop('aspects');out_target['aspects']=copy.deepcopy(C.definition(d,target)[1]['aspects'])
            self.assertEqual(out,independent)
            self.assertEqual(d,before);self.assertEqual(m,mb)
            self.assertEqual(len(changes),2);self.assertEqual(index,0)
            self.assertEqual(meta['valueStrings'][:len(m['valueStrings'])],m['valueStrings'])

    def test_reject_neutral_eridium_and_modified_donor(self):
        import cash_child_experiment as C
        src='Nexus-Data-inv0.ncs';d,m=self.fixture(src)
        with self.assertRaises(ValueError):C.edit_cash_eridium(d,m,src,'3','1')
        _,donor=C.definition(d,C.TARGETS[src][1]);donor['aspects']['value'][0]['value']['attributeeffects']['value'][0]['value']['modifiervalue']['value']['constant']['value']='2.000000'
        with self.assertRaises(ValueError):C.edit_cash_eridium(d,m,src,'3','3')

    def test_reject_ambiguous_eridium_definition(self):
        import cash_child_experiment as C
        src='Nexus-Data-inv4.ncs';d,m=self.fixture(src)
        entries=d['inv']['records'][0]['entries'];entries.append(copy.deepcopy(entries[-1]))
        with self.assertRaises(ValueError):C.edit_cash_eridium(d,m,src,'3','3')
