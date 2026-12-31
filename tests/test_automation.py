"""Otomasyon (gözcü, yedek deposu, olaylar, otomatik başlatma) testleri."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import automation as auto
from app.utils.verify import verify_fla_file

DOM = (b'<DOMDocument xmlns="http://ns.adobe.com/xfl/2008/" xflVersion="2.1">'
       b'<timelines><DOMTimeline name="Scene 1"><layers/></DOMTimeline></timelines>'
       b'</DOMDocument>')


def make_fla(path, extra=b""):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("DOMDocument.xml", DOM + extra)
        z.writestr("anim.xfl", "PROXY-CS5")


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_tek_yedek_tutulur_onceki_silinir(self):
        store = auto.BackupStore(os.path.join(self.dir, "backups"))
        path = os.path.join(self.dir, "proje.fla")
        make_fla(path, b"v1")
        first = store.snapshot(path)
        self.assertTrue(first and os.path.isfile(first))
        make_fla(path, b"v2")
        second = store.snapshot(path)
        self.assertTrue(second and os.path.isfile(second))
        snaps = store.snapshots(path)
        self.assertEqual(len(snaps), 1, "yalnızca son sağlam kopya tutulmalı")
        self.assertFalse(os.path.exists(first), "önceki kopya silinmeli")
        self.assertEqual(store.latest(path), second)
        # Değişmeyen dosya tekrar yedeklenmez
        self.assertIsNone(store.snapshot(path))

    def test_guard_bozulan_dosyayi_kurtarir(self):
        watch = os.path.join(self.dir, "projeler")
        os.makedirs(watch)
        path = os.path.join(watch, "sahne.fla")
        make_fla(path)
        guard = auto.Guard(auto.BackupStore(os.path.join(self.dir, "backups")))
        guard._seen[path] = {"sig": (os.stat(path).st_size, os.stat(path).st_mtime_ns),
                             "stable": True}
        self.assertIsNone(guard._handle(path))  # sağlam -> yedeklendi
        self.assertIsNotNone(guard.store.latest(path))

        # Dosya 0x00 ile bozuldu
        with open(path, "wb") as fh:
            fh.write(b"\x00" * 2000)
        guard._seen.pop(path, None)
        self.assertEqual(guard.scan([watch]), [])  # ilk tur: kararlılık bekleniyor
        events = guard.scan([watch])              # ikinci tur: kurtarma
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev["type"], "recovered")
        self.assertTrue(os.path.isfile(ev["restored"]))
        self.assertEqual(os.path.basename(ev["restored"]),
                         "sahne_KurtarıldıAnimFix.fla")
        ok, errors = verify_fla_file(ev["restored"])
        self.assertTrue(ok, errors)

        # Yeni gözcü (yeniden başlatma) aynı yedek için tekrar kopya üretmez
        guard2 = auto.Guard(guard.store)
        guard2.scan([watch])
        self.assertEqual(guard2.scan([watch]), [])

    def test_kurtarma_adi_cakismaz(self):
        src = os.path.join(self.dir, "proje.fla")
        snap = os.path.join(self.dir, "snap.fla")
        make_fla(src)
        make_fla(snap)
        first = auto.restore_copy(src, snap)
        self.assertEqual(os.path.basename(first), "proje_KurtarıldıAnimFix.fla")
        second = auto.restore_copy(src, snap)
        self.assertEqual(os.path.basename(second), "proje_KurtarıldıAnimFix_2.fla")
        self.assertNotEqual(first, second)

    def test_olaylar_kaydedilir_ve_okunur(self):
        ev_file = os.path.join(self.dir, "events.json")
        with mock.patch.object(auto, "EVENTS_FILE", ev_file):
            auto.append_events([{"type": "recovered", "restored": "x.fla"}])
            auto.append_events([{"type": "recovered", "restored": "y.fla"}])
            evs = auto.pop_events()
            self.assertEqual([e["restored"] for e in evs], ["x.fla", "y.fla"])
            self.assertEqual(auto.pop_events(), [])

    def test_config_kaydet_yukle(self):
        cfg_file = os.path.join(self.dir, "config.json")
        with mock.patch.object(auto, "CONFIG_FILE", cfg_file):
            cfg = auto.load_config()
            self.assertFalse(cfg["enabled"])
            cfg.update({"enabled": True, "folders": [self.dir]})
            auto.save_config(cfg)
            self.assertTrue(auto.load_config()["enabled"])
            self.assertEqual(auto.load_config()["folders"], [self.dir])

    def test_animate_calismiyor_mu_cokmez(self):
        self.assertIsInstance(auto.is_adobe_animate_running(), bool)

    @unittest.skipIf(os.name == "nt", "Linux oturum açılış kaydı testi")
    def test_otomatik_baslatma_kur_kaldir(self):
        cfg_home = os.path.join(self.dir, "xdg")
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": cfg_home, "HOME": self.dir}):
            self.assertFalse(auto.is_autostart_installed())
            self.assertTrue(auto.install_autostart())
            self.assertTrue(auto.is_autostart_installed())
            desktop = os.path.join(cfg_home, "autostart", "animfixer-guard.desktop")
            with open(desktop, encoding="utf-8") as fh:
                content = fh.read()
            self.assertIn("--guard", content)
            self.assertTrue(auto.remove_autostart())
            self.assertFalse(auto.is_autostart_installed())

    def test_gui_import(self):
        from app import gui
        self.assertTrue(hasattr(gui, "run_gui"))


if __name__ == "__main__":
    unittest.main()
