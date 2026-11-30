"""Mock native calculation hooks; no game execution or actual earned award claim."""
import contextlib
import math
import unittest
from test_foundation import Test
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr


class MockHooks:
    class Type: PRE = 'pre'
    class Block: pass
    class Unset: pass
    def __init__(self):
        self.entries={};self.events=[];self.fail_on=None;self.fail_remove=False;self.bypassing=False
    def has_hook(self,path,kind,id):return (path,kind,id) in self.entries
    def add_hook(self,path,kind,id,callback):
        k=(path,kind,id);self.events.append(('add',path));self.entries[k]=callback
        if path==self.fail_on:raise RuntimeError('insert then throw')
        return True
    def remove_hook(self,path,kind,id):
        self.events.append(('remove',path))
        if self.fail_remove:return False
        self.entries.pop((path,kind,id),None);return True
    @contextlib.contextmanager
    def prevent_hooking_direct_calls(self):
        self.bypassing=True
        try:yield
        finally:self.bypassing=False


class ContractRewardTests(unittest.TestCase):
    def setUp(self):
        self.base=Test();self.base.setUp();self.addCleanup(self.base.tearDown)
        from bl4_custom_foundation import contract_rewards as C
        self.C=C;self.hooks=MockHooks();self.allowed=self.eligible=True;self.now=0.;self.tid=1
        self.messages=[];self.calls=[];self.pawn=Node(Class=t('OakCharacter','/Script/OakGame.OakCharacter'))
        self.pc=Node(Pawn=self.pawn,PlayerState=Node());self.world=Node();self.obj=Node();self.funcs=[]
        self.attr=t('GbxAttributeDef',C.DEF,p('Context','ZGbxInlineStructProperty'),p('Value','ZGbxInlineStructProperty'));self.attr.definitions={}
        self.exp=t('GbxAttributeExpression',C.EXPR_STRUCT)
        self.resolver=t('GbxExpressionValueResolver',C.EXPR,p('Expression','ZStructProperty',Struct=self.exp))
        for names in C.KINDS.values():
            for name in names:self.attr.definitions[name]=Node(Context=None,Value=Node(_type=self.resolver,Expression=Node(_type=self.exp)))
        self.outer=Node(Name=C.LIB[:-1],ClassDefaultObject=self.obj)
        self.on_call=None;self.values={False:125.,True:125}
        for name,typ in C.GETTERS.items():
            integer=name.endswith('AsInteger')
            fn=Node(Name=C.LIB+name,Outer=self.outer,NumParams=4,_properties=lambda typ=typ:[p('AttributeDef','ZNameProperty'),p('ContextSource','ZObjectProperty',PropertyClass=Node(Name='/Script/CoreUObject.Object')),p('DefaultValue',typ),p('ReturnValue',typ)])
            def bound(*args,integer=integer):
                self.assertTrue(self.hooks.bypassing)
                self.calls.append((integer,args))
                if self.on_call:self.on_call()
                return self.values[integer]
            bound.func=fn;setattr(self.obj,name,bound);self.funcs.append(fn)
        self.binding=C.ContractBinding(self.funcs,FGbxDefPtr,self.attr)
    def lane(self,kind='Experience',scale=2.5):
        return self.C.ContractRewardTrial(kind,scale,self.binding,self.hooks,lambda:(self.pc,self.pawn,self.world,self.eligible),lambda o:lambda:o,lambda:self.now,lambda:self.tid,self.messages.append,lambda:self.allowed)
    def start(self,kind='Experience',scale=2.5):
        l=self.lane(kind,scale);self.assertTrue(l.begin(),self.messages);self.addCleanup(l.stop,'test end');return l
    def pre(self,l,kind='Experience',tier='Medium',integer=False,**kw):
        C=self.C;name='Att_Reward_Contract_'+kind+'_'+tier;func=getattr(self.obj,'GetValueOfAttributeAsInteger' if integer else 'GetValueOfAttribute');args=Node(AttributeDef=kw.get('name',name),ContextSource=kw.get('owner',self.pawn),DefaultValue=kw.get('default',0 if integer else 0.))
        return l.pre(func.func._path_name(),kw.get('obj',self.obj),args,kw.get('ret',self.hooks.Unset),kw.get('func',func))
    def test_xp_all_five_tiers(self):
        l=self.start()
        for tier in self.C.TIERS:self.assertEqual(self.pre(l,tier=tier),(self.hooks.Block,312.5))
        self.assertEqual(len(self.calls),5);self.assertEqual(l.count,5)
    def test_independent_eridium_and_integer_rounding(self):
        l=self.start('Eridium');self.assertIsNone(self.pre(l));self.assertEqual(self.pre(l,kind='Eridium',integer=True),(self.hooks.Block,313));self.assertEqual(len(self.calls),1)
    def test_other_reward_names_not_intercepted(self):
        l=self.start()
        for n in ('Att_CombatXP_Multiplier','calc_cash_pickup','calc_eridium_pickup','Att_Reward_MainMission_Experience_Large','Att_Reward_Contract_Cash_Medium','Att_Reward_Contract_Experience_Unknown'):
            self.assertIsNone(self.pre(l,name=n))
        self.assertFalse(self.calls)
    def test_no_owner_fallback(self):
        l=self.start()
        for owner in (self.pc,self.pc.PlayerState,Node(),None):self.assertIsNone(self.pre(l,owner=owner))
        self.assertFalse(self.calls)
    def test_wrong_bound_function_or_cdo(self):
        l=self.start();self.assertIsNone(self.pre(l,obj=Node()));self.assertIsNone(self.pre(l,func=self.obj.GetValueOfAttributeAsInteger));self.assertFalse(self.calls)
    def test_previous_override_not_replaced(self):
        l=self.start();self.assertIsNone(self.pre(l,ret=75.));self.assertFalse(self.calls)
    def test_default_and_negative_preserved(self):
        l=self.start();self.assertEqual(self.pre(l,default=125.),(self.hooks.Block,125.));self.values[False]=-1.;self.assertEqual(self.pre(l),(self.hooks.Block,-1.));self.assertEqual(l.count,0)
    def test_overflow_preserves_native(self):
        l=self.start();self.values[True]=90_000_000;self.assertEqual(self.pre(l,integer=True),(self.hooks.Block,90_000_000));self.assertEqual(l.count,0)
    def test_nonfinite_preserved(self):
        l=self.start();self.values[False]=float('nan');r=self.pre(l);self.assertIs(r[0],self.hooks.Block);self.assertTrue(math.isnan(r[1]));self.assertEqual(l.count,0)
    def test_wrong_default_type_bypasses(self):
        l=self.start();self.assertIsNone(self.pre(l,default=0));self.assertFalse(self.calls)
    def test_no_double_scale_nested_getter(self):
        l=self.start();seen=[];self.on_call=lambda:seen.append(self.pre(l));self.assertEqual(self.pre(l,integer=True),(self.hooks.Block,313));self.assertEqual(seen,[None]);self.assertEqual(len(self.calls),1)
    def test_permission_loss_before_call(self):
        l=self.start();self.allowed=False;self.assertIsNone(self.pre(l));self.assertFalse(self.calls);l.tick();self.assertFalse(self.hooks.entries)
    def test_permission_loss_during_call_returns_native_once(self):
        l=self.start();self.on_call=lambda:setattr(self,'allowed',False);self.assertEqual(self.pre(l),(self.hooks.Block,125.));self.assertEqual(len(self.calls),1);l.tick();self.assertFalse(self.hooks.entries)
    def test_join_after_call(self):
        l=self.start();self.on_call=lambda:setattr(self,'eligible',False);self.assertEqual(self.pre(l),(self.hooks.Block,125.));l.tick();self.assertEqual(l.phase,'done')
    def test_playerstate_replacement(self):
        l=self.start();self.pc.PlayerState=Node();self.assertIsNone(self.pre(l));self.assertFalse(self.calls);l.tick();self.assertFalse(self.hooks.entries)
    def test_definition_replaced(self):
        l=self.start();n=self.C.KINDS['Experience'][2];self.attr.definitions[n]=Node(**vars(self.attr.definitions[n]));self.assertIsNone(self.pre(l));self.assertFalse(self.calls);l.tick();self.assertFalse(self.hooks.entries)
    def test_definition_wrong_type_or_missing(self):
        n=self.C.KINDS['Experience'][0];self.attr.definitions[n].Value._type=t('Wrong','/Script/Wrong');l=self.lane();self.assertFalse(l.begin());self.assertFalse(self.hooks.entries)
    def test_aliased_definitions_rejected(self):
        a,b,*_=self.C.KINDS['Experience'];self.attr.definitions[b]=self.attr.definitions[a];self.assertFalse(self.lane().begin());self.assertFalse(self.hooks.entries)
    def test_wrong_thread_stops_before_dispatch(self):
        l=self.start();self.tid=2;self.assertIsNone(self.pre(l));self.assertFalse(self.calls);self.tid=1;l.tick();self.assertFalse(self.hooks.entries)
    def test_deadline_disarms_before_monitor(self):
        l=self.start();self.now=30.;self.assertIsNone(self.pre(l));self.assertFalse(self.calls);l.tick();self.assertFalse(self.hooks.entries)
    def test_partial_registration_cleanup(self):
        self.hooks.fail_on=self.C.LIB+'GetValueOfAttributeAsInteger';l=self.lane();self.assertFalse(l.begin());self.assertFalse(self.hooks.entries);self.assertIsNone(l.record)
    def test_stop_immediately_inerts_then_removes(self):
        l=self.start();l.stop('off');self.assertIsNone(self.pre(l));l.tick();self.assertFalse(self.hooks.entries);self.assertFalse(l.begin())
    def test_failed_removal_leaves_inert_fault(self):
        l=self.start();self.hooks.fail_remove=True;l.stop('off');l.tick();self.assertTrue(l.fault);self.assertTrue(self.hooks.entries);self.assertIsNone(self.pre(l));self.assertFalse(self.calls)
    def test_no_duplicate_hook_registration(self):
        path=self.C.LIB+'GetValueOfAttribute';self.hooks.entries[(path,'pre',self.C.HOOK_ID)]='foreign';self.assertFalse(self.lane().begin());self.assertEqual(self.hooks.entries[(path,'pre',self.C.HOOK_ID)],'foreign')
    def test_wrong_getter_descriptor_not_hooked(self):
        self.funcs[0].NumParams=3;self.binding=self.C.ContractBinding(self.funcs,FGbxDefPtr,self.attr);l=self.start();self.assertEqual(len(self.hooks.entries),1);self.assertIn((self.C.LIB+'GetValueOfAttributeAsInteger','pre',self.C.HOOK_ID),self.hooks.entries)
    def test_f8_dispatch_and_existing_selection(self):
        m=self.base.m;seen=[];m.begin_contract_reward=lambda *args:seen.append(args);m.execute_activation('contract_reward_xp',3.);m.execute_activation('contract_reward_eridium',4.);self.assertEqual(seen,[('Experience',3.),('Eridium',4.)]);self.assertNotIn('contract_reward_xp',m.REWARD_KEYS);self.assertIn(m._PREVIEW_BY_KEY['progress_mission_xp'],m._COMPACT_OPTIONS[1]);self.assertIn(m._PREVIEW_BY_KEY['progress_eridium'],m._COMPACT_OPTIONS[1])
    def test_actual_factory_registers_and_drains(self):
        import sys, threading, time
        from unittest.mock import patch
        m=self.base.m;h=self.hooks;h.Type.POST_UNCONDITIONAL='post';h.entries[(m._MONITOR_PATH,h.Type.POST_UNCONDITIONAL,m._MONITOR_ID)]='monitor'
        sdk=Node(hooks=h,unreal=Node(FGbxDefPtr=FGbxDefPtr,WeakPointer=lambda o:lambda:o),find_all=lambda cls,exact=False:[self.attr] if cls=='ScriptStruct' else self.funcs)
        for name,f in zip(self.C.GETTERS,self.funcs):f.Name=name;f._path_name=lambda n=name:self.C.LIB+n
        m.bound_session=lambda _:'scope';m.current_session=lambda _:(self.pc,self.pawn,self.world,self.eligible)
        m._monitor_registered=True;m._monitor_thread=threading.get_ident();m._monitor_seen=time.monotonic();m._offline_confirmed=True
        m.report_live=self.messages.append
        with patch.dict(sys.modules,{'unrealsdk':sdk}):
            m.execute_activation('contract_reward_eridium',3.)
            l=m._health_pulse;self.assertTrue(m.health_active(),self.messages);self.assertEqual(self.pre(l,kind='Eridium'),(h.Block,375.))
            m.stop_health_pulse('restore');l.tick();self.assertFalse(m.health_active());self.assertEqual(len(h.entries),1)
    def test_invalid_selection(self):
        for v in (1.,0.,11.,True,float('nan')):
            with self.assertRaises(ValueError):self.lane(scale=v)
    def test_adjust_exception_preserves_completed_native_return(self):
        l=self.start();l.adjust=lambda *a:(_ for _ in ()).throw(RuntimeError('adjust failed'))
        self.assertEqual(self.pre(l),(self.hooks.Block,125.));self.assertEqual(len(self.calls),1)
        self.assertTrue(l.fault);l.tick();self.assertFalse(self.hooks.entries)
    def test_permission_lost_inside_adjust_preserves_native(self):
        l=self.start()
        def adjust(*args):self.allowed=False;return 250.
        l.adjust=adjust
        self.assertEqual(self.pre(l),(self.hooks.Block,125.));self.assertEqual(len(self.calls),1)
        self.assertEqual(l.count,0);l.tick();self.assertFalse(self.hooks.entries)
    def test_adjust_wrong_type_preserves_completed_native_return(self):
        l=self.start();l.adjust=lambda *a:250
        self.assertEqual(self.pre(l),(self.hooks.Block,125.));self.assertEqual(len(self.calls),1)
        self.assertTrue(l.fault);l.tick();self.assertFalse(self.hooks.entries)
    def test_deadline_lost_inside_adjust_preserves_native(self):
        l=self.start()
        def adjust(*args):self.now=30.;return 250.
        l.adjust=adjust
        self.assertEqual(self.pre(l),(self.hooks.Block,125.));self.assertEqual(l.count,0)
        l.tick();self.assertFalse(self.hooks.entries)
    def test_nonfinite_adjustment_preserves_completed_native_return(self):
        l=self.start();l.adjust=lambda *a:float('inf')
        self.assertEqual(self.pre(l),(self.hooks.Block,125.));self.assertEqual(len(self.calls),1)
        self.assertEqual(l.count,0)
    def test_hook_bypass_exit_failure_preserves_completed_native_return(self):
        l=self.start()
        @contextlib.contextmanager
        def bypass():
            self.hooks.bypassing=True
            try:yield
            finally:
                self.hooks.bypassing=False
                raise RuntimeError('hook bypass cleanup failed')
        self.hooks.prevent_hooking_direct_calls=bypass
        self.assertEqual(self.pre(l),(self.hooks.Block,125.));self.assertEqual(len(self.calls),1)
        self.assertTrue(l.fault);l.tick();self.assertFalse(self.hooks.entries)
    def test_getter_exception_fault_no_custom_reward(self):
        l=self.start();self.on_call=lambda:(_ for _ in ()).throw(RuntimeError('read failed'));self.assertIsNone(self.pre(l));self.assertTrue(l.fault);self.assertEqual(len(self.calls),1);l.tick();self.assertFalse(self.hooks.entries)

