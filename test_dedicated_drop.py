"""Synthetic dedicated loot probability hooks, not native drop proof."""
import unittest
from test_contract_rewards import KillXPTests
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr
from test_f8_simple import SimpleF8

class DedicatedDropTests(unittest.TestCase):
    def setUp(self):
        self.k=KillXPTests();self.k.setUp();self.addCleanup(self.k.doCleanups)
        self.f=f=self.k.f;self.C=C=f.C;self.actor=self.k.enemy
        f.values[False]=.15
        vs=t('GbxExpressionVariablesContainer','/Script/GbxEngine.GbxExpressionVariablesContainer')
        exp=t('GbxAttributeExpression',C.EXPR_STRUCT,p('variables','ZStructProperty',Struct=vs))
        resolver=t('GbxExpressionValueResolver',C.EXPR,p('Expression','ZStructProperty',Struct=exp))
        for name in C.DROP_NAMES:
            f.attr.definitions[name]=Node(Context=None,Value=Node(_type=resolver,Expression=Node(_type=exp,variables=Node(_type=vs))))
        self.name=C.DROP_NAMES[0]
        h=self.actor.HealthState._type
        self.actor.Class=t('OakCharacter','/Script/OakGame.OakCharacter',p('HealthState','ZStructProperty',Struct=h),p('KillerActor','ZObjectProperty',PropertyClass=Node(Name='/Script/Engine.Actor')))
        self.actor.KillerActor=f.pawn
        self.fn=Node(Name=C.DROP_PATH,Outer=self.actor.Class,NumParams=0,_properties=lambda:[])
        def drop(*args):self.fail('DropLoot must never be invoked')
        drop.func=self.fn;self.actor.DropLoot=self.func=drop;f.funcs.append(self.fn)
        self.binding=self.bind()
    def bind(self):return self.C.DedicatedDropBinding(self.f.funcs,FGbxDefPtr,self.f.attr)
    def lane(self,scale=3.):
        f=self.f;return self.C.DedicatedDropTrial(scale,self.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self,scale=3.):
        l=self.lane(scale);self.assertTrue(l.begin(),self.f.messages);self.addCleanup(l.stop,'test end');return l
    def event(self,l,**kw):return l.event_pre(kw.get('obj',self.actor),None,kw.get('ret',self.f.hooks.Unset),kw.get('func',self.func))
    def get(self,l,**kw):return self.f.pre(l,**({'name':self.name,'owner':self.actor}|kw))
    def post(self,l):l.event_post(self.actor,None,None,self.func)
    def test_all_sixteen_exact_names_and_native_event_only(self):
        l=self.start();self.assertEqual(len(l.names),16);self.assertIsNone(self.get(l));self.event(l)
        for n in self.C.DROP_NAMES:
            r=self.get(l,name=n);self.assertIs(r[0],self.f.hooks.Block);self.assertAlmostEqual(r[1],.45)
        self.post(l);self.assertIsNone(self.get(l));self.assertEqual(len(self.f.calls),16)
    def test_cap_and_nonpositive_out_of_range_fallback(self):
        l=self.start(5.);self.event(l)
        for a,b in ((.4,1.),(0.,0.),(-.1,-.1),(1.,1.),(1.5,1.5),(.1,.5)):
            self.f.values[False]=a;self.assertEqual(self.get(l),(self.f.hooks.Block,b))
        self.f.values[False]=.2;self.assertEqual(self.get(l,default=.2),(self.f.hooks.Block,.2));self.assertEqual(l.count,2)
    def test_unrelated_getters_and_contexts_bypass(self):
        l=self.start();self.event(l)
        for n in ('Att_Luck_Gear','Att_CombatXP_Multiplier','Att_Loot_UVH_UnknownScalar'):self.assertIsNone(self.get(l,name=n))
        for a in (Node(),None,self.f.pc.PlayerState):self.assertIsNone(self.get(l,owner=a))
        self.assertFalse(self.f.calls)
    def test_player_controller_killer_and_context(self):
        self.actor.KillerActor=self.f.pc;l=self.start();self.event(l);self.assertAlmostEqual(self.get(l,owner=self.f.pc)[1],.45);self.assertAlmostEqual(self.get(l,owner=self.f.pawn)[1],.45)
    def test_foreign_killer_no_gate(self):
        self.actor.KillerActor=Node();l=self.start();self.event(l);self.assertIsNone(self.get(l));self.assertFalse(self.f.calls)
    def test_non_dead_or_non_authoritative(self):
        l=self.start();self.actor.HealthState.bCurrentlyDead=False;self.event(l);self.assertIsNone(self.get(l));self.actor.HealthState.bCurrentlyDead=True;self.actor.HasAuthority=lambda:False;self.event(l);self.assertIsNone(self.get(l));self.assertFalse(self.f.calls)
    def test_foreign_level(self):
        self.actor.Outer=Node(Class=self.actor.Outer.Class);l=self.start();self.event(l);self.assertIsNone(self.get(l));self.assertFalse(self.f.calls)
    def test_killer_changes_during_read(self):
        l=self.start();self.event(l);self.f.on_call=lambda:setattr(self.actor,'KillerActor',Node());self.assertEqual(self.get(l),(self.f.hooks.Block,.15));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_missing_post_and_nested_event(self):
        l=self.start();self.event(l);self.event(l);self.assertIsNone(self.get(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_timeout_and_scope_loss(self):
        l=self.start();self.event(l);self.f.now=.26;self.assertIsNone(self.get(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_wrong_function_and_prior_override(self):
        l=self.start();self.event(l,func=self.k.event_func);self.assertIsNone(self.get(l));self.event(l,ret=1.);self.assertIsNone(self.get(l));self.assertFalse(self.f.calls)
    def test_signature_rejected(self):
        self.fn.NumParams=1
        with self.assertRaises(ValueError):self.bind()
    def test_subset_admission_no_guessed_names(self):
        for name in self.C.DROP_NAMES[1:]:del self.f.attr.definitions[name]
        self.binding=self.bind();l=self.start();self.assertEqual(l.names,(self.name,));self.event(l);self.assertIsNone(self.get(l,name=self.C.DROP_NAMES[1]));self.assertAlmostEqual(self.get(l)[1],.45)
    def test_definition_change_mid_call(self):
        l=self.start();self.event(l);d=self.f.attr.definitions[self.name];self.f.on_call=lambda:self.f.attr.definitions.__setitem__(self.name,Node(**vars(d)));self.assertEqual(self.get(l),(self.f.hooks.Block,.15));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_invalid_selection_and_route(self):
        for x in (1.,0.,5.1,True,float('nan')):
            with self.assertRaises(ValueError):self.lane(x)
        m=self.f.base.m;seen=[];m.begin_contract_reward=lambda *a:seen.append(a);m.execute_activation(m.DEDICATED_DROP_KEY,3.);self.assertEqual(seen,[('DedicatedDrop',3.)]);self.assertNotIn(m.DEDICATED_DROP_KEY,m.REWARD_KEYS)
    def test_no_integer_hook_or_existing_override(self):
        l=self.start();self.event(l);self.assertNotIn(self.C.LIB+'GetValueOfAttributeAsInteger',l.binding.apis);self.assertIsNone(self.get(l,ret=.8));self.assertFalse(self.f.calls)
    def test_partial_hook_cleanup(self):
        self.f.hooks.fail_on=self.C.DROP_PATH;l=self.lane();self.assertFalse(l.begin());self.assertFalse(self.f.hooks.entries)

class DedicatedDropUI(SimpleF8):
    def test_drop_slider_reused_in_compact_view(self):
        m=self.m;m._compact_view=True;m._category=2;m._PREVIEW_BY_KEY['drops'].value=3.
        seen=[];m.activate_feature=lambda *args:seen.append(args)
        labels=self.render(clicks=['Test dedicated drop rate (30 sec)']);self.assertIn('Test dedicated drop rate (30 sec)',labels);self.assertEqual(seen,[(m.DEDICATED_DROP_KEY,3.)]);self.assertIn(m._PREVIEW_BY_KEY['drops'],m._COMPACT_OPTIONS[2])

# The existing monitor/permission factory is exercised with the real adapter,
# not a stub dispatcher, in addition to direct hook tests above.
def _test_factory(self):
    import sys, threading, time
    from unittest.mock import patch
    f=self.f;m=f.base.m;h=f.hooks
    h.entries[(m._MONITOR_PATH,h.Type.POST_UNCONDITIONAL,m._MONITOR_ID)]='monitor'
    sdk=Node(hooks=h,unreal=Node(FGbxDefPtr=FGbxDefPtr,WeakPointer=lambda o:lambda:o),find_all=lambda cls,exact=False:[f.attr] if cls=='ScriptStruct' else f.funcs)
    for fn in f.funcs:
        path=fn._path_name();fn.Name=path.rsplit(':',1)[1];fn._path_name=lambda path=path:path
    m.bound_session=lambda _:'scope';m.current_session=lambda _:(f.pc,f.pawn,f.world,f.eligible)
    m._monitor_registered=True;m._monitor_thread=threading.get_ident();m._monitor_seen=time.monotonic();m._offline_confirmed=True;m.report_live=f.messages.append
    with patch.dict(sys.modules,{'unrealsdk':sdk}):
        m.execute_activation(m.DEDICATED_DROP_KEY,3.)
        l=m._health_pulse;self.assertTrue(m.health_active(),f.messages);self.event(l);self.assertAlmostEqual(self.get(l)[1],.45)
        self.post(l);m.stop_health_pulse('restore');l.tick();self.assertFalse(m.health_active());self.assertEqual(len(h.entries),1)
DedicatedDropTests.test_actual_factory=_test_factory
