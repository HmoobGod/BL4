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
         for k in ('Experience', 'Eridium')}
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
        self.binding, self.hooks, self.context, self.weak = binding, hooks, context, weak
        self.clock, self.thread, self.report, self.permission = clock, thread, report, permission
        self.record = None
        self.fault = self.busy = self.used = self.stop_requested = False
        self.phase = 'idle'
        self.installed = []
        self.defs = {}
        self.count = 0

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
        return all(self.hooks.has_hook(p, self.hooks.Type.PRE, HOOK_ID) is True for p in self.installed)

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
            self.defs = {n:self.binding.definition(n) for n in KINDS[self.kind]}
            if len({k[0] for k in self.defs.values()}) != len(self.defs):
                raise ValueError('aliased contract reward definitions')
            if self._scope()[1] != ids or not self.permission():
                raise ValueError('local scope changed during contract preflight')
            paths = tuple(self.binding.apis)
            if not paths or any(self.hooks.has_hook(p, self.hooks.Type.PRE, HOOK_ID) is not False for p in paths):
                raise ValueError('contract hook identity unavailable')
            self.record = (tuple(self.weak(o) for o in objs), ids, self.thread(), self.clock()+30.)
            # Track every attempted registration for cleanup, including an
            # exception after insertion; callbacks remain inert until all pass.
            for path in paths:
                self.installed.append(path)
                result = self.hooks.add_hook(path, self.hooks.Type.PRE, HOOK_ID,
                                             lambda obj,args,ret,func,p=path:self.pre(p,obj,args,ret,func))
                if result is not True or self.hooks.has_hook(path,self.hooks.Type.PRE,HOOK_ID) is not True:
                    raise ValueError('contract getter hook registration failed')
            if self._scope()[1] != ids or not self.permission() or not self._registered():
                raise ValueError('contract hook admission changed')
            self.phase = 'active'
            self.report('EXPERIMENT: contract '+self.kind+' calculation hook active for 30 seconds; native award consumer unverified.')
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
                state = self.hooks.has_hook(path,self.hooks.Type.PRE,HOOK_ID)
                if state is True:
                    self.hooks.remove_hook(path,self.hooks.Type.PRE,HOOK_ID)
                if self.hooks.has_hook(path,self.hooks.Type.PRE,HOOK_ID) is not False:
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

    def pre(self, path, obj, args, ret, func):
        # Non-target getters bypass immediately; no session scan for normal
        # unrelated attribute calls. No mutation of hook args.
        if self.record is None or self.phase != 'active' or self.stop_requested or self.busy or self.fault:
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
            if owner is None or identity(owner) != self.record[1][1]:
                return None
            typ = int if integer else float
            if type(default) is not typ or not math.isfinite(default):
                return None
        except Exception:
            self.stop('callback validation failed')
            return None
        self.busy = True
        called = False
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
            # Even when permission changes mid-call return the already calculated
            # unmodified value rather than allowing a second native invocation.
            try:
                self._scope()
                permitted = (not self.stop_requested and self.permission()
                             and self.clock() < self.record[3] and self._registered()
                             and self.binding.definition(name) == self.defs[name])
            except Exception:
                permitted = False
            if not permitted:
                self.stop('scope changed after getter')
                return self.hooks.Block, original
            result = return_value(original, default, self.selection, integer)
            if result != original and math.isfinite(result):
                self.count += 1
            return self.hooks.Block, result
        except Exception:
            if called:
                # A failed getter/result conversion cannot manufacture a reward.
                # Fall through to the normal engine getter, fault the trial and
                # never replay the failed call ourselves. This is a read path.
                self.fault = True
            self.stop('contract calculation rejected')
            return None
        finally:
            self.busy = False
