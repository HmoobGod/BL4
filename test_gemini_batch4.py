"""Adapted Gemini Batch 4 fixtures and integration checks, synthetic only."""
import unittest
from test_foundation import Test
from test_combat_r13 import Node, desc, arraydesc
from test_double_jump_r52 import p,t
from test_blackboard_rewards import RewardTests
from test_native_resource_rates import NativeRateTests

class TestGeminiBatch4(unittest.TestCase):
    def setUp(self):
        self.base=Test(); self.base.setUp(); self.addCleanup(self.base.tearDown)
        from bl4_custom_foundation import xp_telemetry,eridium_consumer,skill_rate_compat,luck_category_expansion
        self.x,self.e,self.s,self.l=xp_telemetry,eridium_consumer,skill_rate_compat,luck_category_expansion
    def tracks(self):
        token=t('SName','/Fixture.SName'); entry=t('PlayerExperienceState',self.x.ENTRY,desc('ExperienceId',token),p('ExperienceLevel','ZIntProperty'),p('ExperiencePoints','ZUInt64Property'),p('bIsUnlocked','ZBoolProperty'))
        def row(n,l,x):return Node(_type=entry,ExperienceId=Node(_type=token,decoded=n),ExperienceLevel=l,ExperiencePoints=x,bIsUnlocked=True)
        return Node(Class=t('OakPlayerState',self.x.PLAYER,arraydesc('ExperienceState',desc('inner',entry))),ExperienceState=[row('Character',10,5000),row('Specialization',2,1200)])
    def observer(self,ps):
        pc,pawn,world=Node(PlayerState=ps),Node(),Node();scope=[pc,pawn,world,True]
        o=self.x.XpTelemetryObserver(lambda o:lambda:o,lambda v:v.decoded);o.arm(lambda:scope,0.)
        return o,scope
    def test_xp_telemetry_tracks_character_and_specialization_deltas(self):
        ps=self.tracks();o,scope=self.observer(ps);ps.ExperienceState[0].ExperiencePoints+=450;ps.ExperienceState[1].ExperiencePoints+=150
        self.assertEqual(o.poll(lambda:scope,1.),((1.,'Character',0,450),(1.,'Specialization',0,150)))
    def test_xp_telemetry_rejects_duplicate_track_and_resets_on_session_change(self):
        ps=self.tracks();o,scope=self.observer(ps);scope[1]=Node();self.assertEqual(o.poll(lambda:scope,1.),());self.assertFalse(o.active)
        ps.ExperienceState[1].ExperienceId.decoded='character'
        with self.assertRaises(ValueError):self.x.snapshot_experience_tracks(ps,lambda v:v.decoded)
    def test_xp_rejects_regression_and_clock_reversal(self):
        ps=self.tracks();o,scope=self.observer(ps);ps.ExperienceState[0].ExperiencePoints-=1;self.assertEqual(o.poll(lambda:scope,1.),());self.assertFalse(o.active)
        o.arm(lambda:scope,5.);self.assertEqual(o.poll(lambda:scope,4.),());self.assertFalse(o.active)
    def test_eridium_formula_witness_and_cash_isolation(self):
        f=self.e.validate_eridium_formula_witness;self.assertEqual(f(3,3,1,1,40,40),(3,3,1,40))
        for args in ((3,1,1,1,40,40),(3,3,1,3,40,40),(3,3,1,1,40,41),(3,3,1,1,None,None)):
            with self.assertRaises(ValueError):f(*args)
    def test_currency_balance_isolation_diff(self):
        token=t('SToken','/Fixture.SToken');entry=t('GbxCurrency','/Script/GbxGame.GbxCurrency',desc('type',token),p('Amount','ZUInt64Property'))
        def row(n,a):return Node(_type=entry,type=Node(_type=token,decoded=n),Amount=a)
        m=Node(Class=t('GbxCurrencyManager','/Script/GbxGame.GbxCurrencyManager',arraydesc('currencies',desc('inner',entry))),currencies=[row('Cash',1000),row('Eridium',50)])
        snap=lambda:self.e.extract_currency_balances(m,lambda v:v.decoded)
        before=snap();m.currencies[1].Amount=55;self.assertEqual(self.e.diff_currency_balances(before,snap(),'Eridium'),(5,{}))
        m.currencies[0].Amount=1001;self.assertEqual(self.e.diff_currency_balances(before,snap(),'Eridium'),(5,{'Cash':1}))
        m.currencies[1].type.decoded='cash';self.assertRaises(ValueError,snap)
        self.assertRaises(ValueError,self.e.diff_currency_balances,{'Cash':1,'cash':2},{'Cash':1},'Cash')
    def test_skill_rate_compat_and_duration_parsed_path(self):
        from bl4_custom_foundation import native_resource_rates as R
        for spec,mode in zip(self.s.NAMED_SKILL_RATE_SPECS,(R.CONTAGION_MODE,R.FORGE_MODE),strict=True):
            self.assertEqual((spec.attribute_name,spec.expected_property,spec.resource_name),(R.TARGETS[mode][0],R.TARGETS[mode][1],R.TARGETS[mode][3]));self.assertIsNotNone(self.s.match_named_skill_spec(spec.resource_name,spec.excluded_aux_resources))
        self.assertFalse(self.s.diagnose_duration_parsed_path(('MaxValue',),True)[0]);self.assertTrue(self.s.diagnose_duration_parsed_path(('ConsumptionRate',),True)[0]);self.assertFalse(self.s.diagnose_duration_parsed_path(('ConsumptionRate',''),True)[0]);self.assertFalse(self.s.diagnose_duration_parsed_path(('ConsumptionRate',),1)[0])
    def test_luck_category_expansion_classifier(self):
        def row(n,c='ModifiableAttribute',m='ScaleMultiply',v=1.):return dict(name=n,category_type=c,modifier_type=m,value=v,base_value=1.)
        rows=[row('LuckCategory_Gear'),row('Formula','Formula'),row('Add',m='PostAdd'),row('Drift',v=2.)];r=self.l.classify_luck_category_rows(rows)
        self.assertEqual(r['scale_candidates'],('LuckCategory_Gear',));self.assertEqual(r['formula_readonly'],('Formula',));self.assertEqual(len(r['rejected']),2)
        rows.append(row('luckcategory_gear'));self.assertFalse(self.l.classify_luck_category_rows(rows)['scale_candidates'])

