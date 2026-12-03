"""Prepare private decoded NCS data for offline reward experiments.

Not a runtime hook, NCS encoder, PAK builder or installer. Never edits input,
shared live definitions, save files or installed game files. Use freshly
decoded data from your own installed build, and keep generated data private.
"""
import argparse
import copy
import hashlib
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROWS = frozenset(('Chump','Normal','Elite','Badass','BadassCorrupt','BadassSuper',
                  'Loot','BossMini','Boss','BossRaid','BossVault'))
GEAR = frozenset(k+'_howmany' for k in
                 ('guns','shields','grenadesgadgets','repkits','enhancements','classmods'))
ROW_STRUCT = "Asset'/Game/GameData/Loot/Balance/DataTables/Struct_EnemyDrops.Struct_EnemyDrops'"
PICKUPS = {
    'currency_eridium_singlestack': ('eridium', 'Currency_Eridium_SingleStack', 1,
        "Asset'/Game/World/Interactives/Lootables/Pile/Eridium/SM_Eridium_Bar_Single.SM_Eridium_Bar_Single'"),
    'currency_eridium_multistack': ('eridium', 'Currency_Eridium_MultiStack', 5,
        "Asset'/Game/World/Interactives/Lootables/Pile/Eridium/SM_Eridium_Bar_Quad.SM_Eridium_Bar_Quad'"),
    'currency_money_smallamount': ('cash', 'currency_money_smallamount', 2,
        "Asset'/Game/World/Interactives/Pickups/Money/SM_Money_Stack_Single.SM_Money_Stack_Single'"),
}
EMPTY_TABLE = {'datatable':"gbx_ue_data_table'none'",'rowname':'None','columnname':'None'}
MAX_BYTES = 64*1024*1024


def factor(value, maximum):
    if type(value) not in (str, int, Decimal) or not re.fullmatch(r'(?:[1-9]|10)(?:\.[0-9])?',str(value)):
        raise ValueError('use an explicit multiplier with at most one decimal')
    d=Decimal(value)
    if not 1<=d<=maximum:raise ValueError('multiplier out of range')
    return d


def constant_text(value):
    if type(value) is not str or not re.fullmatch(r'(?:0|[1-9][0-9]{0,5})\.[0-9]{6}',value):
        raise ValueError('unknown decoded constant representation')
    return Decimal(value)


def scale_count(value, multiplier, cap):
    n=constant_text(value)
    if n!=n.to_integral_value():raise ValueError('nonintegral count')
    if not 0<n<=cap:return value
    result=min(Decimal(cap),(n*multiplier).quantize(Decimal(1),rounding=ROUND_HALF_UP))
    return format(result,'.6f')


def entries(data, family):
    if type(data) is not dict or set(data)!={family}:raise ValueError('unexpected decoded root')
    root=data[family]
    if type(root) is not dict or type(root.get('records')) is not list:
        raise ValueError('decoded records unavailable')
    for rec in root['records']:
        if type(rec) is not dict or type(rec.get('entries')) is not list:
            raise ValueError('invalid record')
        for entry in rec['entries']:
            if type(entry) is not dict:
                raise ValueError('invalid decoded entry')
            # The decoder attaches dependent inventory compositions to the
            # root entry as metadata. Preserve them without traversal or edits.
            keys=[k for k in entry if k not in ('__dep_entries','__op')]
            if (len(keys)!=1 or keys[0].startswith('__')
                    or ('__dep_entries' in entry and type(entry['__dep_entries']) is not list)):
                raise ValueError('invalid decoded entry')
            if '__op' in entry:
                op=entry['__op']
                if type(op) is not int or op not in (1,2,3):
                    raise ValueError('unknown decoded record operation')
                # Full decoder operation 2 supplies data; delete/ref records
                # cannot be treated as an actual reward definition.
                if op!=2 and (keys[0] in ('table_enemydrops','pickup_cash_aspect','itempool_trait_loot_cash') or keys[0] in PICKUPS):
                    raise ValueError('target is not a data definition')
            yield keys[0],entry[keys[0]]


def scaled_distribution(distribution,multiplier):
    if (type(distribution) is not dict or not distribution
            or set(distribution)-{'default','defaultchance','chances'}):
        raise ValueError('unknown quantity distribution shape')
    # Weights are not counts. Preserve defaultchance and chance dictionaries
    # byte-for-value; never normalize or draw from the distribution here.
    for weight in ([distribution['defaultchance']] if 'defaultchance' in distribution else []):
        if type(weight) is not dict or set(weight)!={'constant'}:raise ValueError('unknown default weight')
        constant_text(weight['constant'])
    out=copy.deepcopy(distribution)
    targets=[]
    if 'default' in out:targets.append(out['default'])
    if 'chances' in out:
        if type(out['chances']) is not list or not 1<=len(out['chances'])<=64:
            raise ValueError('unsupported quantity alternatives')
        for alt in out['chances']:
            if type(alt) is not dict or set(alt)-{'chance','value'} or 'value' not in alt:
                raise ValueError('unsupported quantity alternative')
            if 'chance' in alt:
                weight=alt['chance']
                if type(weight) is not dict or set(weight)!={'constant'}:raise ValueError('unknown weight')
                constant_text(weight['constant'])
            targets.append(alt['value'])
    if not targets:raise ValueError('distribution has no explicit quantity outcomes')
    count=0
    for target in targets:
        if type(target) is not dict or set(target)!={'constant'}:raise ValueError('unsupported quantity initializer')
        old=target['constant'];new=scale_count(old,multiplier,25)
        if old!=new:target['constant']=new;count+=1
    return out,count


