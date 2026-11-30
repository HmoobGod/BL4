"""Native named skill rate routing with mock SDK; no game certification."""
import unittest
from types import SimpleNamespace as N
from test_forge_rate import ForgeRateTests
from test_native_resource_rates import NativeRateTests
from test_skill_pulse_r19 import Handle

class NamedNativeSkillRates(unittest.TestCase):
    def setUp(self):
        self.f=ForgeRateTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.R,self.S,self.s,self.m=self.f.R,self.f.S,self.f.s,self.f.m
        self.mode='phaseavatar_cooldown';self.select(self.mode)
        for f in self.f.n.funcs[:2]:
            cdo=f.Outer.ClassDefaultObject;name=f.Name
            def read(p,h,name=name):
                self.assertIs(p,self.s.p)
                idx=next((i for i,x in enumerate(self.s.h) if x is h),None)
                if idx is None:
                    value=self.f.n.values[h._name]
                    maximum=getattr(self,'charge_capacity',100.)
                else:
                    value=self.s.val[idx];maximum=100.
                return value*maximum if name=='GetResourcePoolValue' else value
            read.func=f;setattr(cdo,name,read)
        def definition(m):
            self.assertEqual(m,self.mode);return self.f.defn,('exact named definition',self.mode)
        def read(m,pawn):
            self.assertEqual(m,self.mode);self.assertIs(pawn,self.s.p);return self.f.rate
        def add(m,d,pawn,selection):
            self.assertEqual(m,self.mode);self.assertIs(d,self.f.defn);self.assertIs(pawn,self.s.p)
            self.f.events.append('add');self.f.rate*=self.R.trial_amount(m,selection);return self.f.handle,True
        self.f.fake.definition=definition;self.f.fake.read=read;self.f.fake.add=add
    def select(self,mode):
        self.mode=mode
        if mode==self.R.SCOURGE_DURATION_MODE:
            self.s.h[0]._name=self.R.NAMED_COOLDOWN_TARGETS['scourge_cooldown'][1]
            self.s.h[1]._name=self.R.SCOURGE_DURATION_RESOURCE
            self.f.defn.Context.ResourceDef=self.s.h[1]
        else:
            self.s.h[0]._name=self.R.NAMED_COOLDOWN_TARGETS[mode][1]
            self.f.defn.Context.ResourceDef=self.s.h[0]
    def arm(self):
        selected='duration' if self.mode==self.R.SCOURGE_DURATION_MODE else 'cooldown'
        self.m.activate_feature('native_rate_'+selected,2.);self.m.monitor_tick();self.s.advance(dt=.2)
    def cycle(self,mode,expected=4.):
        self.select(mode);self.arm();self.assertEqual(self.f.events,['add'],self.s.b.report());self.assertEqual(self.f.rate,expected)
        self.f.finish();self.assertEqual(self.f.events,['add','remove']);self.assertEqual(self.f.rate,2.);self.assertFalse(self.m.health_fault());self.assertEqual(self.f.n.direct+self.s.calls+self.f.n.n.calls,[])
    def test_phase_avatar(self):self.cycle('phaseavatar_cooldown')
    def test_phase_shard(self):self.cycle('phaseshard_cooldown')
    def test_scourge_cooldown(self):self.cycle('scourge_cooldown')
    def test_warforge_cooldown(self):self.cycle('warforge_cooldown')
    def test_scourge_duration(self):self.cycle(self.R.SCOURGE_DURATION_MODE,1.)
    def test_missing_direct_no_shared_fallback(self):
        self.s.funcs.remove(self.f.n.funcs[0]);self.arm();self.f.no_mutation()
    def test_duration_missing_direct_no_shared_fallback(self):
        self.select(self.R.SCOURGE_DURATION_MODE);self.s.funcs.remove(self.f.n.funcs[0]);self.arm();self.f.no_mutation()
    def test_duration_wrong_resource(self):
        self.select(self.R.SCOURGE_DURATION_MODE);self.s.h[1]._name='other_duration';self.arm();self.f.no_mutation()
    def test_wrong_handle(self):
        self.f.defn.Context.ResourceDef=Handle(self.s.h[0]._name);self.arm();self.f.no_mutation()
    def test_aux_not_admitted(self):
        self.s.d.AuxCooldownPoolDefs=[self.f.n.auxdef];self.f.n.values={'distinct_aux':.4};self.arm();self.f.no_mutation()
    def test_charge_not_admitted(self):
        self.f.n.add_charge();self.f.n.values[self.f.n.ch._name]=.5;self.arm();self.f.no_mutation()
    def charged_shard(self):
        self.select('phaseshard_cooldown')
        self.f.n.add_charge();self.f.n.values[self.f.n.ch._name]=.5
        self.charge_capacity=3.
    def test_charged_shard_main_rate_and_restore(self):
        self.charged_shard();self.arm();self.assertEqual(self.f.events,['add'],self.s.b.report())
        self.assertEqual(self.f.rate,4.);self.assertEqual(self.f.n.values[self.f.n.ch._name],.5)
        self.f.n.values[self.f.n.ch._name]=0.
        self.s.advance(dt=.3);self.assertEqual(self.f.events,['add'])
        self.f.finish();self.assertEqual(self.f.events,['add','remove']);self.assertEqual(self.f.rate,2.)
        self.assertFalse(self.m.health_fault());self.assertEqual(self.f.n.direct+self.s.calls+self.f.n.n.calls,[])
    def test_charged_shard_empty_initial_refused(self):
        self.charged_shard();self.f.n.values[self.f.n.ch._name]=0.;self.arm();self.f.no_mutation()
    def test_charged_shard_auxiliary_refused(self):
        self.charged_shard();self.s.d.AuxCooldownPoolDefs=[self.f.n.auxdef];self.f.n.values['distinct_aux']=.4
        self.arm();self.f.no_mutation()
    def test_charged_shard_charge_alias_refused(self):
        self.charged_shard();self.f.n.charge.ChargePoolHandle=self.s.h[0];self.arm();self.f.no_mutation()
    def test_charged_shard_charge_capacity_change_removes_handle(self):
        self.charged_shard();self.arm();self.assertEqual(self.f.events,['add'])
        self.charge_capacity=4.;self.s.advance(dt=.3)
        self.assertEqual(self.f.events,['add','remove']);self.assertEqual(self.f.rate,2.);self.assertTrue(self.m.health_fault())
    def test_charged_shard_join_cleanup(self):
        self.charged_shard();self.arm();self.assertEqual(self.f.events,['add'])
        self.s.b.f.players=2;self.s.advance(dt=.3);self.s.advance(dt=.3)
        self.assertEqual(self.f.events,['add','remove']);self.assertEqual(self.f.rate,2.);self.assertFalse(self.m.health_fault())
    def test_charged_shard_persistent(self):
        self.charged_shard();self.m.apply({'persistent_master':True,'persistent_offline':True,'persistent_native_rate_cooldown':True,'native_rate_selection_cooldown':2.})
        for _ in range(4):self.s.advance(dt=.3)
        self.assertEqual(self.f.events,['add'],str(self.m._automation_status));self.assertEqual(self.f.rate,4.)
        self.m.restore_all_ui()
        for _ in range(4):self.s.advance(dt=.3)
        self.assertEqual(self.f.events,['add','remove']);self.assertEqual(self.f.rate,2.)
    def test_charged_shard_bad_charge_read_refused(self):
        self.charged_shard();self.f.n.values[self.f.n.ch._name]=1.1;self.arm();self.f.no_mutation()
    def test_peer_mismatch(self):
        old=self.S.direct_sample
        from unittest.mock import patch
        def wrong(api,pawn,h,ht):return (20.,.1) if h is self.s.h[1] else old(api,pawn,h,ht)
        with patch.object(self.S,'direct_sample',side_effect=wrong):self.arm()
        self.f.no_mutation()
    def test_join_cleanup(self):
        self.arm();self.assertEqual(self.f.events,['add']);self.s.b.f.players=2
        self.s.advance(dt=.3);self.s.advance(dt=.3);self.assertEqual(self.f.events,['add','remove']);self.assertEqual(self.f.rate,2.)
    def test_persistent_scourge_duration(self):
        self.select(self.R.SCOURGE_DURATION_MODE)
        self.m.apply({'persistent_master':True,'persistent_offline':True,'persistent_native_rate_duration':True,'native_rate_selection_duration':2.})
        for _ in range(4):self.s.advance(dt=.3)
        self.assertEqual(self.f.events,['add'],str(self.m._automation_status));self.assertEqual(self.f.rate,1.)
        self.m.restore_all_ui()
        for _ in range(4):self.s.advance(dt=.3)
        self.assertEqual(self.f.events,['add','remove']);self.assertEqual(self.f.rate,2.)
    def test_all_exact_native_definition_bindings(self):
        t=NativeRateTests();t.setUp();self.addCleanup(t.doCleanups)
        for mode in sorted(t.R.NAMED_DIRECT_MODES):
            with self.subTest(mode=mode):
                t.native.clear();d,k=t.binding.definition(mode)
                self.assertEqual(d.Context.ResourceDef._name,t.R.TARGETS[mode][3]);self.assertEqual(d.Value.Property.PropertyPath,t.R.TARGETS[mode][1])
                t.cycle(mode,2.,1. if mode==t.R.SCOURGE_DURATION_MODE else 4.)
    def test_scourge_duration_max_path_refused(self):
        t=NativeRateTests();t.setUp();self.addCleanup(t.doCleanups)
        mode=t.R.SCOURGE_DURATION_MODE;lane=t.trial(mode,2.)
        t.attr.definitions[t.R.TARGETS[mode][0]].Value.Property.ParsedPath[0].PropertyName='MaxValue'
        self.assertFalse(lane.begin());self.assertFalse(t.native)
