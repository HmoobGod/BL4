"""Experimental native resource-rate modifiers; no refill pulses or shared writes.

Manual opt-in candidate; exact runtime definition, owner, and modifier ABI
must all be resolved before any dispatch. One handle per bounded manual trial; never replay an add
or remove after uncertain native dispatch. See SOURCES.md for provenance.
"""
import math
import re
from .gameplay_fields import identity
from .health_pulse import numeric, enum_name
from .weapon_rates import prop
from .double_jump import struct

LIB='/Script/GbxEngine.GbxAttributeBlueprintLibrary:'
DEF='/Script/GbxEngine.GbxAttributeDef'
HANDLE='/Script/GbxEngine.GbxAttributeModifierHandle'
MOD_ENUM='/Script/GbxCore.EGbxAttributeModifierType'
RESULT_ENUM='/Script/GbxEngine.EGbxAttributeModifierActionExecOutput'
VALUE='/Script/GbxEngine.PropertyValueResolver'
PARSED='/Script/GbxCore.ParsedProperty'
HEALTH_CONTEXT='/Script/GbxGame.GameResourcePoolContextResolver'
SKILL_CONTEXT='/Script/OakGame.OakActionSkillResourcePoolResolver'
LUCK_CONTEXT='/Script/GbxGame.GbxPlayerControllerContextResolver'
LUCK_VALUE='/Script/OakGame.LuckCategoryValueResolver'
LUCK_MODE='gear_luck'
WEAPON_MODE='weapon_damage'
RELOAD_MODE='weapon_reload'
FIRE_RATE_MODE='weapon_fire_rate'
CHARGE_MODE='weapon_charge_speed'
WEAPON_CHARGE='/Script/OakGame.WeaponBehavior_Charge'
WEAPON_RELOAD='/Script/GbxWeapon.WeaponBehavior_Reload'
WEAPON_MODES=frozenset((WEAPON_MODE,RELOAD_MODE,FIRE_RATE_MODE,CHARGE_MODE))
FORGE_MODE='forge_cooldown'
FORGE_RESOURCE='Resource_Paladin_ActionSkill_Forgeskill_Cooldown'
CONTAGION_MODE='contagion_cooldown'
CONTAGION_RESOURCE='Resource_Corpohacker_ActionSkill_Contagion_Cooldown'
CONTAGION_AUX='Resource_Corpohacker_ActionSkill_Contagion_ExecutableCooldown'
CONTAGION_PEER='Att_Corpohacker_ActionSkill_Contagion_Executable_CooldownRate'

# Exact decoded attribute6 main resource definitions. Only ordinary layouts
# are admitted; do not mutate charge or auxiliary pools.
NAMED_COOLDOWN_TARGETS={
    'phaseavatar_cooldown': ('Att_DarkSiren_ActionSkill_PhaseAvatar_CooldownRate','Resource_DarkSiren_ActionSkill_PhaseAvatar_Cooldown'),
    'phaseshard_cooldown': ('Att_DarkSiren_ActionSkill_PhaseShard_CooldownRate','Resource_DarkSiren_ActionSkill_PhaseShard_Cooldown'),
    'scourge_cooldown': ('Att_Paladin_ActionSkill_Scourge_CooldownRate','Resource_Paladin_ActionSkill_Scourge_Cooldown'),
    'warforge_cooldown': ('Att_Paladin_ActionSkill_Warforge_CooldownRate','Resource_Paladin_ActionSkill_Warforge_Cooldown'),
}
SCOURGE_DURATION_MODE='scourge_duration'
SCOURGE_DURATION_RESOURCE='Resource_Paladin_ActionSkill_Scourge_Duration'
NAMED_DIRECT_MODES=frozenset(NAMED_COOLDOWN_TARGETS) | {SCOURGE_DURATION_MODE}

VAULT_RESOURCE='Vault_Power'
VAULT_MODES=frozenset(('vaultregen','vaultdelay','vaultdepleted'))
VAULT_TOOLTIP={'vaultregen':'vault_power_resource_on_idle_regen_tooltip','vaultdelay':'vault_power_resource_on_idle_regen_delay_tooltip'}
WEAPON_CONTEXT='/Script/GbxWeapon.WeaponAttributeContextResolver'
WEAPON_FIRE='/Script/GbxWeapon.WeaponBehavior_Fire'
# Name, native property, exact context, selector, modifier, bounded experiment.
TARGETS={
    **{mode:(name,'ActiveRegenerationRate',HEALTH_CONTEXT,resource,'ScaleMultiply',2.) for mode,(name,resource) in NAMED_COOLDOWN_TARGETS.items()},
    SCOURGE_DURATION_MODE: ('Att_Paladin_ActionSkill_Scourge_DurationRate','ConsumptionRate',HEALTH_CONTEXT,SCOURGE_DURATION_RESOURCE,'ScaleMultiply',.5),
    'vaultregen': ('vault_power_resource_on_idle_regen','OnIdleRegenerationRate',HEALTH_CONTEXT,VAULT_RESOURCE,'ScaleMultiply',2.),
    'vaultdelay': ('vault_power_resource_on_idle_regen_delay','OnIdleRegenerationDelay',HEALTH_CONTEXT,VAULT_RESOURCE,'ScaleMultiply',.5),
    'vaultdepleted': ('vault_power_resource_on_depleted_idle_regen_delay','OnDepletedIdleRegenerationDelay',HEALTH_CONTEXT,VAULT_RESOURCE,'ScaleMultiply',.5),
    FORGE_MODE: ('Att_PLD_ForgeSkill_Pool_Cooldown_Rate','ActiveRegenerationRate',HEALTH_CONTEXT,FORGE_RESOURCE,'ScaleMultiply',2.),
    CONTAGION_MODE: ('Att_Corpohacker_ActionSkill_Contagion_Contagion_CooldownRate','ActiveRegenerationRate',HEALTH_CONTEXT,CONTAGION_RESOURCE,'ScaleMultiply',2.),
    RELOAD_MODE: ('weapon_reload_time','ReloadTime',WEAPON_CONTEXT,WEAPON_RELOAD,'ScaleMultiply',.5),
    FIRE_RATE_MODE: ('weapon_fire_rate','FireRate',WEAPON_CONTEXT,WEAPON_FIRE,'ScaleMultiply',2.),
    CHARGE_MODE: ('weapon_charge_time','ChargeTime',WEAPON_CONTEXT,WEAPON_CHARGE,'ScaleMultiply',.5),
    WEAPON_MODE: ('weapon_damage','Damage',WEAPON_CONTEXT,WEAPON_FIRE,'ScaleMultiply',2.),
    LUCK_MODE: ('att_luck_gear','Category',LUCK_CONTEXT,'LuckCategory_Gear','ScaleMultiply',2.),
    'shieldpassive': ('shield_resource_passive_pct_regen','PassivePercentRegenerationRate',HEALTH_CONTEXT,'Shield','PostAdd',.001),
    'health': ('health_resource_passive_pct_regen','PassivePercentRegenerationRate',HEALTH_CONTEXT,'Health','PostAdd',.001),
    'missing_health': ('health_resource_passive_missing_pct_regen','PassiveMissingPercentRegenerationRate',HEALTH_CONTEXT,'Health','PostAdd',.001),
    'shield_idle_rate': ('shield_resource_idle_regen_rate','OnIdleRegenerationRate',HEALTH_CONTEXT,'Shield','ScaleMultiply',2.),
    'shield_idle_delay': ('shield_resource_idle_regen_delay','OnIdleRegenerationDelay',HEALTH_CONTEXT,'Shield','ScaleMultiply',.5),
    'cooldown': ('Att_PlayerShared_ActionSkill_Pool_Cooldown_Rate','ActiveRegenerationRate',SKILL_CONTEXT,'Cooldown','ScaleMultiply',2.),
    'duration': ('Att_PlayerShared_ActionSkill_Pool_Duration_Rate','ConsumptionRate',SKILL_CONTEXT,'Duration','ScaleMultiply',.5),
}
HEALTH_MODES=frozenset(('health','missing_health'))
SHIELD_PASSIVE_MODE='shieldpassive'
SHIELD_MODES=frozenset(('shield_idle_rate','shield_idle_delay',SHIELD_PASSIVE_MODE))
ADDITIVE_MODES=HEALTH_MODES | {SHIELD_PASSIVE_MODE}
RESOURCE_MODES=HEALTH_MODES | SHIELD_MODES | VAULT_MODES
SPECS={
    'GetValueOfAttribute':(('AttributeDef','ZNameProperty'),('ContextSource','ZObjectProperty'),('DefaultValue','ZFloatProperty'),('ReturnValue','ZFloatProperty')),
    'AddModifierToGbxAttribute':(('attribute','ZGbxDefPtrProperty'),('ContextSource','ZObjectProperty'),('ModifierType','ZEnumProperty'),('modifiervalue','ZFloatProperty'),('bAutoRefresh','ZBoolProperty'),('ModifierActionResult','ZEnumProperty'),('ReturnValue','ZStructProperty')),
    'RemoveAttributeModifier':(('ModifierHandle','ZStructProperty'),('ReturnValue','ZBoolProperty')),
}