def gear_patch(data, multiplier):
    m=factor(multiplier,5)
    out=copy.deepcopy(data)
    tables=[v for k,v in entries(out,'gbx_ue_data_table') if k=='table_enemydrops']
    if len(tables)!=1:raise ValueError('enemy table absent or ambiguous')
    table=tables[0]
    if (table.get('gbx_ue_data_table')!='Table_EnemyDrops' or table.get('row_struct')!=ROW_STRUCT
            or type(table.get('data')) is not list):raise ValueError('enemy table identity mismatch')
    names=[];changes=[]
    for row in table['data']:
        name=row['row_name'];names.append(name);values=row['row_value']
        if name not in ROWS or type(values) is not dict:raise ValueError('unknown enemy row')
        for key in sorted(GEAR & values.keys()):
            adjusted,count=scaled_distribution(values[key],m)
            values[key]=adjusted
            if count:changes.append((name,key,count))
    if len(names)!=len(ROWS) or set(names)!=ROWS:
        raise ValueError('enemy rank set differs from reviewed schema')
    if m>1 and not changes:raise ValueError('no supported count change')
    return out,changes


def pickup_patch(data, cash='1', eridium='1'):
    scales={'cash':factor(cash,10),'eridium':factor(eridium,10)}
    out=copy.deepcopy(data);seen=set();changes=[];found=set()
    for key,definition in entries(out,'inv'):
        if key not in PICKUPS:continue
        kind,name,expected,body=PICKUPS[key]
        if scales[kind]==1:continue
        if key in seen:raise ValueError('ambiguous pickup definition')
        seen.add(key);found.add(kind)
        base='currency_money' if kind=='cash' else 'currency_eridium'
        if (definition.get('inv')!=name or definition.get('basetype')!="inv'"+base+"'"
                or definition.get('body')!=body):raise ValueError('pickup identity mismatch')
        aspects=definition.get('aspects')
        if type(aspects) is not list or len(aspects)!=1:raise ValueError('unknown pickup aspect layout')
        aspect=aspects[0]
        if aspect.get('parent')!="inv_aspect'pickup_"+kind+"_aspect'":raise ValueError('pickup aspect mismatch')
        effects=aspect.get('attributeeffects')
        if type(effects) is not list or len(effects)!=1:raise ValueError('unknown pickup effect layout')
        effect=effects[0];v=effect.get('modifiervalue')
        if (effect.get('attributetomodify')!="attribute'"+kind+"_held'" or effect.get('modifiertype')!='PostAdd'
                or type(v) is not dict or set(v)!={'constant','datatablevalue','attribute','postscale'}
                or v['datatablevalue']!=EMPTY_TABLE or v['attribute']!="attribute'none'"
                or v['postscale']!='1.000000' or constant_text(v['constant'])!=expected):
            raise ValueError('pickup constant no longer matches reviewed baseline')
        old=v['constant'];new=scale_count(old,scales[kind],100)
        if new!=old:v['constant']=new;changes.append((key,old,new))
    if any(s>1 and k not in found for k,s in scales.items()):
        raise ValueError('requested currency not present in this decoded file')
    if any(s>1 for s in scales.values()) and not changes:raise ValueError('no supported pickup change')
    return out,changes


CASH_POOL = 'itempool_trait_loot_cash'


def cash_pool_patch(data, cash):
    """Multiply only the explicit cash-only Loot-rank pool's stack count.

    Native per-pickup level scaling is left untouched; this is not a
    general cash payout multiplier. Cap at 40 pickups for this experiment.
    """
    m=factor(cash,2)
    out=copy.deepcopy(data)
    records=list(entries(out,'itempool'))
    matches=[v for k,v in records if k==CASH_POOL]
    if len(matches)!=1:raise ValueError('cash-only pool absent or ambiguous')
    pool=matches[0]
    expected=[{'item':{'criteria':{'criteria':{'name':[
        {'currency_money':{'name':{'currency_money':'currency_money'},'tags':[
            {'currency_money_triplestack':'currency_money_triplestack'},
            {'currency_money_singlestack':'currency_money_singlestack'}]}},
        {'type':{'name':{'type':'Type'},'tags':[{'currency_money':'currency_money'}]}}
    ]}}}}]
    if (type(pool) is not dict or set(pool)!={'itempool','items','quantity'}
            or pool['itempool']!='ItemPool_Trait_Loot_Cash' or pool['items']!=expected
            or pool['quantity']!={'constant':'20.000000','datatablevalue':{'datatable':"gbx_ue_data_table'none'"}}):
        raise ValueError('cash-only pool identity or quantity differs from reviewed source')
    old=pool['quantity']['constant'];new=scale_count(old,m,40)
    changes=[]
    if old!=new:
        pool['quantity']['constant']=new
        changes.append((CASH_POOL,old,new))
    return out,changes


