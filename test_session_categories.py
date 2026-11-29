"""Continuous two-entry native category damage synthetic integration."""
from test_category_damage import CategoryDamageTests
from test_f8_simple import SimpleF8
from test_combat_r13 import Node

class SessionCategories(CategoryDamageTests):
    def group(self,scale=2.):
        f=self.f
        return self.R.SessionCategoryDamage(scale,self.binding,lambda:(f.pc,f.pawn,f.state,f.ok),lambda o:lambda:o,lambda:f.time,lambda:f.tid,f.messages.append,lambda:f.permission)
    def keys(self):return tuple(s[0] for s in self.R.CATEGORY_DAMAGE.values())
    def values(self):return tuple(self.f.values[k][1] for k in self.keys())
    def tick(self,g,permit=True,dt=.6):self.f.time+=dt;g.tick(permit)
    def test_group_session(self):
        g=self.group();self.assertTrue(g.begin(),self.f.messages);self.assertFalse(self.f.calls);self.tick(g);self.assertEqual(g.phase,'active',self.f.messages);self.assertEqual(self.values(),(2.,2.));self.tick(g,dt=100.);self.assertEqual(self.values(),(2.,2.));g.stop('off');self.tick(g);self.tick(g);self.assertEqual((g.phase,self.values()),('done',(1.,1.)));self.assertEqual([c[0] for c in self.f.calls],[*self.keys(),*reversed(self.keys())])
    def test_group_reduction(self):
        g=self.group(.5);self.assertTrue(g.begin());self.tick(g);self.assertEqual(self.values(),(.5,.5));g.stop('off');self.tick(g);self.tick(g);self.assertEqual(self.values(),(1.,1.))
    def test_group_missing_second_before_dispatch(self):
        del self.f.values[self.keys()[1]];g=self.group();self.assertFalse(g.begin());self.assertFalse(self.f.calls);self.assertIsNone(g.record)
    def test_group_missing_second_after_arm(self):
        g=self.group();self.assertTrue(g.begin());self.override['calc_caused_damage_action_skill_multiplier']=7.;self.tick(g);self.tick(g);self.assertEqual(self.values(),(1.,1.));self.assertIsNone(g.record);self.assertFalse(self.f.calls)
    def test_group_second_formula_nonresponse(self):
        g=self.group();self.assertTrue(g.begin());old=self.binding.write
        def write(name,owner,value,key):
            old(name,owner,value,key)
            if name==self.keys()[1] and value==2.:self.override['calc_caused_damage_action_skill_additive']=0.
            elif name==self.keys()[1]:self.override.pop('calc_caused_damage_action_skill_additive',None)
        self.binding.write=write;self.tick(g);self.tick(g);self.assertTrue(g.fault);self.assertEqual(self.values(),(1.,1.));self.assertIsNone(g.record)
    def test_group_second_dispatch_foreign_first_drift(self):
        g=self.group();g.begin();old=self.binding.write
        def write(name,owner,value,key):
            old(name,owner,value,key)
            if name==self.keys()[1] and value==2.:self.f.values[self.keys()[0]]=('Float',3.)
        self.binding.write=write;self.tick(g);self.tick(g);self.assertTrue(g.fault);self.assertEqual(self.values(),(3.,1.))
    def test_group_second_permission_loss(self):
        g=self.group();g.begin();old=self.binding.write
        def write(name,owner,value,key):
            old(name,owner,value,key)
            if name==self.keys()[1] and value==2.:self.f.permission=False
        self.binding.write=write;self.tick(g);self.tick(g);self.assertFalse(g.fault);self.assertEqual(self.values(),(1.,1.))
    def test_group_join_after_active(self):
        g=self.group();g.begin();self.tick(g);self.f.ok=False;self.f.permission=False;self.tick(g,False);self.tick(g,False);self.assertEqual((g.phase,self.values()),('done',(1.,1.)))
    def test_group_join_before_dispatch(self):
        g=self.group();g.begin();self.f.ok=False;self.f.permission=False;self.tick(g,False);self.assertFalse(self.f.calls);self.assertIsNone(g.record)
    def test_group_foreign_drift_preserved(self):
        g=self.group();g.begin();self.tick(g);self.f.values[self.keys()[0]]=('Float',3.);self.tick(g);self.tick(g);self.assertTrue(g.fault);self.assertEqual(self.values(),(3.,1.))
    def test_group_reentrant_stop(self):
        g=self.group();g.begin();old=self.binding.write
        def write(name,owner,value,key):
            old(name,owner,value,key)
            if value==2.:g.stop('reentrant stop')
        self.binding.write=write;self.tick(g);self.tick(g);self.assertEqual(self.values(),(1.,1.));self.assertEqual([c[0] for c in self.f.calls],[self.keys()[0]]*2)
    def test_group_no_silent_rearm(self):
        g=self.group();g.begin();original=g.record;self.tick(g);g.stop('edit');self.tick(g);self.tick(g);self.assertFalse(g.rearm_verified(original,3.));self.assertFalse(g.begin())
    def test_group_native_lane_conflicts(self):
        m=self.f.base.m;k=m.CATEGORY_LANE;m.NATIVE_AUTO_OPTIONS[k].value=True;m._PREVIEW_BY_KEY['damage'].value=2.;self.assertTrue(m.native_rate_allowed(k,2.));m.NATIVE_AUTO_OPTIONS[m.CASH_LANE].value=True;m._PREVIEW_BY_KEY['progress_money'].value=2.;self.assertFalse(m.native_rate_allowed(k,2.));m.NATIVE_AUTO_OPTIONS[m.CASH_LANE].value=False;m.GUN_ACTOR_BACKEND.value=True;m.AUTO_OPTIONS['damage'].value=True;self.assertTrue(m.native_rate_allowed(k,2.));self.assertFalse(m.native_rate_allowed(m.ACTOR_GUN_LANE,2.));m._automation_leases[m.ACTOR_GUN_LANE]=Node(record=object());self.assertFalse(m.native_rate_allowed(k,2.));m._automation_leases.clear();m.GUN_ACTOR_BACKEND.value=False;m.NATIVE_AUTO_OPTIONS[m.MELEE_LANE].value=True;m.NATIVE_RATE_OPTIONS['melee'].value=2.;self.assertTrue(m.native_rate_allowed(k,2.));self.assertFalse(m.native_rate_allowed(m.MELEE_LANE,2.));m._automation_leases[k]=Node(record=object());self.assertFalse(m.native_rate_allowed(m.MELEE_LANE,2.));m._automation_leases.clear();m._automation_leases[m.MELEE_LANE]=Node(record=object());self.assertFalse(m.native_rate_allowed(k,2.))
    def test_group_cleanup_through_monitor(self):
        m=self.f.base.m;k=m.CATEGORY_LANE;g=self.group();g.begin();self.tick(g);m._automation_leases[k]=g;m._automation_attempted.add(k);m.automation_permitted=lambda:False;m.stop_automation_lane(k,'off');self.assertIs(m._automation_leases[k],g);self.f.time+=.6;m.automation_tick();self.assertEqual(g.phase,'verify');self.f.time+=.6;m.automation_tick();self.assertNotIn(k,m._automation_leases);self.assertEqual(self.values(),(1.,1.))

class CategoryUI(SimpleF8):
    def test_group_ui_uses_existing_damage_slider(self):
        m=self.m;m._category=0;k=m.CATEGORY_LANE;flag=m.NATIVE_AUTO_OPTIONS[k];o=m._PREVIEW_BY_KEY['damage'];label=flag.display_name+'##'+flag.identifier
        self.assertIs(m.NATIVE_RATE_OPTIONS['categories'],o);self.assertEqual(sum(x is o for x in m.ALL),1);self.assertEqual(sum(x is flag for x in m.ALL),1);self.assertFalse(flag.value);self.assertIn(label,self.render());self.render({'Damage multiplier##damage':2.,label:True});self.assertTrue(flag.value);self.assertTrue(m.auto_master.value);self.render(clicks=['Restore All']);self.assertFalse(flag.value)
    def test_group_factory(self):
        m=self.m;m._PREVIEW_BY_KEY['damage'].value=2.;seen=[];m.make_session_categories=lambda session,scale:seen.append((session,scale)) or 'group';self.assertEqual(m.make_automation_lane(m.CATEGORY_LANE,'scope'),'group');self.assertEqual(seen,[('scope',2.)])
