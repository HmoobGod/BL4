import unittest
from unittest.mock import patch
from test_contract_rewards import KillXPTests
from test_combat_r13 import Node

class XPObservationTests(unittest.TestCase):
    def setUp(self):
        self.k=KillXPTests();self.k.setUp();self.addCleanup(self.k.doCleanups)
        from bl4_custom_foundation import native_xp_host as H
        self.H=H;self.f=self.k.f
        self.rows=(('Character',12,1000,True),('Specialization',0,0,False))
        self.snap=patch.object(H,'snapshot_experience_tracks',side_effect=lambda ps:self.rows).start()
        self.bind=patch.object(H,'native_track_binding',side_effect=lambda *a,**kw:(self.f.pc.PlayerState._get_address(),128,1000,144)).start()
        self.addCleanup(patch.stopall)
    def start(self):
        f=self.f
        l=self.H.KillXPObservation([self.k.event_func.func],f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
        self.assertTrue(l.begin(),f.messages);self.addCleanup(l._cleanup);self.bind.reset_mock();return l
    def post(self,l,enemy=None):
        return l.event_post(self.k.event_obj,Node(ContextActor=enemy or self.k.enemy,OptionalKiller=self.f.pc),None,self.k.event_func)
    def test_one_read_only_event(self):
        l=self.start();self.assertEqual(len(self.f.hooks.entries),2)
        self.assertIsNone(self.k.event(l));self.rows=(('Character',12,1020,True),('Specialization',0,0,False))
        self.assertIsNone(self.post(l));self.assertTrue(l.stop_requested);l.tick()
        self.assertFalse(self.f.hooks.entries);self.assertFalse(self.f.calls)
        self.assertTrue(any("('Character', 0, 20)" in s and 'event correlation only' in s for s in self.f.messages))
    def test_foreign_and_missing_post(self):
        l=self.start();self.k.event(l,killer=Node());self.bind.assert_not_called()
        self.k.event(l);l.tick();self.assertFalse(self.f.hooks.entries)
        self.assertFalse(any('XP OBSERVE POST:' in s for s in self.f.messages))
    def test_scope_loss_or_foreign_post(self):
        l=self.start();self.k.event(l);self.post(l,Node());l.tick()
        self.assertFalse(any('XP OBSERVE POST:' in s for s in self.f.messages));self.assertFalse(self.f.hooks.entries)
    def test_layout_failure_still_reports_read_only_delta(self):
        self.bind.side_effect=ValueError('not inline');l=self.start();self.k.event(l);self.post(l);l.tick()
        self.assertTrue(any("('Character', False)" in s for s in self.f.messages));self.assertTrue(any('XP OBSERVE POST:' in s for s in self.f.messages))
    def test_activation_uses_only_1x(self):
        m=self.f.base.m;seen=[];m.begin_contract_reward=lambda *a:seen.append(a)
        m.execute_activation(m.XP_OBSERVE_KEY,1.);self.assertEqual(seen,[('ObserveXP',1.)])
        with self.assertRaises(ValueError):m.execute_activation(m.XP_OBSERVE_KEY,2.)

    def test_timeout_reports_no_callback_without_scaling(self):
        l=self.start();self.f.now=31.;l.tick()
        self.assertFalse(self.f.hooks.entries);self.assertFalse(self.f.calls)
        self.assertTrue(any('no eligible complete callback pair captured' in s for s in self.f.messages))
    def test_permission_withdrawal_drops_post(self):
        l=self.start();self.k.event(l);self.f.allowed=False;self.post(l);l.tick()
        self.assertFalse(self.f.hooks.entries);self.assertFalse(self.f.calls)
        self.assertFalse(any('XP OBSERVE POST:' in s for s in self.f.messages))

    def test_initial_layout_independent_of_event(self):
        l=self.start()
        self.assertTrue(any("initial slot/inline layout matches [('Character', True)]" in s for s in self.f.messages))
        self.f.now=31.;l.tick()
        self.assertTrue(any('PRE=0; POST=0; admitted PRE=0' in s for s in self.f.messages))
    def test_rejected_callback_distinguished_from_no_dispatch(self):
        l=self.start();self.k.event(l,killer=Node());self.post(l);self.f.now=31.;l.tick()
        self.assertTrue(any('PRE=1; POST=1; admitted PRE=0' in s for s in self.f.messages))
        self.assertFalse(any('XP OBSERVE POST:' in s for s in self.f.messages))
