"""Synthetic cross-lane equipment acquisition and relocation coordination."""
from types import SimpleNamespace as N
from unittest.mock import patch
from test_gear_pickup import GearPickupTests, Node
from test_vacuum_r26 import Continuous


class CollectorCooperation(GearPickupTests):
    def paired(self, dist=200.):
        m=self._base.m
        cal=self.calibrator();self.calibrate_manual_tap(cal,inst_id=9700)
        a=self.make_pickup('CooperativeWeapon',9701,dist=dist);self.pickups=[a]
        col=self.collector(cal);col.vacuum_contending=m.vacuum_collection_contending;col.pickup_ready=m.vacuum_pickup_ready
        vac=N(busy=False,fault=False,gear_move_times={},record=object())
        m._automation_leases.update(vacuum=vac,gear_pickup=col)
        self.addCleanup(m._automation_leases.clear)
        self.assertTrue(col.begin())
        return m,cal,a,col,vac

    def test_both_real_adapters_move_then_collect_same_gear(self):
        import struct
        from test_gear_pickup import make_prop, make_type, FakeEnum
        from bl4_custom_foundation import loot_vacuum as v
        m,cal,a,col,_=self.paired(600.)
        lev=Node(Class=make_type('/Script/Engine.Level'))
        moves=[]
        def fn(path,sig,call):
            props=[make_prop(n,t,**({'Struct':make_type(target)} if t=='ZStructProperty' else {})) for n,t,target in sig]
            call.func=Node(_path_name=lambda:path,NumParams=len(sig),_properties=lambda:props)
            return call
        for obj in (self.pawn,a):
            obj.Outer=lev;obj.bHidden=False;obj.IsActorBeingDestroyed=lambda:False
            obj.K2_GetActorLocation=fn(v.LOCATION,v.LOC_SIG,lambda o=obj:Node(X=self.distances[id(o)] if o is a else 0,Y=0,Z=0))
        self.pawn.HealthCondition=FakeEnum('Healthy',0);self.pawn.CharacterMovement=Node(IsMovingOnGround=lambda:True)
        a.Owner=None;a.HasAuthority=lambda:True;a.RootPrimitiveComponent=Node(Outer=a)
        a.BodyData=Node(_path_name=lambda:'/Game/Gear/Weapons/Body.Body')
        a.AttractEffectComponent=Node(OverrideParameters=Node(ParameterData=struct.pack('<4f',*self.colors[id(a)]),SortedParameterOffsets=[Node(Name='User.Color',Offset=0)]))
        a.K2_GetActorRotation=fn(v.ROTATION,v.ROT_SIG,lambda:'rotation')
        def relocate(pos,rot):
            moves.append((pos.X,pos.Y,pos.Z));self.distances[id(a)]=(pos.X**2+pos.Y**2+pos.Z**2)**.5;return True
        a.K2_TeleportTo=fn(v.TELEPORT,v.TP_SIG,relocate)
        vac=v.Vacuum(self.context,self.weak,lambda kind,**kw:self.pickups if kind=='InventoryPickup' else [],lambda n,**kw:Node(**kw),lambda:self.time,lambda:self.tid,self.reports.append,('gear',),30.,continuous=True,gear_move_allowed=m.vacuum_gear_move_allowed)
        m._automation_leases['vacuum']=vac;self.assertTrue(vac.begin())
        with patch.object(m.time,'monotonic',lambda:self.time):
            self.assertFalse(col.tick(True));self.assertFalse(self.dispatches)
            self.time+=.6;vac.tick(True);self.assertEqual(len(moves),1)
            self.assertFalse(col.tick(True));self.assertFalse(self.dispatches)
            self.time+=.4;self.assertTrue(col.tick(True));self.assertEqual(col.collected_count,1)
            self.time+=.6;vac.tick(True);self.assertEqual(len(moves),1)
        self.assertEqual(len(self.dispatches),1);self.assertIs(self.dispatches[0][0],a)

    def test_active_vacuum_does_not_block_calibrated_collection(self):
        m,cal,a,col,vac=self.paired()
        self.assertTrue(col.tick(True));self.assertEqual(col.collected_count,1)
        self.assertFalse(m.vacuum_gear_move_allowed(id(a),(9701,1)))
        self.assertFalse(m.vacuum_gear_move_allowed(123,(9701,2)))
        self.assertTrue(m.vacuum_gear_move_allowed(123,(9702,1)))

    def test_relocated_item_waits_independently_then_collects(self):
        m,cal,a,col,vac=self.paired();vac.gear_move_times[id(a)]=self.time
        with patch.object(m.time,'monotonic',lambda:self.time):
            self.assertFalse(col.tick(True));self.assertFalse(self.dispatches)
            self.time+=.4;self.assertTrue(col.tick(True))
        self.assertEqual(len(self.dispatches),1)

    def test_recent_relocation_does_not_starve_other_item(self):
        m,cal,a,col,vac=self.paired(100.);b=self.make_pickup('Other',9702,dist=150.);self.pickups.append(b)
        vac.gear_move_times[id(a)]=self.time
        with patch.object(m.time,'monotonic',lambda:self.time):
            self.assertTrue(col.tick(True))
        self.assertEqual(col.attempted_actors,{id(b)})

    def test_pending_receipt_blocks_relocation_then_allows_unrelated(self):
        m,cal,a,col,vac=self.paired();self.sync_deliver=False
        self.assertFalse(col.tick(True));self.assertIsNotNone(col.pending_receipt)
        self.assertFalse(m.vacuum_gear_move_allowed(123,(9702,1)))
        self._next_handle+=1;self.bp_items.items.append(self.make_bp_slot(self._next_handle,9701,1,equip_slot=-1));a.UsableActorState.bInteractabilityLockedReplicated=True
        self.time+=.5;self.assertTrue(col.tick(True))
        self.assertTrue(m.vacuum_gear_move_allowed(123,(9702,1)))
        self.assertFalse(m.vacuum_gear_move_allowed(id(a),(9701,1)))

    def test_manual_calibration_pauses_both_until_post_or_expiry(self):
        m,cal,a,col,vac=self.paired();b=self.make_pickup('Manual',9702,category='Weapons');args=Node(Usable=b,UseType=self.primary,bWasHeld=False)
        cal.on_pre(self.pc,args);self.assertIsNotNone(cal.pending)
        self.assertFalse(m.vacuum_gear_move_allowed(123,(9703,1)))
        self.assertFalse(col.tick(True));self.assertFalse(self.dispatches)
        self.time+=3
        self.assertTrue(m.vacuum_gear_move_allowed(123,(9703,1)));self.assertIsNone(cal.pending)
        self.assertFalse(col.tick(True));self.assertFalse(self.dispatches)

    def test_busy_and_fault_vacuum_block_native_pickup(self):
        m,cal,a,col,vac=self.paired();vac.busy=True
        self.assertFalse(col.tick(True));vac.busy=False;vac.fault=True;self.time+=.5
        self.assertFalse(col.tick(True));self.assertFalse(self.dispatches)

    def test_final_ready_recheck_refuses_late_relocation(self):
        m,cal,a,col,vac=self.paired();old=cal.witness
        def moved(*args):
            result=old(*args)
            if col.busy and col.pickup_ready(id(a)) is True and len(calls)>0:vac.gear_move_times[id(a)]=self.time
            calls.append(1);return result
        calls=[];cal.witness=moved
        with patch.object(m.time,'monotonic',lambda:self.time):
            self.assertFalse(col.tick(True))
        self.assertFalse(self.dispatches)


