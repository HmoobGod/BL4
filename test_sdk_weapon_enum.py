"""Real Python IntFlag objects matching pyunrealsdk UEnum construction."""
from enum import IntFlag
import unittest
from test_reload_r20 import ReloadTests
from test_native_charge_speed import NativeChargeTests
from test_combat_r13 import Combat

# Values are arbitrary fixtures: only the exact member names are relied upon.
WeaponState = IntFlag('EWeaponState', {'Inactive': 0, 'Active': 1, 'Using': 2,
                                     'Firing': 4, 'Reloading': 8, 'Equipping': 16})

class SDKWeaponEnumTests(unittest.TestCase):
    def fixture(self, cls):
        f=cls(); f.setUp(); self.addCleanup(f.doCleanups); return f

    def test_actual_intflag_reload_request_once(self):
        f=self.fixture(ReloadTests)
        f.w.CurrentState=WeaponState.Active
        f.start(); self.assertTrue(f.m.health_active())
        f.advance(0,state=WeaponState.Firing); f.advance(state=WeaponState.Active)
        self.assertEqual(f.calls,[(0,0)])
        f.advance(); self.assertEqual(len(f.calls),1)

    def test_actual_intflag_charge_and_restore(self):
        f=self.fixture(NativeChargeTests)
        f.w.CurrentState=WeaponState.Active
        f.start(); self.assertEqual(f.a.Value,1.)
        f.w.CurrentState=WeaponState.Firing
        f.tick(); self.assertEqual(f.lane.phase,'active')
        f.lane.stop('test'); f.finish()
        self.assertEqual(f.calls,[('add',.5),('remove',)])

    def test_actual_intflag_reload_speed(self):
        f=self.fixture(Combat)
        f.w.CurrentState=WeaponState.Active
        f.activate('reload',2.); self.assertEqual(f.vals(f.reload),(1.5,1.5))
        f.activate('reload',1.); self.assertEqual(f.vals(f.reload),(3.,3.))

    def test_unknown_and_composite_states_not_admitted(self):
        f=self.fixture(ReloadTests)
        for state in (WeaponState(32), WeaponState.Active|WeaponState.Firing, 1, '1'):
            f.w.CurrentState=state
            from bl4_custom_foundation.weapon_rates import active_weapon
            with self.assertRaises(ValueError): active_weapon(f.p)
        self.assertFalse(f.calls)

    def test_reload_flags_alias_on_native_request(self):
        f=self.fixture(ReloadTests)
        f.w.CurrentState=WeaponState.Active
        props=tuple(f.fn._properties());props[1].Name='Flags'
        f.fn._properties=lambda:props
        f.start(); self.assertTrue(f.m.health_active())
        f.advance(0,state=WeaponState.Firing); f.advance(state=WeaponState.Active)
        self.assertEqual(f.calls,[(0,0)])

    def test_reload_flags_alias_on_request_window(self):
        from test_reload_window import ReloadEvent
        from types import SimpleNamespace as N
        f=self.fixture(ReloadEvent)
        props=tuple(f.fn._properties());props[1].Name='Flags'
        f.fn._properties=lambda:props
        f.args=N(UseModeIndex=0,Flags=0)
        f.c.w.CurrentState=WeaponState.Active
        f.arm(); f.pre(args=N(UseModeIndex=0,Flags=0,Flags_0=0)); self.assertEqual(f.c.reload.Value,3.)
        f.pre(args=N(UseModeIndex=0,Flags=1)); self.assertEqual(f.c.reload.Value,3.)
        f.pre(); self.assertEqual(f.c.reload.Value,1.5); f.post(); self.assertEqual(f.c.reload.Value,3.)
