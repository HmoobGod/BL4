"""Synthetic mission base calculations; no native award proof."""
import unittest
from test_contract_rewards import ContractRewardTests
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr

class Handle(Node): pass

class MissionTableTests(unittest.TestCase):
    def setUp(self):
        f=self.f=ContractRewardTests();f.setUp();self.addCleanup(f.doCleanups);C=self.C=f.C
        tt=t('GbxUEDataTableDef','/Script/GbxEngine.GbxUEDataTableDef');tt.definitions={'Table_MissionReward':Node(Context=None,Value=None)}
        self.dt=FGbxDefPtr('Table_MissionReward',tt)
        h=t('DataTableValueHandle','/Script/GbxEngine.DataTableValueHandle',p('DataTable','ZGbxDefPtrProperty'),p('RowName','ZNameProperty'),p('ColumnName','ZNameProperty'))
        i=t('GbxAttributeInit','/Script/GbxEngine.GbxAttributeInit',p('DataTableValue','ZStructProperty',Struct=h),p('attribute','ZGameDataHandleProperty'),p('constant','ZFloatProperty'),p('PostScale','ZFloatProperty'))
        v=t('GbxConstantAttributeValueResolver','/Script/GbxEngine.GbxConstantAttributeValueResolver',p('AttributeInit','ZStructProperty',Struct=i))
        for n,(r,c) in C.MISSION_DEFS.items():
            f.attr.definitions[n]=Node(Context=None,Value=Node(_type=v,AttributeInit=Node(_type=i,constant=0.,PostScale=1.,attribute=Handle(_name='None',_type_handle=0),DataTableValue=Node(_type=h,DataTable=self.dt,RowName=r,ColumnName=c))))
        self.binding=C.MissionTableBinding(f.funcs,FGbxDefPtr,f.attr,Handle)
        self.name='Att_Reward_MainMission_Experience_Medium'
    def lane(self,kind='Experience'):
        f=self.f;return self.C.MissionTableTrial(kind,2.,self.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self,kind='Experience'):
        l=self.lane(kind);self.assertTrue(l.begin(),self.f.messages);return l
    def get(self,l,**kw):return self.f.pre(l,**({'name':self.name}|kw))
    def init(self):return self.f.attr.definitions[self.name].Value.AttributeInit
    def test_all_xp_categories(self):
        l=self.start();self.assertEqual(len(l.names),15)
        for n in l.names:self.assertEqual(self.get(l,name=n),(self.f.hooks.Block,250.))
    def test_eridium_independent(self):
        l=self.start('Eridium');self.assertIsNone(self.get(l));self.assertEqual(len(l.names),15)
        for n in l.names:self.assertEqual(self.get(l,name=n,integer=True),(self.f.hooks.Block,250))
    def test_wrong_row_holds(self):
        self.init().DataTableValue.RowName='Side_Experience';self.assertFalse(self.lane().begin())
    def test_wrong_column_holds(self):
        self.init().DataTableValue.ColumnName='Medium';self.assertFalse(self.lane().begin())
    def test_wrong_table_holds(self):
        self.dt._name='Table_ContractRewards';self.assertFalse(self.lane().begin())
    def test_nested_attribute_holds(self):
        self.init().attribute._name='Att_Unexpected';self.assertFalse(self.lane().begin())
    def test_context_resolver_holds(self):
        self.f.attr.definitions[self.name].Context=Node(_type=Node());self.assertFalse(self.lane().begin())
    def test_foreign_and_contract_bypass(self):
        l=self.start();self.assertIsNone(self.get(l,owner=Node()));self.assertIsNone(self.get(l,owner=None));self.assertIsNone(self.get(l,name='Att_Reward_Contract_Experience_Medium'));self.assertFalse(self.f.calls)
    def test_definition_drift_inert(self):
        l=self.start();self.init().PostScale=3.;self.assertIsNone(self.get(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_mid_call_drift_native(self):
        l=self.start();self.f.on_call=lambda:setattr(self.init(),'PostScale',2.);self.assertEqual(self.get(l),(self.f.hooks.Block,125.));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_default_and_deadline(self):
        l=self.start();self.assertEqual(self.get(l,default=125.),(self.f.hooks.Block,125.));self.f.now=30.;self.assertIsNone(self.get(l));l.tick();self.assertFalse(self.f.hooks.entries)
    def test_activation_route(self):
        m=self.f.base.m;seen=[];m.begin_contract_reward=lambda *a:seen.append(a);m.execute_activation('mission_table_xp',2.);m.execute_activation('mission_table_eridium',3.);self.assertEqual(seen,[('MissionExperience',2.),('MissionEridium',3.)])
