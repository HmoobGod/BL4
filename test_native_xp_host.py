"""Real native decision library plus existing synthetic SDK event fixture."""
import ctypes as C
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_contract_rewards import KillXPTests
from test_combat_r13 import Node


class NativeXPHostTests(unittest.TestCase):
    def setUp(self):
        self.k=KillXPTests();self.k.setUp();self.addCleanup(self.k.doCleanups)
        from bl4_custom_foundation import native_xp_host as H
        self.H=H;self.f=self.k.f
        # Only an allocated, benign off-game slot and actual compiled decision.
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        so=Path(tmp.name)/'xp.so'
        subprocess.run(['c++','-std=c++17','-O2','-shared','-fPIC','-Wall','-Wextra','-Werror','native_reward/xp_site/decision.cpp','native_reward/reward_core.cpp','-o',str(so)],check=True)
        self.lib=C.CDLL(str(so));U=C.c_uint64
        self.lib.bl4_xp_configure.argtypes=[C.c_void_p];self.lib.bl4_xp_configure.restype=C.c_uint32
        self.lib.bl4_xp_decide.argtypes=[U]*4;self.lib.bl4_xp_decide.restype=U
        # Test-only sentinel: no jump or gateway execution occurs.
        self.assertEqual(self.lib.bl4_xp_configure(1),1)
        self.gate=H.NativeXPGate(self.lib);self.slot=(U*2)(0,1000)
        self.addr=C.addressof(self.slot);self.owner=self.f.pc.PlayerState._get_address()
        self.resolve=patch.object(H,'native_track_binding',return_value=(self.owner,self.addr,1000)).start();self.addCleanup(patch.stopall)
    def start(self):
        f=self.f
        l=self.H.NativeKillXPTrial(2.,[self.k.event_func.func],f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed,self.gate,'Character',0)
        self.assertTrue(l.begin(),f.messages);self.addCleanup(l._cleanup);return l
    def decide(self,owner=None):
        return self.lib.bl4_xp_decide(self.owner if owner is None else owner,self.addr,10,2000)
    def test_native_gate_only_during_original_event_once(self):
        l=self.start();self.assertEqual(len(self.f.hooks.entries),2);self.assertEqual(self.decide(),10)
        self.k.event(l);self.assertEqual(self.decide(self.owner+1),10);self.assertEqual(self.decide(),20);self.assertEqual(self.decide(),10)
        self.k.post(l);self.assertEqual(self.decide(),10);self.assertEqual(self.slot[1],1000);self.assertFalse(self.f.calls)
        self.k.event(l);self.assertEqual(self.decide(),20)
    def test_post_and_stop_disarm_unconsumed(self):
        l=self.start();self.k.event(l);self.k.post(l);self.assertEqual(self.decide(),10)
        self.k.event(l);l.stop('off');self.assertEqual(self.decide(),10);l.tick();self.assertFalse(self.f.hooks.entries)
    def test_missing_post_and_nested_event_disarm(self):
        l=self.start();self.k.event(l);self.k.event(l);self.assertEqual(self.decide(),10);l.tick();self.assertFalse(self.f.hooks.entries)
    def test_foreign_killer_and_permission_loss(self):
        l=self.start();self.k.event(l,killer=Node());self.assertEqual(self.decide(),10);self.resolve.assert_not_called()
        self.resolve.side_effect=lambda *a:(setattr(self.f,'allowed',False) or (self.owner,self.addr,1000))
        self.k.event(l);self.assertEqual(self.decide(),10)
    def test_missing_post_monitor_disarms(self):
        l=self.start();self.k.event(l);l.tick();self.assertEqual(self.decide(),10);self.assertFalse(self.f.hooks.entries)

    def test_entry_host_forwards_only_exact_identifier_during_event(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        so=Path(tmp.name)/'entry.so'
        subprocess.run(['c++','-std=c++17','-O2','-shared','-fPIC','-Wall','-Wextra','-Werror','native_reward/xp_site/decision.cpp','native_reward/reward_core.cpp','-o',str(so)],check=True)
        lib=C.CDLL(str(so));U=C.c_uint64
        lib.bl4_xp_configure_entry.argtypes=[C.c_void_p];lib.bl4_xp_configure_entry.restype=C.c_uint32
        lib.bl4_xp_entry_decide.argtypes=[U]*3;lib.bl4_xp_entry_decide.restype=U
        # Test-only nonexecuted trampoline sentinel; actual call tested in entry_witness.
        self.assertEqual(lib.bl4_xp_configure_entry(1),1)
        self.gate=self.H.NativeXPEntryGate(lib)
        ident=self.addr+16
        self.resolve.return_value=(self.owner,self.addr,1000,ident)
        l=self.start();self.k.event(l)
        self.assertTrue(self.resolve.call_args.kwargs['include_identifier'])
        self.assertEqual(lib.bl4_xp_entry_decide(self.owner,ident+8,10),10)
        self.assertEqual(lib.bl4_xp_entry_decide(self.owner,ident,10),20)
        self.k.post(l);self.assertEqual(lib.bl4_xp_entry_decide(self.owner,ident,10),10)
        self.k.event(l);l.stop('off');self.assertEqual(lib.bl4_xp_entry_decide(self.owner,ident,10),10)

    def test_recreated_host_uses_native_epoch(self):
        self.assertTrue(self.gate.arm(self.owner,self.addr,1000,0,20))
        self.assertEqual(self.decide(),20)
        self.gate.disarm()
        next_gate=self.H.NativeXPGate(self.lib)
        self.assertTrue(next_gate.arm(self.owner,self.addr,1000,0,20))
        self.assertEqual(self.decide(),20)
        self.assertEqual(self.decide(),10)
    def test_recreated_host_cannot_replace_armed_event(self):
        self.assertTrue(self.gate.arm(self.owner,self.addr,1000,0,20))
        next_gate=self.H.NativeXPGate(self.lib)
        self.assertFalse(next_gate.arm(self.owner,self.addr,1000,0,30))
        self.assertEqual(self.decide(),10)
