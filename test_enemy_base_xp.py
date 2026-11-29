"""Synthetic exact enemy base calculation event; no native award proof."""
import unittest
from test_contract_rewards import KillXPTests
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr

class Handle(Node):pass

class EnemyBaseXPTests(unittest.TestCase):
    def setUp(self):
        self.k=KillXPTests();self.k.setUp();self.addCleanup(self.k.doCleanups)
        f=self.f=self.k.f;C=self.C=f.C
        table=t('DataTableValueHandle','/Script/GbxEngine.DataTableValueHandle',p('DataTable','ZGbxDefPtrProperty'),p('RowName','ZNameProperty'),p('ColumnName','ZNameProperty'))
        init=t('GbxAttributeInit','/Script/GbxEngine.GbxAttributeInit',p('DataTableValue','ZStructProperty',Struct=table),p('attribute','ZGameDataHandleProperty'),p('constant','ZFloatProperty'),p('PostScale','ZFloatProperty'))
        fields=('Multiplier','Level','Power','Offset','Scalar')
        v=t('BalanceFormulaValueResolver','/Script/GbxGame.BalanceFormulaValueResolver',*(p(k,'ZStructProperty',Struct=init) for k in fields))
        dt=FGbxDefPtr.__new__(FGbxDefPtr);dt._name='None';dt._type=None
        self.value=Node(_type=v)
        for k,a,c in zip(fields,('None',C.ENEMY_XP_LEVEL,'None','None',C.ENEMY_XP_RANK),(8.,1.,1.,4.,0.)):
            setattr(self.value,k,Node(_type=init,constant=c,PostScale=1.,attribute=Handle(_name=a,_type_handle=0 if a=='None' else 9),DataTableValue=Node(_type=table,DataTable=dt,RowName='None',ColumnName='None')))
        f.attr.definitions[C.ENEMY_BASE_XP_NAME]=Node(Context=None,Value=self.value)
        ctx=t('ActorContextResolver','/Script/GbxEngine.ActorContextResolver')
        e=Node(Name='/Script/GbxGame.EBalanceValueType')
        lv=t('BalanceStateValueResolver','/Script/GbxGame.BalanceStateValueResolver',p('ValueToResolve','ZEnumProperty',Enum=e))
        f.attr.definitions[C.ENEMY_XP_LEVEL]=Node(Context=Node(_type=ctx),Value=Node(_type=lv,ValueToResolve=Node(name='ExperienceLevel')))
        f.attr.definitions[C.ENEMY_XP_RANK]=Node(Context=None,Value=Node(_type=t('GameplayTagBasedAttributeValueResolver','/Script/GbxGame.GameplayTagBasedAttributeValueResolver')))
        self.binding=C.EnemyBaseXPBinding(f.funcs,FGbxDefPtr,f.attr,Handle)
    def lane(self):
        f=self.f;return self.C.EnemyBaseXPTrial(2.,self.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self):
        l=self.lane();self.assertTrue(l.begin(),self.f.messages);return l
    def get(self,l,**kw):return self.f.pre(l,**({'name':self.C.ENEMY_BASE_XP_NAME,'owner':self.k.enemy}|kw))
    def event(self,l,**kw):return self.k.event(l,**kw)
    def test_distinct_base_calculation(self):
        l=self.start();self.assertIsNone(self.get(l));self.event(l);self.assertEqual(self.get(l),(self.f.hooks.Block,250.));self.k.post(l);self.assertIsNone(self.get(l));self.assertEqual(len(self.f.calls),1)
    def test_other_contexts_or_attributes_bypass(self):
        l=self.start();self.event(l)
        for owner in (self.f.pawn,self.f.pc,Node(),None):self.assertIsNone(self.get(l,owner=owner))
        for name in (self.C.KILL_NAME,self.C.DIFFICULTY_XP_NAME,self.C.ENEMY_XP_LEVEL,self.C.ENEMY_XP_RANK):self.assertIsNone(self.get(l,name=name))
        self.assertFalse(self.f.calls)
    def test_foreign_killer(self):
        l=self.start();self.event(l,killer=Node());self.assertIsNone(self.get(l));self.assertFalse(self.f.calls)
    def test_changed_dead_actor(self):
        l=self.start();self.event(l);self.k.enemy.HealthState.bCurrentlyDead=False;self.assertIsNone(self.get(l));self.assertFalse(self.f.calls)
    def test_mid_call_actor_state_change(self):
        l=self.start();self.event(l);self.f.on_call=lambda:setattr(self.k.enemy.HealthState,'bCurrentlyDead',False);self.assertEqual(self.get(l),(self.f.hooks.Block,125.));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_wrong_scalar_reference(self):
        self.value.Scalar.attribute._name='Att_Unexpected';self.assertFalse(self.lane().begin())
    def test_wrong_level_reference(self):
        self.value.Level.attribute._type_handle=10;self.assertFalse(self.lane().begin())
    def test_wrong_table(self):
        self.value.Level.DataTableValue.RowName='Unexpected';self.assertFalse(self.lane().begin())
    def test_formula_drift(self):
        l=self.start();self.event(l);self.value.Multiplier.constant=9.;self.assertIsNone(self.get(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_default_overflow_preserved(self):
        l=self.start();self.event(l);self.assertEqual(self.get(l,default=125.),(self.f.hooks.Block,125.));self.f.values[False]=90_000_000.;self.assertEqual(self.get(l),(self.f.hooks.Block,90_000_000.));self.assertEqual(l.count,0)
    def test_missing_post(self):
        l=self.start();self.event(l);self.f.now=.26;self.assertIsNone(self.get(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_activation_route(self):
        m=self.f.base.m;seen=[];m.begin_contract_reward=lambda *a:seen.append(a);m.execute_activation(m.ENEMY_BASE_XP_EVENT_KEY,2.);self.assertEqual(seen,[('EnemyBaseXP',2.)]);self.assertNotIn(m.ENEMY_BASE_XP_EVENT_KEY,m.REWARD_KEYS)
