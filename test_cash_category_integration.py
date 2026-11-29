"""Native-shaped synthetic integration of continuous cash and category damage."""
from test_session_categories import SessionCategories
from test_combat_r13 import Node
from test_double_jump_r52 import p,t
from test_native_resource_rates import FGbxDefPtr,WrappedStruct

class CashCategoryIntegration(SessionCategories):
    def setUp(self):
        super().setUp(); f=self.f; R=self.R; self.m=m=f.base.m
        self.ck=m.CASH_LANE;self.dk=m.CATEGORY_LANE
        self.primary=R.TARGETS['progress_money'];self.generic=R.CASH_GENERIC
        f.values[self.generic]=('Float',1.5)
        f.defs.definitions[self.generic]=Node(Context=Node(_type=f.ctx),Value=Node(_type=f.val,Variable=f.key(self.generic)))
        actor=t('ActorContextResolver',R.ENGINE+'ActorContextResolver')
        et=t('GbxAttributeExpression',R.ENGINE+'GbxAttributeExpression')
        resolver=t('GbxExpressionValueResolver',R.ENGINE+'GbxExpressionValueResolver',p('Expression',R.S,Struct=et))
        f.defs.definitions[R.CASH_FORMULA]=Node(Context=Node(_type=actor),Value=Node(_type=resolver,Expression=Node(_type=et)))
        m.auto_master.value=True;m.auto_consent.value=True
        m.GUN_ACTOR_BACKEND.value=False;m.AUTO_OPTIONS['damage'].value=False
        m._PREVIEW_BY_KEY['damage'].value=2.;m._PREVIEW_BY_KEY['progress_money'].value=2.
        m.NATIVE_AUTO_OPTIONS[self.ck].value=True;m.NATIVE_AUTO_OPTIONS[self.dk].value=True
        m.automation_permitted=lambda:f.permission and not m.automation_fault()
    def cash(self,primary=True):
        f=self.f; R=self.R
        cls=R.SessionCashPrimary if primary else R.SessionCashGeneric
        b=(R.CashPrimaryBinding if primary else R.CashFormulaBinding)(f.fs,f.bound,lambda typ,Name:f.key(Name),FGbxDefPtr,f.defs,WrappedStruct)
        original=b.calls['GetValueOfAttribute']
        def read(k,owner,default):
            if k==R.CASH_LEVEL:return 25.
            if k==R.CASH_FORMULA:return 100.*f.values[self.primary][1]*f.values[self.generic][1]
            return original(k,owner,default)
        b.calls['GetValueOfAttribute']=read
        return cls('progress_money',2.,b,lambda:(f.pc,f.pawn,f.state,f.ok),lambda o:lambda:o,lambda:f.time,lambda:f.tid,f.messages.append,lambda:f.permission and self.m.native_rate_allowed(self.ck,2.))
    def add_cash(self,primary=True):
        c=self.cash(primary);self.m._automation_leases[self.ck]=c;self.m._automation_attempted.add(self.ck)
        self.assertTrue(c.begin(),self.f.messages);self.tick(c);self.assertEqual(c.phase,'active');return c
    def add_group(self):
        g=self.group();g.permission=lambda:self.f.permission and self.m.native_rate_allowed(self.dk,2.)
        for child in g.children:child.permission=g.permission
        self.m._automation_leases[self.dk]=g;self.m._automation_attempted.add(self.dk)
        self.assertTrue(g.begin(),self.f.messages);self.tick(g);self.assertEqual(g.phase,'active',self.f.messages);return g
    def advance(self,dt=.6):self.f.time+=dt;self.m.automation_tick()
    def pair(self,primary=True):return self.add_cash(primary),self.add_group()
    def test_primary_cash_and_both_categories(self):
        self.assertFalse(self.m.native_rate_allowed(self.dk,2.));c,g=self.pair();self.advance();self.assertEqual((c.phase,g.phase),('active','active'));self.assertEqual(self.values(),(2.,2.));self.assertEqual(self.f.values[self.primary][1],4.);self.assertEqual(len(self.f.calls),3)
    def test_generic_cash_and_categories_restore_order(self):
        c,g=self.pair(False);self.advance();self.assertEqual(self.f.values[self.generic][1],3.);self.m.NATIVE_AUTO_OPTIONS[self.ck].value=False
        self.advance();self.assertEqual((c.phase,g.phase),('active','verify'));self.assertEqual(self.values(),(1.,1.));self.assertEqual(self.f.values[self.generic][1],3.)
        self.advance();self.advance();self.assertEqual((c.phase,g.phase),('done','done'));self.assertEqual(self.f.values[self.generic][1],1.5);self.assertEqual([x[0] for x in self.f.calls],[self.generic,*self.keys(),*reversed(self.keys()),self.generic])
    def test_primary_cash_disable_order(self):
        c,g=self.pair();self.m.NATIVE_AUTO_OPTIONS[self.ck].value=False;self.advance();self.assertEqual((c.phase,g.phase),('active','verify'));self.assertEqual(self.f.values[self.primary][1],4.);self.advance();self.advance();self.assertEqual((c.phase,g.phase),('done','done'));self.assertEqual(self.f.values[self.primary][1],2.)
    def test_category_disable_keeps_cash(self):
        c,g=self.pair();self.m.NATIVE_AUTO_OPTIONS[self.dk].value=False;self.advance();self.advance();self.assertEqual((c.phase,g.phase),('active','done'));self.assertEqual(self.f.values[self.primary][1],4.);self.assertEqual(self.values(),(1.,1.))
    def test_cash_edit_drains_group_first(self):
        c,g=self.pair();self.m._PREVIEW_BY_KEY['progress_money'].value=3.;c.next_selection=3.;self.advance();self.assertEqual((c.phase,g.phase),('active','verify'));self.advance();self.advance();self.assertEqual((c.phase,g.phase),('done','done'));self.assertTrue({self.ck,self.dk}<=self.m._automation_attempted)
    def test_permission_loss_restores_categories_first(self):
        c,g=self.pair();self.f.permission=False;self.f.ok=False;self.advance();self.assertEqual((c.phase,g.phase),('active','verify'));self.advance();self.advance();self.assertEqual((c.phase,g.phase),('done','done'));self.assertFalse(self.m.automation_fault())
    def test_pending_cash_drains_existing_group(self):
        self.m.NATIVE_AUTO_OPTIONS[self.ck].value=False;g=self.add_group();self.m.NATIVE_AUTO_OPTIONS[self.ck].value=True;self.assertFalse(self.m.native_rate_allowed(self.ck,2.));self.advance();self.assertEqual(g.phase,'verify');self.assertFalse(self.m.native_rate_allowed(self.ck,2.));self.advance();self.assertEqual(g.phase,'done');self.assertTrue(self.m.native_rate_allowed(self.ck,2.))
    def test_cash_formula_failure_defers_until_group_drained(self):
        c,g=self.pair();c.binding.formula=lambda pawn:('invalid',);self.advance();self.assertTrue(c.stop_requested);self.assertTrue(g.stop_requested);self.assertEqual(self.f.values[self.primary][1],4.);self.advance();self.assertEqual(g.phase,'verify');self.advance();self.assertTrue(c.fault);self.assertEqual(g.phase,'done');self.assertEqual(self.f.values[self.primary][1],2.)
    def test_foreign_generic_cash_drift_does_not_overwrite(self):
        c,g=self.pair(False);self.f.values[self.generic]=('Float',7.);self.advance();self.advance();self.advance();self.assertTrue(c.fault or g.fault);self.assertEqual(self.f.values[self.generic][1],7.);self.assertEqual(self.values(),(1.,1.))
    def test_restore_all_order(self):
        c,g=self.pair();self.m.stop_automation('Restore All');self.advance();self.assertEqual((c.phase,g.phase),('active','verify'));self.advance();self.advance();self.assertEqual((c.phase,g.phase),('done','done'));self.assertFalse(self.m._automation_leases)
    def test_scope_loss_at_admission_prevents_write(self):
        import threading
        c=self.add_cash();g=self.group();c.thread=threading.get_ident;c.record=(*c.record[:2],threading.get_ident(),c.record[3]);c.board_key=('foreign',0)
        g.permission=lambda:all(self.m.cooperating_cash_scope(child,c) for child in g.children)
        for child in g.children:child.permission=g.permission
        self.assertFalse(g.begin());self.assertEqual(len(self.f.calls),1);self.assertEqual(self.values(),(1.,1.))
