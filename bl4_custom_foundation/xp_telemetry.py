"""Source-only read observer; a verified FSName decoder is required at the boundary.
Historical FPlayerExperienceState uses ExperienceId, not ExperienceName.
Positive deltas are observations, not proof of earned combat or mission XP.
"""
from collections import deque
import math
import re
from .gameplay_fields import identity
from .weapon_rates import prop

ENTRY='/Script/OakGame.PlayerExperienceState'
PLAYER='/Script/OakGame.OakPlayerState'
MAX_TRACKS=16
UINT64=(1<<64)-1

def token_text(value):
    if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9_./:-]{1,256}',value) or value.casefold() in ('none','null'):
        raise ValueError('invalid decoded token')
    return value

def decode_single_experience_id(value):
    """Decode an SDK-reflected, single-token FSName without raw reads.

    Composite identifiers are deliberately refused: their canonical joining
    convention and storage selection have not been established. Never stringify
    an arbitrary wrapper or guess a name from a numeric token hash.
    """
    typ = value._type
    if typ._path_name() != '/Script/CoreUObject.SName':
        raise ValueError('unexpected FSName type')
    prop(typ, 'TokenCount', 'ZIntProperty')
    if type(value.TokenCount) is not int or value.TokenCount != 1:
        raise ValueError('not a single-token experience identifier')
    inline = prop(typ, 'InlineTokens', 'ZStructProperty')
    external = prop(typ, 'ExternalTokens', 'ZArrayProperty').Inner
    if (inline.Struct._path_name() != '/Script/CoreUObject.SToken'
            or type(external).__name__ != 'ZStructProperty'
            or identity(external.Struct) != identity(inline.Struct)
            or len(value.ExternalTokens) != 0):
        raise ValueError('unexpected FSName token storage')
    token = value.InlineTokens
    if identity(token._type) != identity(inline.Struct):
        raise ValueError('unexpected inline token wrapper')
    prop(token._type, 'Name', 'ZNameProperty')
    return token_text(token.Name)


def snapshot_experience_tracks(ps, decode_id=decode_single_experience_id):
    if ps.Class._path_name()!=PLAYER or 'Default__' in ps._path_name():
        raise ValueError('exact PlayerState required')
    d=prop(ps.Class,'ExperienceState','ZArrayProperty').Inner
    if type(d).__name__!='ZStructProperty' or d.Struct._path_name()!=ENTRY:
        raise ValueError('unexpected ExperienceState schema')
    arr=ps.ExperienceState; count=len(arr)
    if not 0<count<=MAX_TRACKS:raise ValueError('invalid track count')
    rows={}
    for item in arr:
        if len(rows)>=count or identity(item._type)!=identity(d.Struct):raise ValueError('track array changed')
        desc=prop(item._type,'ExperienceId','ZStructProperty')
        if not desc.Struct._path_name().endswith('.SName') or identity(item.ExperienceId._type)!=identity(desc.Struct):raise ValueError('expected typed FSName wrapper')
        name=token_text(decode_id(item.ExperienceId)); key=name.casefold()
        if key in rows:raise ValueError('duplicate XP track')
        for field,kind in (('ExperienceLevel','ZIntProperty'),('ExperiencePoints','ZUInt64Property'),('bIsUnlocked','ZBoolProperty')):prop(item._type,field,kind)
        level,points,unlocked=item.ExperienceLevel,item.ExperiencePoints,item.bIsUnlocked
        if type(level) is not int or not 0<=level<=0x7fffffff or type(points) is not int or not 0<=points<=UINT64 or type(unlocked) is not bool:raise ValueError('invalid XP values')
        rows[key]=(name,level,points,unlocked)
    if len(arr)!=count or len(rows)!=count:raise ValueError('XP array changed')
    return tuple(rows[k] for k in sorted(rows))

