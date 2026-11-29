"""Persistent reserve-aware delivery, synthetic native adapter only."""
from test_ammo_need_vacuum import AmmoNeedVacuumTests
from test_vacuum_r26 import Continuous

class AmmoDelivery(AmmoNeedVacuumTests):
    def start_with(self,reader,kinds=('ammo',)):
        self.assertTrue(Continuous.start(self,kinds));self.lease.ammo_reader=reader
    def setup_pair(self):
        self.a=self.exact('first','pistol',(300,0,0));self.b=self.exact('second','pistol',(350,0,0));self.actors=[self.a,self.b];self.ratio=.2
        self.start_with(lambda pawn,body:self.ratio)
    def test_one_known_reserve_per_scan_other_lanes_continue(self):
        self.actors=[self.exact(str(i),'pistol',(300+i,0,0)) for i in range(8)]+[self.exact('smg','smg',(400,0,0)),self.drop('cash','cash',(450,0,0))]
        self.start_with(lambda pawn,body:.2,('ammo','cash'));self.tick()
        self.assertEqual({c[0] for c in self.calls},{'0','smg','cash'})
    def test_no_repeat_until_reserve_rise(self):
        self.setup_pair();self.tick();self.tick();self.tick();self.assertEqual(len(self.calls),1)
        self.ratio=.4;self.tick();self.assertEqual([c[0] for c in self.calls],['first','second'])
    def test_crowded_unconfirmed_contact_waits(self):
        self.setup_pair();self.tick();self.a.pos=(0,0,-40);self.tick(4);self.assertEqual(len(self.calls),1)
        self.a.pos=(250,0,0);self.tick();self.assertEqual(len(self.calls),2)
    def test_failed_contact_releases_after_grace_without_retry(self):
        self.setup_pair();self.tick();self.tick(2);self.assertEqual(len(self.calls),1)
        self.tick(1.1);self.assertEqual([c[0] for c in self.calls],['first','second'])
    def test_destroyed_actor_releases_after_grace(self):
        self.setup_pair();self.tick();self.a.pos=(0,0,0);self.a.IsActorBeingDestroyed=lambda:True;self.tick(3.1);self.assertEqual(len(self.calls),2)
    def test_unreadable_reserve_holds_only_original_type(self):
        self.setup_pair();self.tick();self.ratio=None
        self.actors.append(self.drop('cash','cash',(400,0,0)));self.lease.update_preferences(('cash','ammo'),30);self.tick(4)
        self.assertEqual([c[0] for c in self.calls],['first','cash']);self.ratio=.4;self.tick();self.assertEqual(len(self.calls),3)
    def test_refusal_does_not_park_reserve(self):
        self.setup_pair();self.move=lambda *a:self.calls.append(a) or False;self.tick();self.assertFalse(self.lease.ammo_in_flight);self.tick();self.assertEqual(len(self.calls),2)
    def test_stop_clears_pending(self):
        self.setup_pair();self.tick();self.assertTrue(self.lease.ammo_in_flight);self.ok=False;self.tick();self.assertFalse(self.lease.ammo_in_flight);self.assertIsNone(self.lease.record)
    def test_full_after_first_does_not_move_second(self):
        self.setup_pair();self.tick();self.ratio=1.;self.tick(4);self.assertEqual(len(self.calls),1)
    def test_original_unknown_compatibility(self):
        self.actors=[self.exact(str(i),'pistol',(300+i,0,0)) for i in range(4)];self.start_with(lambda *a:None);self.tick();self.assertEqual(len(self.calls),4)
    def test_readback_before_dispatch_still_required(self):
        self.setup_pair();self.tick();self.ratio=.4;reads=iter((.4,1.));self.lease.ammo_reader=lambda *a:next(reads);self.tick();self.assertEqual(len(self.calls),1)
    def test_full_then_new_deficit_rearms_without_stale_receipt(self):
        self.setup_pair();self.tick();self.a.pos=(0,0,-40);self.ratio=1.;self.tick();self.assertFalse(self.lease.ammo_in_flight)
        self.ratio=.1;self.tick();self.assertEqual(len(self.calls),2)
    def test_distinct_reserve_during_pending_contact(self):
        self.setup_pair();self.tick();self.a.pos=(0,0,-40);self.actors.append(self.exact('sniper','sniper',(450,0,0)));self.tick()
        self.assertEqual([c[0] for c in self.calls],['first','sniper'])
