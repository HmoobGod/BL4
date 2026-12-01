"""Development-only connection from the existing kill event to native XP gate.
No DLL loading, hook installation, executable bytes, or default F8 activation.
The externally configured native gateway must remain loaded for this object's
lifetime; the actual in-game installer and unwind/award proof are outstanding.
"""
import ctypes as C
from types import SimpleNamespace
from .contract_rewards import KillXPTrial, kill_event_identity
from .xp_telemetry import native_track_binding, token_text, snapshot_experience_tracks
from .gameplay_fields import identity


class NativeXPGate:
    """Bind only existing exports; caller owns the already configured DLL."""
    def __init__(self, library):
        self._library = library
        self._arm = library.bl4_xp_arm
        self._arm.argtypes = [C.c_uint64]*4 + [C.c_uint32]*2
        self._arm.restype = C.c_uint32
        self._disarm = library.bl4_xp_disarm
        self._disarm.argtypes = []
        self._disarm.restype = None
        self._last_epoch = library.bl4_xp_last_epoch
        self._last_epoch.argtypes = []
        self._last_epoch.restype = C.c_uint64
        self._epoch = 0

    def _prepare_arm(self, owner, track, points, lane, factor):
        if (any(type(v) is not int or not 0 <= v < 1<<64 for v in (owner,track,points))
                or type(lane) is not int or lane not in (0,1)
                or type(factor) is not int or not 11 <= factor <= 100
                or self._epoch >= (1<<64)-1):
            self.disarm()
            return False
        last = self._last_epoch()
        if last >= (1<<64)-1:
            self.disarm()
            return False
        self._epoch = max(self._epoch,last)+1
        return True

    def arm(self, owner, track, points, lane, factor):
        return self._prepare_arm(owner,track,points,lane,factor) and self._arm(self._epoch,owner,track,points,lane,factor)==1

    def disarm(self):
        self._disarm()


class NativeXPEntryGate(NativeXPGate):
    """Separate externally configured entry-mode DLL; no installation here."""
    def __init__(self, library):
        super().__init__(library)
        self._arm = library.bl4_xp_arm_entry
        self._arm.argtypes = [C.c_uint64]*4 + [C.c_uint32]*2 + [C.c_uint64]
        self._arm.restype = C.c_uint32

    def arm(self, owner, track, points, lane, factor, identifier):
        if type(identifier) is not int or not 0 < identifier < 1<<64 or identifier%8:
            self.disarm()
            return False
        return (self._prepare_arm(owner,track,points,lane,factor)
                and self._arm(self._epoch,owner,track,points,lane,factor,identifier)==1)


class XPEventOnlyTrial(KillXPTrial):
    """Shared registration of the exact original event, without getter hooks."""
    def _disarm(self):
        pass

    def begin(self):
        if self.used or self.record is not None or self.fault:
            return False
        self.used = True
        try:
            if not self.permission():
                raise ValueError('native XP permission unavailable')
            objs, ids = self._scope()
            kinds = (self.hooks.Type.POST_UNCONDITIONAL, self.hooks.Type.PRE)
            if any(self.hooks.has_hook(self.event_path,k,self.hook_id) is not False for k in kinds):
                raise ValueError('native XP hook identity unavailable')
            self._disarm()
            if self.fault:
                raise ValueError('XP event host disarm failed')
            self.record = (tuple(self.weak(o) for o in objs), ids, self.thread(), self.clock()+self.duration)
            for kind, callback in zip(kinds,(self.event_post,self.event_pre),strict=True):
                self.event_hooks.append(kind)
                result = self.hooks.add_hook(self.event_path,kind,self.hook_id,callback)
                if type(result) is not bool or not self._registered():
                    raise ValueError('native XP event hook registration failed')
            if self._scope()[1] != ids or not self.permission():
                raise ValueError('native XP scope changed')
            self.phase = 'active'
            self.report(self.start_message)
            return True
        except Exception as exc:
            self.report('HOLD: '+self.label+' '+str(exc)[:120])
            if self.record is not None:
                self._cleanup()
            return False

class NativeKillXPTrial(XPEventOnlyTrial):
    """Reuse original local/dead-enemy PRE/POST proof, not failed getters.

    One explicit named track only. No inferred name or lane mapping. A native
    owner mismatch passes the original delta through. Not an installer.
    """
    def __init__(self, scale, functions, hooks, context, weak, clock, thread,
                 report, permission, gate, track_name, track_lane):
        super().__init__(scale, SimpleNamespace(event_ids=kill_event_identity(functions)),
                         hooks, context, weak, clock, thread, report, permission)
        self.hook_id = 'bl4_custom_native_kill_xp_host'
        self.label = 'native kill XP'
        self.start_message = 'EXPERIMENT: native XP event gate registered; live gateway installation not established.'
        self.native_gate = gate
        self.track_name = token_text(track_name)
        if type(track_lane) is not int or track_lane not in (0,1):
            raise ValueError('explicit XP lane required')
        self.track_lane = track_lane
        self.factor = round(self.selection*10)
        if not 11 <= self.factor <= 100 or abs(self.selection*10-self.factor)>1e-6:
            raise ValueError('XP factor must use tenths')
        self._entering = False

    def event_pre(self,obj,args,ret,func):
        if self._entering:
            self.stop('reentrant native XP event')
            return None
        self._entering = True
        try:
            super().event_pre(obj,args,ret,func)
            if not self.gate() or self.stop_requested or self.fault:
                self.native_gate.disarm()
                return None
            entry = isinstance(self.native_gate, NativeXPEntryGate)
            binding = (native_track_binding(self.context,None,self.track_name,include_identifier=True)
                       if entry else native_track_binding(self.context,None,self.track_name))
            owner, slot, points = binding[:3]
            if (not self.gate() or self.stop_requested or not self.permission()
                    or not self.callback_ready() or not self._registered()
                    or self.clock() >= self.record[3] or owner != self._scope()[1][3]):
                self.stop('native XP source or scope lost')
                return None
            if self.stop_requested or self.fault or not self.gate():
                self.stop('native XP event interrupted')
                return None
            if not self.native_gate.arm(owner,slot,points,self.track_lane,self.factor,*binding[3:]):
                self.stop('native XP gate not configured or arm rejected')
        except Exception:
            self.stop('native XP admission failed')
        finally:
            self._entering = False
        return None

    def _disarm(self):
        try:
            self.native_gate.disarm()
        except Exception:
            self.fault = True

    def event_post(self,obj,args,ret,func):
        self._disarm()
        return super().event_post(obj,args,ret,func)

    def stop(self,reason):
        self._disarm()
        super().stop(reason)

    def _cleanup(self):
        self._disarm()
        super()._cleanup()


