"""Regression of reported R63 failure paths, not a game execution."""
import unittest
from test_automation_r28 import SwapReload
from test_f8_simple import SimpleF8

class ReloadSyncRepair(unittest.TestCase):
    def setUp(self):
        self.fx=SwapReload();self.fx.setUp();self.addCleanup(self.fx.doCleanups)
        self.a=self.fx.a;self.r=self.fx.r
    def mismatch(self):
        self.r.loaded=self.r.pool.LoadedAmmo=0
        self.r.pool.ServerSyncedLoadedAmmo=1
        self.fx.tick(state='Firing')
    def test_firing_replication_gap_then_real_idle_reload(self):
        self.mismatch();self.assertIsNotNone(self.a.record);self.assertIsNotNone(self.a.sync_since);self.assertFalse(self.r.calls)
        self.fx.tick(state='Active');self.assertFalse(self.r.calls)
        self.fx.tick(0,'Active');self.assertFalse(self.r.calls)
        self.fx.tick();self.assertEqual(self.r.calls,[(0,0)])
    def test_persistent_disagreement_stops(self):
        self.mismatch();self.fx.tick(dt=2.1);self.assertIsNone(self.a.record);self.assertFalse(self.r.calls)
    def test_native_getter_disagreement_not_waited(self):
        self.r.loaded=0;self.fx.tick(state='Firing');self.assertIsNone(self.a.record);self.assertFalse(self.r.calls)
    def test_join_during_gap_stops(self):
        self.mismatch();self.r.b.f.players=2;self.fx.tick();self.assertIsNone(self.a.record);self.assertFalse(self.r.calls)
    def test_new_weapon_disagreement_not_adopted(self):
        self.fx.swap();self.r.pool.ServerSyncedLoadedAmmo=2;self.fx.tick();self.assertIsNone(self.a.record);self.assertFalse(self.r.calls)
    def test_wait_does_not_issue_duplicate_inflight(self):
        self.fx.empty();self.assertEqual(self.r.calls,[(0,0)])
        self.fx.tick(state='Reloading');self.r.loaded=self.r.pool.LoadedAmmo=8;self.r.pool.ServerSyncedLoadedAmmo=0
        self.fx.tick(state='Active');self.assertTrue(self.a.waiting);self.assertEqual(self.r.calls,[(0,0)])
        self.fx.tick(8,'Active');self.fx.tick();self.assertFalse(self.a.waiting);self.assertEqual(self.r.calls,[(0,0)])

class IsolatedTrialVisibility(unittest.TestCase):
    def setUp(self):
        self.fx=SimpleF8();self.fx.setUp();self.addCleanup(self.fx.doCleanups);self.m=self.fx.m
    def test_xp_visible_with_active_persistent_mode(self):
        self.fx.consent();self.m.apply({'progress_enemy_xp':2.,'persistent_master':True,'persistent_walk_speed':True})
        self.m._category=1;labels=self.fx.render();self.assertIn('Restore All before Test native kill-event XP (30 sec)',labels)
    def test_restore_click_does_not_arm_trial(self):
        self.fx.consent();self.m.apply({'progress_enemy_xp':2.,'persistent_master':True,'persistent_walk_speed':True})
        self.m._category=1;self.fx.render(clicks=['Restore All before Test native kill-event XP (30 sec)'])
        self.assertFalse(self.m.auto_master.value);self.assertIsNone(self.m._activation_request)
        self.assertEqual(self.m._PREVIEW_BY_KEY['progress_enemy_xp'].value,2.)
        self.assertIn('Test native kill-event XP (30 sec)',self.fx.render())

class AmmoBindingReadiness(unittest.TestCase):
    def setUp(self):
        from test_ammo_need_vacuum import AmmoNeedBindingTests,FGbxDefPtr
        from types import SimpleNamespace
        self.fx=AmmoNeedBindingTests();self.fx.setUp();self.addCleanup(self.fx.doCleanups)
        self.now=100.;self.defs=[];self.functions=[];self.scans=[]
        def find(kind,exact=False):
            self.scans.append(kind);return self.defs if kind=='ScriptStruct' else self.functions
        sdk=SimpleNamespace(find_all=find,unreal=SimpleNamespace(FGbxDefPtr=FGbxDefPtr))
        self.read=self.fx.v.lazy_ammo_reader(sdk,lambda *a:self.fx.get,clock=lambda:self.now)
    def sample(self):return self.read(self.fx.pawn,self.fx.pistol())
    def test_late_loaded_definition_and_function(self):
        self.assertIsNone(self.sample());self.defs=[self.fx.attr];self.functions=[self.fx.fn]
        self.assertIsNone(self.sample());self.assertEqual(self.scans,['ScriptStruct'])
        self.now+=2.;self.assertEqual(self.sample(),.5);self.assertEqual(self.sample(),.5)
        self.assertEqual(self.scans,['ScriptStruct','ScriptStruct','Function'])
    def test_ambiguous_binding_terminal(self):
        self.defs=[self.fx.attr,self.fx.attr];self.assertIsNone(self.sample());self.defs=[self.fx.attr];self.functions=[self.fx.fn]
        self.now+=3.;self.assertIsNone(self.sample());self.assertEqual(len(self.scans),1)
    def test_missing_function_later_loads(self):
        self.defs=[self.fx.attr];self.assertIsNone(self.sample());self.now+=2.;self.functions=[self.fx.fn];self.assertEqual(self.sample(),.5)
    def test_missing_binding_budget(self):
        for _ in range(5):self.assertIsNone(self.sample());self.now+=2.
        self.assertEqual(len(self.scans),3)
    def test_malformed_signature_never_retried(self):
        self.defs=[self.fx.attr];self.functions=[self.fx.fn];self.fx.fn.NumParams=3
        with self.assertRaises(ValueError):self.sample()
        self.fx.fn.NumParams=len(self.fx.R.SPECS['GetValueOfAttribute']);self.now+=2.;self.assertIsNone(self.sample());self.assertFalse(self.fx.calls)
