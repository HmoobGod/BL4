"""Exercise real lane factory and exact SDK 3.2.0 append-return behavior."""
import unittest
from types import SimpleNamespace as N
from unittest.mock import patch
from test_reload_r20 import ReloadTests
from test_vacuum_r25 import VacuumTests, Obj
from test_reward_session import RewardSessionTests

class Wiring(unittest.TestCase):
    def setUp(self):
        self.r=ReloadTests();self.r.setUp();self.addCleanup(self.r.doCleanups)
        r=self.r;self.m=m=r.m
        from bl4_custom_foundation import loot_vacuum as v
        self.v=v;self.fixture=f=VacuumTests();f.v=v;f.calls=[];f.lev=Obj('level',Class=Obj('/Script/Engine.Level'))
        r.p.Outer=f.lev;r.p._path_name=lambda:'LocalPawn';r.p.bHidden=False;r.p.IsActorBeingDestroyed=lambda:False
        r.p.CharacterMovement.IsMovingOnGround=lambda:True
        r.p.K2_GetActorLocation=f.func(v.LOCATION,v.LOC_SIG,lambda:N(X=0,Y=0,Z=0))
        self.drop=f.drop('ammo','ammo',(300,0,0));self.drop.BodyData.path=next(b for b,(k,_) in v.AMMO_TYPES.items() if k=='pistol')
        sdk=r.b.f.sdk;old=sdk.find_all
        sdk.find_all=lambda name,**kw:[self.drop] if name=='InventoryPickup' else [] if name=='OakVendingMachine' else old(name,**kw)
        sdk.make_struct=lambda name,**kw:N(**kw)
        # Reserve getter boundary is synthetic; real factory, context, lease, scanner and relocation execute.
        self.need=.5
        m.apply({'persistent_master':True,'persistent_offline':True,'persistent_automatic_ammo_pickup':True})
    def tick(self):
        self.r.advance(dt=.3)
        lane=self.m._automation_leases.get('vacuum')
        if lane is not None:lane.ammo_reader=lambda *_:self.need
        for _ in range(4):self.r.advance(dt=.3)
    def test_ammo_only_real_factory(self):
        self.tick();self.assertIn('vacuum',self.m._automation_leases);self.assertEqual(len(self.fixture.calls),1)
        self.assertFalse(self.m.AUTOMATION_OPTIONS['vacuum'].value)
    def test_full_reserve_and_join(self):
        self.need=1.;self.tick();self.assertIn('vacuum',self.m._automation_leases);self.assertFalse(self.fixture.calls)
        self.r.b.f.players=2;self.need=.5;self.tick();self.assertFalse(self.fixture.calls);self.assertNotIn('vacuum',self.m._automation_leases)

class AppendCompatibility(unittest.TestCase):
    def setUp(self):
        self.f=RewardSessionTests();self.f.setUp();self.addCleanup(self.f.doCleanups);self.h=self.f.h
    def test_shared_getter_and_event_collection(self):
        h=self.h;orig=h.add_hook
        # v3.2.0 returns false after successfully appending to an existing same-type collection.
        for lane in self.f.lanes:
            for path in lane.binding.apis:h.entries[(path,h.Type.PRE,'foreign')]='foreign'
            h.entries[(lane.event_path,h.Type.PRE,'foreign')]='foreign'
        foreign=dict(h.entries)
        def append(p,t,i,cb):
            collision=any(k[:2]==(p,t) for k in h.entries);orig(p,t,i,cb);return not collision
        h.add_hook=append
        b=self.f.start();self.f.f.values[False]=1.5;self.f.k.event(self.f.xp)
        self.assertEqual(self.f.k.getter(self.f.xp),(h.Block,3.));self.f.k.post(self.f.xp)
        self.f.f.values[False]=2.;self.f.currency_event();self.assertEqual(self.f.currency_get(),(h.Block,10.));self.f.currency_post()
        b.stop('end');b.tick(False);self.assertEqual(h.entries,foreign)
    def test_false_without_insert_refused(self):
        self.h.add_hook=lambda *_:False;b=self.f.bundle();self.assertFalse(b.begin());self.assertFalse(self.h.entries)
