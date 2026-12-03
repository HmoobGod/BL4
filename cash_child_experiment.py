"""Isolated ordinary cash child-effect experiment, using exact reviewed schemas.

Copies only the observed explicit pickup-effect shape from a same-shard donor.
Native inheritance/replacement and postscale semantics are NOT gameplay-proven.
Do not combine separately built inventory-shard PAKs or install these in multiplayer.
"""
import copy
from prepare_offline_reward_data import factor, PICKUPS, EMPTY_TABLE

TARGETS = {
    'Nexus-Data-inv0.ncs': ('currency_money_singlestack', 'currency_eridium_singlestack'),
    'Nexus-Data-inv4.ncs': ('currency_money_triplestack', 'currency_money_smallamount'),
}
PARENT = "inv_aspect'pickup_cash_aspect'"
INACTIVE = {'count':0,'valueBitWidth':0,'values':[]}


def w(flags,value):return {'__typeFlags':flags,'value':value}


def definition(data,key):
    if type(data) is not dict or set(data)!={'inv'}:
        raise ValueError('inventory root required')
    matches=[]
    for i,record in enumerate(data['inv']['records']):
        for entry in record['entries']:
            if key in entry:
                if entry.get('__op')!=2 or type(entry.get('__op')) is not int:
                    raise ValueError('pickup is not an active data definition')
                node=entry[key]
                if type(node) is not dict or set(node)!={'__typeFlags','value'} or node['__typeFlags']!=515:
                    raise ValueError('unexpected pickup type wrapper')
                matches.append((i,node['value']))
    if len(matches)!=1:raise ValueError('missing or duplicate pickup')
    return matches[0]


def donor_aspects(kind,count):
    return w(514,[w(515,{'parent':w(513,"inv_aspect'pickup_"+kind+"_aspect'"),
        'attributeeffects':w(530,[w(515,{'attributetomodify':w(513,"attribute'"+kind+"_held'"),
        'modifiertype':w(513,'PostAdd'),'modifiervalue':w(515,{
        'constant':w(513,f'{count:.6f}'),'datatablevalue':w(515,{k:w(513,v) for k,v in EMPTY_TABLE.items()}),
        'attribute':w(513,"attribute'none'"),'postscale':w(513,'1.000000')})})])})])


def edit_cash_child(baseline,metadata,source_name,cash):
    if source_name not in TARGETS:raise ValueError('unsupported ordinary cash shard')
    m=factor(cash,3)
    if m<=1:raise ValueError('explicit non-neutral child experiment required')
    target_key,donor_key=TARGETS[source_name]
    index,target=definition(baseline,target_key)
    _,donor=definition(baseline,donor_key)
    kind,name,count,body=PICKUPS[donor_key]
    base='currency_money' if kind=='cash' else 'currency_eridium'
    if (donor.get('inv')!=w(513,name) or donor.get('basetype')!=w(513,"inv'"+base+"'")
            or donor.get('body')!=w(769,body) or donor.get('aspects')!=donor_aspects(kind,count)):
        raise ValueError('explicit pickup donor differs from reviewed typed shape')
    if (target.get('inv')!=w(513,target_key) or target.get('basetype')!=w(513,"inv'currency_money'")
            or target.get('body')!=w(769,PICKUPS['currency_money_smallamount'][3])
            or target.get('aspects')!=w(514,[w(515,{'parent':w(513,PARENT)})])):
        raise ValueError('ordinary cash target differs from inherited-only shape')
    strings=metadata.get('valueStrings');count=metadata.get('valueStringsDeclaredCount')
    remaps=metadata.get('tableRemaps')
    if (type(strings) is not list or any(type(v) is not str for v in strings)
            or type(count) is not int or count!=len(strings) or count<2
            or type(remaps) is not dict or set(remaps)!={'inv'}
            or remaps['inv'].get('valueStrings')!=INACTIVE or remaps['inv'].get('pairVec')!=INACTIVE):
        raise ValueError('inventory string table or remap differs')
    scale=format(m,'.6f')
    additions=[v for v in ('cash_held','calc_cash_pickup','0.000000',scale) if v not in strings]
    additions=list(dict.fromkeys(additions))
    if (count-1).bit_length()!=(count+len(additions)-1).bit_length():
        raise ValueError('inventory value index width would change')
    result=copy.deepcopy(baseline)
    _,edited=definition(result,target_key)
    effect=copy.deepcopy(donor['aspects']['value'][0]['value']['attributeeffects'])
    node=effect['value'][0]['value'];node['attributetomodify']['value']="attribute'cash_held'"
    value=node['modifiervalue']['value'];value['constant']['value']='0.000000'
    value['attribute']['value']="attribute'calc_cash_pickup'";value['postscale']['value']=scale
    edited['aspects']['value'][0]['value']['attributeeffects']=effect
    new_meta=dict(metadata,valueStrings=strings+additions,valueStringsDeclaredCount=count+len(additions))
    return result,new_meta,[(target_key,'inherited-only','explicit-dynamic-postscale:'+scale)],index