class EligibilityLost(ValueError):
    """Authoritative context returned a false eligibility flag; not an add failure."""


def trial_amount(mode,selection=None):
    """Health selection scales the .001 additive increment, skill selection is a speed/duration factor."""
    if mode not in TARGETS:raise ValueError('unknown native rate trial')
    if selection is None:return TARGETS[mode][-1]
    if mode in (RELOAD_MODE,CHARGE_MODE):
        if type(selection) not in (int,float) or not math.isfinite(selection) or not .5<=selection<=3 or selection==1:
            raise ValueError('choose .5–3x reload/charge speed other than 1x')
        return 1./selection
    if mode==FIRE_RATE_MODE:
        if type(selection) not in (int,float) or not math.isfinite(selection) or not .5<=selection<=3 or selection==1:
            raise ValueError('choose .5–3x fire rate other than 1x')
        return selection
    if mode==WEAPON_MODE:
        if type(selection) not in (int,float) or not math.isfinite(selection) or not .5<=selection<=5 or selection==1:
            raise ValueError('choose .5–5x damage other than 1x')
        return selection
    if mode==LUCK_MODE:
        if type(selection) not in (int,float) or not math.isfinite(selection) or not 1<selection<=10:
            raise ValueError('choose gear luck above 1x through 10x')
        return selection
    if mode in VAULT_MODES:
        if type(selection) not in (int,float) or not math.isfinite(selection) or not 1<selection<=5:
            raise ValueError('choose Vault Power speed above 1x through 5x')
        return selection if mode=='vaultregen' else 1./selection
    if mode==SHIELD_PASSIVE_MODE:
        if type(selection) not in (int,float) or not math.isfinite(selection) or not 1<selection<=5:
            raise ValueError('choose shield passive increment above 1x through 5x')
        return .001*selection
    if mode in SHIELD_MODES:
        if type(selection) not in (int,float) or not math.isfinite(selection) or not .5<=selection<=3 or selection==1:
            raise ValueError('choose .5–3x shield speed other than 1x')
        return selection if mode=='shield_idle_rate' else 1./selection
    if type(selection) not in (int,float) or not math.isfinite(selection) or not 1<=selection<=5 or (mode not in HEALTH_MODES and selection==1):
        raise ValueError('select 1–5x health increment or above 1x skill factor')
    return .001*selection if mode in HEALTH_MODES else selection if mode in {'cooldown',CONTAGION_MODE,FORGE_MODE} | NAMED_COOLDOWN_TARGETS.keys() else 1./selection


def close(a,b):
    return math.isclose(a,b,rel_tol=1e-5,abs_tol=1e-7)


def enum_member(desc, path, name):
    if desc.Enum._path_name()!=path:raise ValueError('unexpected enum descriptor')
    typ=desc.Enum._as_py()
    v=getattr(typ,name)
    if enum_name(v)!=name:raise ValueError('unexpected enum member')
    return v


def additional_luck_target(category):
    """A lookup hypothesis, NOT evidence until exact live resolver agreement.

    Only a positively observed, explicitly selected non-gear category is tried.
    No category is created, and no global target registry is altered.
    """
    if type(category) is not str or not re.fullmatch(r'LuckCategory_[A-Za-z0-9_]{1,80}',category) or category.casefold()=='luckcategory_gear':
        raise ValueError('exact non-gear luck category token required')
    return ('att_luck_'+category[len('LuckCategory_'):].lower(),'Category',LUCK_CONTEXT,category,'ScaleMultiply',2.)


