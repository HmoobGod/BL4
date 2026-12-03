import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
import reward_trial as R


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.paks=self.root/'OakGame/Content/Paks';self.paks.mkdir(parents=True)
        self.old=self.paks/'pakchunk0-Windows_22_P.pak';self.new=self.paks/'pakchunk0-Windows_23_P.pak'
        for p in (self.old,self.new):p.write_bytes(b'abc')
        self.member='../../../Engine/Content/_NCS/Nexus-Data-inv0.ncs';self.pinned=[self.old,self.new]
        self.data=b'original';self.entries={p:{self.member:1} for p in self.pinned}
        self.collector=SimpleNamespace(discover=lambda *_:self.pinned,_priority=lambda p:(int(p.name.split('_')[1]),0))
        self.backend=SimpleNamespace(list_entries=lambda p:self.entries[p],read_entry=lambda *_:self.data)
        self.snapshot={'indexed_paks':[{'name':p.name,'size':p.stat().st_size,'priority':self.collector._priority(p)} for p in self.pinned]}
        self.targets=[{'name':'Nexus-Data-inv0.ncs','entry':self.member,'pak':self.new.name,'sha256':hashlib.sha256(self.data).hexdigest(),'size':len(self.data)}]
    def audit(self):return R.inspect_sources(self.root,None,self.collector,self.backend,self.snapshot,self.targets)
    def test_original_sources_and_unrelated_pak(self):
        mod=self.paks/'unrelated_999_P.pak';mod.write_bytes(b'abc');self.entries[mod]={'unrelated.ncs':1}
        self.assertEqual(self.audit(),3)
    def test_conflicting_mod_and_unreadable_index(self):
        mod=self.paks/'reward_999_P.pak';mod.write_bytes(b'abc')
        with self.assertRaisesRegex(ValueError,'Cannot inspect'):self.audit()
        self.entries[mod]={self.member:1}
        with self.assertRaisesRegex(ValueError,'Competing'):self.audit()
    def test_source_drift_and_deleted_winner(self):
        self.data=b'changed!'
        with self.assertRaisesRegex(ValueError,'bytes changed'):self.audit()
        self.entries[self.new]={self.member:None}
        with self.assertRaisesRegex(ValueError,'Winning source changed'):self.audit()
    def test_inventory_changed(self):
        self.new.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'inventory changed'):self.audit()
    def test_stage_no_overwrite_and_exact_rollback(self):
        src=self.root/'candidate.pak';src.write_bytes(b'candidate');dst=self.paks/R.TRIAL_NAME;digest=R.sha(src)
        R.write_trial(src,dst,digest);self.assertEqual(R.sha(dst),digest)
        with self.assertRaises(FileExistsError):R.write_trial(src,dst,digest)
        self.assertTrue(R.remove_trial(dst,{digest}));self.assertFalse(R.remove_trial(dst,{digest}))
        dst.write_bytes(b'foreign')
        with self.assertRaises(ValueError):R.remove_trial(dst,{digest})
        self.assertEqual(dst.read_bytes(),b'foreign')
