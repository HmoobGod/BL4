"""Default-clean F8 presentation; compare controls and preserve safety notices."""
import unittest
from unittest.mock import patch
from test_batch import Batch


class CleanF8(unittest.TestCase):
    def setUp(self):
        self.b=Batch(); self.b.setUp(); self.addCleanup(self.b.doCleanups)
        self.m=self.b.m; self.ui=self.b.gui.imgui

    def render(self,cat=0,details=False):
        self.m._category=cat; self.ui.labels=[]; self.ui.clicks=set()
        self.ui.edits={'Show explanations and technical details':details}
        self.m.draw();return list(self.ui.labels)

    def test_default_and_reduction_preserve_controls(self):
        self.assertFalse(self.m._show_menu_details)
        controls=[]
        for method in ('checkbox','button','slider_float'):
            fn=getattr(self.ui,method)
            def capture(label,*args,_fn=fn,_method=method):
                controls.append((_method,label));return _fn(label,*args)
            patcher=patch.object(self.ui,method,side_effect=capture);patcher.start();self.addCleanup(patcher.stop)
        for cat in range(len(self.m.CATEGORIES)):
            controls.clear();simple=self.render(cat);expected=list(controls)
            controls.clear();full=self.render(cat,True)
            self.assertEqual(expected,controls,cat)
            self.assertLessEqual(sum(map(len,simple)),sum(map(len,full)),cat)
            if cat in (0,1,4,5,6):
                control_chars=sum(len(label) for _,label in controls)
                self.assertLess(sum(map(len,simple))-control_chars,(sum(map(len,full))-control_chars)*.8,cat)
        self.assertFalse(self.b.f.writes)

    def test_details_restores_original_explanation(self):
        clean=self.render(0);full=self.render(0,True)
        text='Damage slider uses equipped ordinary gun fire behavior by default'
        self.assertFalse(any(text in x for x in clean));self.assertTrue(any(text in x for x in full))
        self.assertIn('Restore All',clean);self.assertIn('Close menu',clean)
        self.assertIn('I use Offline Local Only; tuning mods disabled##persistent_offline',clean)

    def test_critical_warnings_remain(self):
        self.m._native_overtime_used=True;self.m._loot_test_status='HOLD: test rejected'
        with patch.object(self.m,'health_fault',return_value=True):
            for cat in (0,1,3,5,6):
                labels=self.render(cat)
                self.assertIn('FAULT LATCHED: exit game immediately; do not play.',labels)
                self.assertIn('HOLD: test rejected',labels)
                self.assertTrue(any('Native timed recovery test attempted' in x for x in labels))
                self.assertIn('Restore All',labels)

    def test_status_helper_hides_only_idle_off(self):
        self.ui.labels=[]
        for text in ('Off','reload: Off','Off / restoring','HOLD: blocked','Active','FAULT: exit'):
            self.m.menu_status_line(self.ui,text)
        self.assertEqual(self.ui.labels,['Off / restoring','HOLD: blocked','Active','FAULT: exit'])
        self.m._show_menu_details=True;self.m.menu_status_line(self.ui,'Off')
        self.assertEqual(self.ui.labels[-1],'Off')