class NativeBinding:
    def __init__(self, functions, existing, def_type, handle_wrapper, *, luck_category=None):
        self.luck_target=additional_luck_target(luck_category) if luck_category is not None else TARGETS[LUCK_MODE]
        self.def_type=def_type;self.handle_wrapper=handle_wrapper
        self.calls={};self.descriptors={}
        for name,sig in SPECS.items():
            matches=[f for f in functions if f._path_name()==LIB+name]
            if len(matches)!=1:raise ValueError('native rate API missing/ambiguous: '+name)
            fn=matches[0];ps=tuple(fn._properties())
            if fn.Outer._path_name()!=LIB[:-1] or fn.NumParams!=len(sig) or tuple((str(p.Name),type(p).__name__) for p in ps)!=sig or any(p.ArrayDim!=1 for p in ps):
                raise ValueError('native rate signature mismatch')
            if name!='RemoveAttributeModifier' and ps[1].PropertyClass._path_name()!='/Script/CoreUObject.Object':
                raise ValueError('native context type mismatch')
            self.descriptors[name]=ps;self.calls[name]=existing(functions,LIB+name,sig)
        a=self.descriptors['AddModifierToGbxAttribute'];r=self.descriptors['RemoveAttributeModifier']
        if a[0].Struct._path_name()!=DEF or a[6].Struct._path_name()!=HANDLE or r[0].Struct._path_name()!=HANDLE or identity(a[6].Struct)!=identity(r[0].Struct):
            raise ValueError('native attribute or handle type mismatch')
        self.attr_type=a[0].Struct;self.handle_type=a[6].Struct
        self.mods={n:enum_member(a[2],MOD_ENUM,n) for n in ('PostAdd','ScaleMultiply')}
        self.success=enum_member(a[5],RESULT_ENUM,'Success');self.failure=enum_member(a[5],RESULT_ENUM,'Failure')

    def target(self,mode):
        return self.luck_target if mode==LUCK_MODE else TARGETS[mode]

    def definition(self,mode,*,minimum=False):
        name,field,ctx,selector,_,_=self.target(mode)
        if minimum:
            if mode!=RELOAD_MODE:raise ValueError('minimum witness only for reload')
            name,field='weapon_min_reload_time','MinReloadTime'
        d=self.def_type(name,self.attr_type,True)
        if type(d) is not self.def_type or d._name!=name or d._type._path_name()!=DEF or identity(d._type)!=identity(self.attr_type):
            raise ValueError('native attribute definition unavailable')
        # Access only known reflected fields of a resolved FGbxDefPtr. No definition writes.
        for key in ('Context','Value'):prop(d._type,key,'ZGbxInlineStructProperty')
        c,v=d.Context,d.Value
        if c._type._path_name()!=ctx or v._type._path_name()!=(LUCK_VALUE if mode==LUCK_MODE else VALUE):
            raise ValueError('unexpected native resolver kind')
        if mode==LUCK_MODE:
            from .luck_categories import DEFINITION,CATEGORY_ENUM,MODIFIER_ENUM
            cp=prop(v._type,'Category','ZGbxDefPtrProperty');cat=v.Category
            if (cp.Struct._path_name()!=DEFINITION or type(cat) is not self.def_type or cat._name!=selector
                    or cat._type._path_name()!=DEFINITION or identity(cat._type)!=identity(cp.Struct)):
                raise ValueError('exact selected luck category definition required')
            for member,path in (('CategoryType',CATEGORY_ENUM),('ModifierType',MODIFIER_ENUM)):
                if prop(cat._type,member,'ZEnumProperty').Enum._path_name()!=path:
                    raise ValueError('unexpected luck category enum')
            if enum_name(cat.CategoryType)!='ModifiableAttribute' or enum_name(cat.ModifierType)!='ScaleMultiply':
                raise ValueError('luck category must advertise a multiplicative modifiable category')
            return d,(identity(d),identity(d._type),identity(c._type),identity(v._type),selector,identity(cat))
        if mode in WEAPON_MODES:
            desc=prop(c._type,'BehaviorTypeToFurtherResolveTo','ZSoftClassProperty')
            cls=c.BehaviorTypeToFurtherResolveTo
            # The SDK may return None for unloaded soft classes. Never load or guess.
            if (desc.MetaClass._path_name() not in ('/Script/GbxWeapon.WeaponBehavior','/Script/CoreUObject.Object','/Script/CoreUObject.Class') or cls is None
                    or cls._path_name()!=selector):
                raise ValueError('exact loaded weapon behavior class unavailable')
            prop(c._type,'usemodebitmask','ZUInt32Property')
            mask=c.usemodebitmask
            if type(mask) is not int or not 0<=mask<=0xffffffff:raise ValueError('invalid weapon use-mode mask')
            context_key=(identity(cls),mask)
        elif mode in RESOURCE_MODES | {CONTAGION_MODE,FORGE_MODE} | NAMED_DIRECT_MODES:
            resource_prop=prop(c._type,'ResourceDef','ZGameDataHandleProperty')
            resource=c.ResourceDef
            if resource._name!=selector or type(resource._type_handle) is not int or resource._type_handle<=0 or resource._type_handle!=resource_prop.TypeHandle:
                raise ValueError('unexpected native resource identity')
            context_key=(resource._name,resource._type_handle,identity(resource))
        else:
            p=prop(c._type,'PoolType','ZEnumProperty')
            if p.Enum._path_name()!='/Script/OakGame.EOakActionSkillResourcePoolType' or enum_name(c.PoolType)!=selector:
                raise ValueError('unexpected action skill resource selector')
            context_key=(selector,)
        prop(v._type,'PropertySupportsModifierRemoval','ZBoolProperty')
        prop(v._type,'ResolvedType','ZEnumProperty')
        if v.PropertySupportsModifierRemoval is not True or enum_name(v.ResolvedType)!='Float':
            raise ValueError('native property does not advertise removable float modifiers')
        parsed=struct(v,'Property',PARSED)
        prop(parsed._type,'PropertyPath','ZStrProperty');prop(parsed._type,'ParsedPathLength','ZUInt32Property')
        fields=[p for p in parsed._type._properties() if str(p.Name)=='ParsedPath']
        if len(fields)!=1 or type(fields[0]).__name__!='ZStructProperty' or fields[0].ArrayDim!=5 or fields[0].Struct._path_name()!='/Script/GbxCore.ParsedPropertyPathElement':
            raise ValueError('unexpected native parsed property schema')
        if str(parsed.PropertyPath)!=field or type(parsed.ParsedPathLength) is not int or parsed.ParsedPathLength!=1:
            raise ValueError('native path is not the exact rate property: '+str(parsed.PropertyPath)[:80])
        element=parsed.ParsedPath[0]
        if identity(element._type)!=identity(fields[0].Struct):raise ValueError('native parsed element mismatch')
        prop(element._type,'PropertyName','ZNameProperty');prop(element._type,'bUsesArrayIndex','ZBoolProperty')
        if mode=='duration':
            from .skill_rate_compat import diagnose_duration_parsed_path
            allowed,reason,_=diagnose_duration_parsed_path((str(element.PropertyName),),v.PropertySupportsModifierRemoval)
            if not allowed:raise ValueError(reason)
        if str(element.PropertyName)!=field or element.bUsesArrayIndex is not False:raise ValueError('native parsed path disagrees with rate property')
        return d,(identity(d),identity(d._type),identity(c._type),identity(v._type),field,context_key)

    def vault_tooltip(self,mode,pawn,ht,expected_resource):
        # A distinct native value resolver is read-only and corroborates the
        # property resolver, not a second modifier or a shared definition write.
        name=VAULT_TOOLTIP[mode];field=TARGETS[mode][1]
        d=self.def_type(name,self.attr_type,True)
        if type(d) is not self.def_type or d._name!=name or identity(d._type)!=identity(self.attr_type):
            raise ValueError('Vault Power tooltip unavailable')
        for key in ('Context','Value'):prop(d._type,key,'ZGbxInlineStructProperty')
        c,v=d.Context,d.Value
        if c._type._path_name()!=HEALTH_CONTEXT or v._type._path_name()!='/Script/GbxGame.GameResourcePoolValueResolver':
            raise ValueError('Vault Power tooltip resolver mismatch')
        for item in (c,v):
            h=item.ResourceDef;desc=prop(item._type,'ResourceDef','ZGameDataHandleProperty')
            if type(h) is not ht or (h._name,h._type_handle)!=expected_resource or desc.TypeHandle!=h._type_handle:
                raise ValueError('Vault Power tooltip resource mismatch')
        if prop(v._type,'ValueType','ZEnumProperty').Enum._path_name()!='/Script/GbxGame.EGameResourcePoolValueType' or enum_name(v.ValueType)!=field:
            raise ValueError('Vault Power tooltip value type mismatch')
        value=numeric(self.calls['GetValueOfAttribute'](name,pawn,-123456.))
        if not 0<value<=1e4 or not close(value,self.read(mode,pawn)):
            raise ValueError('Vault Power tooltip and native property disagree')
        return (identity(d),identity(c._type),identity(v._type),handle_identity(c.ResourceDef),handle_identity(v.ResourceDef))

    def read(self,mode,pawn):
        value=numeric(self.calls['GetValueOfAttribute'](self.target(mode)[0],pawn,-123456.))
        if not (0<=value<=(1e6 if mode==WEAPON_MODE else 1e4) if mode not in ADDITIVE_MODES else 0<=value<=.1):
            raise ValueError('native rate unresolved or outside conservative range')
        if mode not in ADDITIVE_MODES and value<=0:raise ValueError('positive native skill rate required')
        return value

    def valid_handle(self,h):
        return type(h) is self.handle_wrapper and h._type._path_name()==HANDLE and identity(h._type)==identity(self.handle_type)

    def add(self,mode,d,pawn,selection=None):
        modifier=TARGETS[mode][-2];amount=trial_amount(mode,selection)
        result=self.calls['AddModifierToGbxAttribute'](d,pawn,self.mods[modifier],amount,True,self.failure)
        # The SDK returns return value followed by *all* out parameters,
        # including the const-ref definition, not merely the success enum.
        if type(result) is not tuple or len(result)!=3:raise ValueError('native add return shape uncertain')
        h,echo,status=result
        if type(status) is not type(self.success) or status!=self.success or not self.valid_handle(h):
            raise ValueError('native add did not return an exact successful handle')
        # The valid handle must not be discarded if echo validation fails.
        echo_ok=False
        try:echo_ok=(type(echo) is self.def_type and echo._name==d._name and identity(echo._type)==identity(d._type) and identity(echo)==identity(d))
        except Exception:pass
        return h,echo_ok

    def remove(self,h):
        if not self.valid_handle(h):raise ValueError('unexpected native handle wrapper')
        result=self.calls['RemoveAttributeModifier'](h)
        if type(result) is not tuple or len(result)!=2 or result[0] is not True or not self.valid_handle(result[1]):
            raise ValueError('native removal result uncertain')


