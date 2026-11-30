"""Native charge-time modifier tests using synthetic SDK reflection only."""
import unittest
from test_native_weapon_damage import NativeWeaponDamageTests
from test_native_resource_rates import Modifier, Result, WrappedStruct
from test_combat_r13 import Node, attr, desc
from test_double_jump_r52 import p,t

class NativeChargeTests(unittest.TestCase):
    def setUp(self):
        self.f=NativeWeaponDamageTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f;self.R=f.R;self.w=f.w;self.a=attr(2.);self.calls=[];self.override=None
        self.enum=t('EWeaponChargeState','/Script/OakGame.EWeaponChargeState')
        self.cls=t('WeaponBehavior_Charge',self.R.WEAPON_CHARGE,desc('ChargeTime',self.a._type),p('ChargeState','ZEnumProperty',Enum=self.enum))
        self.b=Node(Name='UM0_Charge',Class=self.cls,Outer=self.w,ChargeTime=self.a,ChargeState=Node(name='None'),NumStackCharges=0,MaxChargeStack=1)
        self.w.behaviors.append(self.b)
        row=f.n.attr.definitions['weapon_charge_time'];row.Context=Node(_type=f.ctx._type,BehaviorTypeToFurtherResolveTo=self.cls,usemodebitmask=0)
        self.row=row
        f.binding.calls.update(GetValueOfAttribute=self.get,AddModifierToGbxAttribute=self.add,RemoveAttributeModifier=self.remove)
        self.lane=self.make(2.)
    def make(self,selection):
        from bl4_custom_foundation.native_weapon_damage import make_charge_trial
        f=self.f
        return make_charge_trial(f.binding,lambda:(f.pc,f.pawn,f.n.world,f.ok),lambda o:lambda:o,lambda:f.n.now,lambda:f.n.tid,f.n.msg.append,lambda:f.allowed,selection)
    def get(self,name,obj,default):
        self.assertEqual(name,'weapon_charge_time');self.assertIs(obj,self.w)
        return self.a.Value if self.override is None else self.override
    def add(self,d,obj,m,amount,refresh,result):
        self.assertEqual(d._name,'weapon_charge_time');self.assertIs(obj,self.w);self.assertEqual(m,Modifier.ScaleMultiply)
        self.calls.append(('add',amount));self.a._values['Value']*=amount
        return WrappedStruct(_type=self.f.n.handle_type),d,Result.Success
    def remove(self,h):
        self.calls.append(('remove',));self.a._values['Value']=2.
        return True,WrappedStruct(_type=self.f.n.handle_type)
    def tick(self,dt=.3):self.f.n.now+=dt;self.lane.tick(True)
    def start(self):
        self.assertTrue(self.lane.begin(),self.f.n.msg);self.tick();self.assertEqual(self.lane.phase,'active',self.f.n.msg)
    def finish(self):
        self.tick();self.tick();self.assertEqual(self.lane.phase,'done',self.f.n.msg)
        self.assertEqual((self.a.Value,self.a.BaseValue),(2.,2.));self.assertEqual(self.a.writes,[]);self.assertEqual(self.f.c.fire.Value,8.)
    def test_charge_speed_and_natural_charge(self):
        self.start();self.assertEqual(self.a.Value,1.);self.b.ChargeState=Node(name='Charging');self.b.NumStackCharges=1;self.w.CurrentState='Firing';self.tick();self.assertEqual(self.lane.phase,'active');self.lane.stop('test');self.finish();self.assertEqual(self.b.NumStackCharges,1);self.assertEqual(self.calls,[('add',.5),('remove',)])
    def test_slow_charge(self):
        self.lane=self.make(.5);self.start();self.assertEqual(self.a.Value,4.);self.lane.stop('test');self.finish()
    def test_no_active_charge_admission(self):
        self.b.ChargeState=Node(name='Charging');self.assertFalse(self.lane.begin());self.assertFalse(self.calls)
    def test_late_charge_reject(self):
        self.assertTrue(self.lane.begin());self.b.ChargeState=Node(name='Charged');self.tick();self.assertFalse(self.calls)
    def test_wrong_charge_enum(self):
        self.enum._path_name=lambda:'wrong';self.assertFalse(self.lane.begin());self.assertFalse(self.calls)
    def test_multiple_charge_behaviors(self):
        self.w.behaviors.append(Node(Name='UM1_Charge',Class=self.cls,Outer=self.w));self.assertFalse(self.lane.begin());self.assertFalse(self.calls)
    def test_wrong_native_readback(self):
        self.override=3.;self.assertFalse(self.lane.begin());self.assertFalse(self.calls)
    def test_unequal_base(self):
        self.a._values['BaseValue']=3.;self.assertFalse(self.lane.begin());self.assertFalse(self.calls)
    def test_mode_change_cleanup(self):
        self.start();self.w.CurrentUseModeIndex=1;self.finish()
    def test_permission_loss_cleanup(self):
        self.start();self.f.ok=False;self.finish()
    def test_native_route(self):
        m=self.f.n.base.m;calls=[];m.begin_blackboard_reward=lambda *a:calls.append(a);m.execute_activation(m.CHARGE_TRIAL_KEY,2.);self.assertEqual(calls,[(m.CHARGE_TRIAL_KEY,2.)]);self.assertNotIn(m.CHARGE_TRIAL_KEY,m.AUTO_OPTIONS)
    def test_subclass_alias_rejected(self):
        cls=t('OtherCharge','/Script/OakGame.OtherCharge');cls._superfields=lambda:iter((self.cls,))
        self.w.behaviors.append(Node(Name='UM1_Charge',Class=cls,Outer=self.w));self.assertFalse(self.lane.begin());self.assertFalse(self.calls)
    def test_excessive_baseline_refused(self):
        self.a._values.update(Value=80.,BaseValue=80.);self.assertFalse(self.lane.begin());self.assertFalse(self.calls)
