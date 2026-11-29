"""Synthetic native-shaped passive skill formula integration, not gameplay evidence."""
import unittest
from test_cash_category_integration import CashCategoryIntegration
from test_combat_r13 import Node
from test_double_jump_r52 import p,t

class PassiveSkillDamage(CashCategoryIntegration):
    def setUp(self):
        super().setUp(); f=self.f;R=self.R
        actor=t('ActorContextResolver',R.ENGINE+'ActorContextResolver')
        et=t('GbxAttributeExpression',R.ENGINE+'GbxAttributeExpression')
        resolver=t('GbxExpressionValueResolver',R.ENGINE+'GbxExpressionValueResolver',p('Expression',R.S,Struct=et))
        f.values[R.PASSIVE_KEY]=('Float',1.)
        f.defs.definitions[R.PASSIVE_KEY]=Node(Context=Node(_type=actor),Value=Node(_type=f.val,Variable=f.key(R.PASSIVE_KEY)))
        names=[R.PASSIVE_MAIN]+['calc_caused_damage_passive_skill_'+c+'_multiplier' for c in R.PASSIVE_CLASSES]
        for name in names:f.defs.definitions[name]=Node(Context=Node(_type=actor),Value=Node(_type=resolver,Expression=Node(_type=et)))
        for i,c in enumerate(R.PASSIVE_CLASSES):f.values['skill_potency_'+c+'_multiplier']=('Float',1.+i*.1)
        old=self.binding.calls['GetValueOfAttribute']
        def read(name,owner,default):
            if name in self.override:return self.override[name]
            main=f.values[R.PASSIVE_PEER][1]+f.values.get(R.PASSIVE_KEY,('Float',1.))[1]-1.
            if name==R.PASSIVE_MAIN:return main
            for c in R.PASSIVE_CLASSES:
                if name=='calc_caused_damage_passive_skill_'+c+'_multiplier':return main+f.values['skill_potency_'+c+'_multiplier'][1]-1.
            return old(name,owner,default)
        self.binding.calls['GetValueOfAttribute']=read
    def group(self,scale=2.,include=True):
        f=self.f
        return self.R.SessionCategoryDamage(scale,self.binding,lambda:(f.pc,f.pawn,f.state,f.ok),lambda o:lambda:o,lambda:f.time,lambda:f.tid,f.messages.append,lambda:f.permission,include_passive=include)
    def test_passive_persistent_full_restore(self):
        g=self.group();before=self.f.values.copy();self.assertTrue(g.begin(),self.f.messages);self.tick(g);self.assertEqual(g.phase,'active',self.f.messages);self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],2.);self.tick(g,dt=100.);self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],2.);g.stop('off');self.tick(g);self.tick(g);self.assertEqual(g.phase,'done');self.assertEqual(self.f.values,before)
    def test_passive_opt_out_keeps_original_pair(self):
        g=self.group(include=False);self.assertTrue(g.begin());self.tick(g);self.assertEqual(len(g.children),2);self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],1.)
    def test_passive_missing_entry_falls_back(self):
        del self.f.values[self.R.PASSIVE_KEY];g=self.group();self.assertTrue(g.begin());self.tick(g);self.assertEqual(len(g.children),2);self.assertEqual(g.phase,'active');self.assertNotIn(self.R.PASSIVE_KEY,self.f.values)
    def test_passive_missing_class_formula_falls_back(self):
        del self.f.defs.definitions['calc_caused_damage_passive_skill_siren_multiplier'];g=self.group();self.assertTrue(g.begin());self.tick(g);self.assertEqual(len(g.children),2);self.assertEqual(g.phase,'active');self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],1.)
    def test_passive_bad_formula_falls_back(self):
        self.override[self.R.PASSIVE_MAIN]=20.;g=self.group();self.assertTrue(g.begin());self.tick(g);self.assertEqual(len(g.children),2);self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],1.)
    def test_passive_armed_formula_change_no_dispatch(self):
        g=self.group();self.assertTrue(g.begin());self.override[self.R.PASSIVE_MAIN]=20.;self.tick(g);self.tick(g);self.assertFalse(self.f.calls);self.assertIsNone(g.record)
    def test_passive_active_peer_drift_restore(self):
        g=self.group();self.assertTrue(g.begin());self.tick(g);self.f.values['skill_potency_exo_multiplier']=('Float',2.);self.tick(g);self.tick(g);self.assertTrue(g.fault);self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],1.);self.assertEqual(self.values(),(1.,1.));self.assertEqual(self.f.values['skill_potency_exo_multiplier'][1],2.)
    def test_passive_native_cash_restore_order(self):
        self.m.PASSIVE_CATEGORY.value=True;c,g=self.pair();self.assertEqual(len(g.children),3);self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],2.);self.m.NATIVE_AUTO_OPTIONS[self.ck].value=False;self.advance();self.assertEqual((c.phase,g.phase),('active','verify'));self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],1.);self.advance();self.advance();self.assertEqual((c.phase,g.phase),('done','done'));self.assertEqual(self.f.values[self.primary][1],2.)
    def test_passive_permission_loss(self):
        g=self.group();g.begin();self.tick(g);self.f.ok=False;self.f.permission=False;self.tick(g,False);self.tick(g,False);self.assertEqual(g.phase,'done');self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],1.);self.assertEqual(self.values(),(1.,1.))
    def test_passive_failure_after_dispatch_drains_pair(self):
        g=self.group();g.begin();old=self.binding.write
        def write(name,owner,value,key):
            old(name,owner,value,key)
            if name==self.R.PASSIVE_KEY and value==2.:self.override[self.R.PASSIVE_MAIN]=99.
            elif name==self.R.PASSIVE_KEY:self.override.pop(self.R.PASSIVE_MAIN,None)
        self.binding.write=write;self.tick(g);self.tick(g);self.assertTrue(g.fault);self.assertEqual(self.values(),(1.,1.));self.assertEqual(self.f.values[self.R.PASSIVE_KEY][1],1.)
    def test_passive_ui_scope_default_and_lock(self):
        m=self.m;flag=m.PASSIVE_CATEGORY;self.assertFalse(flag.value);self.assertIn(flag,m.ALL);m.set_auto_setting(flag,True);self.assertFalse(flag.value);m.NATIVE_AUTO_OPTIONS[self.dk].value=False;m.set_auto_setting(flag,True);self.assertTrue(flag.value)
