"""Independent synthetic gadget/action skill damage lifecycle checks."""
import unittest
import test_blackboard_rewards as fixtures
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr,WrappedStruct


class CategoryDamageTests(unittest.TestCase):
    def setUp(self):
        f=self.f=fixtures.RewardTests();f.setUp();self.addCleanup(f.doCleanups)
        self.R=R=f.R
        actor=t('ActorContextResolver',R.ENGINE+'ActorContextResolver')
        et=t('GbxAttributeExpression',R.ENGINE+'GbxAttributeExpression')
        resolver=t('GbxExpressionValueResolver',R.ENGINE+'GbxExpressionValueResolver',p('Expression',R.S,Struct=et))
        self.formulas={};self.override={}
        for mode,(name,add,branches) in R.CATEGORY_DAMAGE.items():
            f.values[name]=('Float',1.)
            f.defs.definitions[name]=Node(Context=Node(_type=actor),Value=Node(_type=f.val,Variable=f.key(name)))
            self.formulas[add]=(name,None)
            for expression,peer in branches:
                f.values[peer]=('Float',1.25);self.formulas[expression]=(name,peer)
        for name in self.formulas:
            f.defs.definitions[name]=Node(Context=Node(_type=actor),Value=Node(_type=resolver,Expression=Node(_type=et)))
        self.binding=R.CategoryDamageBinding(f.fs,f.bound,lambda typ,Name:f.key(Name),FGbxDefPtr,f.defs,WrappedStruct)
        old=self.binding.calls['GetValueOfAttribute']
        def read(name,owner,default):
            if name in self.override:return self.override[name]
            if name in self.formulas:
                target,peer=self.formulas[name]
                return f.values.get(target,('Float',1.))[1]-1.+(f.values[peer][1] if peer else 0.)
            return old(name,owner,default)
        self.binding.calls['GetValueOfAttribute']=read
    def trial(self,mode='native_gadget_damage',scale=2.):
        f=self.f
        return self.R.CategoryDamageTrial(mode,scale,self.binding,lambda:(f.pc,f.pawn,f.state,f.ok),lambda o:lambda:o,lambda:f.time,lambda:f.tid,f.messages.append,lambda:f.permission)
    def cycle(self,mode,scale):
        f=self.f;l=self.trial(mode,scale);before=f.values.copy()
        self.assertTrue(l.begin(),f.messages);f.tick(l);self.assertEqual(l.phase,'active',f.messages)
        self.assertEqual(f.values[l.name],('Float',scale));self.assertEqual({k:v for k,v in f.values.items() if k!=l.name},{k:v for k,v in before.items() if k!=l.name})
        l.stop('off');f.tick(l);f.tick(l);self.assertEqual(l.phase,'done',f.messages);self.assertEqual(before,f.values)
        self.assertEqual([c[0] for c in f.calls],[l.name,l.name])
    def test_gadget_cycle(self):self.cycle('native_gadget_damage',2.)
    def test_action_skill_cycle(self):self.cycle('native_action_skill_damage',3.)
    def test_reduction_signed_additive(self):self.cycle('native_gadget_damage',.5)
    def test_missing_target_not_created(self):
        l=self.trial();del self.f.values[l.name];self.assertFalse(l.begin());self.assertFalse(self.f.calls)
    def test_wrong_type(self):
        l=self.trial();self.f.values[l.name]=('Int',1);self.assertFalse(l.begin());self.assertFalse(self.f.calls)
    def test_missing_branch(self):
        del self.f.defs.definitions['calc_caused_damage_turret_multiplier'];self.assertFalse(self.trial().begin());self.assertFalse(self.f.calls)
    def test_formula_mismatch(self):
        self.override['calc_caused_damage_action_skill_multiplier']=6.;self.assertFalse(self.trial('native_action_skill_damage').begin());self.assertFalse(self.f.calls)
    def test_nonresponsive_rollback(self):
        f=self.f;l=self.trial();self.assertTrue(l.begin());self.override['calc_caused_damage_gadget_additive']=0.;f.tick(l);self.assertTrue(l.fault);self.assertEqual(f.values[l.name][1],1.);self.assertEqual(len(f.calls),2)
    def test_peer_drift_rollback(self):
        f=self.f;l=self.trial();self.assertTrue(l.begin());f.tick(l);f.values['caused_damage_grenade_multiplier']=('Float',2.);f.tick(l);self.assertTrue(l.fault);self.assertEqual(f.values[l.name][1],1.);self.assertEqual(f.values['caused_damage_grenade_multiplier'][1],2.)
    def test_join_before_add(self):
        l=self.trial();self.assertTrue(l.begin());self.f.ok=False;self.f.tick(l);self.assertFalse(self.f.calls)
    def test_join_after_add(self):
        f=self.f;l=self.trial();self.assertTrue(l.begin());f.tick(l);f.ok=False;f.tick(l,permit=False);f.tick(l,permit=False);self.assertEqual(l.phase,'done');self.assertEqual(f.values[l.name][1],1.)
    def test_invalid_target(self):
        self.f.values['caused_damage_skill_multiplier']=('Float',.1);self.assertFalse(self.trial('native_action_skill_damage',.5).begin());self.assertFalse(self.f.calls)
    def test_wrong_scope(self):
        self.f.pc.Pawn=Node();self.assertFalse(self.trial().begin());self.assertFalse(self.f.calls)
    def test_ui_dispatch_keys(self):
        m=self.f.base.m;calls=[];m.begin_blackboard_reward=lambda *args:calls.append(args)
        for mode in self.R.CATEGORY_DAMAGE:m.execute_activation(mode,2.)
        self.assertEqual(calls,[(mode,2.) for mode in self.R.CATEGORY_DAMAGE]);self.assertFalse(m.CATEGORY_DAMAGE_KEYS & m.REWARD_KEYS)
