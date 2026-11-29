"""Delayed native manual acquisition: exact receipt, no replay or self calibration."""
from test_gear_pickup import GearPickupTests, Node

class DelayedGearCalibration(GearPickupTests):
    def manual(self, cal, inst=9801):
        a=self.make_pickup('DelayedManual',inst,category='Weapons')
        args=Node(Usable=a,UseType=self.primary,bWasHeld=False)
        cal.on_pre(self.pc,args);cal.on_post(self.pc,args)
        return a,args

    def deliver(self,a,inst=9801,lock=True):
        self._next_handle+=1
        self.bp_items.items.append(self.make_bp_slot(self._next_handle,inst,1,equip_slot=-1))
        if lock:a.UsableActorState.bInteractabilityLockedReplicated=True

    def test_delayed_manual_receipt_enables_collection(self):
        cal=self.calibrator();col=self.collector(cal);self.assertTrue(col.begin())
        a,_=self.manual(cal);b=self.make_pickup('Next',9802,category='Weapons');self.pickups=[b]
        self.assertTrue(cal.calibration_in_flight());self.assertFalse(col.tick(True));self.assertFalse(self.dispatches)
        self.deliver(a);self.time+=.5
        self.assertTrue(col.tick(True));self.assertEqual(col.collected_count,1);self.assertEqual(len(self.dispatches),1)
        self.assertIs(self.dispatches[0][0],b)

    def test_inventory_before_actor_lock_waits(self):
        cal=self.calibrator();a,_=self.manual(cal);self.deliver(a,lock=False)
        self.assertFalse(cal.poll_receipt());self.assertTrue(cal.calibration_in_flight())
        a.UsableActorState.bInteractabilityLockedReplicated=True
        self.assertTrue(cal.poll_receipt());self.assertFalse(cal.calibration_in_flight())

    def test_actor_lock_before_inventory_waits(self):
        cal=self.calibrator();a,_=self.manual(cal);a.UsableActorState.bInteractabilityLockedReplicated=True
        self.assertFalse(cal.poll_receipt());self.deliver(a);self.assertTrue(cal.poll_receipt())

    def test_unrelated_item_rejects_permanently(self):
        cal=self.calibrator();a,_=self.manual(cal);self.deliver(a,9809,False)
        self.assertFalse(cal.poll_receipt());self.assertFalse(cal.calibration_in_flight())
        self.bp_items.items.pop();self.deliver(a);self.assertFalse(cal.poll_receipt());self.assertFalse(cal.calibrated_by_category)

    def test_equip_change_rejects(self):
        cal=self.calibrator();a,_=self.manual(cal);self.deliver(a);self.eq_slots[0].bLocked=True
        self.assertFalse(cal.poll_receipt());self.assertFalse(cal.calibrated_by_category)

    def test_timeout_rejects(self):
        cal=self.calibrator();a,_=self.manual(cal);self.deliver(a);self.time+=2.01
        self.assertFalse(cal.poll_receipt());self.assertFalse(cal.calibration_in_flight())

    def test_permission_loss_rejects(self):
        cal=self.calibrator();cal.permission=lambda:self.permitted;a,_=self.manual(cal);self.deliver(a);self.permitted=False
        self.assertFalse(cal.poll_receipt());self.permitted=True;self.assertFalse(cal.poll_receipt())

    def test_thread_change_rejects(self):
        cal=self.calibrator();a,_=self.manual(cal);self.deliver(a);self.tid+=1
        self.assertFalse(cal.poll_receipt());self.assertFalse(cal.calibration_in_flight())

    def test_scope_change_rejects(self):
        cal=self.calibrator();a,_=self.manual(cal);self.deliver(a);self.ok=False
        self.assertFalse(cal.poll_receipt());self.assertFalse(cal.calibrated_by_category)

    def test_new_manual_pre_invalidates_old_receipt(self):
        cal=self.calibrator();a,_=self.manual(cal);b=self.make_pickup('Other',9802,category='Weapons')
        cal.on_pre(self.pc,Node(Usable=b,UseType=self.primary,bWasHeld=True));self.deliver(a)
        self.assertFalse(cal.poll_receipt());self.assertFalse(cal.calibration_in_flight())

    def test_missing_post_never_calibrates(self):
        cal=self.calibrator();a=self.make_pickup('Missing',9801,category='Weapons')
        cal.on_pre(self.pc,Node(Usable=a,UseType=self.primary,bWasHeld=False));self.deliver(a)
        self.assertFalse(cal.poll_receipt());self.time+=3;self.assertFalse(cal.calibration_in_flight())

    def test_stop_clears_pending_calibration(self):
        cal=self.calibrator();col=self.collector(cal);self.assertTrue(col.begin());a,_=self.manual(cal)
        col.stop('manual stop');self.deliver(a);self.assertFalse(cal.poll_receipt());self.assertFalse(cal.calibrated_by_category)
