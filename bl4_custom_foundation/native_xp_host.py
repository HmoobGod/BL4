"""Development-only connection from the existing kill event to native XP gate.
No DLL loading, hook installation, executable bytes, or default F8 activation.
The externally configured native gateway must remain loaded for this object's
lifetime; the actual in-game installer and unwind/award proof are outstanding.
"""
import ctypes as C
from types import SimpleNamespace
from .contract_rewards import KillXPTrial, kill_event_identity
from .xp_telemetry import native_track_binding, token_text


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
        self._epoch = 0

    def _prepare_arm(self, owner, track, points, lane, factor):
        if (any(type(v) is not int or not 0 <= v < 1<<64 for v in (owner,track,points))
                or type(lane) is not int or lane not in (0,1)
                or type(factor) is not int or not 11 <= factor <= 100
                or self._epoch >= (1<<64)-1):
            self.disarm()
            return False
        self._epoch += 1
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


class NativeKillXPTrial(KillXPTrial):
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
        self.native_gate = gate
        self.track_name = token_text(track_name)
        if type(track_lane) is not int or track_lane not in (0,1):
            raise ValueError('explicit XP lane required')
        self.track_lane = track_lane
        self.factor = round(self.selection*10)
        if not 11 <= self.factor <= 100 or abs(self.selection*10-self.factor)>1e-6:
            raise ValueError('XP factor must use tenths')
        self._entering = False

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
            self.native_gate.disarm()
            self.record = (tuple(self.weak(o) for o in objs), ids, self.thread(), self.clock()+self.duration)
            for kind, callback in zip(kinds,(self.event_post,self.event_pre),strict=True):
                self.event_hooks.append(kind)
                result = self.hooks.add_hook(self.event_path,kind,self.hook_id,callback)
                if type(result) is not bool or not self._registered():
                    raise ValueError('native XP event hook registration failed')
            if self._scope()[1] != ids or not self.permission():
                raise ValueError('native XP scope changed')
            self.phase = 'active'
            self.report('EXPERIMENT: native XP event gate registered; live gateway installation not established.')
            return True
        except Exception:
            if self.record is not None:
                self._cleanup()
            return False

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
