"""Opt-in pre-award *calculation* return experiment for contract rewards.

Only the explicitly named native numeric getters are intercepted. Native callers
which bypass reflection are unaffected. There is no award replay, state write,
shared definition change or proof the getter is used by contract completion.
"""
import math
from .gameplay_fields import identity
from .weapon_rates import prop
from .double_jump import struct

LIB = '/Script/GbxEngine.GbxAttributeBlueprintLibrary:'
DEF = '/Script/GbxEngine.GbxAttributeDef'
EXPR = '/Script/GbxEngine.GbxExpressionValueResolver'
EXPR_STRUCT = '/Script/GbxEngine.GbxAttributeExpression'
TIERS = ('VerySmall', 'Small', 'Medium', 'Large', 'VeryLarge')
# Every exact name is present in the pinned decoded attribute0/4/6 records.
KINDS = {k: tuple('Att_Reward_Contract_'+k+'_'+tier for tier in TIERS)
         for k in ('Experience', 'Eridium', 'Cash')}
GETTERS = {'GetValueOfAttribute': 'ZFloatProperty', 'GetValueOfAttributeAsInteger': 'ZIntProperty'}
HOOK_ID = 'bl4_custom_contract_reward_calc_r63'
MAX_RESULT = 100_000_000


def selection_value(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 1 < value <= 10:
        raise ValueError('choose a contract reward multiplier above 1x through 10x')
    return float(value)


def return_value(original, default, scale, integer):
    """Preserve the native fallback and invalid/overflow values unchanged."""
    typ = int if integer else float
    if type(original) is not typ or type(default) is not typ:
        raise ValueError('unexpected numeric getter result/argument')
    if not math.isfinite(original) or not math.isfinite(default):
        return original
    if original <= 0 or original == default or original > MAX_RESULT:
        return original
    result = original * scale
    if not math.isfinite(result) or result > MAX_RESULT:
        return original
    return math.floor(result + .5) if integer else float(result)


class ContractBinding:
    def __init__(self, functions, def_type, def_struct):
        if def_struct._path_name() != DEF:
            raise ValueError('unexpected attribute definition type')
        self.def_type, self.def_struct = def_type, def_struct
        self.apis = {}
        for name, value_type in GETTERS.items():
            path = LIB + name
            matches = [f for f in functions if f._path_name() == path]
            if len(matches) != 1:
                continue
            fn = matches[0]
            ps = tuple(fn._properties())
            sig = (('AttributeDef', 'ZNameProperty'), ('ContextSource', 'ZObjectProperty'),
                   ('DefaultValue', value_type), ('ReturnValue', value_type))
            if (fn.Outer._path_name() != LIB[:-1] or fn.NumParams != len(sig)
                    or tuple((str(p.Name), type(p).__name__) for p in ps) != sig
                    or any(p.ArrayDim != 1 for p in ps)
                    or ps[1].PropertyClass._path_name() != '/Script/CoreUObject.Object'):
                continue
            obj = fn.Outer.ClassDefaultObject
            bound = getattr(obj, name)
            if identity(bound.func) != identity(fn) or bound.func._path_name() != path:
                continue
            self.apis[path] = (identity(fn), identity(obj), name.endswith('AsInteger'))
        if not self.apis:
            raise ValueError('no exact reflected contract calculation getter available')

    def definition(self, name):
        if not any(name in names for names in KINDS.values()):
            raise ValueError('not a supported contract reward expression')
        d = self.def_type(name, self.def_struct, True)
        if type(d) is not self.def_type or d._name != name or identity(d._type) != identity(self.def_struct):
            raise ValueError('unresolved contract reward definition')
        for k in ('Context', 'Value'):
            prop(d._type, k, 'ZGbxInlineStructProperty')
        # The decoded contract expressions omit the context field. Only a null
        # context or exact actor context is supported; the call's ContextSource
        # must still be the original local pawn, never a global or other actor.
        ctx = d.Context
        ct = getattr(ctx, '_type', None)
        if ctx is not None and ct is None and not hasattr(ctx, '_type'):
            raise ValueError('unknown contract context wrapper')
        if ct is not None and ct._path_name() != '/Script/GbxEngine.ActorContextResolver':
            raise ValueError('unsupported contract context resolver')
        v = d.Value
        if v._type._path_name() != EXPR:
            raise ValueError('not the exact contract expression resolver')
        e = struct(v, 'Expression', EXPR_STRUCT)
        return (identity(d), identity(d._type), identity(ct) if ct is not None else None,
                identity(v._type), identity(e._type))


class ContractRewardTrial:
    """Bounded original-scope PRE hook. No saved attributes or grants.

    Stop requests disable return overrides immediately; hook removal happens
    from the monitor, not from inside the getter's callback. A failure to
    remove a hook leaves an inert callback and latches a fault.
    """
    def __init__(self, kind, scale, binding, hooks, context, weak, clock, thread, report, permission):
        if kind not in KINDS:
            raise ValueError('unknown contract reward kind')
        self.kind, self.selection = kind, selection_value(scale)
        self.names = KINDS[kind]
        self.hook_id = HOOK_ID
        self.label = 'contract '+kind
        self.binding, self.hooks, self.context, self.weak = binding, hooks, context, weak
        self.clock, self.thread, self.report, self.permission = clock, thread, report, permission
        self.record = None
        self.fault = self.busy = self.used = self.stop_requested = False
        self.phase = 'idle'
        self.installed = []
        self.defs = {}
        self.count = 0
        self.duration = 30.
        self.callback_ready = lambda:True

    def _scope(self):
        pc, pawn, world, ok = self.context()
        if ok is not True or pawn.Class._path_name() != '/Script/OakGame.OakCharacter' or 'Default__' in pawn._path_name():
            raise ValueError('eligible local pawn required')
        if identity(pc.Pawn) != identity(pawn) or getattr(pc, 'PlayerState', None) is None:
            raise ValueError('local player identity unavailable')
        objs = (pc, pawn, world, pc.PlayerState)
        ids = tuple(identity(o) for o in objs)
        if len(set(ids)) != len(ids):
            raise ValueError('ambiguous original reward scope')
        if self.record is not None:
            refs, old, tid, _ = self.record
            if ids != old or self.thread() != tid or any(r() is None or identity(r()) != i for r,i in zip(refs,old,strict=True)):
                raise ValueError('original reward scope changed')
        return objs, ids

    def _registered(self):
        return all(self.hooks.has_hook(p, self.hooks.Type.PRE, self.hook_id) is True for p in self.installed)

    def begin(self):
        if self.used or self.record is not None or self.fault:
            return False
        self.used = True
        try:
            if not self.permission():
                raise ValueError('isolated local permission unavailable')
            objs, ids = self._scope()
            # Resolve all five distinct definitions, without calling calculators
            # or touching shared data. No generic name or tier fallback.
            self.defs = {n:self.binding.definition(n) for n in self.names}
            if len({k[0] for k in self.defs.values()}) != len(self.defs):
                raise ValueError('aliased contract reward definitions')
            if self._scope()[1] != ids or not self.permission():
                raise ValueError('local scope changed during contract preflight')
            paths = tuple(self.binding.apis)
            if not paths or any(self.hooks.has_hook(p, self.hooks.Type.PRE, self.hook_id) is not False for p in paths):
                raise ValueError('contract hook identity unavailable')
            self.record = (tuple(self.weak(o) for o in objs), ids, self.thread(), self.clock()+self.duration)
            # Track every attempted registration for cleanup, including an
            # exception after insertion; callbacks remain inert until all pass.
            for path in paths:
                self.installed.append(path)
                result = self.hooks.add_hook(path, self.hooks.Type.PRE, self.hook_id,
                                             lambda obj,args,ret,func,p=path:self.pre(p,obj,args,ret,func))
                # UnrealSDK 3.2.0 appends a new identifier but returns False.
                # All identifiers were absent before registration; require actual insertion.
                if type(result) is not bool or self.hooks.has_hook(path,self.hooks.Type.PRE,self.hook_id) is not True:
                    raise ValueError('contract getter hook registration failed')
            if self._scope()[1] != ids or not self.permission() or not self._registered():
                raise ValueError('contract hook admission changed')
            self.phase = 'active'
            self.report('EXPERIMENT: '+self.label+' calculation hook active for '+str(int(self.duration))+' seconds; native award consumer unverified.')
            return True
        except Exception as exc:
            self.report('HOLD: contract reward '+str(exc)[:120])
            if self.record is not None:
                self.stop_requested = True
                self._cleanup()
            return False

    def stop(self, reason):
        if self.record is not None:
            self.stop_requested = True
            self.phase = 'stopping'

    def _cleanup(self):
        self.stop_requested = True
        self.phase = 'stopping'
        failed = False
        for path in reversed(self.installed):
            try:
                state = self.hooks.has_hook(path,self.hooks.Type.PRE,self.hook_id)
                if state is True:
                    self.hooks.remove_hook(path,self.hooks.Type.PRE,self.hook_id)
                if self.hooks.has_hook(path,self.hooks.Type.PRE,self.hook_id) is not False:
                    failed = True
            except Exception:
                failed = True
        self.installed.clear()
        self.record = None
        self.fault = self.fault or failed
        self.phase = 'fault' if self.fault else 'done'
        self.report(('FAULT: inert contract hook removal/dispatch could not be verified; exit game.' if self.fault else
                     'STOP: contract calculation hook removed; '+str(self.count)+' scaled getter returns, not confirmed rewards.'))

    def tick(self, permit=True):
        if self.record is None or self.busy:
            return
        try:
            if (self.stop_requested or permit is not True or not self.permission()
                    or self.clock() >= self.record[3]):
                self._cleanup()
                return
            self._scope()
            if not self._registered():
                raise ValueError('contract hook registration lost')
        except Exception:
            self._cleanup()

    def owner_allowed(self, owner):
        return owner is not None and identity(owner) == self.record[1][1]

    def gate(self):
        return True

    def adjust(self, original, default, integer, func, name, owner):
        return return_value(original, default, self.selection, integer)

    def pre(self, path, obj, args, ret, func):
        # Non-target getters bypass immediately; no session scan for normal
        # unrelated attribute calls. No mutation of hook args.
        if self.record is None or self.phase != 'active' or self.stop_requested or self.busy or self.fault or not self.callback_ready() or not self.gate():
            return None
        try:
            name = args.AttributeDef
            if type(name) is not str or name not in self.defs:
                return None
            if ret is not self.hooks.Unset:
                return None  # do not overwrite another hook's return
            fn_id, obj_id, integer = self.binding.apis[path]
            if func.func._path_name() != path or identity(func.func) != fn_id or identity(obj) != obj_id:
                return None
            if self.thread() != self.record[2]:
                self.stop('callback thread changed')
                return None
            if self.clock() >= self.record[3] or not self.permission() or not self._registered():
                self.stop('permission/deadline')
                return None
            owner, default = args.ContextSource, args.DefaultValue
            if not self.owner_allowed(owner):
                return None
            typ = int if integer else float
            if type(default) is not typ or not math.isfinite(default):
                return None
        except Exception:
            self.stop('callback validation failed')
            return None
        self.busy = True
        called = False
        original_valid = False
        try:
            self._scope()
            if self.binding.definition(name) != self.defs[name]:
                raise ValueError('contract definition changed')
            if self.stop_requested or not self.permission() or self.clock() >= self.record[3]:
                return None
            # The only direct invocation is the original numeric getter, once,
            # with its original arguments and SDK-supported hook bypass. Nested
            # integer-to-float getters remain unmodified while this is busy.
            with self.hooks.prevent_hooking_direct_calls():
                called = True
                original = func(name, owner, default)
                if type(original) is not typ:
                    raise ValueError('unexpected native getter result')
                original_valid = True
            # Even when permission changes mid-call return the already calculated
            # unmodified value rather than allowing a second native invocation.
            try:
                self._scope()
                permitted = (not self.stop_requested and self.permission()
                             and self.clock() < self.record[3] and self._registered()
                             and self.binding.definition(name) == self.defs[name] and self.gate())
            except Exception:
                permitted = False
            if not permitted:
                self.stop('scope changed after getter')
                return self.hooks.Block, original
            result = self.adjust(original, default, integer, func, name, owner)
            if type(result) is not typ:
                raise ValueError('unexpected adjusted getter result')
            if not math.isfinite(result):
                return self.hooks.Block, original
            # Witness getters may run during adjustment. Check the same live
            # scope again immediately before publishing any changed result.
            if result != original and math.isfinite(result):
                self._scope()
                if (self.stop_requested or self.fault or not self.permission()
                        or self.clock() >= self.record[3] or not self._registered()
                        or self.binding.definition(name) != self.defs[name] or not self.gate()):
                    self.stop('scope changed during adjustment')
                    return self.hooks.Block, original
                self.count += 1
            return self.hooks.Block, result
        except Exception:
            if called:
                self.fault = True
            self.stop('contract calculation rejected')
            # Once a typed native result exists, never permit a second engine
            # evaluation merely because an adjustment or guard failed.
            # If the original call itself failed, no valid result is available.
            return (self.hooks.Block, original) if original_valid else None
        finally:
            self.busy = False


KILL_PATH = '/Script/OakGame.OakExperienceStatics:AwardKillExperienceToParty'
KILL_NAME = 'Att_CombatXP_Multiplier'
KILL_HOOK = 'bl4_custom_kill_xp_event_r63'


def kill_event_identity(functions):
    """Exact event descriptor independent of attribute getter availability."""
    fs = [f for f in functions if f._path_name() == KILL_PATH]
    if len(fs) != 1:
        raise ValueError('exact kill award required')
    f = fs[0]; ps = tuple(f._properties())
    if (f.Outer._path_name() != KILL_PATH.rsplit(':',1)[0] or f.NumParams != 2
            or tuple((str(p.Name),type(p).__name__,p.PropertyClass._path_name()) for p in ps) !=
                (('ContextActor','ZObjectProperty','/Script/Engine.Actor'),('OptionalKiller','ZObjectProperty','/Script/OakGame.OakPlayerController'))
            or any(p.ArrayDim != 1 for p in ps)):
        raise ValueError('kill award signature mismatch')
    obj = f.Outer.ClassDefaultObject
    if identity(obj.AwardKillExperienceToParty.func) != identity(f):
        raise ValueError('kill award binding mismatch')
    return identity(f), identity(obj)

class KillXPBinding(ContractBinding):
    def __init__(self, functions, def_type, def_struct):
        super().__init__(functions, def_type, def_struct)
        self.apis = {p:v for p,v in self.apis.items() if not v[2]}
        if not self.apis:
            raise ValueError('float getter required')
        self.event_ids = kill_event_identity(functions)

    def definition(self, name):
        if name != KILL_NAME: raise ValueError('unsupported kill XP definition')
        d = self.def_type(name,self.def_struct,True)
        if type(d) is not self.def_type or d._name != name or identity(d._type) != identity(self.def_struct):
            raise ValueError('unresolved combat XP definition')
        for k in ('Context','Value'): prop(d._type,k,'ZGbxInlineStructProperty')
        c,v=d.Context,d.Value
        if c._type._path_name() != '/Script/GbxEngine.GbxBlackboardOwnerContextResolver' or v._type._path_name() != '/Script/GbxEngine.GbxBlackboardValueResolver':
            raise ValueError('combat XP resolver mismatch')
        entry=struct(v,'Variable','/Script/GbxEngine.GbxBlackboardEntryRef')
        prop(entry._type,'Name','ZNameProperty')
        if entry.Name != name: raise ValueError('combat XP variable mismatch')
        return identity(d),identity(c._type),identity(v._type),identity(entry._type)


class KillXPTrial(ContractRewardTrial):
    """Only a matching original kill award's synchronous reflected getter.

    Never invokes, blocks, or replays the award; never sets XP or enemy state.
    Native internal calculation may bypass reflection entirely.
    """
    event_path = KILL_PATH
    event_label = 'enemy XP calculation only inside native kill-award event'

    def __init__(self,scale,binding,hooks,context,weak,clock,thread,report,permission):
        super().__init__('Experience',scale,binding,hooks,context,weak,clock,thread,report,permission)
        self.names=(KILL_NAME,); self.hook_id=KILL_HOOK; self.label="kill XP"
        self.event_hooks=[]; self.event=None

    def _registered(self):
        return super()._registered() and all(self.hooks.has_hook(self.event_path,k,self.hook_id) is True for k in self.event_hooks)

    def begin(self):
        if not super().begin(): return False
        try:
            kinds=(self.hooks.Type.POST_UNCONDITIONAL,self.hooks.Type.PRE)
            if any(self.hooks.has_hook(self.event_path,k,self.hook_id) is not False for k in kinds):
                raise ValueError('reward event hook identity unavailable')
            for k,cb in zip(kinds,(self.event_post,self.event_pre),strict=True):
                self.event_hooks.append(k)
                result = self.hooks.add_hook(self.event_path,k,self.hook_id,cb)
                if type(result) is not bool or not self._registered():
                    raise ValueError('reward event registration failed')
            self.report('EXPERIMENT: '+self.event_label+'; actual awards unverified.')
            return True
        except Exception:
            self._cleanup();return False

    def _cleanup(self):
        self.event=None; self.stop_requested=True
        for k in reversed(self.event_hooks):
            try:
                if self.hooks.has_hook(self.event_path,k,self.hook_id) is True:self.hooks.remove_hook(self.event_path,k,self.hook_id)
                if self.hooks.has_hook(self.event_path,k,self.hook_id) is not False:self.fault=True
            except Exception:self.fault=True
        self.event_hooks.clear()
        super()._cleanup()

    def event_pre(self,obj,args,ret,func):
        if self.phase!='active' or self.stop_requested or self.fault or not self.callback_ready(): return None
        if self.event is not None:
            self.event=None; self.stop('nested kill award');return None
        try:
            if self.thread()!=self.record[2] or not self.permission() or not self._registered() or self.clock()>=self.record[3]:
                self.stop('kill scope expired');return None
            if (func.func._path_name()!=KILL_PATH or (identity(func.func),identity(obj))!=self.binding.event_ids
                    or ret is not self.hooks.Unset):return None
            (pc,pawn,world,ps),ids=self._scope()
            a=args.ContextActor;k=args.OptionalKiller
            if k is None or identity(k)!=ids[0] or a is None or identity(a) in ids:return None
            if (pc.Class._path_name()!='/Script/OakGame.OakPlayerController' or a.Class._path_name()!='/Script/OakGame.OakCharacter'
                    or 'Default__' in a._path_name() or a.HasAuthority() is not True or getattr(a,'PlayerState',None) is not None):return None
            from .loot_vacuum import level
            if level(a)!=level(pawn):return None
            health=struct(a,'HealthState','/Script/OakGame.OakCharacterHealthState')
            prop(health._type,'bCurrentlyDead','ZBoolProperty')
            if health.bCurrentlyDead is not True:return None
            if self._scope()[1]!=ids or not self.permission():return None
            self.event=(self.weak(a),identity(a),self.clock())
        except Exception: self.event=None
        return None

    def event_post(self,obj,args,ret,func):
        # Always close the gate. No award call is made by this mod.
        self.event=None
        return None

    def gate(self):
        if self.event is None:return False
        try:
            ref,token,when=self.event; a=ref()
            return self.thread()==self.record[2] and 0<=self.clock()-when<=.25 and a is not None and identity(a)==token
        except Exception:return False

    def owner_allowed(self,owner):
        return owner is not None and identity(owner) in self.record[1][:2]

    def tick(self,permit=True):
        if self.event is not None:
            self.event=None; self.stop('missing synchronous reward event post')
        super().tick(permit)

    def adjust(self,original,default,integer,func,name,owner):
        # A real 1x multiplier can equal the native fallback. A second pure
        # read with a distinct sentinel establishes resolution, not an award.
        if integer or not math.isfinite(original) or not 0<original<=100:return original
        if original==default:
            with self.hooks.prevent_hooking_direct_calls():
                witness=func(name,owner,-123456.)
            if type(witness) is not float or witness!=original:return original
            try:
                self._scope()
                if not self.gate() or not self.permission() or self.stop_requested or not self._registered() or self.binding.definition(name)!=self.defs[name]:return original
            except Exception:return original
        target=original*self.selection
        return float(target) if target<=100 else original


DIFFICULTY_XP_NAME = 'Att_PlayerDifficulty_CombatXP_Multiplier'
DIFFICULTY_XP_HOOK = 'bl4_custom_difficulty_xp_r63'
DIFFICULTY_VALUE = '/Script/OakGame.PlayerDifficultyDataTableValueResolver'
DIFFICULTY_CONTEXT = '/Script/GbxGame.GbxPlayerControllerContextResolver'


class DifficultyXPBinding(KillXPBinding):
    """Separate decoded difficulty-column reader, not the blackboard setter."""
    def definition(self, name):
        if name != DIFFICULTY_XP_NAME:
            raise ValueError('unsupported difficulty reward definition')
        d=self.def_type(name,self.def_struct,True)
        if type(d) is not self.def_type or d._name!=name or identity(d._type)!=identity(self.def_struct):
            raise ValueError('unresolved difficulty XP definition')
        for k in ('Context','Value'):prop(d._type,k,'ZGbxInlineStructProperty')
        c,v=d.Context,d.Value
        if c._type._path_name()!=DIFFICULTY_CONTEXT or v._type._path_name()!=DIFFICULTY_VALUE:
            raise ValueError('difficulty XP resolver mismatch')
        prop(v._type,'bUseWorldDifficulty','ZBoolProperty')
        prop(v._type,'BalanceTableColumn','ZNameProperty')
        e=prop(v._type,'ResolvedType','ZEnumProperty').Enum
        if (v.bUseWorldDifficulty is not False or v.BalanceTableColumn!='CombatExperience'
                or e._path_name()!='/Script/GbxCore.EGbxType' or getattr(v.ResolvedType,'name',None)!='Float'):
            raise ValueError('not the local float combat experience column')
        # The existing effective XP resolver is a separate read-only witness.
        effective=super().definition(KILL_NAME)
        if effective[0]==identity(d):raise ValueError('difficulty and effective XP definitions alias')
        return (identity(d),identity(c._type),identity(v._type),identity(e),effective)


class DifficultyXPTrial(KillXPTrial):
    """Experimental alternate calculation: never modifies difficulty or XP.

    A nonnegative raw bonus is admitted only when a separate effective
    blackboard getter agrees with 1+raw. This is a conservative correlation,
    not proof of native additive semantics or downstream award consumption.
    The existing kill-event trial remains a separate mutually exclusive lane.
    """
    event_label='difficulty XP column calculation inside native kill-award event'

    def __init__(self,*args):
        super().__init__(*args)
        self.names=(DIFFICULTY_XP_NAME,);self.hook_id=DIFFICULTY_XP_HOOK
        self.label='difficulty-table XP'

    def adjust(self,original,default,integer,func,name,owner):
        if integer or type(original) is not float or not math.isfinite(original) or not 0<=original<=9:
            return original
        def still_eligible():
            self._scope()
            return (self.gate() and self.permission() and not self.stop_requested and not self.fault
                    and self.clock()<self.record[3] and self._registered()
                    and self.binding.definition(name)==self.defs[name])
        try:
            if original==default:
                with self.hooks.prevent_hooking_direct_calls():
                    raw=func(name,owner,-123456.)
                if type(raw) is not float or raw!=original or not still_eligible():return original
            with self.hooks.prevent_hooking_direct_calls():
                effective=func(KILL_NAME,owner,-123456.)
            if (type(effective) is not float or not math.isfinite(effective)
                    or not math.isclose(effective,1.+original,rel_tol=1e-6,abs_tol=1e-6)
                    or not still_eligible()):return original
            target=(1.+original)*self.selection-1.
            return float(target) if original<target<=99. else original
        except Exception:
            # Witnesses are pure getter calls; return the original result once.
            return original


PICKUP_PATH = '/Script/GbxGame.InventoryPickup:OnActorOverlap'
PICKUP_NAME = 'calc_cash_pickup'
PICKUP_HOOK = 'bl4_custom_eridium_overlap_calc_r63'


class EridiumOverlapBinding(ContractBinding):
    """Historical ordinary Eridium aspect points to the cash expression.

    Intercept its numeric result only in an exact Eridium overlap; neither
    the shared formula nor either player multiplier is modified.
    """
    def __init__(self, functions, def_type, def_struct):
        super().__init__(functions, def_type, def_struct)
        fs = [f for f in functions if f._path_name() == PICKUP_PATH]
        if len(fs) != 1:
            raise ValueError('exact inventory overlap unavailable')
        f=fs[0]; ps=tuple(f._properties())
        if (f.Outer._path_name()!=PICKUP_PATH.rsplit(':',1)[0] or f.NumParams!=2
                or tuple((str(p.Name),type(p).__name__,p.PropertyClass._path_name()) for p in ps)!=
                tuple((n,'ZObjectProperty','/Script/Engine.Actor') for n in ('OverlappedActor','OtherActor'))
                or any(p.ArrayDim!=1 for p in ps)):
            raise ValueError('inventory overlap signature mismatch')
        self.event_id=identity(f)

    def definition(self,name):
        if name!=PICKUP_NAME:raise ValueError('unsupported pickup calculation')
        d=self.def_type(name,self.def_struct,True)
        if type(d) is not self.def_type or d._name!=name or identity(d._type)!=identity(self.def_struct):
            raise ValueError('unresolved pickup formula')
        for k in ('Context','Value'):prop(d._type,k,'ZGbxInlineStructProperty')
        c,v=d.Context,d.Value
        if c._type._path_name()!='/Script/GbxEngine.ActorContextResolver' or v._type._path_name()!=EXPR:
            raise ValueError('pickup expression resolver mismatch')
        e=struct(v,'Expression',EXPR_STRUCT)
        return identity(d),identity(c._type),identity(v._type),identity(e._type)


class EridiumOverlapTrial(KillXPTrial):
    """Natural single-stack Eridium overlap only; no collection invocation.

    Body/package and beam are positive decoded evidence, not proof of a live
    inventory definition. Native callers and constant overrides may bypass us.
    """
    event_path=PICKUP_PATH
    event_label='Eridium-only overlap calculation (cash expression referenced by decoded Eridium aspect)'

    def __init__(self,scale,binding,hooks,context,weak,clock,thread,report,permission):
        super().__init__(scale,binding,hooks,context,weak,clock,thread,report,permission)
        self.names=(PICKUP_NAME,);self.hook_id=PICKUP_HOOK;self.label='Eridium overlap'

    def pickup_witness(self,a,pawn):
        from .loot_vacuum import PICKUP, ERIDIUM_SINGLE_STACK_BODY, pickup_body_witness, classify, active, level
        if (a.Class._path_name()!=PICKUP or not active(a) or level(a)!=level(pawn)
                or a.HasAuthority() is not True or a.Owner is not None
                or a.RootPrimitiveComponent is None or identity(a.RootPrimitiveComponent.Outer)!=identity(a)
                or a.UsableActorState.bInteractabilityLockedReplicated is not False):
            raise ValueError('pickup not eligible')
        witness=pickup_body_witness(a)
        if len(witness)!=4 or witness[0]!=ERIDIUM_SINGLE_STACK_BODY or classify(a)!='eridium':
            raise ValueError('not exact single-stack Eridium')
        return witness

    def event_pre(self,obj,args,ret,func):
        if self.phase!='active' or self.stop_requested or self.fault or not self.callback_ready():return None
        if self.event is not None:
            self.event=None;self.stop('nested pickup overlap');return None
        try:
            if self.thread()!=self.record[2] or not self.permission() or not self._registered() or self.clock()>=self.record[3]:
                self.stop('pickup scope expired');return None
            if (ret is not self.hooks.Unset or func.func._path_name()!=PICKUP_PATH
                    or identity(func.func)!=self.binding.event_id
                    or identity(obj.OnActorOverlap.func)!=self.binding.event_id):return None
            (pc,pawn,world,ps),ids=self._scope()
            if identity(args.OverlappedActor)!=identity(obj) or identity(args.OtherActor)!=ids[1]:return None
            if identity(obj) in ids:return None
            witness=self.pickup_witness(obj,pawn)
            if self._scope()[1]!=ids or not self.permission():return None
            self.event=(self.weak(obj),identity(obj),self.clock(),witness)
        except Exception:self.event=None
        return None

    def gate(self):
        if self.event is None:return False
        try:
            ref,token,when,witness=self.event;a=ref()
            if (self.thread()!=self.record[2] or not 0<=self.clock()-when<=.25
                    or a is None or identity(a)!=token):return False
            return self.pickup_witness(a,self._scope()[0][1])==witness
        except Exception:return False

    def owner_allowed(self,owner):
        return ContractRewardTrial.owner_allowed(self,owner)

    def adjust(self,original,default,integer,func,name,owner):
        # Preserve ambiguous fallback values instead of a second query; actual
        # native formula may be overridden by a constant on the item base.
        return return_value(original,default,self.selection,integer)


class IndependentCurrencyTrial(EridiumOverlapTrial):
    """Choose independent scales for natural, exact cash/Eridium pickups.

    One shared calculation hook, one event scope, no global multiplier write.
    Retains the original Eridium-only trial as a separate fallback.
    """
    event_label='independent cash and Eridium pickup calculation; native awards unverified'

    def __init__(self, scales, binding, hooks, context, weak, clock, thread, report, permission):
        if (type(scales) is not tuple or len(scales)!=2 or
                any(type(s) not in (int,float) or not math.isfinite(s) or not 1<=s<=10 for s in scales)
                or max(scales)<=1):
            raise ValueError('choose at least one currency above 1x, through 10x')
        super().__init__(max(scales),binding,hooks,context,weak,clock,thread,report,permission)
        self.scales=dict(zip(('cash','eridium'),map(float,scales),strict=True))
        self.hook_id='bl4_custom_independent_currency_r63'
        self.label='independent currency pickup'

    def pickup_witness(self,a,pawn):
        from .loot_vacuum import PICKUP, CASH_SINGLE_STACK_BODY, ERIDIUM_SINGLE_STACK_BODY, pickup_body_witness, classify, active, level
        if (a.Class._path_name()!=PICKUP or not active(a) or level(a)!=level(pawn)
                or a.HasAuthority() is not True or a.Owner is not None
                or a.RootPrimitiveComponent is None or identity(a.RootPrimitiveComponent.Outer)!=identity(a)
                or a.UsableActorState.bInteractabilityLockedReplicated is not False):
            raise ValueError('pickup not eligible')
        witness=pickup_body_witness(a)
        kind={CASH_SINGLE_STACK_BODY:'cash',ERIDIUM_SINGLE_STACK_BODY:'eridium'}.get(witness[0])
        if len(witness)!=4 or kind is None or classify(a)!=kind or self.scales[kind]==1.:
            raise ValueError('not a selected exact currency pickup')
        return witness+(kind,)

    def adjust(self,original,default,integer,func,name,owner):
        # Parent already verified the same original live pickup after the getter.
        # Select by immutable event witness, never by caller-provided currency.
        if self.event is None:return original
        return return_value(original,default,self.scales[self.event[3][-1]],integer)

# Separate ordinary mission table bases, not contract expression formulas.
MISSION_COLUMNS = {
    'VerySmall':'VerySmall_15_E9F137AB490F20A60FAA08B3C5416430',
    'Small':'Small_4_A8AB43CA461A0EBF9DF1A38F89EEC72D',
    'Medium':'Medium_6_574E3CE84132FA2A610EEFB205A1438A',
    'Large':'Large_10_27CF65FE40FA72E26F29DDBB191C370F',
    'VeryLarge':'VeryLarge_16_10A9286342DEBB0B32074F92D7628C6F',
}
MISSION_DEFS = {
    'Att_Reward_'+category+'Mission_'+kind+'_'+tier: (category+'_'+kind, column)
    for category in ('Main','Side','Micro') for kind in ('Experience','Eridium','Cash')
    for tier,column in MISSION_COLUMNS.items()
}

class MissionTableBinding(ContractBinding):
    def __init__(self, functions, def_type, def_struct, handle_type):
        super().__init__(functions, def_type, def_struct)
        self.handle_type=handle_type

    def definition(self, name):
        row,column=MISSION_DEFS[name]
        d=self.def_type(name,self.def_struct,True)
        if type(d) is not self.def_type or d._name!=name or identity(d._type)!=identity(self.def_struct):
            raise ValueError('unresolved mission attribute')
        for k in ('Context','Value'):prop(d._type,k,'ZGbxInlineStructProperty')
        ctx=d.Context
        if ctx is not None and (not hasattr(ctx,'_type') or ctx._type is not None):
            raise ValueError('unexpected mission context resolver')
        v=d.Value
        if v._type._path_name()!='/Script/GbxEngine.GbxConstantAttributeValueResolver':
            raise ValueError('not exact mission table constant')
        init=struct(v,'AttributeInit','/Script/GbxEngine.GbxAttributeInit')
        table=struct(init,'DataTableValue','/Script/GbxEngine.DataTableValueHandle')
        prop(table._type,'DataTable','ZGbxDefPtrProperty')
        for k in ('RowName','ColumnName'):prop(table._type,k,'ZNameProperty')
        dt=table.DataTable
        if (type(dt) is not self.def_type or dt._name!='Table_MissionReward' or dt._type is None
                or dt._type._path_name()!='/Script/GbxEngine.GbxUEDataTableDef'
                or str(table.RowName)!=row or str(table.ColumnName)!=column):
            raise ValueError('mission reward table/row/column mismatch')
        prop(init._type,'attribute','ZGameDataHandleProperty'); a=init.attribute
        if type(a) is not self.handle_type or a._name!='None' or type(a._type_handle) is not int or a._type_handle!=0:
            raise ValueError('unexpected nested attribute')
        for k in ('constant','PostScale'):prop(init._type,k,'ZFloatProperty')
        if any(type(x) is not float or not math.isfinite(x) for x in (init.constant,init.PostScale)):
            raise ValueError('invalid mission initializer')
        return (identity(d),identity(d._type),identity(v._type),identity(init._type),identity(table._type),
                identity(dt),identity(dt._type),row,column,init.constant,init.PostScale)

class MissionTableTrial(ContractRewardTrial):
    """Separate mission base getter experiment, not a confirmed award hook."""
    def __init__(self, kind, scale, binding, hooks, context, weak, clock, thread, report, permission):
        super().__init__(kind,scale,binding,hooks,context,weak,clock,thread,report,permission)
        self.names=tuple(n for n,(r,c) in MISSION_DEFS.items() if r.endswith('_'+kind))
        self.hook_id='bl4_custom_mission_table_r63'
        self.label='mission table '+kind

class CashRewardBinding(MissionTableBinding):
    """Two distinct cash reward sources, never currency delivery or spend."""
    def definition(self,name):
        if name in KINDS['Cash']:
            return ContractBinding.definition(self,name)
        if name in MISSION_DEFS and MISSION_DEFS[name][0].endswith('_Cash'):
            return super().definition(name)
        raise ValueError('not an exact cash reward definition')


class CashRewardTrial(ContractRewardTrial):
    """One isolated session for the exact contract and mission cash calculations."""
    def __init__(self,*args):
        super().__init__('Cash',*args)
        self.names=(*KINDS['Cash'],*(n for n,(r,c) in MISSION_DEFS.items() if r.endswith('_Cash')))
        self.hook_id='bl4_custom_mission_contract_cash'
        self.label='mission and contract cash'


# Separate enemy base calculation: no enemy attribute or health writes.
ENEMY_BASE_XP_NAME = 'Att_Calc_EnemyExperienceFormula'
ENEMY_BASE_XP_HOOK = 'bl4_custom_enemy_base_xp_r63'
ENEMY_XP_LEVEL = 'Att_ActorExperienceLevel'
ENEMY_XP_RANK = 'Att_EnemyTagExperienceMultiplier'

class EnemyBaseXPBinding(KillXPBinding):
    """Validate the decoded five-input balance formula, not a player multiplier."""
    def __init__(self, functions, def_type, def_struct, handle_type):
        super().__init__(functions, def_type, def_struct)
        self.handle_type=handle_type

    def _def(self,name):
        d=self.def_type(name,self.def_struct,True)
        if type(d) is not self.def_type or d._name!=name or identity(d._type)!=identity(self.def_struct):
            raise ValueError('unresolved enemy XP definition')
        for k in ('Context','Value'):prop(d._type,k,'ZGbxInlineStructProperty')
        return d

    @staticmethod
    def _null_context(c):
        return c is None or (hasattr(c,'_type') and c._type is None)

    def _initializer(self, v, field, attr, constant):
        i=struct(v,field,'/Script/GbxEngine.GbxAttributeInit')
        dt=struct(i,'DataTableValue','/Script/GbxEngine.DataTableValueHandle')
        prop(dt._type,'DataTable','ZGbxDefPtrProperty')
        for k in ('RowName','ColumnName'):prop(dt._type,k,'ZNameProperty')
        d=dt.DataTable
        if type(d) is not self.def_type or d._name!='None' or d._type is not None or str(dt.RowName)!='None' or str(dt.ColumnName)!='None':
            raise ValueError('unexpected enemy XP table input')
        prop(i._type,'attribute','ZGameDataHandleProperty');h=i.attribute
        if (type(h) is not self.handle_type or h._name!=attr or type(h._type_handle) is not int
                or (h._type_handle!=0 if attr=='None' else not 0<h._type_handle<=0xffffffff)):
            raise ValueError('enemy XP input identity mismatch')
        for k in ('constant','PostScale'):prop(i._type,k,'ZFloatProperty')
        if (type(i.constant) is not float or not math.isfinite(i.constant) or
                (constant is not None and i.constant!=constant) or
                type(i.PostScale) is not float or i.PostScale!=1.):
            raise ValueError('enemy XP initializer differs from decoded formula')
        return (identity(i._type),identity(dt._type),h._name,h._type_handle,i.constant,i.PostScale)

    def definition(self,name):
        if name!=ENEMY_BASE_XP_NAME:raise ValueError('unsupported enemy base XP calculation')
        d=self._def(name);v=d.Value
        if not self._null_context(d.Context) or v._type._path_name()!='/Script/GbxGame.BalanceFormulaValueResolver':
            raise ValueError('enemy base XP resolver mismatch')
        ins=tuple(self._initializer(v,*x) for x in (
            ('Multiplier','None',8.),('Level',ENEMY_XP_LEVEL,1.),('Power','None',1.),
            ('Offset','None',4.),('Scalar',ENEMY_XP_RANK,None)))
        level_def=self._def(ENEMY_XP_LEVEL);rank_def=self._def(ENEMY_XP_RANK)
        lc,lv=level_def.Context,level_def.Value;rv=rank_def.Value
        if (lc._type._path_name()!='/Script/GbxEngine.ActorContextResolver' or
                lv._type._path_name()!='/Script/GbxGame.BalanceStateValueResolver' or
                not self._null_context(rank_def.Context) or
                rv._type._path_name()!='/Script/GbxGame.GameplayTagBasedAttributeValueResolver'):
            raise ValueError('enemy XP input resolver mismatch')
        e=prop(lv._type,'ValueToResolve','ZEnumProperty').Enum
        if e._path_name()!='/Script/GbxGame.EBalanceValueType' or getattr(lv.ValueToResolve,'name',None)!='ExperienceLevel':
            raise ValueError('not enemy experience level')
        if ins[1][3]!=ins[4][3] or len({identity(d),identity(level_def),identity(rank_def)})!=3:
            raise ValueError('enemy XP input type/identity ambiguity')
        return (identity(d),identity(v._type),ins,identity(level_def),identity(lc._type),identity(lv._type),identity(e),identity(rank_def),identity(rv._type))

class EnemyBaseXPTrial(KillXPTrial):
    """Only the base XP return inside the original local kill award.

    The dead actor is a read-only context, never a modification target. No
    general enemy calculator override outside the synchronous award event.
    """
    event_label='base enemy XP calculation inside original local kill-award event'
    def __init__(self,*args):
        super().__init__(*args)
        self.names=(ENEMY_BASE_XP_NAME,);self.hook_id=ENEMY_BASE_XP_HOOK;self.label='base enemy XP'

    def gate(self):
        if not super().gate():return False
        try:
            a=self.event[0]();(_,pawn,_,_),ids=self._scope()
            if (identity(a) in ids or a.Class._path_name()!='/Script/OakGame.OakCharacter'
                    or 'Default__' in a._path_name() or a.HasAuthority() is not True
                    or getattr(a,'PlayerState',None) is not None):return False
            from .loot_vacuum import level
            if level(a)!=level(pawn):return False
            h=struct(a,'HealthState','/Script/OakGame.OakCharacterHealthState')
            prop(h._type,'bCurrentlyDead','ZBoolProperty')
            return h.bCurrentlyDead is True
        except Exception:return False

    def owner_allowed(self,owner):
        return self.gate() and owner is not None and identity(owner)==self.event[1]

    def adjust(self,original,default,integer,func,name,owner):
        # Base reward, not a multiplier. Preserve fallback values and bound
        # the result using the existing numeric reward calculation policy.
        if integer:return original
        return return_value(original,default,self.selection,False)

# Separate difficulty-table Eridium input, not the shared cash expression.
DIFFICULTY_ERIDIUM_NAME = 'Att_PlayerDifficulty_Eridium_Multiplier'
EFFECTIVE_ERIDIUM_NAME = 'Att_PickupEridium_Multiplier'
DIFFICULTY_ERIDIUM_HOOK = 'bl4_custom_difficulty_eridium_r63'


class DifficultyEridiumBinding(EridiumOverlapBinding):
    def __init__(self, functions, def_type, def_struct):
        super().__init__(functions, def_type, def_struct)
        self.apis = {p:v for p,v in self.apis.items() if not v[2]}
        if not self.apis:
            raise ValueError('exact float getter required')

    def definition(self, name):
        if name != DIFFICULTY_ERIDIUM_NAME:
            raise ValueError('unsupported difficulty Eridium definition')
        d=self.def_type(name,self.def_struct,True)
        effective=self.def_type(EFFECTIVE_ERIDIUM_NAME,self.def_struct,True)
        for obj,expected in ((d,name),(effective,EFFECTIVE_ERIDIUM_NAME)):
            if (type(obj) is not self.def_type or obj._name!=expected
                    or identity(obj._type)!=identity(self.def_struct)):
                raise ValueError('unresolved Eridium definition')
            for k in ('Context','Value'):prop(obj._type,k,'ZGbxInlineStructProperty')
        if identity(d)==identity(effective):raise ValueError('Eridium definitions alias')
        c,v=d.Context,d.Value
        if c._type._path_name()!=DIFFICULTY_CONTEXT or v._type._path_name()!=DIFFICULTY_VALUE:
            raise ValueError('difficulty Eridium resolver mismatch')
        prop(v._type,'bUseWorldDifficulty','ZBoolProperty')
        prop(v._type,'BalanceTableColumn','ZNameProperty')
        e=prop(v._type,'ResolvedType','ZEnumProperty').Enum
        if (v.bUseWorldDifficulty is not False or v.BalanceTableColumn!='Eridium'
                or e._path_name()!='/Script/GbxCore.EGbxType' or getattr(v.ResolvedType,'name',None)!='Float'):
            raise ValueError('not the local float Eridium column')
        ec,ev=effective.Context,effective.Value
        if (ec._type._path_name()!='/Script/GbxEngine.GbxBlackboardOwnerContextResolver'
                or ev._type._path_name()!='/Script/GbxEngine.GbxBlackboardValueResolver'):
            raise ValueError('effective Eridium resolver mismatch')
        entry=struct(ev,'Variable','/Script/GbxEngine.GbxBlackboardEntryRef')
        prop(entry._type,'Name','ZNameProperty')
        if entry.Name!=EFFECTIVE_ERIDIUM_NAME:raise ValueError('effective Eridium variable mismatch')
        return (identity(d),identity(c._type),identity(v._type),identity(e),
                identity(effective),identity(ec._type),identity(ev._type),identity(entry._type))


class DifficultyEridiumTrial(EridiumOverlapTrial):
    """Bounded natural pickup event only. Additive convention is a hypothesis.

    The independent effective Eridium getter must match 1+raw. No cash
    expression or blackboard change; no guarantee of downstream consumption.
    """
    event_label='difficulty Eridium column inside natural Eridium pickup'

    def __init__(self,*args):
        super().__init__(*args)
        self.names=(DIFFICULTY_ERIDIUM_NAME,)
        self.hook_id=DIFFICULTY_ERIDIUM_HOOK
        self.label='difficulty-table Eridium'

    def adjust(self,original,default,integer,func,name,owner):
        if integer or type(original) is not float or not math.isfinite(original) or not 0<=original<=9:
            return original
        def still_eligible():
            self._scope()
            return (self.gate() and self.permission() and not self.stop_requested and not self.fault
                    and self.clock()<self.record[3] and self._registered()
                    and self.binding.definition(name)==self.defs[name])
        try:
            if original==default:
                with self.hooks.prevent_hooking_direct_calls():
                    raw=func(name,owner,-123456.)
                if type(raw) is not float or raw!=original or not still_eligible():return original
            with self.hooks.prevent_hooking_direct_calls():
                effective=func(EFFECTIVE_ERIDIUM_NAME,owner,-123456.)
            if (type(effective) is not float or not math.isfinite(effective)
                    or not math.isclose(effective,1.+original,rel_tol=1e-6,abs_tol=1e-6)
                    or not still_eligible()):return original
            target=(1.+original)*self.selection-1.
            return float(target) if original<target<=99. else original
        except Exception:
            return original

# Dedicated item-pool probability inputs, not rarity weights or gear luck.
DROP_PATH = '/Script/OakGame.OakCharacter:DropLoot'
DROP_HOOK = 'bl4_custom_dedicated_drop_r63'
DROP_NAMES = tuple('Att_Loot_UVH_'+tier+'Scalar'+suffix
                   for suffix in ('','_Raid1','_Raid2','_Tuba')
                   for tier in ('Primary','Secondary','Tertiary','Shiny'))


class DedicatedDropBinding(ContractBinding):
    def __init__(self,functions,def_type,def_struct):
        super().__init__(functions,def_type,def_struct)
        self.apis={p:v for p,v in self.apis.items() if not v[2]}
        fs=[f for f in functions if f._path_name()==DROP_PATH]
        if len(fs)!=1 or not self.apis:raise ValueError('exact DropLoot and float getter required')
        f=fs[0]
        if (f.Outer._path_name()!=DROP_PATH.rsplit(':',1)[0] or f.NumParams!=0
                or tuple(f._properties())):raise ValueError('DropLoot signature mismatch')
        self.event_id=identity(f)
        # Builds differ in available raid/DLC definitions. Admit only exact
        # individually resolved definitions, never substitute a similar name.
        admitted=[]
        for name in DROP_NAMES:
            try:self.definition(name)
            except Exception:continue
            admitted.append(name)
        if not admitted:raise ValueError('no exact dedicated drop definitions available')
        self.names=tuple(admitted)

    def definition(self,name):
        if name not in DROP_NAMES:raise ValueError('unsupported dedicated drop probability')
        d=self.def_type(name,self.def_struct,True)
        if type(d) is not self.def_type or d._name!=name or identity(d._type)!=identity(self.def_struct):
            raise ValueError('unresolved dedicated drop definition')
        for k in ('Context','Value'):prop(d._type,k,'ZGbxInlineStructProperty')
        c,v=d.Context,d.Value
        if not EnemyBaseXPBinding._null_context(c) or v._type._path_name()!=EXPR:
            raise ValueError('dedicated drop resolver mismatch')
        e=struct(v,'Expression',EXPR_STRUCT)
        vs=struct(e,'variables','/Script/GbxEngine.GbxExpressionVariablesContainer')
        # Compiled formula is opaque in the historical reflection dump. Pin
        # the exact definition/resolver/layout; no raw memory or map writes.
        return (identity(d),identity(d._type),identity(v._type),identity(e._type),identity(vs._type))


class DedicatedDropTrial(KillXPTrial):
    """Override only an existing pure probability getter during natural loot.

    Never invoke DropLoot, reroll an item, mutate a pool or write actor state.
    Internal native callers may bypass both reflected hooks.
    """
    event_path=DROP_PATH
    event_label='dedicated loot probability inside natural local DropLoot'

    def __init__(self,scale,*args):
        if type(scale) not in (int,float) or not math.isfinite(scale) or not 1.<scale<=5.:
            raise ValueError('choose Drop Rate above 1x through 5x')
        super().__init__(scale,*args)
        self.names=self.binding.names;self.hook_id=DROP_HOOK;self.label='dedicated drop probability'

    def _actor(self,a):
        (pc,pawn,_,_),ids=self._scope()
        if (a is None or identity(a) in ids or pc.Class._path_name()!='/Script/OakGame.OakPlayerController'
                or a.Class._path_name()!='/Script/OakGame.OakCharacter' or 'Default__' in a._path_name()
                or a.HasAuthority() is not True or getattr(a,'PlayerState',None) is not None):return False
        from .loot_vacuum import level
        if level(a)!=level(pawn):return False
        p=prop(a.Class,'KillerActor','ZObjectProperty')
        if p.PropertyClass._path_name()!='/Script/Engine.Actor':return False
        killer=a.KillerActor
        if killer is None or identity(killer) not in ids[:2]:return False
        h=struct(a,'HealthState','/Script/OakGame.OakCharacterHealthState')
        prop(h._type,'bCurrentlyDead','ZBoolProperty')
        return h.bCurrentlyDead is True

    def event_pre(self,obj,args,ret,func):
        if self.phase!='active' or self.stop_requested or self.fault or not self.callback_ready():return None
        if self.event is not None:
            self.event=None;self.stop('nested DropLoot');return None
        try:
            if self.thread()!=self.record[2] or not self.permission() or not self._registered() or self.clock()>=self.record[3]:
                self.stop('loot scope expired');return None
            if (ret is not self.hooks.Unset or func.func._path_name()!=DROP_PATH
                    or identity(func.func)!=self.binding.event_id or not self._actor(obj)):return None
            if (identity(obj.DropLoot.func)!=self.binding.event_id or not self.permission()):return None
            self.event=(self.weak(obj),identity(obj),self.clock())
        except Exception:self.event=None
        return None

    def gate(self):
        if not super().gate():return False
        try:return self._actor(self.event[0]())
        except Exception:return False

    def owner_allowed(self,owner):
        return (owner is not None and self.gate()
                and identity(owner) in (*self.record[1][:2],self.event[1]))

    def adjust(self,original,default,integer,func,name,owner):
        # Out-of-range values may have different units or semantics. Never
        # convert them, activate a zero-probability pool or scale a fallback.
        if integer or not math.isfinite(original) or not 0.<original<1. or original==default:return original
        return min(1.,original*self.selection)

# Ordinary enemy gear pool probabilities are direct Table_EnemyDrops cells,
# not named attributes. Never touch its XP, currency/ammo or weighted counts.
WORLD_TABLE='Table_EnemyDrops'
WORLD_ROWS=frozenset(('Chump','Normal','Elite','Badass','BadassCorrupt','BadassSuper','Loot','BossMini','Boss','BossRaid','BossVault'))
WORLD_COLUMNS=frozenset(('Guns_Probability_38_5EF9B63146C6680F186B26BEFBA2B37B',
    'Shields_Probability_39_4107553C467AC84EBC22B5B9AAFF63AE',
    'GrenadesOrGadgets_Probability_40_C486186142A48F92B82784916D0F37BE',
    'RepKits_Probability_54_DD40BF4C4351E5D23C00C49A21896474',
    'Enhancements_Probability_56_6BB8F5284AB8949E3AFF8C944834912B',
    'ClassMods_Probability_58_8EABD0B04173DF56608A6C86593A99B7'))
WORLD_TABLE_TYPE='/Script/GbxEngine.GbxUEDataTableDef'
WORLD_HANDLE='/Script/GbxEngine.DataTableValueHandle'
WORLD_PARAM='/Script/GbxEngine.GbxParam'
WORLD_GET='/Script/GbxEngine.GbxDataTableFunctionLibrary:GetDataTableValueFromHandle'
WORLD_READ='/Script/GbxEngine.GbxParamBlueprintLibrary:GetGbxParam_Float'
WORLD_MAKE='/Script/GbxEngine.GbxParamBlueprintLibrary:Conv_FloatToGbxParam'
WORLD_HOOK='bl4_custom_world_gear_probability_r63'


class WorldDropBinding:
    """Exact reflected table getter and native param conversion only.

    FGbxParam is opaque. Never inspect or construct its storage manually.
    The original native result is retained if conversion or scope fails.
    """
    columns=WORLD_COLUMNS

    def signature_specs(self):
        return {
            WORLD_GET:(('ValueHandle','ZStructProperty',WORLD_HANDLE),('ContextSource','ZObjectProperty','/Script/CoreUObject.Object'),('ReturnValue','ZStructProperty',WORLD_PARAM)),
            WORLD_READ:(('GbxParam','ZStructProperty',WORLD_PARAM),('Context','ZObjectProperty','/Script/CoreUObject.Object'),('ReturnValue','ZFloatProperty','')),
            WORLD_MAKE:(('Value','ZFloatProperty',''),('ReturnValue','ZStructProperty',WORLD_PARAM))}

    def __init__(self,functions,def_type,table_struct,wrapped_type):
        self.def_type,self.table_struct,self.wrapped_type=def_type,table_struct,wrapped_type
        if table_struct._path_name()!=WORLD_TABLE_TYPE:raise ValueError('wrong table definition type')
        self.names=(WORLD_TABLE,)
        self.bound={};self.fn_ids={};self.param_type=None;self.handle_type=None
        self.const_out={}
        for path,sig in self.signature_specs().items():
            matches=[f for f in functions if f._path_name()==path]
            if len(matches)!=1:raise ValueError('world loot API unavailable: '+path)
            fn=matches[0];ps=tuple(fn._properties())
            if fn.Outer._path_name()!=path.rsplit(':',1)[0] or fn.NumParams!=len(sig) or len(ps)!=len(sig):raise ValueError('world loot API signature mismatch')
            for p,(name,kind,typ) in zip(ps,sig,strict=True):
                if str(p.Name)!=name or type(p).__name__!=kind or p.ArrayDim!=1:raise ValueError('world loot API parameter mismatch')
                if kind=='ZStructProperty':
                    if p.Struct._path_name()!=typ:raise ValueError('world loot struct mismatch')
                    field='param_type' if typ==WORLD_PARAM else 'handle_type'
                    old=getattr(self,field)
                    if old is not None and identity(old)!=identity(p.Struct):raise ValueError('world loot struct alias mismatch')
                    setattr(self,field,p.Struct)
                elif kind=='ZObjectProperty' and p.PropertyClass._path_name()!=typ:raise ValueError('world loot context mismatch')
            # SDK returns (return, out...) for every non-return OutParm, even
            # const-reference inputs. Only the known const input echo may be
            # ignored by our return override; mutable outputs are not safe.
            flags=tuple(p.PropertyFlags for p in ps)
            if any(type(f) is not int or not f&0x80 for f in flags) or any(f&0x400 for f in flags[:-1]) or not flags[-1]&0x400:
                raise ValueError('world loot parameter flags mismatch')
            outs=tuple(i for i,f in enumerate(flags[:-1]) if f&0x100)
            if outs and (path==WORLD_MAKE or outs!=(0,) or flags[0]&0x08000002!=0x08000002):
                raise ValueError('world loot unexpected mutable output')
            self.const_out[path]=bool(outs)
            obj=fn.Outer.ClassDefaultObject;bound=getattr(obj,path.rsplit(':',1)[1])
            if identity(bound.func)!=identity(fn) or bound.func._path_name()!=path:raise ValueError('world loot binding mismatch')
            self.bound[path]=(obj,bound);self.fn_ids[path]=identity(fn)
        self.apis={WORLD_GET:(self.fn_ids[WORLD_GET],identity(self.bound[WORLD_GET][0]),False)}
        fs=[f for f in functions if f._path_name()==DROP_PATH]
        if len(fs)!=1:raise ValueError('exact DropLoot unavailable')
        f=fs[0]
        if f.Outer._path_name()!=DROP_PATH.rsplit(':',1)[0] or f.NumParams!=0 or tuple(f._properties()):raise ValueError('DropLoot signature mismatch')
        self.event_id=identity(f)
        self.definition(WORLD_TABLE)

    def definition(self,name):
        if name!=WORLD_TABLE:raise ValueError('unsupported world loot table')
        dt=self.def_type(name,self.table_struct,True)
        return self.table_token(dt)

    def table_token(self,dt):
        if type(dt) is not self.def_type or dt._name!=WORLD_TABLE or identity(dt._type)!=identity(self.table_struct):raise ValueError('unresolved world loot table')
        return (identity(dt),identity(dt._type))

    def cell(self,h):
        if type(h) is not self.wrapped_type or identity(h._type)!=identity(self.handle_type):raise ValueError('world loot handle mismatch')
        prop(h._type,'DataTable','ZGbxDefPtrProperty')
        for name in ('RowName','ColumnName'):prop(h._type,name,'ZNameProperty')
        row,col=h.RowName,h.ColumnName
        if type(row) is not str or type(col) is not str or row not in WORLD_ROWS or col not in self.columns:return None
        if type(h.DataTable) is not self.def_type or h.DataTable._name!=WORLD_TABLE:return None
        return (self.table_token(h.DataTable),row,col)

    def param(self,v):
        if type(v) is not self.wrapped_type or identity(v._type)!=identity(self.param_type):raise ValueError('unexpected native world loot param')
        return v

    def primary_return(self,result):
        # Preserve a valid primary value even if the echo is malformed. The
        # hook already called the original getter; never replay it on HOLD.
        return self.param(result[0] if type(result) is tuple and result else result)

    def validate_table_return(self,result,cell):
        if self.const_out[WORLD_GET]:
            if type(result) is not tuple or len(result)!=2 or self.cell(result[1])!=cell:
                raise ValueError('world loot table input echo mismatch')
        elif type(result) is tuple:
            raise ValueError('unexpected world loot table output')

    def read_float(self,value,owner):
        result=self.converter(WORLD_READ)(value,owner)
        if self.const_out[WORLD_READ]:
            if type(result) is not tuple or len(result)!=2:
                raise ValueError('world loot float input echo missing')
            self.param(result[1])  # const opaque FGbxParam echo: type only, not pointer equality
            return result[0]
        if type(result) is tuple:raise ValueError('unexpected world loot float output')
        return result

    def converter(self,path):
        obj,bound=self.bound[path]
        live=getattr(obj,path.rsplit(':',1)[1])
        if identity(live.func)!=self.fn_ids[path] or live.func._path_name()!=path:raise ValueError('world loot converter changed')
        return live


class WorldDropTrial(DedicatedDropTrial):
    """Separate ordinary gear pool chance, no roll, spawn or table edit."""
    event_label='ordinary gear probability inside natural local DropLoot'
    def __init__(self,scale,*args):
        super().__init__(scale,*args)
        self.hook_id=WORLD_HOOK;self.label='ordinary gear drop probability'

    def valid(self,cell,handle,owner):
        return (not self.stop_requested and self.permission() and self.clock()<self.record[3]
                and self._registered() and self.owner_allowed(owner)
                and self.binding.cell(handle)==cell and cell[0]==self.defs[WORLD_TABLE]
                and self.binding.definition(WORLD_TABLE)==cell[0])

    def pre(self,path,obj,args,ret,func):
        if (self.record is None or self.phase!='active' or self.stop_requested or self.busy
                or self.fault or not self.callback_ready() or not self.gate() or ret is not self.hooks.Unset):return None
        try:
            if path!=WORLD_GET or func.func._path_name()!=path or (identity(func.func),identity(obj))!=self.binding.apis[path][:2]:return None
            handle,owner=args.ValueHandle,args.ContextSource
            cell=self.binding.cell(handle)
            if cell is None or not self.valid(cell,handle,owner):return None
        except Exception:
            self.stop('world loot validation failed');return None
        self.busy=True;original=None
        try:
            with self.hooks.prevent_hooking_direct_calls():
                result=func(handle,owner)
                original=self.binding.primary_return(result)
                self.binding.validate_table_return(result,cell)
                if not self.valid(cell,handle,owner):raise ValueError('world loot scope changed after read')
                n=self.binding.read_float(original,owner)
                if type(n) is not float or not math.isfinite(n) or not 0.<n<1.:return self.hooks.Block,original
                if not self.valid(cell,handle,owner):raise ValueError('world loot scope changed after conversion')
                target=min(1.,n*self.selection)
                make=self.binding.converter(WORLD_MAKE)
                adjusted=self.binding.param(make(target))
                if not self.valid(cell,handle,owner):raise ValueError('world loot scope changed after construction')
                witness=self.binding.read_float(adjusted,owner)
                if type(witness) is not float or not math.isclose(witness,target,rel_tol=1e-6,abs_tol=1e-7):raise ValueError('world loot conversion roundtrip mismatch')
                if not self.valid(cell,handle,owner):raise ValueError('world loot scope changed before return')
            self.count+=1
            return self.hooks.Block,adjusted
        except Exception:
            self.stop('world loot calculation rejected')
            # Preserve the original native result if it was returned correctly.
            # No second explicit native call, no shared mutation.
            if original is not None:return self.hooks.Block,original
            self.fault=True;return None
        finally:self.busy=False


# Separate gear quantity: the weighted distribution is never decoded or rerolled.
QUANTITY_RESOLVE='/Script/GbxEngine.GbxParamBlueprintLibrary:Resolve_Int'
QUANTITY_COLUMNS=frozenset((
    'Guns_HowMany_61_9DA525DF4203F34702DC1F8EEE38F2B1',
    'Shields_HowMany_62_7EF7DC344C146AA40A29818F6FD70E77',
    'GrenadesGadgets_HowMany_63_F6AC0DD6421645D925BD5EBE132CF14E',
    'RepKits_HowMany_64_2A2CB25E4563F7F7019C09850702ADB3',
    'Enhancements_HowMany_65_49440B4643EF2A874DDD25AB45206C63',
    'ClassMods_HowMany_66_F704E46A4BFA6A12784FD89A67AC9FDD'))
QUANTITY_CAP=25


class QuantityBinding(WorldDropBinding):
    columns=QUANTITY_COLUMNS

    def signature_specs(self):
        return {
            WORLD_GET:super().signature_specs()[WORLD_GET],
            QUANTITY_RESOLVE:(('Param','ZStructProperty',WORLD_PARAM),
                ('Context','ZObjectProperty','/Script/CoreUObject.Object'),
                ('ReturnValue','ZIntProperty',''))}

    def __init__(self,*args):
        super().__init__(*args)
        self.apis[QUANTITY_RESOLVE]=(self.fn_ids[QUANTITY_RESOLVE],
            identity(self.bound[QUANTITY_RESOLVE][0]),True)

    def resolved_integer(self,result):
        value=result[0] if type(result) is tuple and result else result
        if type(value) is not int:raise ValueError('non-integer quantity result')
        return value

    def validate_resolved_return(self,result):
        if self.const_out[QUANTITY_RESOLVE]:
            if type(result) is not tuple or len(result)!=2:raise ValueError('quantity const input echo missing')
            self.param(result[1])
        elif type(result) is tuple:raise ValueError('unexpected quantity output')


class QuantityTrial(DedicatedDropTrial):
    """Experimental nested provenance, not a verified native pool-loop hook.

    The original integer resolver is called once. Only a single matching
    reflected quantity cell read nested within that call is admitted.
    No standalone RNG draw, pool generation, mutation or extra DropLoot.
    """
    event_label='resolved enemy gear quantity experiment; reflected nesting required'

    def __init__(self,scale,*args):
        super().__init__(scale,*args)
        self.hook_id='bl4_custom_resolved_gear_quantity'
        self.label='resolved enemy gear quantity'
        self.pending=None

    def _cleanup(self):
        self.pending=None
        super()._cleanup()

    def pre(self,path,obj,args,ret,func):
        # A nested callback must not invoke another getter or another draw.
        # Capture only the handle from the actual engine call.
        if self.pending is not None:
            p=self.pending
            try:
                if (path!=WORLD_GET or ret is not self.hooks.Unset
                        or (identity(func.func),identity(obj))!=self.binding.apis[path][:2]
                        or func.func._path_name()!=path or self.thread()!=self.record[2]
                        or identity(args.ContextSource)!=p['owner']):
                    p['invalid']=True;return None
                cell=self.binding.cell(args.ValueHandle)
                if cell is None or cell[0]!=self.defs[WORLD_TABLE] or p['cell'] is not None:
                    p['invalid']=True
                else:p['cell']=cell
            except Exception:p['invalid']=True
            return None
        if (path!=QUANTITY_RESOLVE or self.record is None or self.phase!='active'
                or self.stop_requested or self.busy or self.fault or not self.callback_ready()
                or ret is not self.hooks.Unset):return None
        def eligible(owner):
            return (self.gate() and self.permission() and not self.stop_requested and not self.fault
                and self.clock()<self.record[3] and self._registered()
                and identity(owner)==self.event[1]
                and self.binding.definition(WORLD_TABLE)==self.defs[WORLD_TABLE])
        try:
            if (func.func._path_name()!=path or (identity(func.func),identity(obj))!=self.binding.apis[path][:2]):return None
            owner=args.Context
            if owner is None or not eligible(owner):return None
            param=self.binding.param(args.Param)
        except Exception:self.stop('quantity admission failed');return None
        self.busy=True;original=None
        try:
            self.pending={'owner':identity(owner),'cell':None,'invalid':False}
            with self.hooks.prevent_hooking_direct_calls():
                result=func(param,owner)
                original=self.binding.resolved_integer(result)
            witness=self.pending;self.pending=None
            self.binding.validate_resolved_return(result)
            # No provenance or an ambiguous nested read: preserve native result.
            if witness['invalid'] or witness['cell'] is None or not eligible(owner):
                return self.hooks.Block,original
            if not 0<original<=QUANTITY_CAP:return self.hooks.Block,original
            target=min(QUANTITY_CAP,math.floor(original*self.selection+.5))
            if target>original:self.count+=1
            return self.hooks.Block,target
        except Exception:
            self.stop('quantity resolver fault');self.fault=True
            if original is not None:return self.hooks.Block,original
            # SDK cannot safely fabricate a return when original throws.
            return None
        finally:self.pending=None;self.busy=False


class CombinedDropBinding:
    """One event identity and disjoint APIs for both existing drop calculations."""
    def __init__(self, dedicated, world):
        if dedicated.event_id != world.event_id or set(dedicated.apis) & set(world.apis):
            raise ValueError('combined loot bindings disagree')
        self.dedicated,self.world=dedicated,world
        self.event_id=world.event_id
        self.names=(*dedicated.names,*world.names)
        if len(set(self.names))!=len(self.names):raise ValueError('combined loot definitions overlap')
        self.apis={**dedicated.apis,**world.apis}

    def definition(self,name):
        return (self.world if name==WORLD_TABLE else self.dedicated).definition(name)

    def cell(self,handle):return self.world.cell(handle)
    def param(self,value):return self.world.param(value)
    def converter(self,path):return self.world.converter(path)
    def primary_return(self,result):return self.world.primary_return(result)
    def validate_table_return(self,result,cell):return self.world.validate_table_return(result,cell)
    def read_float(self,value,owner):return self.world.read_float(value,owner)


class CombinedDropTrial(WorldDropTrial):
    """Apply both disjoint probability routes inside one original DropLoot.

    Shared event, deadline, reentrancy guard, registration and cleanup: never
    independently arm overlapping trials, roll twice, or invoke a loot event.
    """
    event_label='combined dedicated and ordinary gear probability inside natural local DropLoot'
    def __init__(self,scale,*args):
        super().__init__(scale,*args)
        self.hook_id='bl4_custom_combined_drop_r63';self.label='combined enemy drop probability'
        self.dedicated_count=self.world_count=0

    def pre(self,path,obj,args,ret,func):
        before=self.count
        if path==WORLD_GET:
            result=super().pre(path,obj,args,ret,func)
            self.world_count+=self.count-before
        elif path in self.binding.dedicated.apis:
            result=ContractRewardTrial.pre(self,path,obj,args,ret,func)
            self.dedicated_count+=self.count-before
        else:return None
        return result


class RewardSessionBundle:
    """Explicit ten-minute lease over distinct existing reward event lanes.

    No new calculation or award API: the existing handlers retain their own
    source witnesses and exact argument/return checks. All lanes are admitted
    before any callback can modify a value, and stop together on uncertainty.
    """
    def __init__(self, lanes, report):
        self.lanes=tuple(lanes);self.report=report;self.phase='idle'
        allowed=(KillXPTrial,IndependentCurrencyTrial,CombinedDropTrial)
        if (not 2<=len(self.lanes)<=3 or any(type(l) not in allowed for l in self.lanes)
                or len({type(l) for l in self.lanes})!=len(self.lanes)
                or len({l.event_path for l in self.lanes})!=len(self.lanes)
                or len({l.hook_id for l in self.lanes})!=len(self.lanes)
                or any(l.hooks is not self.lanes[0].hooks or l.used for l in self.lanes)):
            raise ValueError('incompatible reward session lanes')
        names=[n for l in self.lanes for n in l.names]
        if len(names)!=len(set(names)):raise ValueError('overlapping reward definitions')
        for l in self.lanes:
            original=l.permission
            l.duration=600.
            l.callback_ready=lambda l=l:self.ready(l)
            l.permission=lambda l=l,original=original:original() and (self.phase=='admitting' or (self.ready(l) and all(p._registered() for p in self.lanes)))

    @property
    def record(self):
        return next((l.record for l in self.lanes if l.record is not None),None)

    @property
    def fault(self):return any(l.fault for l in self.lanes)

    def ready(self, lane):
        return (self.phase=='active' and all(l.record is not None and l.phase=='active'
                and not l.stop_requested and not l.fault and (l is lane or not l.busy)
                for l in self.lanes))

    def begin(self):
        if self.phase!='idle':return False
        self.phase='admitting'
        try:
            for l in self.lanes:
                if not l.begin():raise ValueError('reward lane admission failed')
            first=self.lanes[0].record
            if any(l.record[1:3]!=first[1:3] or not l._registered() for l in self.lanes):
                raise ValueError('reward lanes do not share original session/thread')
            deadline=min(l.record[3] for l in self.lanes)
            for l in self.lanes:
                l._scope()
                if not l.permission() or l.clock()>=deadline:raise ValueError('reward session admission changed')
                l.record=(*l.record[:3],deadline)
            self.phase='active'
            self.report('EXPERIMENT: combined reward session active for up to 10 minutes; native payouts unverified.')
            return True
        except Exception:
            self.stop('reward session admission failed');self.tick(False)
            return False

    def stop(self,reason):
        if self.phase in ('done','fault'):return
        self.phase='stopping'
        for l in self.lanes:l.stop(reason)

    def tick(self,permit=True):
        if any(l.busy for l in self.lanes):return
        if self.phase not in ('active','stopping'):return
        if permit is not True or self.fault or any(l.stop_requested or l.record is None for l in self.lanes):
            self.stop('reward session scope lost')
        for l in self.lanes:
            l.tick(permit and self.phase=='active')
            if l.record is None or l.stop_requested or l.fault:self.stop('reward session lane stopped')
        if self.phase=='stopping':
            for l in self.lanes:l.tick(False)
            if self.record is None:
                self.phase='fault' if self.fault else 'done'
                self.report(('FAULT: reward session hook cleanup uncertain; exit game.' if self.fault else
                    'STOP: reward session removed; '+', '.join(l.label+': '+str(l.count) for l in self.lanes)+' scaled returns, not confirmed payouts.'))