class NativeRateTrial:
    """Bounded one-add/one-remove controller using a positively resolved local target.

    resolve() must provide the original local objects, immutable pool identity,
    and exact validated native definition. It may not mutate the game. Caller
    must run tick on the existing verified game hook; no scheduling here.
    """
    def __init__(self,mode,binding,resolve,weak,clock,thread,report,can_add,cleanup_key=lambda key:key,selection=None,continuous=False):
        if mode not in TARGETS:raise ValueError('unknown native rate trial')
        self.mode,self.binding,self.resolve,self.weak=mode,binding,resolve,weak
        self.clock,self.thread,self.report,self.can_add=clock,thread,report,can_add
        self.cleanup_key=cleanup_key;self.selection=selection
        if type(continuous) is not bool:raise ValueError('invalid native rate lifetime')
        if mode in {'missing_health'} | WEAPON_MODES and continuous:
            raise ValueError('native rate is isolated manual only')
        self.continuous=continuous
        trial_amount(mode,selection)
        self.record=None;self.fault=False;self.busy=False;self.used=False;self.stop_requested=False
        self.handle=None;self.phase='idle';self.baseline=None;self.expected=None;self.anomaly=False;self.due=0.
        self.next_selection=None

    def dispatch_target(self,cleanup=False,restore_verify=False):
        # Only removal of an already-owned handle may use the original scope
        # after eligibility loss. Verification still requires the full witness,
        # including peer readbacks and maxima; it does not grant add permission.
        resolver=(getattr(self.resolve,'original',self.resolve) if cleanup else
                  getattr(self.resolve,'restored',self.resolve) if restore_verify else self.resolve)
        objs,key,d=resolver()
        ids=tuple(identity(o) for o in objs)
        if len(ids)<3 or len(set(ids))!=len(ids):raise ValueError('ambiguous local owner identity')
        if self.record is not None:
            refs,oldids,oldkey,tid,_=self.record
            if ids!=oldids or (self.cleanup_key(key)!=self.cleanup_key(oldkey) if cleanup else key!=oldkey) or self.thread()!=tid or any(r() is None or identity(r())!=i for r,i in zip(refs,ids,strict=True)):
                raise ValueError('original local pool/session changed')
        return objs,key,d

    def read_context(self,objs):
        return objs[0] if self.mode==LUCK_MODE else objs[1]

    def snapshot(self,restore_verify=False):
        objs,key,d=self.dispatch_target(restore_verify=restore_verify)
        value=self.binding.read(self.mode,self.read_context(objs))
        return objs,key,d,value

    def stable_snapshot(self,restore_verify=False):
        a=self.snapshot(restore_verify);b=self.snapshot(restore_verify)
        if tuple(identity(x) for x in a[0])!=tuple(identity(x) for x in b[0]) or a[1]!=b[1] or not close(a[3],b[3]):
            raise ValueError('local resource identity or rate changed during preflight')
        return b

    def target_value(self,base):
        modifier=TARGETS[self.mode][-2];amount=trial_amount(self.mode,self.selection)
        expected=base+amount if modifier=='PostAdd' else base*amount
        if not 0<expected<=(.1 if self.mode in ADDITIVE_MODES else 1e6 if self.mode==WEAPON_MODE else 1e4):raise ValueError('native trial target outside conservative bound')
        return expected

    def begin(self):
        if self.record or self.fault or self.busy or self.used:return False
        try:
            objs,key,_,base=self.stable_snapshot()
            if not self.permission():raise ValueError('local activation permission unavailable')
            if self.mode==LUCK_MODE and key[0][-2]!='LuckCategory_Gear' and not close(base,key[1][1]):
                raise ValueError('additional category requires unmodified positive baseline')
            self.target_value(base)
            self.record=(tuple(self.weak(o) for o in objs),tuple(identity(o) for o in objs),key,self.thread(),self.clock()+(30. if self.mode in WEAPON_MODES | {LUCK_MODE} else 10.) if not self.continuous else float('inf'))
            self.baseline=base;self.phase='armed'
        except Exception as e:self.report('HOLD: native rate '+str(e)[:120]);return False
        self.report('EXPERIMENT: native '+(key[0][-2] if self.mode==LUCK_MODE else self.mode)+' rate armed; no refill pulses.');return True

    def permission(self):
        try:return self.can_add() is True
        except Exception:return False

    def stop(self,reason):
        if self.record is None:return
        self.stop_requested=True
        self.report('STOP PENDING: native rate; wait for original game hook. '+reason)

    def fail(self,reason):
        self.fault=True;self.record=None;self.phase='fault'
        self.report('FAULT: native rate '+reason+'; exit game, do not travel.')

    def cleanup(self):
        if self.handle is None:raise ValueError('no exact original modifier handle')
        self.dispatch_target(cleanup=True)
        h=self.handle;self.handle=None # never retry even if native raises
        self.binding.remove(h)
        _,_,_,value=self.stable_snapshot(restore_verify=True)
        if not close(value,self.baseline):raise ValueError('immediate removal did not restore baseline')
        self.phase='verify';self.verify_at=self.clock()+.15

    def rearm_verified(self, original, selection):
        """Only a saved explicit edit, following successful delayed cleanup, may rearm.
        Revalidate the original weak scope and captured baseline; never follow a replacement pool.
        """
        if not self.continuous or self.phase!='done' or self.record is not None or self.handle is not None or self.fault or self.anomaly:
            return False
        try:
            trial_amount(self.mode,selection)
            self.selection=selection
            self.record=original
            _,_,_,value=self.stable_snapshot()
            if not close(value,self.baseline) or not self.permission():
                raise ValueError('original rate or permission changed after restoration')
            self.target_value(value)
        except Exception as exc:
            self.record=None
            self.report('HOLD: native rate update '+str(exc)[:100])
            return False
        self.used=False;self.stop_requested=False;self.phase='armed';self.expected=None
        self.report('EXPERIMENT: edited native rate armed after verified restoration.')
        return True

    def tick(self,permitted):
        if self.record is None or self.busy:return
        self.busy=True
        try:
            _,_,_,tid,end=self.record
            if self.thread()!=tid:
                if self.handle is None and self.phase=='armed':self.record=None;return
                raise ValueError('original game hook thread unavailable')
            if self.phase=='verify':
                if self.clock()<self.verify_at:return
                _,_,_,value=self.stable_snapshot(restore_verify=True)
                if not close(value,self.baseline):raise ValueError('delayed removal readback differs from baseline')
                if self.anomaly:raise ValueError('unexpected add response; original value restored')
                self.record=None;self.phase='done';self.report('EXPERIMENT: native rate baseline restored immediately and on delayed readback; gameplay effect unverified.');return
            if self.phase=='active':
                if not permitted or self.stop_requested or self.clock()>=end or not self.permission():
                    self.cleanup();return
                if self.clock()<self.due:return
                self.due=self.clock()+.25
                _,_,_,value=self.stable_snapshot()
                if not close(value,self.expected):
                    self.anomaly=True;self.cleanup()
                return
            if not permitted or self.stop_requested or self.clock()>=end:
                self.record=None;self.phase='idle';return
            try:
                objs,_,d,value=self.stable_snapshot()
                objs,_,d=self.dispatch_target()
                if not close(value,self.baseline) or self.stop_requested or self.clock()>=end or not self.permission():raise ValueError('armed native rate or permission changed')
            except Exception as e:
                self.record=None;self.phase='idle';self.report('HOLD: native rate '+str(e)[:120]);return
            self.expected=self.target_value(value)
            self.used=True;self.phase='active';self.due=self.clock()+.25
            self.handle,echo_ok=self.binding.add(self.mode,d,self.read_context(objs),self.selection)
            if not echo_ok:self.anomaly=True
            _,_,_,observed=self.stable_snapshot()
            if not echo_ok or not close(observed,self.expected):
                self.anomaly=True;self.cleanup();return
            self.report('EXPERIMENT: native '+self.mode+' rate readback changed; effect in actual gameplay unverified.')
            if self.stop_requested or not self.permission():self.cleanup()
        except Exception as e:
            # If a read or peer maximum changed, remove only our returned handle
            # if the original pool identity can still be proven. Never repeat a
            # native removal after an uncertain dispatch.
            if self.phase=='active' and self.handle is not None:
                # A false eligibility flag alone is a normal stop. Other
                # failures (including uncertain add responses) stay faulted.
                self.anomaly=self.anomaly or not isinstance(e,EligibilityLost)
                try:self.cleanup()
                except Exception as cleanup_error:self.fail(str(e)[:65]+'; '+str(cleanup_error)[:65])
            else:self.fail(str(e)[:120])
        finally:self.busy=False


