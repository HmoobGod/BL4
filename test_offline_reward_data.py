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