class EridiumWitnessTests(RewardTests):
    def make_trial(self):
        r=self.R; b=self.binding; self.cash=2.;self.expr=lambda:self.values[r.TARGETS['progress_eridium']][1];self.cash_expr=40.
        b.formula=lambda pawn:('key',self.expr(),self.cash,self.cash_expr)
        return r.EridiumFormulaTrial('progress_eridium',2.,b,lambda:(self.pc,self.pawn,self.state,self.ok),lambda o:lambda:o,lambda:self.time,lambda:self.tid,self.messages.append,lambda:self.permission)
    def test_formula_full_cycle(self):
        l=self.make_trial();self.assertTrue(l.begin());self.tick(l);self.assertEqual(l.phase,'active');l.stop('test');self.tick(l);self.tick(l);self.assertEqual(l.phase,'done');self.assertEqual(len(self.calls),2)
    def test_missing_formula_preflight(self):
        l=self.make_trial();self.expr=lambda:0.;self.assertFalse(l.begin());self.assertFalse(self.calls)
    def test_cash_coupling_restores_owned_entry(self):
        l=self.make_trial();self.assertTrue(l.begin());self.tick(l);self.cash_expr=41.;self.tick(l);self.assertTrue(l.fault);self.assertEqual(self.values[l.name],('Float',3.));self.assertEqual(len(self.calls),2)
    def test_formula_disagreement_restores_entry(self):
        l=self.make_trial();self.assertTrue(l.begin());self.expr=lambda:3.;self.tick(l);self.assertTrue(l.fault);self.assertEqual(self.values[l.name],('Float',3.));self.assertEqual(len(self.calls),2)
    def test_formula_read_loss_restores_entry(self):
        l=self.make_trial();self.assertTrue(l.begin());self.tick(l);self.binding.formula=lambda pawn:None;self.tick(l);self.assertTrue(l.fault);self.assertEqual(self.values[l.name],('Float',3.));self.assertEqual(len(self.calls),2)
    def native_trial(self):
        from test_native_resource_rates import FGbxDefPtr,WrappedStruct
        r=self.R; et=t('GbxAttributeExpression',r.ENGINE+'GbxAttributeExpression')
        actor=t('ActorContextResolver',r.ENGINE+'ActorContextResolver');resolver=t('GbxExpressionValueResolver',r.ENGINE+'GbxExpressionValueResolver',desc('Expression',et))
        for name in ('calc_eridium_pickup','calc_cash_pickup'):
            self.defs.definitions[name]=Node(Context=Node(_type=actor),Value=Node(_type=resolver,Expression=Node(_type=et)))
        b=r.EridiumFormulaBinding(self.fs,self.bound,lambda typ,Name:self.key(Name),FGbxDefPtr,self.defs,WrappedStruct)
        original=b.calls['GetValueOfAttribute']
        b.calls['GetValueOfAttribute']=lambda k,pawn,default: self.values[r.TARGETS['progress_eridium']][1] if k=='calc_eridium_pickup' else 40. if k=='calc_cash_pickup' else original(k,pawn,default)
        return r.EridiumFormulaTrial('progress_eridium',2.,b,lambda:(self.pc,self.pawn,self.state,self.ok),lambda o:lambda:o,lambda:self.time,lambda:self.tid,self.messages.append,lambda:self.permission)
    def test_real_binding_cycle(self):
        l=self.native_trial();self.assertTrue(l.begin(),self.messages);self.tick(l);self.assertEqual(l.phase,'active',self.messages);l.stop('test');self.tick(l);self.tick(l);self.assertEqual(l.phase,'done',self.messages);self.assertEqual(len(self.calls),2)
    def test_wrong_expression_resolver_rejected(self):
        l=self.native_trial();self.defs.definitions['calc_cash_pickup'].Value._type=t('Wrong','/Script/Fixture.Wrong');self.assertFalse(l.begin());self.assertFalse(self.calls)