def bind_health_readers(functions,existing):
    from .skill_pulse import DIRECT,DIRECT_INTERFACE
    readers=[];kind=None
    for name in ('GetResourcePoolValue','GetResourcePoolPercent'):
        path=DIRECT+name
        matches=[f for f in functions if f._path_name()==path]
        if len(matches)!=1:raise ValueError('native health resource reader missing/ambiguous')
        fn=matches[0];ps=tuple(fn._properties())
        sig=(('owner','ZInterfaceProperty'),('InResource','ZGameDataHandleProperty'),('ReturnValue','ZFloatProperty'))
        if (fn.Outer._path_name()!=DIRECT[:-1] or fn.NumParams!=3 or tuple((str(p.Name),type(p).__name__) for p in ps)!=sig
                or any(p.ArrayDim!=1 for p in ps) or ps[0].InterfaceClass._path_name()!=DIRECT_INTERFACE):
            raise ValueError('native health resource reader signature mismatch')
        h=ps[1].TypeHandle
        if type(h) is not int or not 0<h<=0xffffffff or (kind is not None and kind!=h):raise ValueError('health reader resource type mismatch')
        kind=h;readers.append(existing(functions,path,sig))
    return (*readers,kind)


def local_health_target(pawn,d,ht,readers,cleanup_only=False):
    from .health_pulse import select_health
    from .weapon_rates import nested
    from .skill_pulse import handle
    h,key,ratio=select_health(pawn,ht,'flesh',cleanup_only=cleanup_only)
    health=nested(pawn,'HealthState','OakCharacterHealthState')
    matches=[st for st in health.HealthTypeStates if handle(st.HealthType,ht)==key]
    if len(matches)!=1:raise ValueError('flesh layer identity ambiguous')
    current=numeric(nested(matches[0],'SimpleCurrentHealth','GbxAttributeFloat').Value)
    maximum=numeric(nested(matches[0],'SimpleMaxHealth','GbxAttributeFloat').Value)
    res=d.Context.ResourceDef
    if type(res) is not ht or handle(res,ht)[1]!=readers[2]:raise ValueError('native Health resource type mismatch')
    direct_current=numeric(readers[0](pawn,res));direct_ratio=numeric(readers[1](pawn,res))
    if not (0<=current<=maximum<=1e9 and maximum>0 and 0<=direct_ratio<=1 and close(current,direct_current) and abs(ratio-direct_ratio)<=.005
            and (current>0 and direct_ratio>0 or cleanup_only and current==direct_current==direct_ratio==0)):
        raise ValueError('native Health resource does not agree with original flesh layer')
    return (key,identity(health),identity(matches[0])),handle(res,ht),maximum



