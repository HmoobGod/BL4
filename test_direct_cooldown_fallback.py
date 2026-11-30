"""Native API compatibility fixtures, not an actual game run."""
import unittest
from test_forge_rate import ForgeRateTests
from test_skill_pulse_r19 import Handle

class DirectCooldownFallback(unittest.TestCase):
    def setUp(self):
        self.f=ForgeRateTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.s,self.m=self.f.s,self.f.m
        self.s.funcs[:]=[f for f in self.s.funcs if f.Name!='GetCooldownAsPercentInternal']
    def test_missing_component_getter_uses_direct_main(self):
        self.f.arm();self.assertEqual(self.f.events,['add'],self.s.b.report());self.assertEqual(self.f.rate,4.)
        self.s.val[0]=0.;self.s.advance(dt=.3);self.f.finish();self.assertEqual(self.f.events,['add','remove']);self.assertEqual(self.f.rate,2.);self.assertFalse(self.m.health_fault());self.assertEqual(self.f.n.direct+self.s.calls+self.f.n.n.calls,[])
    def test_missing_component_api(self):
        self.s.funcs[:]=[f for f in self.s.funcs if f.Name not in ('GetCurrentValue','GetCurrentPercentage','GetMaxValue')]
        self.f.arm();self.assertEqual(self.f.events,['add'],self.s.b.report());self.f.finish();self.assertEqual(self.f.events,['add','remove'])
    def test_named_external_mismatch(self):
        self.f.n.n.a.override['GetCooldownAsPercent']=.8
        self.f.arm();self.f.no_mutation()
    def test_wrong_resource_refused(self):
        self.f.defn.Context.ResourceDef=Handle(self.f.R.FORGE_RESOURCE);self.f.arm();self.f.no_mutation()
    def test_charge_layout_refused(self):
        self.f.n.add_charge();self.f.arm();self.f.no_mutation()
    def test_zero_initial_refused(self):
        self.s.val[0]=0.;self.f.arm();self.f.no_mutation()
    def test_join_restores(self):
        self.f.arm();self.assertEqual(self.f.events,['add']);self.s.b.f.players=2;self.s.advance(dt=.3);self.s.advance(dt=.3);self.assertEqual(self.f.events,['add','remove']);self.assertFalse(self.m.health_fault())
    def test_persistent(self):
        self.m.apply({'persistent_master':True,'persistent_offline':True,'persistent_native_rate_cooldown':True,'native_rate_selection_cooldown':2.})
        for _ in range(4):self.s.advance(dt=.3)
        self.assertEqual(self.f.events,['add'],str(self.m._automation_status));self.m.restore_all_ui()
        for _ in range(4):self.s.advance(dt=.3)
        self.assertEqual(self.f.events,['add','remove']);self.assertEqual(self.f.rate,2.)
