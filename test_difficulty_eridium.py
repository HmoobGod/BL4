import unittest
from enum import IntEnum
from test_contract_rewards import EridiumOverlapTests
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr


class DifficultyEridiumTests(unittest.TestCase):
    def setUp(self):
        self.e=EridiumOverlapTests();self.e.setUp();self.addCleanup(self.e.doCleanups)
        f=self.f=self.e.f;C=self.C=f.C
        class ValueType(IntEnum):Float=3;Int=2
        self.value_type=ValueType
        ctx=t('GbxPlayerControllerContextResolver',C.DIFFICULTY_CONTEXT)
        val=t('PlayerDifficultyDataTableValueResolver',C.DIFFICULTY_VALUE,
              p('bUseWorldDifficulty','ZBoolProperty'),p('BalanceTableColumn','ZNameProperty'),
              p('ResolvedType','ZEnumProperty',Enum=Node(Name='/Script/GbxCore.EGbxType')))
        self.d=Node(Context=Node(_type=ctx),Value=Node(_type=val,bUseWorldDifficulty=False,BalanceTableColumn='Eridium',ResolvedType=ValueType.Float))
        f.attr.definitions[C.DIFFICULTY_ERIDIUM_NAME]=self.d
        ec=t('GbxBlackboardOwnerContextResolver','/Script/GbxEngine.GbxBlackboardOwnerContextResolver')
        ent=t('GbxBlackboardEntryRef','/Script/GbxEngine.GbxBlackboardEntryRef',p('Name','ZNameProperty'))
        ev=t('GbxBlackboardValueResolver','/Script/GbxEngine.GbxBlackboardValueResolver',p('Variable','ZStructProperty',Struct=ent))
        self.effective_def=Node(Context=Node(_type=ec),Value=Node(_type=ev,Variable=Node(_type=ent,Name=C.EFFECTIVE_ERIDIUM_NAME)))
        f.attr.definitions[C.EFFECTIVE_ERIDIUM_NAME]=self.effective_def
        f.binding=C.DifficultyEridiumBinding(f.funcs,FGbxDefPtr,f.attr)
        self.raw=0.;self.effective=1.;self.fallback=False;self.on_read=None
        old=f.obj.GetValueOfAttribute
        def bound(name,owner,default):
            self.assertTrue(f.hooks.bypassing);f.calls.append((False,(name,owner,default)))
            if self.on_read:self.on_read(name)
            if name==C.EFFECTIVE_ERIDIUM_NAME:return self.effective
            return default if self.fallback else self.raw
        bound.func=old.func;f.obj.GetValueOfAttribute=bound
    def lane(self):
        f=self.f;return self.C.DifficultyEridiumTrial(3.,f.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self):
        l=self.lane();self.assertTrue(l.begin(),self.f.messages);return l
    def getter(self,l,**kw):return self.f.pre(l,name=kw.pop('name',self.C.DIFFICULTY_ERIDIUM_NAME),**kw)
    def test_zero_bonus_resolves_and_scales(self):
        l=self.start();self.assertIsNone(self.getter(l));self.e.event(l)
        self.assertEqual(self.getter(l),(self.f.hooks.Block,2.));self.assertEqual(l.count,1)
        self.assertEqual([a[0] for _,a in self.f.calls],[self.C.DIFFICULTY_ERIDIUM_NAME,self.C.DIFFICULTY_ERIDIUM_NAME,self.C.EFFECTIVE_ERIDIUM_NAME])
        l.event_post(None,None,None,None);self.assertIsNone(self.getter(l))
    def test_positive_bonus(self):
        self.raw=.25;self.effective=1.25;l=self.start();self.e.event(l)
        self.assertEqual(self.getter(l),(self.f.hooks.Block,2.75))
    def test_cash_and_other_names_never_intercepted(self):
        l=self.start();self.e.event(l)
        for n in ('calc_cash_pickup','calc_eridium_pickup','Att_PlayerDifficulty_Cash_Multiplier','Att_PickupCash_Multiplier',self.C.EFFECTIVE_ERIDIUM_NAME,self.C.DIFFICULTY_XP_NAME):self.assertIsNone(self.getter(l,name=n))
        self.assertFalse(self.f.calls)
    def test_cash_actor_rejected(self):
        l=self.start();a=self.e.a;a.BodyData.Name=self.e.V.CASH_SINGLE_STACK_BODY;a.BodyData.Outer.Name=a.BodyData.Name.rpartition('.')[0]
        self.e.event(l);self.assertIsNone(self.getter(l));self.assertFalse(self.f.calls)
    def test_effective_disagreement_and_fallback(self):
        l=self.start();self.e.event(l);self.raw=.25;self.effective=1.
        self.assertEqual(self.getter(l),(self.f.hooks.Block,.25));self.fallback=True
        self.assertEqual(self.getter(l),(self.f.hooks.Block,0.));self.assertEqual(l.count,0)
    def test_out_of_range_and_integer_bypass(self):
        l=self.start();self.e.event(l);self.assertNotIn(self.C.LIB+"GetValueOfAttributeAsInteger",l.binding.apis)
        for raw in (-.5,10.,float('inf')):
            self.raw=raw;self.assertEqual(self.getter(l),(self.f.hooks.Block,raw))
        self.assertEqual(l.count,0)
    def test_wrong_table_type_world_or_column(self):
        for k,bad in (('BalanceTableColumn','Cash'),('bUseWorldDifficulty',True),('ResolvedType',self.value_type.Int)):
            old=getattr(self.d.Value,k);setattr(self.d.Value,k,bad);self.assertFalse(self.lane().begin());self.assertFalse(self.f.hooks.entries);setattr(self.d.Value,k,old)
    def test_effective_wrong_variable_refused(self):
        self.effective_def.Value.Variable.Name='Att_PickupCash_Multiplier';self.assertFalse(self.lane().begin());self.assertFalse(self.f.hooks.entries)
    def test_permission_loss_during_witness(self):
        l=self.start();self.e.event(l);self.on_read=lambda n:setattr(self.f,'allowed',False) if n==self.C.EFFECTIVE_ERIDIUM_NAME else None
        self.assertEqual(self.getter(l),(self.f.hooks.Block,0.));self.assertEqual(l.count,0);l.tick();self.assertFalse(self.f.hooks.entries)
    def test_pickup_lock_during_witness(self):
        l=self.start();self.e.event(l);self.on_read=lambda n:setattr(self.e.a.UsableActorState,'bInteractabilityLockedReplicated',True) if n==self.C.EFFECTIVE_ERIDIUM_NAME else None
        self.assertEqual(self.getter(l),(self.f.hooks.Block,0.));self.assertEqual(l.count,0)
    def test_original_effective_definition_replaced(self):
        l=self.start();self.e.event(l);self.f.attr.definitions[self.C.EFFECTIVE_ERIDIUM_NAME]=Node(**vars(self.effective_def));self.assertIsNone(self.getter(l));self.assertFalse(self.f.calls)
    def test_distinct_dispatch(self):
        m=self.f.base.m;seen=[];m.begin_contract_reward=lambda *args:seen.append(args);m.execute_activation(m.DIFFICULTY_ERIDIUM_KEY,3.);self.assertEqual(seen,[('DifficultyEridium',3.)]);self.assertNotIn(m.DIFFICULTY_ERIDIUM_KEY,m.REWARD_KEYS)
    def test_real_factory_and_restore(self):
        import sys,threading,time
        from unittest.mock import patch
        f=self.f;m=f.base.m;h=f.hooks;h.entries[(m._MONITOR_PATH,h.Type.POST_UNCONDITIONAL,m._MONITOR_ID)]='monitor'
        sdk=Node(hooks=h,unreal=Node(FGbxDefPtr=FGbxDefPtr,WeakPointer=lambda o:lambda:o),find_all=lambda cls,exact=False:[f.attr] if cls=='ScriptStruct' else f.funcs)
        for name,fn in zip(self.C.GETTERS,f.funcs):fn.Name=name;fn._path_name=lambda n=name:self.C.LIB+n
        m.bound_session=lambda _:'scope';m.current_session=lambda _:(f.pc,f.pawn,f.world,f.eligible)
        m._monitor_registered=True;m._monitor_thread=threading.get_ident();m._monitor_seen=time.monotonic();m._offline_confirmed=True;m.report_live=f.messages.append
        with patch.dict(sys.modules,{'unrealsdk':sdk}):
            m.execute_activation(m.DIFFICULTY_ERIDIUM_KEY,3.);l=m._health_pulse
            self.assertTrue(m.health_active(),f.messages);self.e.event(l)
            self.assertEqual(self.getter(l),(h.Block,2.));l.event_post(None,None,None,None)
            m.stop_health_pulse('restore');l.tick();self.assertFalse(m.health_active());self.assertEqual(len(h.entries),1)