def local_shield_target(pawn,d,ht,readers,getter,allow_empty=False,cleanup_only=False):
    from .health_pulse import select_health
    from .weapon_rates import nested
    from .skill_pulse import handle
    from .shield_rates import owned
    shield=getter(pawn);owned(shield,pawn)
    _,key,ratio=select_health(pawn,ht,'shield',cleanup_only=cleanup_only)
    health=nested(pawn,'HealthState','OakCharacterHealthState')
    matches=[st for st in health.HealthTypeStates if handle(st.HealthType,ht)==key]
    if len(matches)!=1:raise ValueError('energy shield layer identity ambiguous')
    current=numeric(nested(matches[0],'SimpleCurrentHealth','GbxAttributeFloat').Value)
    maximum=numeric(nested(matches[0],'SimpleMaxHealth','GbxAttributeFloat').Value)
    res=d.Context.ResourceDef
    if type(res) is not ht or handle(res,ht)[1]!=readers[2]:raise ValueError('native Shield resource type mismatch')
    direct_current=numeric(readers[0](pawn,res));direct_ratio=numeric(readers[1](pawn,res))
    # Zero native reads could also mean an unresolved pool. Admit depletion
    # only after the resolver has independently witnessed the same positive pool.
    if not (0<=current<=maximum<=1e9 and maximum>0 and 0<=direct_ratio<=1 and close(current,direct_current) and abs(ratio-direct_ratio)<=.005
            and (current>0 and direct_ratio>0 or allow_empty is True and current==direct_current==direct_ratio==0)):
        raise ValueError('native Shield resource does not agree with original energy layer')
    if identity(getter(pawn))!=identity(shield):raise ValueError('equipped shield changed during observation')
    return shield,((key,identity(health),identity(matches[0])),handle(res,ht),maximum)

def handle_identity(h):
    return h._name,h._type_handle,identity(h)