class KillXPObservation(XPEventOnlyTrial):
    """One original award event, read-only. No DLL or award override.

    Reports decoded names, original before/after values and whether the SDK
    wrappers match the candidate native slot layout. No addresses or saves.
    An observed delta is correlation, not native callsite/argument proof.
    """
    def __init__(self, functions, hooks, context, weak, clock, thread, report, permission):
        super().__init__(2., SimpleNamespace(event_ids=kill_event_identity(functions)),
                         hooks, context, weak, clock, thread, report, permission)
        self.hook_id = 'bl4_custom_kill_xp_observation'
        self.label = 'read-only kill XP observation'
        self.start_message = 'XP OBSERVE: armed for one natural local kill event, 30 seconds; no reward modification.'
        self.before = None
        self.observed = False
        self.pre_seen = self.post_seen = self.admitted = 0

    def _sample(self):
        (pc,pawn,world,ps), ids = self._scope()
        rows = snapshot_experience_tracks(ps)
        if self._scope()[1] != ids or not self.permission():
            raise ValueError('XP observation scope changed')
        return rows

    def _layouts(self, rows):
        ids = self._scope()[1]
        layouts = []
        for name,level,points,unlocked in rows:
            if unlocked:
                try:
                    binding = native_track_binding(self.context,None,name,include_identifier=True)
                    layouts.append((name,binding[0]==ids[3] and binding[2]==points))
                except Exception:
                    layouts.append((name,False))
        if self._sample()!=rows:
            raise ValueError('XP observation layout snapshot changed')
        return layouts

    def begin(self):
        if self.used or self.record is not None or self.fault:
            return False
        try:
            if not self.permission():
                raise ValueError('XP observation permission unavailable')
            rows = self._sample()
            self.report('XP OBSERVE tracks: '+repr(rows))
            self.report('XP OBSERVE initial slot/inline layout matches '+repr(self._layouts(rows)))
        except Exception as exc:
            self.used = True
            self.report('HOLD: XP observation initial snapshot '+str(exc)[:120])
            return False
        return super().begin()

    def event_pre(self,obj,args,ret,func):
        if self.record is not None and self.phase == 'active':
            self.pre_seen = min(self.pre_seen+1,1000000)
        if self.before is not None:
            self.stop('nested XP observation')
            return None
        super().event_pre(obj,args,ret,func)
        if not self.gate() or self.stop_requested or self.fault:
            return None
        try:
            self.before = self._sample()
            layouts = self._layouts(self.before)
            if (not self.gate() or not self._registered() or not self.permission()
                    or self.stop_requested or self._sample()!=self.before):
                raise ValueError('XP observation preflight changed')
            self.admitted = min(self.admitted+1,1000000)
            self.report('XP OBSERVE PRE: '+repr(self.before)+'; slot/inline layout matches '+repr(layouts))
        except Exception as exc:
            self.report('HOLD: XP observation pre '+str(exc)[:120])
            self.stop('XP observation preflight failed')
        return None

    def event_post(self,obj,args,ret,func):
        if self.record is not None and self.phase == 'active':
            self.post_seen = min(self.post_seen+1,1000000)
        before = self.before
        self.before = None
        try:
            if before is None or self.stop_requested or self.fault:
                return None
            if (not self.gate() or not self.permission() or not self._registered()
                    or (identity(func.func),identity(obj))!=self.binding.event_ids
                    or identity(args.ContextActor)!=self.event[1]
                    or identity(args.OptionalKiller)!=self.record[1][0]):
                raise ValueError('XP observation post identity changed')
            after = self._sample()
            if tuple((n,u) for n,_,_,u in before)!=tuple((n,u) for n,_,_,u in after):
                raise ValueError('XP observation track set changed')
            deltas=tuple((n,l-bl,p-bp) for (n,bl,bp,u),(_,l,p,_) in zip(before,after,strict=True) if u)
            self.report('XP OBSERVE POST: '+repr(after)+'; deltas '+repr(deltas)+'; event correlation only, not native argument proof.')
            self.observed = True
        except Exception as exc:
            self.report('HOLD: XP observation post '+str(exc)[:120])
        finally:
            super().event_post(obj,args,ret,func)
            if before is not None:
                self.stop('XP observation finished')
        return None

    def _cleanup(self):
        active = self.record is not None
        self.before = None
        super()._cleanup()
        if active:
            self.report(f'XP OBSERVE dispatch counts: PRE={self.pre_seen}; POST={self.post_seen}; admitted PRE={self.admitted}')
            self.report('XP OBSERVE END: '+('one callback pair captured' if self.observed else 'no eligible complete callback pair captured')+'; no reward modification.')
