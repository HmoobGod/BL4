"""Exercise actual shared Controller and F8 persistent admission for charge fields."""
import unittest
from test_native_charge_speed import NativeChargeTests
from test_combat_r13 import Node

KEY='weapon_charge_speed'

class PersistentChargeTests(unittest.TestCase):
    def setUp(self):
        self.n=NativeChargeTests();self.n.setUp();self.addCleanup(self.n.doCleanups)
        self.c=self.n.f.c;self.m=self.c.m;self.a=self.n.a;self.b=self.n.b;self.w=self.n.w
    def activate(self,scale):
        self.c.activate(KEY,scale)
    def values(self):return self.a.Value,self.a.BaseValue
    def test_manual_inverse_cycle(self):
        self.activate(2.);self.assertEqual(self.values(),(1.,1.),self.c.b.report())
        self.activate(.5);self.assertEqual(self.values(),(4.,4.))
        self.activate(1.);self.assertEqual(self.values(),(2.,2.))
        self.assertEqual(self.c.fire.Value,8.);self.assertEqual(self.n.calls,[])
    def test_active_charge_wait_and_restore(self):
        self.b.ChargeState=Node(name='Charging');self.activate(2.);self.assertFalse(self.a.writes)
        self.b.ChargeState=Node(name='None');self.activate(2.);self.assertEqual(self.values(),(1.,1.))
        self.b.ChargeState=Node(name='Charging');self.w.CurrentState='Firing';self.m.monitor_tick();self.assertEqual(self.values(),(1.,1.))
        self.m.request_stop('test',immediate=True);self.assertEqual(self.values(),(2.,2.))
        self.assertFalse(self.m._controller.fault)
    def test_mode_change_and_join_restore(self):
        self.activate(2.);self.w.CurrentUseModeIndex=1;self.m.monitor_tick();self.assertEqual(self.values(),(2.,2.))
        self.w.CurrentUseModeIndex=0;self.activate(2.);self.c.b.f.players=2;self.m.monitor_tick();self.assertEqual(self.values(),(2.,2.))
    def test_out_of_bounds_or_foreign_value(self):
        self.a._values.update(Value=.05,BaseValue=.05);self.activate(3.);self.assertFalse(self.a.writes)
        self.a._values.update(Value=2.,BaseValue=2.);self.activate(2.);self.assertEqual(self.values(),(1.,1.))
        self.a._values['Value']=.9;self.m.monitor_tick();self.assertTrue(self.m._controller.fault);self.assertEqual(self.a.Value,.9)
    def test_persistent_activation(self):
        self.assertFalse(self.m.AUTO_OPTIONS[KEY].value)
        self.m.apply({'persistent_master':True,'persistent_offline':True,'persistent_'+KEY:True,KEY:2.})
        self.m.ensure_monitor();self.m.monitor_tick();self.m.monitor_tick()
        self.assertEqual(self.values(),(1.,1.),self.c.b.report());self.assertIn(KEY,self.m._controller.records)
        self.m.set_feature_enabled(self.m.AUTO_OPTIONS[KEY],False);self.m.monitor_tick();self.assertEqual(self.values(),(2.,2.))
    def test_ambiguous_subclass_rejected(self):
        from test_double_jump_r52 import t
        cls=t('OtherCharge','/Script/OakGame.OtherCharge');cls._superfields=lambda:iter((self.b.Class,))
        self.w.behaviors.append(Node(Name='UM0_ExtraCharge',Class=cls,Outer=self.w))
        self.activate(2.);self.assertFalse(self.a.writes)