def make_local_resolver(mode,binding,context,ht,health_readers=None,skill_reader=None,shield_getter=None):
    """Independently witness native pool ownership before allowing a modifier.

    Existing Health layer or action skill readers are never used to refill.
    Skill pool maxima are pinned to catch the known erroneous duration MaxValue
    parsed-path mapping; this does not assert actual timing or rate units.
    """
    shield_scope=None
    vault_scope=None
    vault_max=None
    charge_max=None
    def check_recovery_eligibility(pawn):
        from .weapon_rates import nested
        health=nested(pawn,'HealthState','OakCharacterHealthState')
        disabled=nested(health,'HealingDisabled','GbxAttributeInteger').Value
        if enum_name(pawn.HealthCondition) not in (None,'Healthy') or health.bCurrentlyDead is True or type(disabled) is int and disabled!=0:
            raise EligibilityLost('native recovery state no longer eligible')
    def resolve(include_peer=True,cleanup_only=False):
        nonlocal shield_scope,vault_scope,vault_max,charge_max
        pc,pawn,state,ok=context()
        if ok is False and not cleanup_only:
            raise EligibilityLost('local native rate eligibility ended')
        if (ok is not True and not (cleanup_only and ok is False)) or pawn.Class._path_name()!='/Script/OakGame.OakCharacter' or 'Default__' in pawn._path_name():
            raise ValueError('eligible local OakCharacter required')
        d,def_key=binding.definition(mode)
        if mode==LUCK_MODE:
            from .luck_categories import snapshot
            if identity(pc.Pawn)!=identity(pawn):raise ValueError('local luck controller mismatch')
            rows=snapshot(pc,identities=True)
            selector=def_key[-2]
            targets=[row for row in rows if row[0]==selector]
            if len(targets)!=1:raise ValueError('exact selected luck category unavailable')
            row=targets[0]
            if row[1:3]!=('ModifiableAttribute','ScaleMultiply') or row[6]!=def_key[-1]:
                raise ValueError('luck category definition or modifier mismatch')
            objs=(pc,pawn,state)
            # Array entry and scalar wrapper identity are pinned. No array writes.
            pool_key=(row[5:],)
            if include_peer:
                if not 0<row[3]<=1e4 or not 0<row[4]<=1e4 or not close(binding.read(mode,pc),row[3]):
                    raise ValueError('luck native getter disagrees with local category')
                pool_key=(*pool_key,row[4],tuple(r for r in rows if r[0]!=row[0]))
        elif mode in HEALTH_MODES:
            if not cleanup_only:check_recovery_eligibility(pawn)
            objs=(pc,pawn,state);pool_key=local_health_target(pawn,d,ht,health_readers,cleanup_only=cleanup_only)
            if mode=='missing_health' and include_peer:
                # Independent ordinary-rate witness; never edit this peer.
                peer,peer_key=binding.definition('health')
                if identity(peer)==identity(d) or handle_identity(peer.Context.ResourceDef)!=handle_identity(d.Context.ResourceDef):
                    raise ValueError('missing-health and ordinary rate must be distinct on the same Health resource')
                pool_key=(*pool_key,peer_key,binding.read('health',pawn))
        elif mode in VAULT_MODES:
            from .weapon_rates import nested
            if not cleanup_only:check_recovery_eligibility(pawn)
            comp=pawn.CharacterMovement
            if (comp is None or comp.Class._path_name()!='/Script/OakGame.OakCharacterMovementComponent'
                    or 'Default__' in comp._path_name() or identity(comp.OakCharacterOwner)!=identity(pawn)
                    or identity(pc.Pawn)!=identity(pawn)):
                raise ValueError('original local Vault Power movement component required')
            for member in ('CharacterOwner','PawnOwner'):
                owner=getattr(comp,member,None)
                if owner is not None and identity(owner)!=identity(pawn):raise ValueError('Vault Power movement owner mismatch')
            vs=nested(comp,'VaultPowerState','VaultPowerState')
            if vs._type._path_name()!='/Script/OakGame.VaultPowerState':raise ValueError('Vault Power state schema mismatch')
            res=d.Context.ResourceDef
            if type(res) is not ht or res._type_handle!=health_readers[2]:raise ValueError('Vault Power resource type mismatch')
            objs=(pc,pawn,state,comp)
            pool_key=(identity(vs),handle_identity(res))
            candidate=(tuple(identity(o) for o in objs),def_key,pool_key)
            if vault_scope is not None and candidate!=vault_scope:raise ValueError('original Vault Power state changed')
            if include_peer:
                cur=numeric(health_readers[0](pawn,res));ratio=numeric(health_readers[1](pawn,res))
                if cur>0 and 0<ratio<=1 and 0<cur/ratio<=1e9:
                    maximum=cur/ratio
                    if vault_max is not None and not math.isclose(maximum,vault_max,rel_tol=.005):
                        raise ValueError('Vault Power inferred maximum changed')
                elif cur==ratio==0 and vault_scope is not None and vault_max is not None:
                    maximum=vault_max
                else:raise ValueError('positive native Vault Power pool witness unavailable')
                # Both independently decoded tooltip selectors must agree with
                # their property getter. No peer values pinned (independent lanes).
                peer=tuple(binding.vault_tooltip(m,pawn,ht,(res._name,res._type_handle)) for m in VAULT_TOOLTIP)
                if identity(pawn.CharacterMovement)!=identity(comp) or identity(nested(comp,'VaultPowerState','VaultPowerState'))!=identity(vs):
                    raise ValueError('Vault Power component changed during readback')
                pool_key=(*pool_key,peer)
            if vault_scope is None and not cleanup_only and include_peer:
                vault_scope=candidate;vault_max=maximum
        elif mode in SHIELD_MODES:
            if not cleanup_only:check_recovery_eligibility(pawn)
            shield,pool_key=local_shield_target(pawn,d,ht,health_readers,shield_getter,allow_empty=shield_scope is not None,cleanup_only=cleanup_only)
            objs=(pc,pawn,state,shield)
            candidate=(tuple(identity(o) for o in objs),def_key,pool_key[:2])
            if shield_scope is not None and candidate!=shield_scope:
                raise ValueError('original shield witness changed')
        else:
            # The read-only reader can inspect the same authoritative local
            # actor during cleanup even if the player-count gate is now false.
            objs,key,ref,resources,_,named=(skill_reader.resolve(initial=True,refresh=True,cleanup_only=True)
                if cleanup_only and ok is False else skill_reader.resolve(initial=True,refresh=True))
            if tuple(identity(o) for o in objs[:3])!=tuple(identity(o) for o in (pc,pawn,state)):
                raise ValueError('action skill local session changed')
            maxes=tuple(numeric(skill_reader.api[2](ref,h)) for h in resources)
            if len(maxes)!=2 or any(not 0<m<=1e9 for m in maxes):raise ValueError('invalid native skill maximum')
            pool_key=(key,maxes)
            if mode==CONTAGION_MODE:
                from .skill_pulse import handle
                # Exact named main pool, not the shared action-skill selector.
                # Charge layouts are not admitted by this route. The one
                # executable auxiliary is independently identified and read.
                if named is None or len(key)!=5 or not key[4][2]:
                    raise ValueError('exact Contagion main cooldown layout required')
                charge,auxkeys,chargekeys=key[4][2]
                if any(charge) or chargekeys or len(auxkeys)!=2 or auxkeys[1][0]!=CONTAGION_AUX:
                    raise ValueError('distinct Contagion executable auxiliary required')
                if (handle(resources[0],ht)!=handle(d.Context.ResourceDef,ht)
                        or handle(resources[0],ht)[0]!=CONTAGION_RESOURCE
                        or len(named[2])!=1 or not close(named[1],maxes[0])):
                    raise ValueError('named native Contagion resource mismatch')
                if include_peer:
                    peer=numeric(binding.calls['GetValueOfAttribute'](CONTAGION_PEER,pawn,-123456.))
                    if not 0<peer<=1e4:raise ValueError('executable cooldown rate unavailable')
                    pool_key=(*pool_key,peer)
            elif mode in NAMED_DIRECT_MODES:
                from .skill_pulse import handle,direct_sample
                idx=1 if mode==SCOURGE_DURATION_MODE else 0
                expected=TARGETS[mode][3]
                # Phase Shard's supplied cooked reference identifies a distinct
                # charge component. Only its main rate is eligible, never the
                # charge pool itself or any auxiliary pool. Other named layouts
                # retain their ordinary-only admission.
                extra=key[4][2]
                charged=(mode=='phaseshard_cooldown' and named is not None and bool(extra))
                if charged:
                    charge,auxkeys,chargekeys=extra
                    if (not any(charge) or auxkeys or not chargekeys or len(named[2])!=1
                            or not close(named[1],maxes[0])):
                        raise ValueError('exact Phase Shard main and distinct charge required')
                elif named is not None or extra:
                    raise ValueError('unsupported named charge or auxiliary layout')
                if (skill_reader.direct_api is None
                        or handle(resources[idx],ht)!=handle(d.Context.ResourceDef,ht)
                        or resources[idx]._name!=expected
                        or (idx==1 and resources[0]._name!=NAMED_COOLDOWN_TARGETS['scourge_cooldown'][1])):
                    raise ValueError('exact ordinary named action-skill resource required')
                if include_peer:
                    # Witness both live pools with independent native readers;
                    # maximum checks catch accidental MaxValue modification.
                    for i,h in enumerate(resources):
                        cur,ratio=direct_sample(skill_reader.direct_api,pawn,h,ht)
                        component_cur=numeric(skill_reader.api[1](ref,h))
                        if (abs(cur-component_cur)>maxes[i]*.005 or abs(cur/maxes[i]-ratio)>.005
                                or abs(ratio-numeric(skill_reader.api[0](ref,h)))>.005):
                            raise ValueError('named skill native and component pools disagree')
                    again=skill_reader.resolve(initial=True,refresh=True,cleanup_only=cleanup_only and ok is False)
                    if (again[1]!=key or tuple(identity(o) for o in again[0])!=tuple(identity(o) for o in objs)
                            or tuple(handle(h,ht) for h in again[3])!=tuple(handle(h,ht) for h in resources)):
                        raise ValueError('named skill layout changed during direct read')
                    if charged:
                        # Charges may naturally change while playing. Pin the
                        # inferred capacity, not the live amount; never refill
                        # or call any charge operation. Require a positive
                        # initial witness, then allow a genuinely empty pool.
                        for witness in (named,again[5]):
                            if witness is None or len(witness[2])!=1:
                                raise ValueError('Phase Shard charge witness missing')
                            cur,ratio=witness[2][0]
                            if cur>0 and 0<ratio<=1 and 0<cur/ratio<=1e9:
                                maximum=cur/ratio
                                if charge_max is None:charge_max=maximum
                                elif not math.isclose(maximum,charge_max,rel_tol=.005):
                                    raise ValueError('Phase Shard charge capacity changed')
                            elif not (cur==ratio==0 and charge_max is not None):
                                raise ValueError('positive Phase Shard charge witness required')
                        pool_key=(*pool_key,charge_max)
            elif mode==FORGE_MODE:
                from .skill_pulse import handle,direct_sample
                # Only an independently witnessed actual main skill pool, never a
                # trait or auxiliary pool. Unknown auxiliary/charge layouts HOLD.
                if (named is not None or key[4][2] or skill_reader.direct_api is None
                        or handle(resources[0],ht)!=handle(d.Context.ResourceDef,ht)
                        or handle(resources[0],ht)[0]!=FORGE_RESOURCE):
                    raise ValueError('exact ordinary ForgeSkill main resource required')
                if include_peer:
                    cur,ratio=direct_sample(skill_reader.direct_api,pawn,resources[0],ht)
                    component_cur=numeric(skill_reader.api[1](ref,resources[0]))
                    if (abs(cur-component_cur)>maxes[0]*.005 or abs(cur/maxes[0]-ratio)>.005
                            or abs(ratio-numeric(skill_reader.api[0](ref,resources[0])))>.005):
                        raise ValueError('ForgeSkill native and component pools disagree')
                    # Native getters may change ownership/layout; re-observe before
                    # returning the immutable original pool witness.
                    again=skill_reader.resolve(initial=True,refresh=True,cleanup_only=cleanup_only and ok is False)
                    if (again[1]!=key or tuple(identity(o) for o in again[0])!=tuple(identity(o) for o in objs)
                            or handle(again[3][0],ht)!=handle(resources[0],ht)):
                        raise ValueError('ForgeSkill layout changed during direct read')
            elif named is not None or (mode=='cooldown' and resources[0]._name.casefold() in {FORGE_RESOURCE.casefold(),*(r.casefold() for _,r in NAMED_COOLDOWN_TARGETS.values())}) or (mode=='duration' and resources[0]._name.casefold()==NAMED_COOLDOWN_TARGETS['scourge_cooldown'][1].casefold()):
                raise ValueError('named layout requires an exact resource-rate definition')
        fresh=context()
        if fresh[3] is False and not cleanup_only:
            raise EligibilityLost('local native rate eligibility ended during observation')
        if (fresh[3] is not True and not (cleanup_only and fresh[3] is False)) or tuple(identity(o) for o in fresh[:3])!=tuple(identity(o) for o in objs[:3]):
            raise ValueError('local session changed during rate resolution')
        if mode in RESOURCE_MODES and not cleanup_only:
            check_recovery_eligibility(pawn)
        if mode in SHIELD_MODES and shield_scope is None and not cleanup_only:
            shield_scope=candidate
        return objs,(def_key,pool_key),d
    # The caller must match the original weak owner, pool, and thread before
    # removing its saved handle. Production context still requires local
    # authority and a non-dedicated server; it never returns client authority.
    # Allow the eligibility boolean to be false only for removal/readback.
    # Missing-health peer absence remains a fault during full verification.
    resolve.original=lambda:resolve(include_peer=False,cleanup_only=True)
    resolve.restored=lambda:resolve(cleanup_only=True)
    return resolve


