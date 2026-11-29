"""Exact ordinary weapon status-effect DPS field, synthetic lifecycle only."""
import unittest
from test_combat_r13 import Combat, attr, desc, Node, typ
from test_combat_r31 import PersistentFire
from test_requested_damage import add_damage

KEY='weapon_status_damage'

def add_status(w, value=1.25):
    w.Class._path_name=lambda:'/Script/OakGame.OakWeapon'
    for fire in [b for b in w.behaviors if b.Class.Name=='WeaponBehavior_OakFire']:
        base=next(iter(fire.Class._superfields()))
        base._path_name=lambda:'/Script/GbxWeapon.WeaponBehavior_Fire'
    dps=attr(value);dps._type._path_name=lambda:'/Script/GbxCore.GbxAttributeFloat'
    chance=attr(1.);duration=attr(1.)
    data=Node(DPSApplicationModifier=dps,ChanceApplicationModifier=chance,DurationApplicationModifier=duration,
              _type=typ('OakStatusEffectModifierData_WeaponBehavior',desc('DPSApplicationModifier',dps._type)))
    data._type._path_name=lambda:'/Script/OakGame.OakStatusEffectModifierData_WeaponBehavior'
    base=typ('WeaponBehavior_StatusEffectModifier');base._path_name=lambda:'/Script/GbxWeapon.WeaponBehavior_StatusEffectModifier'
    cls=typ('WeaponBehavior_OakStatusEffectModifier',desc('StatusEffectModifierData',data._type),parents=(base,))
    cls._path_name=lambda:'/Script/OakGame.WeaponBehavior_OakStatusEffectModifier'
    b=Node(Name='UM0_StatusEffect',Class=cls,Outer=w,StatusEffectModifierData=data)
    w.behaviors.append(b)
    return b,dps,chance,duration

class WeaponStatusDamage(unittest.TestCase):
    def setUp(self):
        self.c=Combat();self.c.setUp();self.addCleanup(self.c.doCleanups)
        self.m=self.c.m;self.w=self.c.w
        self.b,self.dps,self.chance,self.duration=add_status(self.w)
        self.hit=add_damage(self.w.behaviors[0],100.)
    def apply(self,v):self.c.activate(KEY,v)
    def vals(self):return self.dps.Value,self.dps.BaseValue
    def test_cycle_and_peers(self):
        for v,e in [(2.,2.5),(.5,.625),(1.,1.25)]:
            self.apply(v);self.assertEqual(self.vals(),(e,e),self.c.b.report())
        self.assertFalse(self.chance.writes+self.duration.writes+self.hit.writes)
    def test_default_off(self):
        self.assertFalse(self.m.AUTO_OPTIONS[KEY].value);self.assertFalse(self.dps.writes)
    def test_wrong_path(self):
        self.b.Class._path_name=lambda:'/Script/Fake.WeaponBehavior_OakStatusEffectModifier';self.apply(2.);self.assertFalse(self.dps.writes)
    def test_wrong_inheritance(self):
        self.b.Class._superfields=lambda:iter(());self.apply(2.);self.assertFalse(self.dps.writes)
    def test_wrong_struct(self):
        self.b.StatusEffectModifierData._type._path_name=lambda:'/Script/OakGame.Other';self.apply(2.);self.assertFalse(self.dps.writes)
    def test_wrong_mode(self):
        self.b.Name='UM1_StatusEffect';self.apply(2.);self.assertFalse(self.dps.writes)
    def test_foreign_outer(self):
        self.b.Outer=Node();self.apply(2.);self.assertFalse(self.dps.writes)
    def test_ambiguous(self):
        add_status(self.w);self.apply(2.);self.assertFalse(self.dps.writes)
    def test_no_ordinary_witness(self):
        self.w.behaviors.remove(self.w.behaviors[1]);self.apply(2.);self.assertFalse(self.dps.writes)
    def test_zero_baseline(self):
        self.dps._values.update(Value=0.,BaseValue=0.);self.apply(2.);self.assertFalse(self.dps.writes)
    def test_bound(self):
        self.dps._values.update(Value=60.,BaseValue=60.);self.apply(2.);self.assertFalse(self.dps.writes)
    def test_join(self):
        self.apply(2.);self.c.b.f.players=2;self.m.monitor_tick();self.assertEqual(self.vals(),(1.25,1.25))
    def test_partial_rollback(self):
        self.dps.raise_after='BaseValue';self.apply(2.);self.assertEqual(self.vals(),(1.25,1.25))
    def test_foreign_drift(self):
        self.apply(2.);self.dps._values['Value']=3.;self.m.monitor_tick();self.assertTrue(self.m._controller.fault);self.assertEqual(self.dps.Value,3.)

class PersistentWeaponStatusDamage(unittest.TestCase):
    def setUp(self):
        self.c=PersistentFire();self.c.setUp();self.addCleanup(self.c.doCleanups)
        self.m=self.c.m;self.w=self.c.w;self.b,self.dps,_,_=add_status(self.w)
    def test_swap(self):
        self.c.arm(**{KEY:2.,'jump':1.5});self.assertEqual(self.dps.Value,2.5)
        other=self.c.r.c.weapon(attr(5.),attr(3.),attr(.5));_,d,_,_=add_status(other,2.)
        self.w.CurrentState='Inactive';self.c.r.p.ActiveWeapons.Slots.append(self.c.r.c.slot(other));self.c.tick(5)
        self.assertEqual(self.dps.Value,1.25);self.assertEqual(d.Value,4.);self.assertIn('jump',self.m._controller.records)
        self.m.set_auto_setting(self.m.auto_master,False);self.c.tick();self.assertEqual(d.Value,2.)
    def test_busy_update_wait(self):
        self.c.arm(**{KEY:2.});self.w.CurrentState='Firing';self.m.apply({KEY:3.});self.c.tick(2);self.assertEqual(self.dps.Value,2.5)
        self.w.CurrentState='Active';self.c.tick(2);self.assertEqual(self.dps.Value,3.75)
    def test_unsupported_wait(self):
        self.w.behaviors.remove(self.b);self.c.arm(**{KEY:2.,'jump':1.5});self.assertFalse(self.dps.writes);self.assertIn('jump',self.m._controller.records);self.assertFalse(self.m._auto_blocked)
