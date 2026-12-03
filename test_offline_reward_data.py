"""Offline data transformations; no game execution."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
import prepare_offline_reward_data as R


def const(n):return {'constant':f'{n:.6f}'}
def gear():
    rows=[{'row_name':n,'row_value':{'guns_howmany':{'default':const(2),'defaultchance':const(.9),
        'chances':[{'chance':const(.1),'value':const(1)}]},
        'currencyammo_howmany':{'default':const(5)},'guns_probability':'0.05'}} for n in sorted(R.ROWS)]
    return {'gbx_ue_data_table':{'records':[{'entries':[{'table_enemydrops':
        {'gbx_ue_data_table':'Table_EnemyDrops','row_struct':R.ROW_STRUCT,'data':rows}}]}]}}

def rows(d):return d['gbx_ue_data_table']['records'][0]['entries'][0]['table_enemydrops']['data']

def pickups():
    entries=[]
    for key,(kind,name,count,body) in R.PICKUPS.items():
        entries.append({key:{'inv':name,'basetype':"inv'"+('currency_money' if kind=='cash' else 'currency_eridium')+"'",
            'body':body,'aspects':[{'parent':"inv_aspect'pickup_"+kind+"_aspect'",
              'attributeeffects':[{'attributetomodify':"attribute'"+kind+"_held'",'modifiertype':'PostAdd',
                 'modifiervalue':{'constant':f'{count:.6f}','datatablevalue':dict(R.EMPTY_TABLE),
                     'attribute':"attribute'none'",'postscale':'1.000000'}}]}]}})
    entries.append({'currency_money_singlestack':{'untouched':True}})
    return {'inv':{'records':[{'entries':entries}]}}

def amount(d,key):
    return dict(R.entries(d,'inv'))[key]['aspects'][0]['attributeeffects'][0]['modifiervalue']


class OfflineRewardData(unittest.TestCase):
    def test_weighted_outcomes_without_weight_changes(self):
        src=gear();before=copy.deepcopy(src);out,changes=R.gear_patch(src,'3')
        self.assertEqual(src,before);self.assertEqual(len(changes),11)
        for row in rows(out):
            v=row['row_value'];q=v['guns_howmany']
            self.assertEqual(q['default'],const(6));self.assertEqual(q['chances'][0]['value'],const(3))
            self.assertEqual(q['defaultchance'],const(.9));self.assertEqual(q['chances'][0]['chance'],const(.1))
            self.assertEqual(v['currencyammo_howmany'],{'default':const(5)})
            self.assertEqual(v['guns_probability'],'0.05')

    def test_zero_implicit_default_cap_and_rounding(self):
        d={'chances':[{'value':const(0)},{'value':const(1)},{'value':const(10)},{'value':const(30)}]}
        out,n=R.scaled_distribution(d,R.factor('3.5',5))
        self.assertNotIn('default',out);self.assertEqual(n,2)
        self.assertEqual([x['value'] for x in out['chances']],[const(0),const(4),const(25),const(30)])

    def test_unknown_distribution_and_fraction_refused(self):
        for d in ({'default':{'attribute':'other'}},{'default':const(.5)},{'chances':[{'value':const(1),'other':1}]},
                  {'default':const(1),'defaultchance':{'attribute':'other'}}):
            with self.assertRaises(ValueError):R.scaled_distribution(d,R.factor('2',5))

    def test_missing_or_duplicate_row_refused(self):
        for change in (lambda a:a.pop(),lambda a:a.append(copy.deepcopy(a[0]))):
            d=gear();change(rows(d))
            with self.assertRaises(ValueError):R.gear_patch(d,'2')

    def test_pickup_independent_currency_constants(self):
        d=pickups();before=copy.deepcopy(d);out,changes=R.pickup_patch(d,'2','3')
        self.assertEqual(d,before);self.assertEqual(len(changes),3)
        self.assertEqual(amount(out,'currency_money_smallamount')['constant'],'4.000000')
        self.assertEqual(amount(out,'currency_eridium_singlestack')['constant'],'3.000000')
        self.assertEqual(amount(out,'currency_eridium_multistack')['constant'],'15.000000')
        self.assertEqual(dict(R.entries(out,'inv'))['currency_money_singlestack'],{'untouched':True})

    def test_only_eridium_selected(self):
        d=pickups();out,changes=R.pickup_patch(d,'1','5')
        self.assertEqual(len(changes),2)
        self.assertEqual(amount(out,'currency_money_smallamount'),amount(d,'currency_money_smallamount'))

    def test_changed_baseline_or_dynamic_initializer_refused(self):
        for edit in (lambda v:v.update(constant='2.000000'),lambda v:v.update(attribute="attribute'other'")):
            d=pickups();edit(amount(d,'currency_eridium_singlestack'))
            with self.assertRaises(ValueError):R.pickup_patch(d,'1','2')

    def test_missing_selected_currency_refused(self):
        d=pickups();d['inv']['records'][0]['entries']=[{'currency_money_singlestack':{}}]
        with self.assertRaises(ValueError):R.pickup_patch(d,'2','1')

    def test_file_hash_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'input.json';dst=Path(tmp)/'output.json';raw=json.dumps(gear()).encode()
            src.write_bytes(raw)
            with self.assertRaises(ValueError):R.prepare(src,dst,'0'*64,'gear','2')
            self.assertFalse(dst.exists())
            changes,sha=R.prepare(src,dst,hashlib.sha256(raw).hexdigest(),'gear','2')
            self.assertTrue(changes);self.assertEqual(src.read_bytes(),raw)
            self.assertEqual(hashlib.sha256(dst.read_bytes()).hexdigest(),sha)
            with self.assertRaises(ValueError):R.prepare(src,dst,hashlib.sha256(raw).hexdigest(),'gear','3')

    def test_duplicate_json_refused(self):
        with self.assertRaises(ValueError):json.loads('{"a":1,"a":2}',object_pairs_hook=R.no_duplicate_keys)

    def test_dependency_metadata_preserved(self):
        src=pickups();first=src['inv']['records'][0]['entries'][0]
        first['__dep_entries']=[{'depTableName':'inv_comp','opaque':{'constant':'9.000000'}}]
        out,_=R.pickup_patch(src,'1','3')
        self.assertEqual(out['inv']['records'][0]['entries'][0]['__dep_entries'],first['__dep_entries'])
        self.assertEqual(amount(out,'currency_eridium_singlestack')['constant'],'3.000000')

    def test_unknown_extra_entry_key_refused(self):
        src=pickups();src['inv']['records'][0]['entries'][0]['unknown']={}
        with self.assertRaises(ValueError):R.pickup_patch(src,'1','3')

    def test_full_decoder_record_operation_preserved(self):
        src=gear()
        e=src['gbx_ue_data_table']['records'][0]['entries'][0]
        e['__op']=2
        out,_=R.gear_patch(src,'3')
        self.assertEqual(out['gbx_ue_data_table']['records'][0]['entries'][0]['__op'],2)
        self.assertEqual(e['__op'],2)

    def test_target_delete_reference_and_unknown_operation_rejected(self):
        for op in (1,3,4,True):
            d=gear()
            d['gbx_ue_data_table']['records'][0]['entries'][0]['__op']=op
            with self.assertRaises(ValueError):R.gear_patch(d,'3')


def cash_aspects():
    def aspect(name,kind):
        return {'inv_aspect':name,'parent':"inv_aspect'pickup_attr_effects'",
                'attributeeffects':[{'attributetomodify':"attribute'"+kind+"_held'",
                  'modifiertype':'PostAdd','modifiervalue':{'constant':'1.000000',
                  'datatablevalue':dict(R.EMPTY_TABLE),'attribute':"attribute'calc_cash_pickup'",
                  'postscale':'1.000000'}}]}
    return {'inv_aspect':{'records':[{'entries':[
        {'__op':2,'pickup_cash_aspect':aspect('pickup_cash_aspect','cash')},
        {'__op':2,'pickup_eridium_aspect':aspect('pickup_eridium_aspect','eridium')},
        {'pickup_attr_effects':{'untouched':True}}]}]}}

def cash_value(data):
    return dict(R.entries(data,'inv_aspect'))['pickup_cash_aspect']['attributeeffects'][0]['modifiervalue']


class OrdinaryCashAspect(unittest.TestCase):
    def test_native_level_initializer_preserved(self):
        src=cash_aspects();before=copy.deepcopy(src)
        out,changes=R.cash_aspect_patch(src,'3.5')
        self.assertEqual(src,before)
        self.assertEqual(changes,[('pickup_cash_aspect','1.000000','3.500000')])
        expected=copy.deepcopy(src);cash_value(expected)['postscale']='3.500000'
        self.assertEqual(out,expected)
        self.assertEqual(cash_value(out)['attribute'],"attribute'calc_cash_pickup'")

    def test_unsupported_dynamic_shape_refused(self):
        for field,value in (('attribute',"attribute'calc_eridium_pickup'"),
                            ('postscale','2.000000'),('constant','5.000000'),
                            ('datatablevalue',{})):
            src=cash_aspects();cash_value(src)[field]=value
            with self.assertRaises(ValueError):R.cash_aspect_patch(src,'2')

    def test_cross_aspect_dependence_refused(self):
        src=cash_aspects()
        dict(R.entries(src,'inv_aspect'))['pickup_eridium_aspect']['parent']="inv_aspect'pickup_cash_aspect'"
        with self.assertRaisesRegex(ValueError,'dependent aspect'):R.cash_aspect_patch(src,'3')

    def test_duplicate_or_removed_aspect_refused(self):
        for operation in (1,3):
            src=cash_aspects();src['inv_aspect']['records'][0]['entries'][0]['__op']=operation
            with self.assertRaises(ValueError):R.cash_aspect_patch(src,'3')
        src=cash_aspects();items=src['inv_aspect']['records'][0]['entries']
        items.append(copy.deepcopy(items[0]))
        with self.assertRaises(ValueError):R.cash_aspect_patch(src,'3')

    def test_neutral_cash_preserves_data(self):
        src=cash_aspects();out,changes=R.cash_aspect_patch(src,'1')
        self.assertEqual(out,src);self.assertEqual(changes,[])

    def test_ordinary_cash_file_is_independent(self):
        with tempfile.TemporaryDirectory() as temp:
            src=Path(temp)/'source.json';dst=Path(temp)/'candidate.json'
            src.write_text(json.dumps(cash_aspects()))
            sha=hashlib.sha256(src.read_bytes()).hexdigest()
            for q,e in (('2','1'),('1','2')):
                with self.assertRaises(ValueError):R.prepare(src,dst,sha,'cash-aspect',q,'3',e)
            changes,_=R.prepare(src,dst,sha,'cash-aspect','1','3','1')
            self.assertEqual(len(changes),1)
            self.assertEqual(cash_value(json.loads(dst.read_text()))['postscale'],'3.000000')


def cash_pool_fixture():
    pool={'itempool':'ItemPool_Trait_Loot_Cash','items':[{'item':{'criteria':{'criteria':{'name':[
        {'currency_money':{'name':{'currency_money':'currency_money'},'tags':[
            {'currency_money_triplestack':'currency_money_triplestack'},
            {'currency_money_singlestack':'currency_money_singlestack'}]}},
        {'type':{'name':{'type':'Type'},'tags':[{'currency_money':'currency_money'}]}}
    ]}}}}], 'quantity':{'constant':'20.000000','datatablevalue':{'datatable':"gbx_ue_data_table'none'"}}}
    return {'itempool':{'records':[{'entries':[{'__op':2,R.CASH_POOL:pool},
        {'__op':2,'other_pool':{'quantity':const(5)}}]}]}}


class CashOnlyPool(unittest.TestCase):
    def test_only_cash_stack_quantity_changes(self):
        src=cash_pool_fixture();before=copy.deepcopy(src)
        out,changes=R.cash_pool_patch(src,'2')
        self.assertEqual(src,before)
        expected=copy.deepcopy(src)
        dict(R.entries(expected,'itempool'))[R.CASH_POOL]['quantity']['constant']='40.000000'
        self.assertEqual(out,expected)
        self.assertEqual(changes,[(R.CASH_POOL,'20.000000','40.000000')])

    def test_reject_changed_pool_and_out_of_range(self):
        src=cash_pool_fixture()
        with self.assertRaises(ValueError):R.cash_pool_patch(src,'3')
        dict(R.entries(src,'itempool'))[R.CASH_POOL]['items'].append({'item':{'handle':"inv'currency_eridium_singlestack'"}})
        with self.assertRaises(ValueError):R.cash_pool_patch(src,'2')

    def test_duplicate_and_removed_cash_pool_rejected(self):
        for op in (1,3):
            src=cash_pool_fixture();src['itempool']['records'][0]['entries'][0]['__op']=op
            with self.assertRaises(ValueError):R.cash_pool_patch(src,'2')
        src=cash_pool_fixture();items=src['itempool']['records'][0]['entries'];items.append(copy.deepcopy(items[0]))
        with self.assertRaises(ValueError):R.cash_pool_patch(src,'2')