def original_pool_identity(mode,key):
    definition,pool=key
    # Maxima are witnesses, not identities. A handle must still be removable
    # after an anomalous maximum change if the original owner/pool is intact.
    return definition,(pool[:2] if mode in RESOURCE_MODES else pool[0])


def direct_named_cooldown(binding,context,ht,inline,find,soft_identifier,direct,external):
    """Alternate native rate resolver when component-reference getters are absent.

    Only exact ordinary named main pools are admitted. The reflected pawn
    percent getter independently corroborates the direct native pool; no
    component reference construction, pool refill, or shared definition edit.
    The returned modifier still uses the existing one-handle lifecycle.
    """
    from .skill_pulse import candidates,handle,direct_sample
    supported={FORGE_RESOURCE:FORGE_MODE, **{r:m for m,(_,r) in NAMED_COOLDOWN_TARGETS.items()}}
    maximum=None
    def layout(cleanup=False):
        pc,pawn,state,ok=context()
        if ok is False and not cleanup:raise EligibilityLost('local cooldown session ended')
        if (ok is not True and not (cleanup and ok is False) or pawn.Class._path_name()!='/Script/OakGame.OakCharacter'
                or 'Default__' in pawn._path_name() or identity(pc.Pawn)!=identity(pawn)
                or (not cleanup and enum_name(pawn.HealthCondition)!='Healthy')):
            raise ValueError('eligible original local cooldown owner required')
        skills=find()
        if len(skills)>256:raise ValueError('skill search exceeds bound')
        owned=[s for s in skills if s.SkillOwner is not None and identity(s.SkillOwner)==identity(pawn)]
        found=[(s,c) for s in owned for c in candidates(s,pawn,ht,inline,soft_identifier,None)]
        if len(found)!=1:raise ValueError('unique ordinary named cooldown unavailable')
        skill,(script,_,cid,resources,keys,origin,peers)=found[0]
        name=resources[0]._name
        if name not in supported or peers or origin[2] or any(handle(h,ht)[1]!=direct[3] for h in resources):
            raise ValueError('exact ordinary named main cooldown required')
        objs=(pc,pawn,state,skill,script)
        key=(identity(skill),identity(script),cid,keys,origin)
        return objs,key,resources,supported[name]
    initial=layout()
    mode=initial[3]
    def resolve(cleanup_only=False,structural=False):
        nonlocal maximum
        objs,key,resources,actual=layout(cleanup_only)
        if actual!=mode:raise ValueError('original named cooldown changed')
        d,dk=binding.definition(mode)
        if handle(resources[0],ht)!=handle(d.Context.ResourceDef,ht):
            raise ValueError('native definition and named cooldown disagree')
        if not structural:
            cur,ratio=direct_sample(direct,objs[1],resources[0],ht)
            actual_ratio=numeric(external(objs[1]))
            if not 0<=actual_ratio<=1 or abs(actual_ratio-ratio)>.005:
                raise ValueError('pawn cooldown getter disagrees with named resource')
            if cur>0 and ratio>0:
                observed=cur/ratio
                if not 0<observed<=1e9:raise ValueError('invalid inferred cooldown maximum')
                if maximum is None:maximum=observed
                elif not math.isclose(maximum,observed,rel_tol=.005):raise ValueError('named cooldown maximum changed')
            elif not (cur==ratio==0 and maximum is not None):
                raise ValueError('positive initial named cooldown witness required')
        again=layout(cleanup_only)
        if (tuple(identity(o) for o in again[0])!=tuple(identity(o) for o in objs) or again[1]!=key
                or again[3]!=mode or handle(again[2][0],ht)!=handle(resources[0],ht)):
            raise ValueError('named cooldown changed during observation')
        return objs,(dk,(key,maximum)),d
    resolve.original=lambda:resolve(True,True)
    resolve.restored=lambda:resolve(True)
    return mode,resolve
