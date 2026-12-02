"""Synthetic ordinary gear table probability experiment; no game execution."""
import unittest
from test_dedicated_drop import DedicatedDropTests
from test_f8_simple import SimpleF8
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr,WrappedStruct

class WorldDropTests(unittest.TestCase):
    def setUp(self):
        self.d=DedicatedDropTests();self.d.setUp();self.addCleanup(self.d.doCleanups)
        self.f=f=self.d.f;self.C=C=f.C;self.actor=self.d.actor
        self.table=t('GbxUEDataTableDef',C.WORLD_TABLE_TYPE)
        self.table.definitions={C.WORLD_TABLE:Node(Context=None,Value=None)}
        self.handle_type=t('DataTableValueHandle',C.WORLD_HANDLE,p('DataTable','ZGbxDefPtrProperty'),p('RowName','ZNameProperty'),p('ColumnName','ZNameProperty'))
        self.param_type=t('GbxParam',C.WORLD_PARAM)
        self.handle=WrappedStruct(_type=self.handle_type,DataTable=FGbxDefPtr(C.WORLD_TABLE,self.table,True),RowName='Normal',ColumnName=sorted(C.WORLD_COLUMNS)[0])
        self.native=WrappedStruct(_type=self.param_type,value=.15);self.calls=[];self.on_get=None;self.on_read=None;self.on_make=None;self.witness_bad=False;self.out_echo=True;self.bad_handle=False;self.bad_param=False;self.missing_echo=False
        self.objects={}
        for path,props,call in ((C.WORLD_GET,[p('ValueHandle','ZStructProperty',Struct=self.handle_type),p('ContextSource','ZObjectProperty',PropertyClass=Node(Name='/Script/CoreUObject.Object')),p('ReturnValue','ZStructProperty',Struct=self.param_type)],self.get_native),(C.WORLD_READ,[p('GbxParam','ZStructProperty',Struct=self.param_type),p('Context','ZObjectProperty',PropertyClass=Node(Name='/Script/CoreUObject.Object')),p('ReturnValue','ZFloatProperty')],self.read),(C.WORLD_MAKE,[p('Value','ZFloatProperty'),p('ReturnValue','ZStructProperty',Struct=self.param_type)],self.make)):
            # Historical SDK flags: const input, reference + OutParm; native
            # return is OutParm + ReturnParm and excluded from echo list.
            for i,prop in enumerate(props):prop.PropertyFlags=0x580 if i==len(props)-1 else 0x80
            if path!=C.WORLD_MAKE:props[0].PropertyFlags|=0x08000102
            prefix,name=path.rsplit(':',1);obj=self.objects.setdefault(prefix,Node());outer=Node(Name=prefix,ClassDefaultObject=obj)
            fn=Node(Name=path,Outer=outer,NumParams=len(props),_properties=lambda props=props:props)
            def bound(*a,call=call):self.assertTrue(f.hooks.bypassing);return call(*a)
            bound.func=fn;setattr(obj,name,bound);f.funcs.append(fn)
        self.obj=self.objects[C.WORLD_GET.rsplit(':',1)[0]];self.func=self.obj.GetDataTableValueFromHandle
        self.binding=self.bind()
    def bind(self):return self.C.WorldDropBinding(self.f.funcs,FGbxDefPtr,self.table,WrappedStruct)
    def get_native(self,h,o):
        self.calls.append('get');self.assertIs(h,self.handle)
        if self.on_get:self.on_get()
        if not self.out_echo or self.missing_echo:return self.native
        echo=WrappedStruct(_type=self.handle_type,DataTable=h.DataTable,RowName='Elite' if self.bad_handle else h.RowName,ColumnName=h.ColumnName)
        return self.native,echo
    def read(self,v,o):
        self.calls.append('read')
        if self.on_read:self.on_read()
        value=.123 if self.witness_bad and v is not self.native else v.value
        if not self.out_echo:return value
        return value,Node() if self.bad_param else WrappedStruct(_type=self.param_type,value=v.value)
    def make(self,v):
        self.calls.append('make')
        if self.on_make:self.on_make()
        return WrappedStruct(_type=self.param_type,value=v)
    def lane(self,scale=3.):
        f=self.f;return self.C.WorldDropTrial(scale,self.binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
    def start(self):
        l=self.lane();self.assertTrue(l.begin(),self.f.messages);self.addCleanup(l.stop,'end');return l
    def event(self,l):self.d.event(l)
    def pre(self,l,**kw):return l.pre(self.C.WORLD_GET,kw.get('obj',self.obj),Node(ValueHandle=self.handle,ContextSource=kw.get('owner',self.actor)),kw.get('ret',self.f.hooks.Unset),self.func)
    def test_all_66_cells(self):
        l=self.start();self.event(l)
        for row in self.C.WORLD_ROWS:
            for col in self.C.WORLD_COLUMNS:
                self.handle.RowName=row;self.handle.ColumnName=col
                result=self.pre(l);self.assertIs(result[0],self.f.hooks.Block);self.assertAlmostEqual(result[1].value,.45)
        self.assertEqual(l.count,66);self.assertEqual(self.calls,['get','read','make','read']*66)
    def test_no_event_and_post(self):
        l=self.start();self.assertIsNone(self.pre(l));self.event(l);self.d.post(l);self.assertIsNone(self.pre(l));self.assertFalse(self.calls)
    def test_excluded_columns_and_rows(self):
        l=self.start();self.event(l);old=self.handle.ColumnName
        for col in ('CurrencyOrAmmo_Probability_37_20336330485BF8094151B0A668345FAC','EXP_Multiplier_36_615DFBBD414624D661EFA8842830565E','Guns_HowMany_61_9DA525DF4203F34702DC1F8EEE38F2B1','unknown'):
            self.handle.ColumnName=col;self.assertIsNone(self.pre(l))
        self.handle.ColumnName=old;self.handle.RowName='Unknown';self.assertIsNone(self.pre(l));self.assertFalse(self.calls)
    def test_cap_zero_and_invalid(self):
        l=self.start();self.event(l)
        for n in (0.,-1.,1.,1.1,float('nan'),True):
            self.native.value=n;self.assertIs(self.pre(l)[1],self.native)
        self.native.value=.75;self.assertEqual(self.pre(l)[1].value,1.);self.assertEqual(l.count,1)
    def test_foreign_killer_context_prior_override(self):
        l=self.start();self.actor.KillerActor=Node();self.event(l);self.assertIsNone(self.pre(l));self.actor.KillerActor=self.f.pawn;self.event(l)
        self.assertIsNone(self.pre(l,owner=Node()));self.assertIsNone(self.pre(l,ret=self.native));self.assertIsNone(self.pre(l,obj=Node()));self.assertFalse(self.calls)
    def test_table_identity_changed_before_read(self):
        l=self.start();self.event(l);self.table.definitions[self.C.WORLD_TABLE]=Node(Context=None,Value=None);self.assertIsNone(self.pre(l));self.assertFalse(self.calls)
    def test_scope_lost_during_original(self):
        l=self.start();self.event(l);self.on_get=lambda:setattr(self.f,'allowed',False);self.assertIs(self.pre(l)[1],self.native);self.assertEqual(self.calls,['get']);l.tick();self.assertFalse(self.f.hooks.entries)
    def test_scope_lost_during_conversion(self):
        l=self.start();self.event(l);self.on_read=lambda:setattr(self.f,'allowed',False);self.assertIs(self.pre(l)[1],self.native);self.assertEqual(self.calls,['get','read'])
    def test_scope_lost_during_make(self):
        l=self.start();self.event(l);self.on_make=lambda:setattr(self.actor,'KillerActor',Node());self.assertIs(self.pre(l)[1],self.native);self.assertEqual(self.calls,['get','read','make'])
    def test_roundtrip_fail(self):
        l=self.start();self.event(l);self.witness_bad=True;self.assertIs(self.pre(l)[1],self.native);self.assertTrue(l.stop_requested);self.assertEqual(l.count,0)
    def test_wrong_param_type(self):
        l=self.start();self.event(l);self.native=Node(value=.15);self.assertIsNone(self.pre(l));self.assertTrue(l.fault)
    def test_reentrant_get_bypasses(self):
        l=self.start();self.event(l);self.on_get=lambda:self.assertIsNone(self.pre(l));self.assertAlmostEqual(self.pre(l)[1].value,.45);self.assertEqual(self.calls.count('get'),1)
    def test_wrong_signature_and_missing_api(self):
        self.func.func.NumParams=4
        with self.assertRaises(ValueError):self.bind()
        self.func.func.NumParams=3;self.f.funcs.remove(self.func.func)
        with self.assertRaises(ValueError):self.bind()
    def test_invalid_table_echo_preserves_original_once(self):
        l=self.start();self.event(l);self.bad_handle=True
        self.assertIs(self.pre(l)[1],self.native);self.assertEqual(self.calls,['get']);self.assertTrue(l.stop_requested);self.assertEqual(l.count,0)
    def test_missing_table_echo_preserves_original_once(self):
        l=self.start();self.event(l);self.missing_echo=True
        self.assertIs(self.pre(l)[1],self.native);self.assertEqual(self.calls,['get']);self.assertTrue(l.stop_requested)
    def test_invalid_float_echo_preserves_original_once(self):
        l=self.start();self.event(l);self.bad_param=True
        self.assertIs(self.pre(l)[1],self.native);self.assertEqual(self.calls,['get','read']);self.assertTrue(l.stop_requested)
    def test_explicit_scalar_signature_supported(self):
        for path in (self.C.WORLD_GET,self.C.WORLD_READ):
            next(f for f in self.f.funcs if f._path_name()==path)._properties()[0].PropertyFlags=0x80
        self.out_echo=False;self.binding=self.bind();l=self.start();self.event(l)
        self.assertAlmostEqual(self.pre(l)[1].value,.45)
    def test_mutable_output_refused(self):
        self.func.func._properties()[0].PropertyFlags=0x08000180
        with self.assertRaisesRegex(ValueError,'mutable output'):self.bind()
    def test_partial_cleanup(self):
        self.f.hooks.fail_on=self.C.DROP_PATH;l=self.lane();self.assertFalse(l.begin());self.assertFalse(self.f.hooks.entries)
    def test_factory(self):
        import sys, threading,time
        from unittest.mock import patch
        f=self.f;m=f.base.m;h=f.hooks
        h.entries[(m._MONITOR_PATH,h.Type.POST_UNCONDITIONAL,m._MONITOR_ID)]='monitor'
        sdk=Node(hooks=h,unreal=Node(FGbxDefPtr=FGbxDefPtr,WrappedStruct=WrappedStruct,WeakPointer=lambda o:lambda:o),find_all=lambda cls,exact=False:[f.attr,self.table] if cls=='ScriptStruct' else f.funcs)
        for fn in f.funcs:
            path=fn._path_name();fn.Name=path.rsplit(':',1)[1];fn._path_name=lambda path=path:path
        m.bound_session=lambda _:'scope';m.current_session=lambda _:(f.pc,f.pawn,f.world,f.eligible)
        m._monitor_registered=True;m._monitor_thread=threading.get_ident();m._monitor_seen=time.monotonic();m._offline_confirmed=True;m.report_live=f.messages.append
        with patch.dict(sys.modules,{'unrealsdk':sdk}):
            m.execute_activation(m.WORLD_DROP_KEY,3.);l=m._health_pulse;self.assertTrue(m.health_active(),f.messages);self.event(l);self.assertAlmostEqual(self.pre(l)[1].value,.45);self.d.post(l);m.stop_health_pulse('restore');l.tick();self.assertFalse(m.health_active());self.assertEqual(len(h.entries),1)

    def quantity_setup(self):
        C=self.C;f=self.f;self.quantity_native=2;self.quantity_reads=1
        self.handle.ColumnName=sorted(C.QUANTITY_COLUMNS)[0]
        path=C.QUANTITY_RESOLVE;prefix,name=path.rsplit(':',1);obj=self.objects[prefix]
        props=[p('Param','ZStructProperty',Struct=self.param_type),
            p('Context','ZObjectProperty',PropertyClass=Node(Name='/Script/CoreUObject.Object')),
            p('ReturnValue','ZIntProperty')]
        for i,q in enumerate(props):q.PropertyFlags=0x580 if i==2 else 0x80
        props[0].PropertyFlags|=0x08000102
        fn=Node(Name=path,Outer=Node(Name=prefix,ClassDefaultObject=obj),NumParams=3,_properties=lambda:props)
        def resolve(param,owner):
            self.assertTrue(f.hooks.bypassing);self.calls.append('resolve')
            for _ in range(self.quantity_reads):
                self.pre(self.quantity_trial,owner=owner)
            if self.on_read:self.on_read()
            return self.quantity_native,param
        resolve.func=fn;setattr(obj,name,resolve);f.funcs.append(fn);self.quantity_obj=obj;self.quantity_func=resolve
        binding=C.QuantityBinding(f.funcs,FGbxDefPtr,self.table,WrappedStruct)
        l=C.QuantityTrial(3.,binding,f.hooks,lambda:(f.pc,f.pawn,f.world,f.eligible),lambda o:lambda:o,lambda:f.now,lambda:f.tid,f.messages.append,lambda:f.allowed)
        self.quantity_trial=l
        self.assertTrue(l.begin(),f.messages);self.addCleanup(l.stop,'end');self.event(l)
        return l

    def resolve_quantity(self,l):
        return l.pre(self.C.QUANTITY_RESOLVE,self.quantity_obj,
            Node(Param=self.native,Context=self.actor),self.f.hooks.Unset,self.quantity_func)

    def test_quantity_original_resolved_once(self):
        l=self.quantity_setup();self.assertEqual(self.resolve_quantity(l),(self.f.hooks.Block,6))
        self.assertEqual(self.calls,['resolve']);self.assertEqual(l.count,1)

    def test_quantity_no_provenance_preserves_native(self):
        l=self.quantity_setup();self.quantity_reads=0
        self.assertEqual(self.resolve_quantity(l),(self.f.hooks.Block,2));self.assertEqual(l.count,0)

    def test_quantity_multiple_reads_ambiguous(self):
        l=self.quantity_setup();self.quantity_reads=2
        self.assertEqual(self.resolve_quantity(l),(self.f.hooks.Block,2));self.assertEqual(l.count,0)

    def test_quantity_excludes_probability_and_currency(self):
        l=self.quantity_setup()
        for col in (sorted(self.C.WORLD_COLUMNS)[0],'CurrencyAmmo_HowMany_60_E09620F34AF446618F731D8CED6476B2','Unknown'):
            self.handle.ColumnName=col
            self.assertEqual(self.resolve_quantity(l),(self.f.hooks.Block,2))
        self.assertEqual(l.count,0)

    def test_quantity_zero_cap_and_native_above_cap(self):
        l=self.quantity_setup()
        for n,v in ((0,0),(10,25),(30,30),(-1,-1)):
            self.quantity_native=n;self.assertEqual(self.resolve_quantity(l),(self.f.hooks.Block,v))
        self.assertEqual(l.count,1)

    def test_quantity_permission_loss_returns_original(self):
        l=self.quantity_setup();self.on_read=lambda:setattr(self.f,'allowed',False)
        self.assertEqual(self.resolve_quantity(l),(self.f.hooks.Block,2));self.assertEqual(l.count,0)
        l.tick();self.assertFalse(self.f.hooks.entries)

    def test_quantity_event_ends(self):
        l=self.quantity_setup();self.d.post(l)
        self.assertIsNone(self.resolve_quantity(l));self.assertFalse(self.calls)

class WorldDropUI(SimpleF8):
    def test_world_drop_slider_reused(self):
        m=self.m;m._compact_view=True;m._category=2;m._PREVIEW_BY_KEY['drops'].value=3.;seen=[];m.activate_feature=lambda *a:seen.append(a)
        labels=self.render(clicks=['Test ordinary gear drop rate (30 sec)']);self.assertIn('Test ordinary gear drop rate (30 sec)',labels);self.assertEqual(seen,[(m.WORLD_DROP_KEY,3.)])

    def test_quantity_distinct_control(self):
        m=self.m;m._compact_view=True;m._category=2;m._PREVIEW_BY_KEY['loot_quantity'].value=3.
        seen=[];m.activate_feature=lambda *a:seen.append(a)
        labels=self.render(clicks=['Test resolved loot quantity (30 sec)'])
        self.assertIn('Test resolved loot quantity (30 sec)',labels);self.assertEqual(seen,[(m.QUANTITY_DROP_KEY,3.)])
        self.assertIsNot(m._PREVIEW_BY_KEY['loot_quantity'],m._PREVIEW_BY_KEY['drops'])
