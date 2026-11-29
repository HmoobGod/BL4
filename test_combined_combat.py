"""Native-shaped integration for all selected actor combat categories (not live gameplay)."""
import sys
import threading
from unittest.mock import patch
from test_passive_skill_damage import PassiveSkillDamage
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr,WrappedStruct

class CombinedCombatTests(PassiveSkillDamage):
    def setUp(self):
        super().setUp();f=self.f;R=self.R;m=self.m
        actor=t('ActorContextResolver',R.ENGINE+'ActorContextResolver')
        et=t('GbxAttributeExpression',R.ENGINE+'GbxAttributeExpression')
        resolver=t('GbxExpressionValueResolver',R.ENGINE+'GbxExpressionValueResolver',p('Expression',R.S,Struct=et))
        for key in (R.GUN_KEY,R.MELEE_KEY):
            f.values[key]=('Float',1.)
            f.defs.definitions[key]=Node(Context=Node(_type=actor),Value=Node(_type=f.val,Variable=f.key(key)))
        self.formulas[R.GUN_ADDITIVE]=(R.GUN_KEY,None)
        for family in R.GUN_FAMILIES:
            peer='caused_damage_'+family+'_multiplier';f.values[peer]=('Float',1.25)
            self.formulas['calc_'+peer]=(R.GUN_KEY,peer)
        f.values[R.MELEE_PEER]=('Float',1.5)
        self.formulas[R.MELEE_FORMULA]=(R.MELEE_KEY,R.MELEE_PEER)
        for name in (R.GUN_ADDITIVE,*(f'calc_caused_damage_{kind}_multiplier' for kind in R.GUN_FAMILIES),R.MELEE_FORMULA):
            f.defs.definitions[name]=Node(Context=Node(_type=actor),Value=Node(_type=resolver,Expression=Node(_type=et)))
        old=self.binding.calls['GetValueOfAttribute']
        self.binding=R.CombinedCombatBinding(f.fs,f.bound,lambda typ,Name:f.key(Name),FGbxDefPtr,f.defs,WrappedStruct)
        self.binding.calls['GetValueOfAttribute']=old
        m.GUN_ACTOR_BACKEND.value=True;m.AUTO_OPTIONS['damage'].value=True;m.PASSIVE_CATEGORY.value=True
        m.NATIVE_AUTO_OPTIONS[m.MELEE_LANE].value=True;m.NATIVE_RATE_OPTIONS['melee'].value=3.

    def group(self,scale=2.,include=True,gun=True,melee=3.):
        f=self.f
        return self.R.SessionCategoryDamage(scale,self.binding,lambda:(f.pc,f.pawn,f.state,f.ok),lambda o:lambda:o,lambda:f.time,lambda:f.tid,f.messages.append,lambda:f.permission,include_passive=include,include_gun=gun,melee_scale=melee)

    def combat_keys(self):return (*self.keys(),self.R.PASSIVE_KEY,self.R.GUN_KEY,self.R.MELEE_KEY)
    def combat_values(self):return tuple(self.f.values[k][1] for k in self.combat_keys())
    def assert_active(self,g,values=(2.,2.,2.,2.,3.)):
        self.assertEqual(g.phase,'active',self.f.messages);self.assertEqual(self.combat_values(),values)
    def start_group(self,g):
        self.assertTrue(g.begin(),self.f.messages);self.assertFalse(self.f.calls);self.tick(g);self.assert_active(g)
    def test_all_five_independent_scaling_and_restoration(self):
        f=self.f;before=f.values.copy();g=self.group();self.start_group(g);self.tick(g,dt=120.)
        self.assert_active(g);self.assertEqual([c[0] for c in f.calls],list(self.combat_keys()))
        g.stop('off');self.tick(g);self.tick(g);self.assertEqual(g.phase,'done');self.assertEqual(before,f.values)
        self.assertEqual([c[0] for c in f.calls],list(self.combat_keys())+list(reversed(self.combat_keys())))
    def test_melee_reduction_separate_from_damage(self):
        g=self.group(melee=.5);self.assertTrue(g.begin());self.tick(g);self.assert_active(g,(2.,2.,2.,2.,.5))
        g.stop('off');self.tick(g);self.tick(g);self.assertEqual(self.combat_values(),(1.,)*5)
    def test_passive_fallback_does_not_drop_required_gun_or_melee(self):
        self.override[self.R.PASSIVE_MAIN]=99.;g=self.group();self.assertTrue(g.begin(),self.f.messages)
        self.assertEqual(len(g.children),4);self.assertTrue(all(self.R.PASSIVE_KEY in c.peer_names() for c in g.children))
        self.tick(g);self.assert_active(g,(2.,2.,1.,2.,3.));g.stop('off');self.tick(g);self.tick(g);self.assertEqual(self.combat_values(),(1.,)*5)
    def test_required_gun_missing_no_dispatch(self):
        del self.f.defs.definitions['calc_caused_damage_pistol_multiplier'];g=self.group();self.assertFalse(g.begin());self.assertFalse(self.f.calls);self.assertIsNone(g.record)
    def test_required_melee_missing_no_dispatch(self):
        del self.f.values[self.R.MELEE_KEY];g=self.group();self.assertFalse(g.begin());self.assertFalse(self.f.calls);self.assertIsNone(g.record)
    def test_cross_lane_expression_alias_no_dispatch(self):
        # Distinct named definitions must not resolve to one native identity.
        self.f.defs.definitions[self.R.MELEE_FORMULA]=self.f.defs.definitions['calc_caused_damage_pistol_multiplier']
        g=self.group();self.assertFalse(g.begin());self.assertFalse(self.f.calls)
    def test_late_melee_dispatch_fault_restores_all(self):
        R=self.R;g=self.group();self.assertTrue(g.begin());old=self.binding.write
        def write(name,owner,value,key):
            old(name,owner,value,key)
            if name==R.MELEE_KEY:
                if value==3.:self.override[R.MELEE_FORMULA]=99.
                else:self.override.pop(R.MELEE_FORMULA,None)
        self.binding.write=write;self.tick(g);self.tick(g);self.assertTrue(g.fault);self.assertEqual(self.combat_values(),(1.,)*5)
    def test_external_normal_damage_drift_is_not_overwritten(self):
        R=self.R;g=self.group();self.start_group(g);self.f.values['caused_damage_normal_multiplier']=('Float',2.)
        self.tick(g);self.tick(g);self.assertTrue(g.fault);self.assertEqual(self.combat_values(),(1.,)*5);self.assertEqual(self.f.values['caused_damage_normal_multiplier'][1],2.)
    def test_foreign_owned_gun_drift_is_not_overwritten(self):
        g=self.group();self.start_group(g);self.f.values[self.R.GUN_KEY]=('Float',7.);self.tick(g);self.tick(g)
        self.assertTrue(g.fault);self.assertEqual(self.combat_values(),(1.,1.,1.,7.,1.))
    def test_join_drains_all_five(self):
        g=self.group();self.start_group(g);self.f.ok=False;self.f.permission=False;self.tick(g,False);self.tick(g,False)
        self.assertEqual(g.phase,'done');self.assertEqual(self.combat_values(),(1.,)*5)
    def test_combined_cash_retains_order(self):
        c,g=self.pair(False);self.assert_active(g);self.advance();self.m.NATIVE_AUTO_OPTIONS[self.ck].value=False
        self.advance();self.assertEqual((c.phase,g.phase),('active','verify'));self.assertEqual(self.combat_values(),(1.,)*5)
        self.assertEqual(self.f.values[self.generic][1],3.);self.advance();self.advance();self.assertEqual((c.phase,g.phase),('done','done'))
        self.assertEqual([x[0] for x in self.f.calls],[self.generic,*self.combat_keys(),*reversed(self.combat_keys()),self.generic])
    def test_membership_toggle_drains_group_and_no_standalone_rearm(self):
        c,g=self.pair();self.assert_active(g);self.m.NATIVE_AUTO_OPTIONS[self.m.MELEE_LANE].value=False;self.advance()
        self.assertEqual(g.phase,'verify');self.advance();self.assertEqual(g.phase,'done');self.assertEqual(c.phase,'active')
        self.assertEqual(self.combat_values(),(1.,)*5);self.assertTrue({self.m.ACTOR_GUN_LANE,self.m.MELEE_LANE,self.dk}<=self.m._automation_attempted)
    def test_melee_selection_change_drains_group(self):
        c,g=self.pair();self.m.NATIVE_RATE_OPTIONS['melee'].value=4.;self.advance();self.assertEqual(g.phase,'verify')
        self.advance();self.assertEqual(g.phase,'done');self.assertEqual(c.phase,'active');self.assertEqual(self.combat_values(),(1.,)*5)
    def test_group_waits_for_existing_standalone_receipt(self):
        m=self.m;m.NATIVE_AUTO_OPTIONS[self.ck].value=False
        for k in (m.ACTOR_GUN_LANE,m.MELEE_LANE):
            m._automation_leases[k]=Node(record=object());self.assertFalse(m.native_rate_allowed(self.dk,2.));self.assertFalse(m.native_rate_allowed(k,2.));m._automation_leases.clear()
        self.assertTrue(m.native_rate_allowed(self.dk,2.))
    def test_real_factory_captures_membership_and_permission(self):
        m=self.m;f=self.f;sdk=Node();mock=patch.dict(sys.modules,{'unrealsdk':sdk});mock.start();self.addCleanup(mock.stop)
        m.NATIVE_AUTO_OPTIONS[self.ck].value=False
        sdk.find_all=lambda cls,exact=False: [f.defs] if cls=='ScriptStruct' else f.fs
        sdk.unreal=Node(FGbxDefPtr=FGbxDefPtr,WrappedStruct=WrappedStruct,WeakPointer=lambda o:lambda:o)
        sdk.make_struct=lambda typ,Name:f.key(Name)
        def bound(fs,path,sig):
            n=path.rsplit(':',1)[1]
            return self.binding.calls[n]
        m.loot_bound=bound;m.current_session=lambda s:(f.pc,f.pawn,f.state,f.ok);m._monitor_thread=threading.get_ident()
        g=m.make_session_categories('scope',2.);self.assertTrue(g.include_gun);self.assertTrue(g.include_passive);self.assertEqual(g.melee_scale,3.)
        for child in g.children:child.clock=lambda:f.time
        m._automation_leases[self.dk]=g;m._automation_attempted.add(self.dk)
        self.assertTrue(g.begin(),f.messages);self.tick(g);self.assert_active(g)
        m.GUN_ACTOR_BACKEND.value=False;self.assertNotIn('damage',m.auto_desired());self.advance();self.advance();self.assertEqual(g.phase,'done');self.assertEqual(self.combat_values(),(1.,)*5)
    def test_gun_only_addition_keeps_melee_unmodified(self):
        g=self.group(include=False,melee=None);self.assertTrue(g.begin());self.tick(g);self.assert_active(g,(2.,2.,1.,2.,1.));g.stop('off');self.tick(g);self.tick(g);self.assertEqual(self.combat_values(),(1.,)*5)
    def test_melee_only_addition_keeps_gun_unmodified(self):
        g=self.group(include=False,gun=False);self.assertTrue(g.begin());self.tick(g);self.assert_active(g,(2.,2.,1.,1.,3.));g.stop('off');self.tick(g);self.tick(g);self.assertEqual(self.combat_values(),(1.,)*5)
    def test_primary_cash_combined_and_category_only_disable(self):
        c,g=self.pair(True);self.assert_active(g);self.m.NATIVE_AUTO_OPTIONS[self.dk].value=False;self.advance();self.advance()
        self.assertEqual((c.phase,g.phase),('active','done'));self.assertEqual(self.f.values[self.primary][1],4.);self.assertEqual(self.combat_values(),(1.,)*5)
    def test_explicit_retoggle_cannot_cancel_group_restore(self):
        c,g=self.pair();m=self.m;flag=m.NATIVE_AUTO_OPTIONS[m.MELEE_LANE]
        m.set_feature_enabled(flag,False);self.assertTrue(g.stop_requested);m.set_feature_enabled(flag,True);self.assertTrue(g.stop_requested)
        self.advance();self.advance();self.assertEqual((c.phase,g.phase),('active','done'));self.assertEqual(self.combat_values(),(1.,)*5)
        self.assertIn(m.MELEE_LANE,m._automation_attempted)
    def test_backend_switch_waits_for_grouped_gun_restore(self):
        c,g=self.pair();m=self.m;m.AUTO_OPTIONS['damage'].value=False
        m.set_auto_setting(m.GUN_ACTOR_BACKEND,False);self.assertTrue(m.GUN_ACTOR_BACKEND.value)
        self.advance();self.advance();self.assertEqual(g.phase,'done');m.set_auto_setting(m.GUN_ACTOR_BACKEND,False);self.assertFalse(m.GUN_ACTOR_BACKEND.value)
