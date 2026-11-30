"""Explicit automatic ammo pickup, native relocation mock only."""
from test_automation_r27 import Automation
from test_vacuum_r26 import Continuous

class StrictAmmoTests(Continuous):
    def exact(self, name='exact', pos=(300,0,0)):
        actor=self.drop(name,'ammo',pos)
        actor.BodyData.path=next(b for b,(k,_) in self.v.AMMO_TYPES.items() if k=='pistol')
        return actor
    def arm_strict(self, reader, categories=('ammo',)):
        self.assertTrue(self.start(categories));self.lease.ammo_reader=reader
        self.assertTrue(self.lease.set_ammo_policy(True))
    def test_unknown_or_unreadable_ammo_stays(self):
        self.actors=[self.exact(),self.a];self.arm_strict(lambda *_:None);self.tick()
        self.assertFalse(self.calls);self.assertFalse(self.lease.attempted)
    def test_collect_only_when_needed(self):
        self.actors=[self.exact(),self.a];ratio=[1.];self.arm_strict(lambda *_:ratio[0]);self.tick();self.assertFalse(self.calls)
        ratio[0]=.5;self.tick();self.assertEqual([c[0] for c in self.calls],['exact']);self.tick(40);self.assertEqual(len(self.calls),1)
    def test_late_reserve_loss(self):
        self.actors=[self.exact()];ratios=iter((.5,None));self.arm_strict(lambda *_:next(ratios));self.tick();self.assertFalse(self.calls)
    def test_cash_independent(self):
        self.actors=[self.exact(),self.drop('cash','cash',(400,0,0))];self.arm_strict(lambda *_:None,('ammo','cash'));self.tick();self.assertEqual([c[0] for c in self.calls],['cash'])
    def test_policy_change_preserves_attempt_ledger(self):
        self.actors=[self.exact(),self.a];self.arm_strict(lambda *_:.5);self.tick();rec=self.lease.record
        self.assertTrue(self.lease.set_ammo_policy(False));self.tick(40);self.assertIs(self.lease.record,rec);self.assertEqual([c[0] for c in self.calls],['exact','a'])
    def test_join_stops_actual_vacuum(self):
        self.actors=[self.exact()];self.arm_strict(lambda *_:.5);self.ok=False;self.tick();self.assertIsNone(self.lease.record);self.assertFalse(self.calls)
    def test_busy_change_refused(self):
        self.arm_strict(lambda *_:.5);self.lease.busy=True;self.assertFalse(self.lease.set_ammo_policy(False));self.assertTrue(self.lease.strict_ammo)

class AutoAmmoUI(Automation):
    def enable(self):
        self.p.configure();self.m.set_feature_enabled(self.m.AMMO_AUTO,True);self.tick();self.tick()
    def test_legacy_preview_cannot_arm(self):
        self.p.configure();self.m.apply({'auto_ammo':True});self.tick();self.assertFalse(self.lanes)
    def test_ammo_only_with_no_general_filter(self):
        self.enable();self.assertEqual(set(self.lanes),{'vacuum'});self.assertEqual(self.m.vacuum_configuration(),(('ammo',),True));self.assertTrue(self.m.feature_enabled(self.m.AMMO_AUTO))
    def test_general_preferences_not_activated(self):
        self.m.apply({'vacuum_pref_cash':True,'vacuum_pref_gear':True});self.enable();self.assertEqual(self.m.vacuum_configuration(),(('ammo',),True))
    def test_shared_config_and_restore_all(self):
        self.enable();m=self.m;m.apply({'persistent_automation_vacuum':True,'vacuum_pref_cash':True});self.assertEqual(m.vacuum_configuration(),(('ammo','cash'),True));m.restore_all_ui();self.assertFalse(m.AMMO_AUTO.value);self.assertFalse(m.auto_master.value);self.assertFalse(m._automation_leases)
    def test_consent_loss(self):
        self.enable();self.m.set_auto_setting(self.m.auto_consent,False);self.assertFalse(self.m._automation_leases)
    def test_toggle_shares_existing_lease(self):
        self.arm();m=self.m;v=self.lanes['vacuum'];v.set_ammo_policy=lambda strict:True;v.update_preferences=lambda *a,**kw:True
        m.set_feature_enabled(m.AMMO_AUTO,True);self.assertIs(m._automation_leases['vacuum'],v)
        m.set_feature_enabled(m.AUTOMATION_OPTIONS['vacuum'],False);self.assertIs(m._automation_leases['vacuum'],v);self.assertEqual(m.vacuum_configuration(),(('ammo',),True))
        m.set_feature_enabled(m.AMMO_AUTO,False);self.assertNotIn('vacuum',m._automation_leases)
    def test_compact_quality_contains_new_control(self):
        m=self.m;m.toggle_menu();m._category=6;m._compact_view=True;m.draw()
        self.assertIn(m.AMMO_AUTO.display_name+'##'+m.AMMO_AUTO.identifier,self.p.b.gui.imgui.labels)