from test_f8_simple import SimpleF8
class ContractRewardUI(SimpleF8):
    def test_reuse_existing_sliders_and_manual_action(self):
        m=self.m;m._category=1;m._compact_view=True;m._PREVIEW_BY_KEY['progress_mission_xp'].value=2.;m._PREVIEW_BY_KEY['progress_eridium'].value=3.
        seen=[];m.activate_feature=lambda *args:seen.append(args)
        labels=self.render(clicks=['Test contract XP calculation (30 sec)']);self.assertIn('Test contract XP calculation (30 sec)',labels);self.assertIn('Test contract Eridium calculation (30 sec)',labels);self.assertEqual(seen,[('contract_reward_xp',2.)]);self.assertFalse(any('Test earned Enemy kill XP' in x for x in labels))

class KillXPTests(unittest.TestCase):
    def setUp(self):
        self.f=ContractRewardTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f;C=f.C;self.C=C;f.hooks.Type.POST_UNCONDITIONAL='post'
        f.pc.Class=t('OakPlayerController','/Script/OakGame.OakPlayerController')
        f.pawn.Outer=Node(Class=t('Level','/Script/Engine.Level'))
        h=t('OakCharacterHealthState','/Script/OakGame.OakCharacterHealthState',p('bCurrentlyDead','ZBoolProperty'))
        self.enemy=Node(Class=t('OakCharacter','/Script/OakGame.OakCharacter',p('HealthState','ZStructProperty',Struct=h)),Outer=f.pawn.Outer,HasAuthority=lambda:True,HealthState=Node(_type=h,bCurrentlyDead=True))
        self.event_obj=Node();outer=Node(Name=C.KILL_PATH.rsplit(':',1)[0],ClassDefaultObject=self.event_obj)
        fn=Node(Name=C.KILL_PATH,Outer=outer,NumParams=2,_properties=lambda:[p('ContextActor','ZObjectProperty',PropertyClass=Node(Name='/Script/Engine.Actor')),p('OptionalKiller','ZObjectProperty',PropertyClass=Node(Name='/Script/OakGame.OakPlayerController'))])
        def event(*args):self.fail('award must never be invoked')
        event.func=fn;self.event_obj.AwardKillExperienceToParty=event;self.event_func=event;f.funcs.append(fn)
        entry=t('GbxBlackboardEntryRef','/Script/GbxEngine.GbxBlackboardEntryRef',p('Name','ZNameProperty'))
        val=t('GbxBlackboardValueResolver','/Script/GbxEngine.GbxBlackboardValueResolver',p('Variable','ZStructProperty',Struct=entry))
        ctx=t('GbxBlackboardOwnerContextResolver','/Script/GbxEngine.GbxBlackboardOwnerContextResolver')
        f.attr.definitions[C.KILL_NAME]=Node(Context=Node(_type=ctx),Value=Node(_type=val,Variable=Node(_type=entry,Name=C.KILL_NAME)))
        f.binding=C.KillXPBinding(f.funcs,FGbxDefPtr,f.attr)
    def lane(self):
        f=self.f;return self.C.KillXPTrial(2.,f.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self):
        l=self.lane();self.assertTrue(l.begin(),self.f.messages);return l
    def event(self,l,**kw):
        f=self.f;return l.event_pre(kw.get('obj',self.event_obj),Node(ContextActor=kw.get('enemy',self.enemy),OptionalKiller=kw.get('killer',f.pc)),kw.get('ret',f.hooks.Unset),self.event_func)
    def getter(self,l,**kw):return self.f.pre(l,name=self.C.KILL_NAME,**kw)
    def post(self,l):return l.event_post(self.event_obj,None,None,self.event_func)
    def test_native_event_only(self):
        l=self.start();self.f.values[False]=1.5;self.assertIsNone(self.getter(l));self.assertIsNone(self.event(l));self.assertEqual(self.getter(l),(self.f.hooks.Block,3.));self.assertEqual(self.getter(l,owner=self.f.pc),(self.f.hooks.Block,3.));self.post(l);self.assertIsNone(self.getter(l));self.assertEqual(len(self.f.calls),2)
    def test_default_value_native_witness(self):
        l=self.start();self.f.values[False]=1.;self.event(l);self.assertEqual(self.getter(l,default=1.),(self.f.hooks.Block,2.));self.assertEqual(len(self.f.calls),2);self.assertEqual(self.f.calls[-1][1][-1],-123456.)
    def test_default_witness_does_not_scale_fallback(self):
        l=self.start();self.f.values[False]=1.;self.event(l);self.f.on_call=lambda:setattr(self.f,'values',{False:1. if len(self.f.calls)==1 else -123456.});self.assertEqual(self.getter(l,default=1.),(self.f.hooks.Block,1.));self.assertEqual(l.count,0)
    def test_foreign_killer_or_actor(self):
        l=self.start()
        for args in ({'killer':Node()},{'killer':None},{'enemy':self.f.pawn},{'enemy':None},{'obj':Node()},{'ret':False}):
            self.event(l,**args);self.assertIsNone(self.getter(l))
        self.assertFalse(self.f.calls)
    def test_living_foreign_level_or_player_actor(self):
        l=self.start();self.enemy.HealthState.bCurrentlyDead=False;self.event(l);self.assertIsNone(self.getter(l));self.enemy.HealthState.bCurrentlyDead=True;self.enemy.PlayerState=Node();self.event(l);self.assertIsNone(self.getter(l));self.enemy.PlayerState=None;self.enemy.Outer=Node(Class=t('Level','/Script/Engine.Level'));self.event(l);self.assertIsNone(self.getter(l));self.assertFalse(self.f.calls)
    def test_unrelated_attribute_and_integer_bypass(self):
        l=self.start();self.event(l);self.assertIsNone(self.f.pre(l,name='calc_eridium_pickup'));self.assertIsNone(self.getter(l,integer=True));self.assertFalse(self.f.calls)
    def test_nested_event_drains(self):
        l=self.start();self.event(l);self.event(l);self.assertIsNone(self.getter(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_missing_post_drains(self):
        l=self.start();self.event(l);self.f.now=.3;self.assertIsNone(self.getter(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_permission_change_during_calculation(self):
        l=self.start();self.event(l);self.f.values[False]=1.5;self.f.on_call=lambda:setattr(self.f,'allowed',False);self.assertEqual(self.getter(l),(self.f.hooks.Block,1.5));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_stop_inerts_then_removes(self):
        l=self.start();self.event(l);l.stop('off');self.assertIsNone(self.getter(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_event_registration_exception_drains(self):
        l=self.lane();self.f.hooks.fail_on=self.C.KILL_PATH;self.assertFalse(l.begin());self.assertFalse(self.f.hooks.entries)
    def test_wrong_signature_hold(self):
        self.event_func.func.NumParams=3
        with self.assertRaises(ValueError):self.C.KillXPBinding(self.f.funcs,FGbxDefPtr,self.f.attr)
    def test_failed_old_route_stays_disabled(self):
        m=self.f.base.m;seen=[];m.begin_contract_reward=lambda *args:seen.append(args);m.execute_activation(m.KILL_XP_EVENT_KEY,3.);self.assertEqual(seen,[('KillXP',3.)]);self.assertIn(m._PREVIEW_BY_KEY['progress_enemy_xp'],m._COMPACT_OPTIONS[1]);self.assertNotIn(m.KILL_XP_EVENT_KEY,m.REWARD_KEYS)


class EridiumOverlapTests(unittest.TestCase):
    def setUp(self):
        import struct as binary
        self.f=ContractRewardTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f;self.C=C=f.C;f.hooks.Type.POST_UNCONDITIONAL='post'
        from bl4_custom_foundation import loot_vacuum as V
        self.V=V
        f.pawn.Outer=Node(Class=t('Level','/Script/Engine.Level'))
        bodyclass=t('InventoryBodyData',V.DLC_BODY_TYPE)
        body=Node(Name=V.ERIDIUM_SINGLE_STACK_BODY,Class=bodyclass,
                  Outer=Node(Name=V.ERIDIUM_SINGLE_STACK_BODY.rpartition('.')[0],Class=Node(Name='/Script/CoreUObject.Package')))
        a=self.a=Node(Class=t('InventoryPickup',V.PICKUP,p('BodyData','ZObjectProperty',PropertyClass=bodyclass)),
                      BodyData=body,Outer=f.pawn.Outer,HasAuthority=lambda:True,Owner=None,bHidden=False,
                      IsActorBeingDestroyed=lambda:False,UsableActorState=Node(bInteractabilityLockedReplicated=False))
        a.RootPrimitiveComponent=Node(Outer=a)
        a.AttractEffectComponent=Node(OverrideParameters=Node(ParameterData=binary.pack('<4f',.5,0.,1.,1.),SortedParameterOffsets=[Node(Name='User.Color',Offset=0)]))
        outer=Node(Name=C.PICKUP_PATH.rsplit(':',1)[0]);fn=Node(Name='OnActorOverlap',Outer=outer,NumParams=2,_properties=lambda:[p(n,'ZObjectProperty',PropertyClass=Node(Name='/Script/Engine.Actor')) for n in ('OverlappedActor','OtherActor')]);fn._path_name=lambda:C.PICKUP_PATH
        def event(*args):self.fail('native pickup must never be invoked')
        event.func=fn;a.OnActorOverlap=event;f.funcs.append(fn)
        ctx=t('ActorContextResolver','/Script/GbxEngine.ActorContextResolver')
        f.attr.definitions[C.PICKUP_NAME]=Node(Context=Node(_type=ctx),Value=Node(_type=f.resolver,Expression=Node(_type=f.exp)))
        f.binding=C.EridiumOverlapBinding(f.funcs,FGbxDefPtr,f.attr)
        f.values={False:2.,True:2}
    def lane(self):
        f=self.f;return self.C.EridiumOverlapTrial(3.,f.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self):
        l=self.lane();self.assertTrue(l.begin(),self.f.messages);return l
    def event(self,l,**kw):
        f=self.f;a=self.a
        return l.event_pre(kw.get('obj',a),Node(OverlappedActor=kw.get('overlap',a),OtherActor=kw.get('other',f.pawn)),kw.get('ret',f.hooks.Unset),kw.get('func',a.OnActorOverlap))
    def getter(self,l,**kw):return self.f.pre(l,name=kw.pop('name',self.C.PICKUP_NAME),**kw)
    def test_exact_pickup_only(self):
        l=self.start();self.assertIsNone(self.getter(l));self.assertIsNone(self.event(l));self.assertEqual(self.getter(l),(self.f.hooks.Block,6.));l.event_post(self.a,None,None,self.a.OnActorOverlap);self.assertIsNone(self.getter(l));self.assertEqual(len(self.f.calls),1)
    def test_integer_and_nested_bypass(self):
        l=self.start();self.event(l);seen=[];self.f.on_call=lambda:seen.append(self.getter(l));self.assertEqual(self.getter(l,integer=True),(self.f.hooks.Block,6));self.assertEqual(seen,[None]);self.assertEqual(len(self.f.calls),1)
    def test_cash_body_never_scales(self):
        l=self.start();self.a.BodyData.Name=self.V.CASH_SINGLE_STACK_BODY;self.a.BodyData.Outer.Name=self.a.BodyData.Name.rpartition('.')[0];self.event(l);self.assertIsNone(self.getter(l));self.assertFalse(self.f.calls)
    def test_foreign_overlap_or_recipient(self):
        l=self.start()
        for kwargs in ({'other':Node()},{'overlap':Node()},{'obj':Node()},{'ret':False}):
            self.event(l,**kwargs);self.assertIsNone(self.getter(l))
        self.assertFalse(self.f.calls)
    def test_wrong_expression_and_owner_bypass(self):
        l=self.start();self.event(l)
        for name in ('calc_eridium_pickup','Att_PickupCash_Multiplier','Att_CombatXP_Multiplier'):
            self.assertIsNone(self.getter(l,name=name))
        for owner in (self.f.pc,self.f.pc.PlayerState,Node(),None):self.assertIsNone(self.getter(l,owner=owner))
        self.assertFalse(self.f.calls)
    def test_body_swap_mid_getter_returns_native(self):
        l=self.start();self.event(l);self.f.on_call=lambda:setattr(self.a.BodyData,'Outer',Node(Name=self.a.BodyData.Outer.Name,Class=self.a.BodyData.Outer.Class));self.assertEqual(self.getter(l),(self.f.hooks.Block,2.));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_invalid_pickup_states(self):
        l=self.start();a=self.a
        for key,bad in (('Owner',Node()),('bHidden',True),('HasAuthority',lambda:False),('IsActorBeingDestroyed',lambda:True),('Outer',Node(Class=Node(Name='/Script/Engine.Level')))):
            old=getattr(a,key);setattr(a,key,bad);self.event(l);self.assertIsNone(self.getter(l));setattr(a,key,old)
        a.UsableActorState.bInteractabilityLockedReplicated=True;self.event(l);self.assertIsNone(self.getter(l));self.assertFalse(self.f.calls)
    def test_missing_body_reflection(self):
        l=self.start();self.a.Class._properties=lambda:[];self.event(l);self.assertIsNone(self.getter(l));self.assertFalse(self.f.calls)
    def test_wrong_beam(self):
        import struct
        l=self.start();self.a.AttractEffectComponent.OverrideParameters.ParameterData=struct.pack('<4f',1.,1.,0.,1.);self.event(l);self.assertIsNone(self.getter(l));self.assertFalse(self.f.calls)
    def test_nested_event_closes_scope(self):
        l=self.start();self.event(l);self.event(l,other=Node());self.assertIsNone(self.getter(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_missing_post_and_expiry(self):
        l=self.start();self.event(l);self.f.now=.26;self.assertIsNone(self.getter(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_permission_change_mid_getter(self):
        l=self.start();self.event(l);self.f.on_call=lambda:setattr(self.f,'allowed',False);self.assertEqual(self.getter(l),(self.f.hooks.Block,2.));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_fallback_preserved(self):
        l=self.start();self.event(l);self.assertEqual(self.getter(l,default=2.),(self.f.hooks.Block,2.));self.assertEqual(l.count,0)
    def test_bad_event_signature(self):
        self.a.OnActorOverlap.func.NumParams=3
        with self.assertRaises(ValueError):self.C.EridiumOverlapBinding(self.f.funcs,FGbxDefPtr,self.f.attr)
    def test_partial_registration_cleanup(self):
        self.f.hooks.fail_on=self.C.PICKUP_PATH;l=self.lane();self.assertFalse(l.begin());self.assertFalse(self.f.hooks.entries)
    def test_real_factory_and_stop(self):
        import sys,threading,time
        from unittest.mock import patch
        f=self.f;m=f.base.m;h=f.hooks;h.entries[(m._MONITOR_PATH,h.Type.POST_UNCONDITIONAL,m._MONITOR_ID)]='monitor'
        sdk=Node(hooks=h,unreal=Node(FGbxDefPtr=FGbxDefPtr,WeakPointer=lambda o:lambda:o),find_all=lambda cls,exact=False:[f.attr] if cls=='ScriptStruct' else f.funcs)
        for name,fn in zip(self.C.GETTERS,f.funcs):fn.Name=name;fn._path_name=lambda n=name:self.C.LIB+n
        m.bound_session=lambda _:'scope';m.current_session=lambda _:(f.pc,f.pawn,f.world,f.eligible)
        m._monitor_registered=True;m._monitor_thread=threading.get_ident();m._monitor_seen=time.monotonic();m._offline_confirmed=True;m.report_live=f.messages.append
        with patch.dict(sys.modules,{'unrealsdk':sdk}):
            m.execute_activation(m.ERIDIUM_OVERLAP_KEY,3.);l=m._health_pulse;self.assertTrue(m.health_active(),f.messages);self.event(l);self.assertEqual(self.getter(l),(h.Block,6.));l.event_post(self.a,None,None,self.a.OnActorOverlap);m.stop_health_pulse('restore');l.tick();self.assertFalse(m.health_active());self.assertEqual(len(h.entries),1)

    def test_post_mid_calculation_preserves_native(self):
        l=self.start();self.event(l);self.f.on_call=lambda:l.event_post(self.a,None,None,self.a.OnActorOverlap);self.assertEqual(self.getter(l),(self.f.hooks.Block,2.));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_foreign_event_hook_preserved(self):
        h=self.f.hooks;key=(self.C.PICKUP_PATH,h.Type.PRE,self.C.PICKUP_HOOK);h.entries[key]='foreign';l=self.lane();self.assertFalse(l.begin());self.assertEqual(h.entries,{key:'foreign'})


class EridiumOverlapUI(SimpleF8):
    def test_existing_eridium_slider_and_specific_action(self):
        m=self.m;m._category=1;m._compact_view=True;m._PREVIEW_BY_KEY['progress_eridium'].value=3.
        seen=[];m.activate_feature=lambda *args:seen.append(args)
        labels=self.render(clicks=['Test native Eridium pickup calculation (30 sec)']);self.assertIn('Test native Eridium pickup calculation (30 sec)',labels);self.assertIn('Test contract Eridium calculation (30 sec)',labels);self.assertEqual(seen,[(m.ERIDIUM_OVERLAP_KEY,3.)]);self.assertNotIn(m.ERIDIUM_OVERLAP_KEY,m.REWARD_KEYS)


class IndependentCurrencyTests(unittest.TestCase):
    def setUp(self):
        self.f=EridiumOverlapTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.C=self.f.C;self.h=self.f.f.hooks
    def lane(self,scales=(2.,5.)):
        f=self.f.f
        return self.C.IndependentCurrencyTrial(scales,f.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self,scales=(2.,5.)):
        l=self.lane(scales);self.assertTrue(l.begin(),self.f.f.messages);return l
    def body(self,kind):
        import struct
        f=self.f;a=f.a
        a.BodyData.Name=f.V.CASH_SINGLE_STACK_BODY if kind=='cash' else f.V.ERIDIUM_SINGLE_STACK_BODY
        a.BodyData.Outer.Name=a.BodyData.Name.rpartition('.')[0]
        a.AttractEffectComponent.OverrideParameters.ParameterData=struct.pack('<4f',*((1.,1.,0.,1.) if kind=='cash' else (.5,0.,1.,1.)))
    def post(self,l):l.event_post(self.f.a,None,None,self.f.a.OnActorOverlap)
    def test_two_independent_scales_same_lease(self):
        l=self.start();self.body('cash');self.f.event(l);self.assertEqual(self.f.getter(l),(self.h.Block,4.));self.post(l)
        self.assertIsNone(self.f.getter(l));self.body('eridium');self.f.event(l);self.assertEqual(self.f.getter(l,integer=True),(self.h.Block,10));self.post(l);self.assertEqual(l.count,2)
    def test_cash_only_neutral_eridium(self):
        l=self.start((3.,1.));self.f.event(l);self.assertIsNone(self.f.getter(l));self.body('cash');self.f.event(l);self.assertEqual(self.f.getter(l),(self.h.Block,6.))
    def test_eridium_only_neutral_cash(self):
        l=self.start((1.,4.));self.body('cash');self.f.event(l);self.assertIsNone(self.f.getter(l));self.body('eridium');self.f.event(l);self.assertEqual(self.f.getter(l),(self.h.Block,8.))
    def test_currency_body_switch_inside_getter_not_scaled(self):
        l=self.start();self.body('cash');self.f.event(l);self.f.f.on_call=lambda:self.body('eridium');self.assertEqual(self.f.getter(l),(self.h.Block,2.));l.tick();self.assertFalse(self.h.entries)
    def test_cash_wrong_beam_and_package(self):
        l=self.start();self.body('cash');self.f.a.BodyData.Outer.Name='bad';self.f.event(l);self.assertIsNone(self.f.getter(l));self.body('cash');self.f.a.AttractEffectComponent.OverrideParameters.ParameterData=bytes(16);self.f.event(l);self.assertIsNone(self.f.getter(l));self.assertFalse(self.f.f.calls)
    def test_cash_foreign_recipient(self):
        l=self.start();self.body('cash');self.f.event(l,other=Node());self.assertIsNone(self.f.getter(l));self.assertFalse(self.f.f.calls)
    def test_nested_distinct_pickup_never_cross_scales(self):
        l=self.start();self.body('cash');self.f.event(l);self.body('eridium');self.f.event(l);self.assertIsNone(self.f.getter(l));l.tick();self.assertFalse(self.h.entries)
    def test_invalid_pairs(self):
        for x in ((1.,1.),(0.,2.),(2.,11.),(True,3.),(2.,float('nan')),[2.,3.],2.,(2.,)):
            with self.assertRaises(ValueError):self.lane(x)
    def test_no_global_multiplier_getter(self):
        l=self.start();self.body('cash');self.f.event(l);self.assertIsNone(self.f.getter(l,name='Att_PickupCash_Multiplier'));self.assertIsNone(self.f.getter(l,name='Att_PickupEridium_Multiplier'));self.assertFalse(self.f.f.calls)
    def test_stop_cleanup(self):
        l=self.start();self.body('cash');self.f.event(l);l.stop('restore');self.assertIsNone(self.f.getter(l));l.tick();self.assertFalse(self.h.entries)
    def test_dispatch(self):
        m=self.f.f.base.m;seen=[];m.begin_contract_reward=lambda *a:seen.append(a);m.execute_activation(m.INDEPENDENT_CURRENCY_KEY,(2.,5.));self.assertEqual(seen,[('IndependentCurrency',(2.,5.))])

    def test_actual_factory_two_currencies_and_restore(self):
        import sys, threading, time
        from unittest.mock import patch
        f=self.f.f;m=f.base.m;h=self.h;h.entries[(m._MONITOR_PATH,h.Type.POST_UNCONDITIONAL,m._MONITOR_ID)]='monitor'
        sdk=Node(hooks=h,unreal=Node(FGbxDefPtr=FGbxDefPtr,WeakPointer=lambda o:lambda:o),find_all=lambda cls,exact=False:[f.attr] if cls=='ScriptStruct' else f.funcs)
        for name,fn in zip(self.C.GETTERS,f.funcs):fn.Name=name;fn._path_name=lambda n=name:self.C.LIB+n
        m.bound_session=lambda _:'scope';m.current_session=lambda _:(f.pc,f.pawn,f.world,f.eligible)
        m._monitor_registered=True;m._monitor_thread=threading.get_ident();m._monitor_seen=time.monotonic();m._offline_confirmed=True;m.report_live=f.messages.append
        with patch.dict(sys.modules,{'unrealsdk':sdk}):
            m.execute_activation(m.INDEPENDENT_CURRENCY_KEY,(2.,5.));l=m._health_pulse;self.assertTrue(m.health_active(),f.messages)
            self.body('cash');self.f.event(l);self.assertEqual(self.f.getter(l),(h.Block,4.));self.post(l)
            self.body('eridium');self.f.event(l);self.assertEqual(self.f.getter(l),(h.Block,10.));self.post(l)
            m.stop_health_pulse('restore');l.tick();self.assertFalse(m.health_active());self.assertEqual(len(h.entries),1)


class IndependentCurrencyUI(SimpleF8):
    def test_reuses_both_existing_sliders(self):
        m=self.m;m._category=1;m._compact_view=True;m._PREVIEW_BY_KEY['progress_money'].value=2.;m._PREVIEW_BY_KEY['progress_eridium'].value=5.
        seen=[];m.activate_feature=lambda *a:seen.append(a)
        labels=self.render(clicks=['Test independent cash and Eridium pickups (30 sec)']);self.assertIn('Test independent cash and Eridium pickups (30 sec)',labels);self.assertIn('Test native Eridium pickup calculation (30 sec)',labels);self.assertEqual(seen,[(m.INDEPENDENT_CURRENCY_KEY,(2.,5.))])

class DifficultyXPTests(unittest.TestCase):
    def setUp(self):
        from enum import IntEnum
        self.k=KillXPTests();self.k.setUp();self.addCleanup(self.k.doCleanups)
        f=self.f=self.k.f;C=self.C=f.C
        class ValueType(IntEnum):Float=3;Int=2
        self.value_type=ValueType
        self.ctx=t('GbxPlayerControllerContextResolver',C.DIFFICULTY_CONTEXT)
        self.val=t('PlayerDifficultyDataTableValueResolver',C.DIFFICULTY_VALUE,
                   p('bUseWorldDifficulty','ZBoolProperty'),p('BalanceTableColumn','ZNameProperty'),
                   p('ResolvedType','ZEnumProperty',Enum=Node(Name='/Script/GbxCore.EGbxType')))
        self.d=Node(Context=Node(_type=self.ctx),Value=Node(_type=self.val,bUseWorldDifficulty=False,BalanceTableColumn='CombatExperience',ResolvedType=ValueType.Float))
        f.attr.definitions[C.DIFFICULTY_XP_NAME]=self.d
        f.binding=C.DifficultyXPBinding(f.funcs,FGbxDefPtr,f.attr)
        self.raw=0.;self.effective=1.;self.fallback=False;self.on_read=None
        old=f.obj.GetValueOfAttribute
        def bound(name,owner,default):
            self.assertTrue(f.hooks.bypassing)
            f.calls.append((False,(name,owner,default)))
            if self.on_read:self.on_read(name)
            if name==C.KILL_NAME:return self.effective
            return default if self.fallback else self.raw
        bound.func=old.func;f.obj.GetValueOfAttribute=bound
    def lane(self):
        f=self.f;return self.C.DifficultyXPTrial(2.,f.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self):
        l=self.lane();self.assertTrue(l.begin(),self.f.messages);self.addCleanup(l.stop,'test end');return l
    def getter(self,l,**kw):return self.f.pre(l,name=self.C.DIFFICULTY_XP_NAME,**kw)
    def test_zero_raw_bonus_with_native_witness(self):
        l=self.start();self.assertIsNone(self.getter(l));self.k.event(l)
        self.assertEqual(self.getter(l),(self.f.hooks.Block,1.));self.assertEqual(l.count,1)
        self.assertEqual([a[0] for _,a in self.f.calls],[self.C.DIFFICULTY_XP_NAME,self.C.DIFFICULTY_XP_NAME,self.C.KILL_NAME]);self.k.post(l);self.assertIsNone(self.getter(l))
    def test_positive_bonus_witness(self):
        self.raw=.25;self.effective=1.25;l=self.start();self.k.event(l)
        self.assertEqual(self.getter(l),(self.f.hooks.Block,1.5));self.assertEqual(len(self.f.calls),2)
    def test_no_blackboard_override_or_other_currency(self):
        l=self.start();self.k.event(l)
        for n in (self.C.KILL_NAME,'Att_PlayerDifficulty_Cash_Multiplier','Att_PlayerDifficulty_Eridium_Multiplier'):
            self.assertIsNone(self.f.pre(l,name=n))
        self.assertFalse(self.f.calls)
    def test_mismatching_effective_returns_native(self):
        self.raw=.25;self.effective=1.;l=self.start();self.k.event(l)
        self.assertEqual(self.getter(l),(self.f.hooks.Block,.25));self.assertEqual(l.count,0)
    def test_negative_or_large_raw_preserved(self):
        l=self.start();self.k.event(l)
        for n in (-.5,10.,float('inf')):
            self.raw=n;self.assertEqual(self.getter(l),(self.f.hooks.Block,n))
        self.assertEqual(l.count,0)
    def test_native_fallback_not_transformed(self):
        self.fallback=True;l=self.start();self.k.event(l)
        self.assertEqual(self.getter(l),(self.f.hooks.Block,0.));self.assertEqual(l.count,0)
    def test_wrong_column_and_world_context_refused(self):
        for member,wrong in (('BalanceTableColumn','Cash'),('bUseWorldDifficulty',True),('ResolvedType',self.value_type.Int)):
            old=getattr(self.d.Value,member);setattr(self.d.Value,member,wrong);self.assertFalse(self.lane().begin());self.assertFalse(self.f.hooks.entries);setattr(self.d.Value,member,old)
    def test_foreign_or_missing_event_refused(self):
        l=self.start();self.k.event(l,killer=Node());self.assertIsNone(self.getter(l));self.k.event(l);self.assertIsNone(self.getter(l,owner=Node()));self.assertFalse(self.f.calls)
    def test_scope_lost_during_effective_witness(self):
        l=self.start();self.k.event(l);self.on_read=lambda n:setattr(self.f,'allowed',False) if n==self.C.KILL_NAME else None
        self.assertEqual(self.getter(l),(self.f.hooks.Block,0.));self.assertEqual(l.count,0);self.k.post(l);l.tick();self.assertFalse(self.f.hooks.entries)
    def test_effective_definition_drift_refused(self):
        l=self.start();self.k.event(l);old=self.f.attr.definitions[self.C.KILL_NAME];self.f.attr.definitions[self.C.KILL_NAME]=Node(**vars(old));self.assertIsNone(self.getter(l));self.assertFalse(self.f.calls)
    def test_integer_bypass(self):
        l=self.start();self.k.event(l);self.assertIsNone(self.getter(l,integer=True));self.assertFalse(self.f.calls)
    def test_dispatch_key_is_distinct(self):
        m=self.f.base.m;seen=[];m.begin_contract_reward=lambda *args:seen.append(args);m.execute_activation(m.DIFFICULTY_XP_EVENT_KEY,3.);self.assertEqual(seen,[('DifficultyXP',3.)]);self.assertNotIn(m.DIFFICULTY_XP_EVENT_KEY,m.REWARD_KEYS)
