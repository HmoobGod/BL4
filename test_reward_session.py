"""Actual reflected adapter bundle with synthetic SDK objects, no game execution."""
import struct as binary
import unittest
from test_combined_drop import CombinedDropTests
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr,WrappedStruct
from test_f8_simple import SimpleF8


class RewardSessionTests(unittest.TestCase):
    def setUp(self):
        self.d=CombinedDropTests();self.d.setUp();self.addCleanup(self.d.doCleanups)
        self.f=f=self.d.f;self.C=C=f.C;self.k=self.d.d.k;self.h=f.hooks
        from bl4_custom_foundation import loot_vacuum as V
        self.V=V
        bodyclass=t('InventoryBodyData',V.DLC_BODY_TYPE)
        body=Node(Name=V.ERIDIUM_SINGLE_STACK_BODY,Class=bodyclass,Outer=Node(Name=V.ERIDIUM_SINGLE_STACK_BODY.rpartition('.')[0],Class=Node(Name='/Script/CoreUObject.Package')))
        a=self.a=Node(Class=t('InventoryPickup',V.PICKUP,p('BodyData','ZObjectProperty',PropertyClass=bodyclass)),BodyData=body,Outer=f.pawn.Outer,HasAuthority=lambda:True,Owner=None,bHidden=False,IsActorBeingDestroyed=lambda:False,UsableActorState=Node(bInteractabilityLockedReplicated=False))
        a.RootPrimitiveComponent=Node(Outer=a)
        a.AttractEffectComponent=Node(OverrideParameters=Node(ParameterData=binary.pack('<4f',.5,0.,1.,1.),SortedParameterOffsets=[Node(Name='User.Color',Offset=0)]))
        outer=Node(Name=C.PICKUP_PATH.rsplit(':',1)[0]);fn=Node(Name='OnActorOverlap',Outer=outer,NumParams=2,_properties=lambda:[p(n,'ZObjectProperty',PropertyClass=Node(Name='/Script/Engine.Actor')) for n in ('OverlappedActor','OtherActor')]);fn._path_name=lambda:C.PICKUP_PATH
        def event(*args):self.fail('native pickup must not be invoked')
        event.func=fn;a.OnActorOverlap=event;f.funcs.append(fn)
        ctx=t('ActorContextResolver','/Script/GbxEngine.ActorContextResolver')
        f.attr.definitions[C.PICKUP_NAME]=Node(Context=Node(_type=ctx),Value=Node(_type=f.resolver,Expression=Node(_type=f.exp)))
        self.xp=self.k.lane();self.drop=self.d.lane()
        self.currency=C.IndependentCurrencyTrial((2.,5.),C.EridiumOverlapBinding(f.funcs,FGbxDefPtr,f.attr),f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
        self.lanes=(self.xp,self.currency,self.drop)
    def bundle(self):return self.C.RewardSessionBundle(self.lanes,self.f.messages.append)
    def start(self):
        b=self.bundle();self.assertTrue(b.begin(),self.f.messages);self.addCleanup(lambda:(b.stop('end'),b.tick(False)));return b
    def currency_event(self):return self.currency.event_pre(self.a,Node(OverlappedActor=self.a,OtherActor=self.f.pawn),self.h.Unset,self.a.OnActorOverlap)
    def currency_get(self,integer=False):return self.f.pre(self.currency,name=self.C.PICKUP_NAME,integer=integer)
    def currency_post(self):self.currency.event_post(self.a,None,None,self.a.OnActorOverlap)
    def cash(self):
        self.a.BodyData.Name=self.V.CASH_SINGLE_STACK_BODY;self.a.BodyData.Outer.Name=self.a.BodyData.Name.rpartition('.')[0]
        self.a.AttractEffectComponent.OverrideParameters.ParameterData=binary.pack('<4f',1.,1.,0.,1.)
    def test_actual_three_lane_session_beyond_old_deadline(self):
        b=self.start();self.f.now=45.;b.tick();self.assertEqual(b.phase,'active');self.assertEqual({l.record[3] for l in self.lanes},{600.})
        self.f.values[False]=1.5;self.k.event(self.xp);self.assertEqual(self.k.getter(self.xp),(self.h.Block,3.));self.k.post(self.xp)
        self.f.values[False]=2.;self.currency_event();self.assertEqual(self.currency_get(),(self.h.Block,10.));self.currency_post()
        self.cash();self.currency_event();self.assertEqual(self.currency_get(),(self.h.Block,4.));self.currency_post()
        self.f.values[False]=.15;self.d.d.event(self.drop);self.assertAlmostEqual(self.d.d.get(self.drop)[1],.45);self.assertAlmostEqual(self.d.w.pre(self.drop)[1].value,.45);self.d.d.post(self.drop)
        self.assertEqual([l.count for l in self.lanes],[1,2,2]);self.assertEqual(len(self.f.calls),4)
        b.stop('restore');self.assertIsNone(self.k.getter(self.xp));b.tick();self.assertEqual(b.phase,'done');self.assertFalse(self.h.entries)
    def test_atomic_partial_admission(self):
        b=self.bundle();self.h.fail_on=self.C.WORLD_GET;self.assertFalse(b.begin());self.assertFalse(self.h.entries);self.assertIsNone(b.record)
    def test_staging_callbacks_inert(self):
        b=self.bundle();old=self.currency.begin
        def begin():
            self.k.event(self.xp);self.assertIsNone(self.k.getter(self.xp));self.assertIsNone(self.xp.event);return old()
        self.currency.begin=begin;self.assertTrue(b.begin());b.stop('done');b.tick();self.assertFalse(self.h.entries)
    def test_expiry_disarms_all(self):
        b=self.start();self.f.now=600.;b.tick();self.assertFalse(self.h.entries);self.assertIsNone(b.record)
    def test_permission_loss_mid_calculation(self):
        b=self.start();self.f.values[False]=1.5;self.k.event(self.xp);self.f.on_call=lambda:setattr(self.f,'allowed',False)
        self.assertEqual(self.k.getter(self.xp),(self.h.Block,1.5));self.assertIsNone(self.currency.event);b.tick();self.assertFalse(self.h.entries)
    def test_peer_hook_loss_blocks_changed_value(self):
        b=self.start();self.f.values[False]=1.5;self.k.event(self.xp)
        self.f.on_call=lambda:self.h.entries.pop((self.currency.event_path,self.h.Type.PRE,self.currency.hook_id))
        self.assertEqual(self.k.getter(self.xp),(self.h.Block,1.5));b.tick();self.assertFalse(self.h.entries)
    def test_peer_getter_reentrancy(self):
        b=self.start();self.f.values[False]=1.5;self.k.event(self.xp);self.currency_event()
        self.f.on_call=lambda:self.assertIsNone(self.currency_get())
        self.assertEqual(self.k.getter(self.xp),(self.h.Block,3.));self.assertEqual(len(self.f.calls),1);self.k.post(self.xp);self.currency_post();b.tick();self.assertEqual(b.phase,'active')
    def test_missing_post_stops_all(self):
        b=self.start();self.k.event(self.xp);b.tick();self.assertFalse(self.h.entries);self.assertEqual(b.phase,'done')
    def test_invalid_lane_set(self):
        for lanes in ((self.xp,), (self.xp,self.xp), (self.xp,self.d.d.lane())):
            with self.assertRaises(ValueError):self.C.RewardSessionBundle(lanes,self.f.messages.append)
    def test_scope_mismatch_cleanup(self):
        b=self.bundle();orig=self.currency.context;other=Node();self.currency.context=lambda:(*orig()[:2],other,True)
        self.assertFalse(b.begin());self.assertFalse(self.h.entries)
    def test_cleanup_failure_is_inert(self):
        b=self.start();self.h.fail_remove=True;b.stop('restore');b.tick();self.assertTrue(b.fault);self.assertEqual(b.phase,'fault');self.k.event(self.xp);self.assertIsNone(self.k.getter(self.xp))
    def test_factory_all_three(self):
        import sys,threading,time
        from unittest.mock import patch
        f=self.f;m=f.base.m;h=self.h
        h.entries[(m._MONITOR_PATH,h.Type.POST_UNCONDITIONAL,m._MONITOR_ID)]='monitor'
        sdk=Node(hooks=h,unreal=Node(FGbxDefPtr=FGbxDefPtr,WrappedStruct=WrappedStruct,WeakPointer=lambda o:lambda:o),find_all=lambda cls,exact=False:[f.attr,self.d.w.table] if cls=='ScriptStruct' else f.funcs)
        for fn in f.funcs:
            path=fn._path_name();fn.Name=path.rsplit(':',1)[1];fn._path_name=lambda path=path:path
        m.bound_session=lambda _:'scope';m.current_session=lambda _:(f.pc,f.pawn,f.world,f.eligible)
        m._monitor_registered=True;m._monitor_thread=threading.get_ident();m._monitor_seen=time.monotonic();m._offline_confirmed=True;m.report_live=f.messages.append
        with patch.dict(sys.modules,{'unrealsdk':sdk}):
            m.execute_activation(m.REWARD_SESSION_KEY,(2.,2.,5.,3.));b=m._health_pulse;self.assertTrue(m.health_active(),f.messages);self.assertEqual(len(b.lanes),3);m.stop_health_pulse('restore');b.tick();self.assertFalse(m.health_active());self.assertEqual(len(h.entries),1)


class RewardSessionUI(SimpleF8):
    def test_reuses_four_existing_sliders(self):
        m=self.m;m._compact_view=True;m._category=1
        for k,v in [('progress_enemy_xp',2.),('progress_money',3.),('progress_eridium',4.),('drops',5.)]:m._PREVIEW_BY_KEY[k].value=v
        seen=[];m.activate_feature=lambda *a:seen.append(a)
        labels=self.render(clicks=['Arm combined reward session (10 min)']);self.assertIn('Arm combined reward session (10 min)',labels);self.assertEqual(seen,[(m.REWARD_SESSION_KEY,(2.,3.,4.,5.))])
    def test_only_one_lane_no_new_action(self):
        m=self.m;m._compact_view=True;m._category=1;m._PREVIEW_BY_KEY['progress_money'].value=3.
        self.assertNotIn('Arm combined reward session (10 min)',self.render())
