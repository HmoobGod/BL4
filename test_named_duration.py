"""Primary duration support for named multi-resource skill layouts (synthetic)."""
import unittest
from test_requested_named_cooldown import NamedCooldown

class NamedDurationTests(unittest.TestCase):
    def setUp(self):
        self.n=NamedCooldown();self.n.setUp();self.addCleanup(self.n.doCleanups)
        self.s,self.m=self.n.s,self.n.m
        self.writes=[];self.effect=None;self.read_effect=None
        from bl4_custom_foundation.skill_pulse import DIRECT_NAMES
        for f in self.n.funcs:
            name=f.Name
            def bound(pawn,h,*args,name=name):
                self.assertIs(pawn,self.s.p)
                if name==DIRECT_NAMES[-1]:
                    self.assertIs(h,self.s.h[1]);self.writes.append(args[0])
                    if self.effect:self.effect(args[0])
                    else:self.s.val[1]+=args[0]/100.
                    return
                if self.read_effect:self.read_effect(name,h)
                value=self.s.val[self.s.h.index(h)] if h in self.s.h else self.n.values[h._name]
                return value*100. if name==DIRECT_NAMES[0] else value
            bound.func=f;setattr(f.Outer.ClassDefaultObject,name,bound)
    def arm(self,rate=2.,**kw):self.n.n.arm('duration',rate=rate,**kw)
    def trend(self):self.s.advance(d=.79);self.s.advance(d=.78)
    def no_calls(self):self.assertEqual(self.writes+self.s.calls+self.n.n.calls,[])
    def stopped(self):self.assertNotIn('skill_duration',self.m._automation_leases)
    def test_auxiliary_duration_only(self):
        self.arm();self.trend();self.assertEqual(len(self.writes),1);self.assertAlmostEqual(self.writes[0],1.);self.assertAlmostEqual(self.s.val[1],.79);self.assertEqual(self.s.val[0],.2);self.assertEqual(self.n.values[self.n.aux._name],.4);self.assertEqual(self.s.calls+self.n.n.calls,[])
    def test_charge_duration_only(self):
        self.s.d.AuxCooldownPoolDefs=[];self.n.add_charge();self.arm();self.trend();self.assertEqual(len(self.writes),1);self.assertEqual(self.n.values[self.n.ch._name],.5)
    def test_charge_and_auxiliary_fractional(self):
        self.n.add_charge();self.arm(rate=1.5);self.trend();self.assertEqual(len(self.writes),1);self.assertAlmostEqual(self.writes[0],.5);self.assertEqual(self.n.values,{self.n.aux._name:.4,self.n.ch._name:.5})
    def test_ordinary_duration_uses_original_dedicated(self):
        self.s.d.AuxCooldownPoolDefs=[];self.arm();self.trend();self.assertEqual(self.writes,[]);self.assertEqual(len(self.n.n.calls),1);self.assertEqual(self.n.n.calls[0][0],1)
    def test_no_direct_writer_stays_held(self):
        self.s.funcs.remove(self.n.funcs[-1]);self.arm();self.trend();self.no_calls();self.stopped()
    def test_unknown_primary_cooldown_stays_held(self):
        self.s.h[0]._name='unknown';self.arm();self.trend();self.no_calls();self.stopped()
    def test_duration_aux_alias_refused(self):
        self.n.auxdef.resource=self.s.h[1];self.arm();self.trend();self.no_calls();self.stopped()
    def test_duration_charge_alias_refused(self):
        self.n.add_charge();self.n.charge.ChargePoolHandle=self.s.h[1];self.arm();self.trend();self.no_calls();self.stopped()
    def test_duration_raw_mismatch_refused(self):
        f=self.n.funcs[0];old=getattr(f.Outer.ClassDefaultObject,f.Name)
        def read(p,h):return old(p,h)+(10. if h is self.s.h[1] else 0.)
        read.func=f;setattr(f.Outer.ClassDefaultObject,f.Name,read);self.arm();self.trend();self.no_calls();self.stopped()
    def test_cooldown_raw_mismatch_refused(self):
        f=self.n.funcs[0];old=getattr(f.Outer.ClassDefaultObject,f.Name)
        def read(p,h):return old(p,h)+(10. if h is self.s.h[0] else 0.)
        read.func=f;setattr(f.Outer.ClassDefaultObject,f.Name,read);self.arm();self.trend();self.no_calls();self.stopped()
    def test_cooldown_drift_fault(self):
        def effect(a):self.s.val[1]+=a/100.;self.s.val[0]+=.01
        self.effect=effect;self.arm();self.trend();self.assertTrue(self.m.automation_fault());self.assertEqual(len(self.writes),1)
    def test_aux_drift_fault(self):
        def effect(a):self.s.val[1]+=a/100.;self.n.values[self.n.aux._name]=.6
        self.effect=effect;self.arm();self.trend();self.assertTrue(self.m.automation_fault());self.assertEqual(len(self.writes),1)
    def test_charge_drift_fault(self):
        self.n.add_charge()
        def effect(a):self.s.val[1]+=a/100.;self.n.values[self.n.ch._name]=.6
        self.effect=effect;self.arm();self.trend();self.assertTrue(self.m.automation_fault());self.assertEqual(len(self.writes),1)
    def test_join_stops_before_dispatch(self):
        self.arm();self.s.advance(d=.79);self.s.b.f.players=2;self.s.advance(d=.78);self.no_calls();self.stopped()
    def test_reentrant_stop_no_dispatch(self):
        self.arm();self.s.advance(d=.79);self.read_effect=lambda *_:self.m.request_stop('reentrant');self.s.advance(d=.78);self.no_calls()
    def test_neutral_one_x(self):self.arm(rate=1.);self.trend();self.no_calls()
    def test_no_effect_no_retry(self):
        self.effect=lambda a:None;self.arm();self.trend();self.s.advance(d=.77);self.s.advance(d=.76);self.assertEqual(len(self.writes),1);self.stopped()
    def test_large_reset_not_natural_drain(self):
        self.arm();self.s.advance(d=.6);self.s.advance(d=.4);self.no_calls()
    def test_follow_keeps_primary_duration(self):
        self.arm(follow_skill_duration=True);self.trend();self.assertEqual(len(self.writes),1)
    def test_cooldown_maximum_drift_at_zero_fault(self):
        self.s.val[0]=0.
        self.arm();self.s.advance(d=.79)
        def effect(a):
            self.s.val[1]+=a/100.
            lease=self.m._automation_leases['skill_duration'];api=lease.api
            lease.api=(api[0],api[1],lambda ref,h:200. if h is self.s.h[0] else api[2](ref,h),api[3])
        self.effect=effect;self.s.advance(d=.78);self.assertEqual(len(self.writes),1);self.assertTrue(self.m.automation_fault())
    def test_duration_maximum_change_refuses(self):
        self.arm();self.s.advance(d=.79);lease=self.m._automation_leases['skill_duration'];a=lease.api
        lease.api=(a[0],lambda r,h:a[1](r,h)*2. if h is self.s.h[1] else a[1](r,h),lambda r,h:a[2](r,h)*2. if h is self.s.h[1] else a[2](r,h),a[3]);self.s.advance(d=.78);self.no_calls();self.stopped()
    def test_wrong_duration_handle_type(self):
        self.s.h[1]._type_handle=9;self.arm();self.trend();self.no_calls();self.stopped()