def expected_child_metadata(expected,actual,record_index,size):
    """Only raw size and zero byte-alignment padding of the edited record may change."""
    result=copy.deepcopy(expected)
    result['ncsHeader'].update(uncompressedSize=size,bodySize=size)
    old=result['recordTails']['inv'];new=actual['recordTails']['inv'];key=str(record_index)
    if set(old)!=set(new):raise ValueError('record tail set changed')
    for k in old:
        if old[k]==new[k]:continue
        if k!=key or any(type(v) is not dict or set(v)!={'bitCount','hex'}
                         or type(v['bitCount']) is not int or not 1<=v['bitCount']<=7 or v['hex']!='00'
                         for v in (old[k],new[k])):
            raise ValueError('unexpected inventory record tail change')
        old[k]=new[k]
    return result



def edit_cash_eridium(baseline,metadata,source_name,cash,eridium):
    """Compose disjoint edits from the SAME original typed inventory shard.

    Validate cash donor against the original before changing Eridium. The
    result is still experimental; this avoids file collisions, not unknown
    native inheritance behavior.
    """
    from build_offline_reward_ncs import flatten_typed, apply_typed_edits, equal_json
    from prepare_offline_reward_data import pickup_patch
    if factor(eridium,10)<=1:
        raise ValueError('explicit non-neutral Eridium multiplier required')
    child,meta,changes,index=edit_cash_child(baseline,metadata,source_name,cash)
    flat=flatten_typed(baseline)
    transformed,eridium_changes=pickup_patch(flat,'1',eridium)
    if len(eridium_changes)!=1 or not eridium_changes[0][0].startswith('currency_eridium_'):
        raise ValueError('expected one independent Eridium edit per inventory shard')
    eridium_key,old,new=eridium_changes[0]
    target_key=TARGETS[source_name][0]
    if eridium_key==target_key:
        raise ValueError('currency edit collision')
    eridium_tree=apply_typed_edits(baseline,flat,transformed)
    _,replacement=definition(eridium_tree,eridium_key)
    _,original_child_eridium=definition(child,eridium_key)
    _,original_eridium=definition(baseline,eridium_key)
    if not equal_json(original_child_eridium,original_eridium):
        raise ValueError('cash edit changed Eridium record')
    original_child_eridium.clear();original_child_eridium.update(copy.deepcopy(replacement))
    strings=meta['valueStrings'];count=meta['valueStringsDeclaredCount']
    if new not in strings:
        if (count-1).bit_length()!=count.bit_length():
            raise ValueError('combined inventory value index width would change')
        meta=dict(meta,valueStrings=strings+[new],valueStringsDeclaredCount=count+1)
    return child,meta,changes+eridium_changes,index