def cash_aspect_patch(data, cash):
    """Experimental inherited ordinary cash payout, not a global formula edit.

    Retain the native level-dependent attribute initializer and change only
    its final postscale. No structural changes, direct grants, or Eridium
    effect edits. Current-build raw aspect layout must match this schema.
    """
    m=factor(cash,10)
    out=copy.deepcopy(data)
    records=list(entries(out,'inv_aspect'))
    matches=[v for k,v in records if k=='pickup_cash_aspect']
    if len(matches)!=1:raise ValueError('cash aspect absent or ambiguous')
    aspect=matches[0]
    if (type(aspect) is not dict or type(aspect.get('inv_aspect')) is not str
            or aspect['inv_aspect'].casefold()!='pickup_cash_aspect'
            or aspect.get('parent')!="inv_aspect'pickup_attr_effects'"):
        raise ValueError('cash aspect identity mismatch')
    effects=aspect.get('attributeeffects')
    if type(effects) is not list or len(effects)!=1 or type(effects[0]) is not dict:
        raise ValueError('unknown cash aspect effect layout')
    effect=effects[0];v=effect.get('modifiervalue')
    if (effect.get('attributetomodify')!="attribute'cash_held'"
            or effect.get('modifiertype')!='PostAdd'
            or type(v) is not dict or set(v)!={'constant','datatablevalue','attribute','postscale'}
            or v['datatablevalue']!=EMPTY_TABLE
            or v['attribute']!="attribute'calc_cash_pickup'"
            or constant_text(v['constant']) not in (0,1)
            or v['postscale']!='1.000000'):
        raise ValueError('cash aspect initializer differs from expected dynamic layout')
    # Refuse a visible cross-currency inheritance edge. The compact historical
    # data suggests sibling aspects; missing shards still require review.
    for key,other in records:
        if key=='pickup_cash_aspect' or type(other) is not dict:continue
        if other.get('parent')=="inv_aspect'pickup_cash_aspect'":
            raise ValueError('cash aspect has dependent aspect; inspect inheritance')
    old=v['postscale'];new=format(m,'.6f')
    changes=[]
    if old!=new:
        v['postscale']=new
        changes.append(('pickup_cash_aspect',old,new))
    return out,changes


def no_duplicate_keys(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('duplicate JSON key')
        d[k]=v
    return d


def prepare(src,dst,expected_sha,kind,quantity='1',cash='1',eridium='1'):
    src,dst=Path(src),Path(dst)
    if src.suffix.lower()!='.json' or dst.suffix.lower()!='.json' or src.resolve()==dst.resolve():
        raise ValueError('use distinct decoded JSON input/output paths')
    if dst.exists() or dst.is_symlink():raise ValueError('output already exists')
    if src.stat().st_size>MAX_BYTES:raise ValueError('input too large')
    with src.open('rb') as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES or hashlib.sha256(raw).hexdigest()!=expected_sha.lower():
        raise ValueError('input SHA256 mismatch')
    data=json.loads(raw,object_pairs_hook=no_duplicate_keys)
    if kind=='gear':
        if factor(cash,10)!=1 or factor(eridium,10)!=1:raise ValueError('separate currency file required')
        out,changes=gear_patch(data,quantity)
    elif kind=='pickup':
        if factor(quantity,5)!=1:raise ValueError('separate gear table file required')
        out,changes=pickup_patch(data,cash,eridium)
    elif kind=='cash-pool':
        if factor(quantity,5)!=1 or factor(eridium,10)!=1:
            raise ValueError('separate gear and Eridium files required')
        out,changes=cash_pool_patch(data,cash)
    elif kind=='cash-aspect':
        if factor(quantity,5)!=1 or factor(eridium,10)!=1:
            raise ValueError('separate gear and Eridium files required')
        out,changes=cash_aspect_patch(data,cash)
    else:raise ValueError('unsupported patch family')
    encoded=(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
    with dst.open('xb') as f:f.write(encoded)
    return changes,hashlib.sha256(encoded).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=('gear','pickup','cash-aspect','cash-pool'));p.add_argument('input');p.add_argument('output')
    p.add_argument('--sha256',required=True);p.add_argument('--quantity',default='1')
    p.add_argument('--cash',default='1');p.add_argument('--eridium',default='1')
    p.add_argument('--offline-only',action='store_true',required=True,
                   help='acknowledge generated data is for private offline testing only, not multiplayer')
    a=p.parse_args()
    changes,sha=prepare(a.input,a.output,a.sha256,a.kind,a.quantity,a.cash,a.eridium)
    print(json.dumps({'changes':changes,'output_sha256':sha,'installed':False},indent=2))


if __name__=='__main__':main()
