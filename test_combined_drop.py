"""Combined ordinary and dedicated enemy probability; synthetic only."""
import unittest
from test_world_drop import WorldDropTests
from test_f8_simple import SimpleF8
from test_combat_r13 import Node
from test_native_resource_rates import FGbxDefPtr,WrappedStruct

class CombinedDropTests(unittest.TestCase):
    def setUp(self):
        self.w=WorldDropTests();self.w.setUp();self.addCleanup(self.w.doCleanups)
        self.f=self.w.f;self.C=self.w.C;self.d=self.w.d
        self.binding=self.C.CombinedDropBinding(self.d.binding,self.w.binding)
    def lane(self):
        f=self.f;return self.C.CombinedDropTrial(3.,self.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self):
        l=self.lane();self.assertTrue(l.begin(),self.f.messages);self.addCleanup(l.stop,'end');return l
    def test_both_routes_same_event(self):
        l=self.start();self.assertEqual(len(self.f.hooks.entries),4);self.d.event(l)
        self.assertAlmostEqual(self.d.get(l)[1],.45);self.assertAlmostEqual(self.w.pre(l)[1].value,.45)
        self.assertEqual((l.count,l.dedicated_count,l.world_count),(2,1,1));self.assertEqual(self.w.calls,['get','read','make','read']);self.assertEqual(len(self.f.calls),1)
        self.d.post(l);self.assertIsNone(self.d.get(l));self.assertIsNone(self.w.pre(l));l.stop('done');l.tick();self.assertFalse(self.f.hooks.entries)
    def test_cross_route_reentrancy(self):
        l=self.start();self.d.event(l);self.w.on_get=lambda:self.assertIsNone(self.d.get(l));self.assertAlmostEqual(self.w.pre(l)[1].value,.45);self.f.on_call=lambda:self.assertIsNone(self.w.pre(l));self.assertAlmostEqual(self.d.get(l)[1],.45);self.assertEqual(l.count,2)
    def test_scope_loss_stops_both(self):
        l=self.start();self.d.event(l);self.w.on_get=lambda:setattr(self.f,'allowed',False);self.assertIs(self.w.pre(l)[1],self.w.native);self.assertIsNone(self.d.get(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_rejected_context_and_unrelated_definitions(self):
        l=self.start();self.d.event(l);self.assertIsNone(self.d.get(l,name='Att_CombatXP_Multiplier'));self.assertIsNone(self.w.pre(l,owner=Node()));self.w.handle.ColumnName='Guns_HowMany_61_9DA525DF4203F34702DC1F8EEE38F2B1';self.assertIsNone(self.w.pre(l));self.assertEqual(l.count,0)
    def test_partial_registration_cleanup(self):
        self.f.hooks.fail_on=self.C.WORLD_GET;l=self.lane();self.assertFalse(l.begin());self.assertFalse(self.f.hooks.entries)
    def test_mismatched_event(self):
        self.w.binding.event_id+=1
        with self.assertRaises(ValueError):self.C.CombinedDropBinding(self.d.binding,self.w.binding)
    def test_factory(self):
        import sys, threading,time
        from unittest.mock import patch
        f=self.f;m=f.base.m;h=f.hooks
        h.entries[(m._MONITOR_PATH,h.Type.POST_UNCONDITIONAL,m._MONITOR_ID)]='monitor'
        sdk=Node(hooks=h,unreal=Node(FGbxDefPtr=FGbxDefPtr,WrappedStruct=WrappedStruct,WeakPointer=lambda o:lambda:o),find_all=lambda cls,exact=False:[f.attr,self.w.table] if cls=='ScriptStruct' else f.funcs)
        for fn in f.funcs:
            path=fn._path_name();fn.Name=path.rsplit(':',1)[1];fn._path_name=lambda path=path:path
        m.bound_session=lambda _:'scope';m.current_session=lambda _:(f.pc,f.pawn,f.world,f.eligible)
        m._monitor_registered=True;m._monitor_thread=threading.get_ident();m._monitor_seen=time.monotonic();m._offline_confirmed=True;m.report_live=f.messages.append
        with patch.dict(sys.modules,{'unrealsdk':sdk}):
            m.execute_activation(m.COMBINED_DROP_KEY,3.);l=m._health_pulse;self.assertTrue(m.health_active(),f.messages);self.d.event(l);self.assertAlmostEqual(self.d.get(l)[1],.45);self.assertAlmostEqual(self.w.pre(l)[1].value,.45);self.d.post(l);m.stop_health_pulse('restore');l.tick();self.assertFalse(m.health_active());self.assertEqual(len(h.entries),1)

class CombinedDropUI(SimpleF8):
    def test_combined_reuses_slider(self):
        m=self.m;m._compact_view=True;m._category=2;m._PREVIEW_BY_KEY['drops'].value=3.;seen=[];m.activate_feature=lambda *a:seen.append(a)
        labels=self.render(clicks=['Test combined enemy drop rate (30 sec)']);self.assertIn('Test combined enemy drop rate (30 sec)',labels);self.assertEqual(seen,[(m.COMBINED_DROP_KEY,3.)])