class VacuumCooperation(Continuous):
    def setup_pair(self):
        m=self.base.m;gear=self.drop('gear','gear',(600,0,0));self.actors.append(gear);self.start(('ammo','gear'))
        cal=N(calibration_in_flight=lambda:False)
        col=N(busy=False,fault=False,pending_receipt=None,calibrator=cal,attempted_actors=set(),attempted_items=set())
        m._automation_leases['gear_pickup']=col;m._automation_leases['vacuum']=self.lease
        self.addCleanup(m._automation_leases.clear);self.lease.gear_move_allowed=m.vacuum_gear_move_allowed
        return m,col,gear

    def test_pending_collection_pauses_only_gear_and_resumes(self):
        m,col,g=self.setup_pair();col.pending_receipt=object();self.tick()
        self.assertEqual([c[0] for c in self.calls],['a'])
        col.pending_receipt=None;self.tick();self.assertEqual([c[0] for c in self.calls],['a','gear'])
        self.assertEqual(self.lease.gear_move_times[id(g)],self.now)

    def test_final_gear_guard_after_native_preparation(self):
        m,col,g=self.setup_pair();old=g.K2_GetActorRotation
        def pending():col.pending_receipt=object();return old()
        pending.func=old.func;g.K2_GetActorRotation=pending;self.tick()
        self.assertEqual([c[0] for c in self.calls],['a']);self.assertNotIn(id(g),self.lease.attempted)

    def test_attempted_collection_actor_never_relocated(self):
        m,col,g=self.setup_pair();col.attempted_actors.add(id(g));self.tick()
        self.assertEqual([c[0] for c in self.calls],['a'])

    def test_no_collector_retains_original_vacuum(self):
        m,col,g=self.setup_pair();m._automation_leases.pop('gear_pickup');self.tick()
        self.assertEqual({c[0] for c in self.calls},{'a','gear'})
        self.lease.stop('test');self.assertTrue(self.lease.begin());self.assertFalse(self.lease.gear_move_times)
