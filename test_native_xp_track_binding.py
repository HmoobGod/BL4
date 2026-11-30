"""Exercise actual reflected-layout resolver; no game or hook installation."""
import unittest
from test_foundation import Test
from test_combat_r13 import Node, desc, arraydesc
from test_double_jump_r52 import p,t

class NativeXPTrackBinding(unittest.TestCase):
    def setUp(self):
        self.base=Test();self.base.setUp();self.addCleanup(self.base.tearDown)
        from bl4_custom_foundation import xp_telemetry as x
        self.x=x
        token=t('SName','/Fixture.SName')
        self.points=p('ExperiencePoints','ZUInt64Property',Offset_Internal=8,ElementSize=8)
        entry=t('PlayerExperienceState',x.ENTRY,desc('ExperienceId',token),p('ExperienceLevel','ZIntProperty'),self.points,p('bIsUnlocked','ZBoolProperty'))
        self.inner=desc('inner',entry);self.inner.ElementSize=32;self.inner.Offset_Internal=0
        class Array(list):
            def _get_address(self):return 0x2000
        def row(n,l,v,addr):
            r=Node(_type=entry,ExperienceId=Node(_type=token,decoded=n),ExperienceLevel=l,ExperiencePoints=v,bIsUnlocked=True)
            r._get_address=lambda:addr
            return r
        self.arr=Array([row('Character',10,5000,0x4000),row('Specialization',2,1200,0x4020)])
        self.ps=Node(Class=t('OakPlayerState',x.PLAYER,arraydesc('ExperienceState',self.inner)),ExperienceState=self.arr)
        self.ps._get_address=lambda:0x1000
        self.scope=[Node(PlayerState=self.ps),Node(),Node(),True]
    def bind(self,name='Character'):
        return self.x.native_track_binding(lambda:self.scope,lambda v:v.decoded,name)
    def test_resolves_exact_unlocked_live_slots(self):
        self.assertEqual(self.bind(),(0x1000,0x4000,5000))
        self.assertEqual(self.bind('Specialization'),(0x1000,0x4020,1200))
    def test_wrong_field_offset_rejected(self):
        self.points.Offset_Internal=16
        with self.assertRaises(ValueError):self.bind()
    def test_wrong_stride_or_copied_wrapper_rejected(self):
        self.arr[1]._get_address=lambda:0x5000
        with self.assertRaises(ValueError):self.bind()
    def test_locked_and_unknown_track_rejected(self):
        self.arr[0].bIsUnlocked=False
        for n in ('Character','Unknown'):
            with self.assertRaises(ValueError):self.bind(n)
    def test_scope_loss_rejected(self):
        self.scope[3]=False
        with self.assertRaises(ValueError):self.bind()
    def test_reallocation_rejected(self):
        calls=[0]
        def context():
            calls[0]+=1
            if calls[0]==2:
                self.arr[0]._get_address=lambda:0x6000
                self.arr[1]._get_address=lambda:0x6020
            return self.scope
        with self.assertRaises(ValueError):self.x.native_track_binding(context,lambda v:v.decoded,'Character')

    def test_reflected_single_name_and_track_binding(self):
        token_type=t('SToken','/Script/CoreUObject.SToken',p('Name','ZNameProperty'))
        name_type=t('SName','/Script/CoreUObject.SName',p('TokenCount','ZIntProperty'),desc('InlineTokens',token_type),arraydesc('ExternalTokens',desc('inner',token_type)))
        entry=self.inner.Struct
        # Keep the actual reflected entry descriptor consistent with the wrapper.
        old=entry._properties
        entry._properties=lambda:[desc('ExperienceId',name_type) if x.Name=='ExperienceId' else x for x in old()]
        for item,label in zip(self.arr,('Character','Specialization')):
            item.ExperienceId=Node(_type=name_type,TokenCount=1,InlineTokens=Node(_type=token_type,Name=label),ExternalTokens=[])
        self.assertEqual(self.x.native_track_binding(lambda:self.scope,None,'Character'),(0x1000,0x4000,5000))
        self.assertEqual(self.x.snapshot_experience_tracks(self.ps)[1][0],'Specialization')
        for field,invalid in [('TokenCount',2),('ExternalTokens',[self.arr[0].ExperienceId.InlineTokens])]:
            value=self.arr[0].ExperienceId;original=getattr(value,field);setattr(value,field,invalid)
            with self.assertRaises(ValueError):self.x.decode_single_experience_id(value)
            setattr(value,field,original)
        self.arr[0].ExperienceId.InlineTokens.Name=123
        with self.assertRaises(ValueError):self.x.decode_single_experience_id(self.arr[0].ExperienceId)

    def test_entry_binding_requires_inline_identifier_address(self):
        token=self.arr[0].ExperienceId._type
        token._path_name=lambda:'/Script/CoreUObject.SName'
        desc_=next(p for p in self.inner.Struct._properties() if p.Name=='ExperienceId')
        desc_.Offset_Internal=16;desc_.ElementSize=16
        for i,item in enumerate(self.arr):
            item.ExperienceId._get_address=lambda i=i:0x4010+i*32
        got=self.x.native_track_binding(lambda:self.scope,lambda v:v.decoded,'Character',include_identifier=True)
        self.assertEqual(got,(0x1000,0x4000,5000,0x4010))
        self.arr[0].ExperienceId._get_address=lambda:0x8000
        with self.assertRaises(ValueError):
            self.x.native_track_binding(lambda:self.scope,lambda v:v.decoded,'Character',include_identifier=True)