class XpTelemetryObserver:
    def __init__(self,weak,decode_id,*,max_events=64):
        if type(max_events) is not int or not 1<=max_events<=64:raise ValueError('invalid event limit')
        self.weak,self.decode_id=weak,decode_id;self._events=deque(maxlen=max_events);self.reset()
    @property
    def active(self):return self._last is not None
    @property
    def events(self):return tuple(self._events)
    def reset(self):
        self._last=None;self._scope=None;self._refs=None;self._time=None;self._events.clear()
    def _snapshot(self,context):
        pc,pawn,world,ok=context()
        if ok is not True:raise ValueError('ineligible scope')
        ps=pc.PlayerState; objs=(pc,pawn,world,ps); ids=tuple(identity(o) for o in objs)
        rows=snapshot_experience_tracks(ps,self.decode_id)
        pc2,pawn2,world2,ok=context()
        if ok is not True or ids!=tuple(identity(o) for o in (pc2,pawn2,world2,pc2.PlayerState)):raise ValueError('scope changed')
        return objs,ids,rows
    def arm(self,context,now):
        self.reset()
        if type(now) not in (int,float) or not math.isfinite(now):raise ValueError('invalid timestamp')
        objs,self._scope,rows=self._snapshot(context);self._refs=tuple(self.weak(o) for o in objs);self._last=rows;self._time=now
        return rows
    def poll(self,context,now):
        if not self.active:return ()
        try:
            if type(now) not in (int,float) or not math.isfinite(now) or now<self._time:raise ValueError('invalid time')
            _,ids,rows=self._snapshot(context)
            if ids!=self._scope or any(r() is None or identity(r())!=i for r,i in zip(self._refs,ids,strict=True)):raise ValueError('scope lost')
            old={n:(l,p,u) for n,l,p,u in self._last}; new={n:(l,p,u) for n,l,p,u in rows}
            if old.keys()!=new.keys() or any(new[n][2]!=old[n][2] or new[n][0]<old[n][0] or new[n][1]<old[n][1] for n in old):raise ValueError('track discontinuity')
            result=tuple((now,n,l-old[n][0],p-old[n][1]) for n,l,p,u in rows if u and p>old[n][1])
            self._last=rows;self._time=now;self._events.extend(result);return result
        except Exception:
            self.reset();return ()


def native_track_binding(context, decode_id, name, *, include_identifier=False):
    """Resolve one live, unlocked XP slot for the candidate native gateway.

    Returns (PlayerState address, track address, current points). This is a
    short-lived binding, not a pinned pointer or an earned-event authorization.
    The caller must independently establish the gateway's owner register and
    source event, and may use the result only synchronously on the game thread.
    No direct native memory access and no writes.
    """
    if decode_id is None:
        decode_id = decode_single_experience_id
    wanted = token_text(name).casefold()

    def sample():
        pc,pawn,world,ok = context()
        if ok is not True:
            raise ValueError('ineligible XP scope')
        ps = pc.PlayerState
        scope = tuple(identity(o) for o in (pc,pawn,world,ps))
        rows = snapshot_experience_tracks(ps,decode_id)
        layout = prop(ps.Class,'ExperienceState','ZArrayProperty')
        inner = layout.Inner
        points = prop(inner.Struct,'ExperiencePoints','ZUInt64Property')
        stride = inner.ElementSize
        if (type(stride) is not int or not 16 <= stride <= 1024 or stride % 8
                or inner.Offset_Internal != 0 or inner.ArrayDim != 1
                or points.Offset_Internal != 8 or points.ElementSize != 8):
            raise ValueError('native XP track layout mismatch')
        arr = ps.ExperienceState
        arr_address = identity(arr)
        if len(arr) != len(rows):
            raise ValueError('XP array size changed')
        addresses = []
        seen = {}
        for i in range(len(rows)):
            item = arr[i]
            addr = identity(item)
            if (addr > UINT64- stride or addr % 8 or identity(item._type) != identity(inner.Struct)
                    or (i and addr != addresses[0]+i*stride)):
                raise ValueError('XP wrapper is not a stable native-stride slot')
            addresses.append(addr)
            key = token_text(decode_id(item.ExperienceId)).casefold()
            if key in seen:
                raise ValueError('duplicate XP slot')
            ident = None
            if include_identifier:
                # Only an exact inline wrapper address is admissible at entry.
                # Native callers with copied identifiers deliberately bypass.
                d = prop(item._type,'ExperienceId','ZStructProperty')
                off, size = d.Offset_Internal, d.ElementSize
                if (type(off) is not int or type(size) is not int or off < 16 or off % 8
                        or size <= 0 or off+size > stride or d.ArrayDim != 1
                        or d.Struct._path_name() != '/Script/CoreUObject.SName'
                        or identity(item.ExperienceId) != addr+off):
                    raise ValueError('XP identifier wrapper is not in original native slot')
                ident = addr+off
            seen[key] = (addr,item.ExperienceLevel,item.ExperiencePoints,item.bIsUnlocked,ident)
        if len(arr) != len(rows) or set(seen) != {r[0].casefold() for r in rows}:
            raise ValueError('XP slots changed')
        for n,level,value,unlocked in rows:
            if seen[n.casefold()][1:4] != (level,value,unlocked):
                raise ValueError('XP slot values changed')
        if wanted not in seen or seen[wanted][3] is not True:
            raise ValueError('requested XP track absent or locked')
        if identity(ps.ExperienceState) != arr_address:
            raise ValueError('XP array wrapper changed')
        return scope,arr_address,stride,tuple(addresses),tuple(sorted(seen.items()))

    first = sample()
    second = sample()
    if first != second:
        raise ValueError('XP scope or backing slots changed')
    scope,_,_,_,rows = second
    addr,_,points,_,ident = dict(rows)[wanted]
    return (scope[3],addr,points,ident) if include_identifier else (scope[3],addr,points)
