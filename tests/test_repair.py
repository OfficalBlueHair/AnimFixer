"""Tanı, kurtarma ve doğrulama testleri."""
import os
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.modules.archive_repair import ArchiveModule
from app.modules.diagnose_mod import DiagnoseModule
from app.modules.fla_repair import FlaModule
from app.utils.diagnose import diagnose_file

DOM = (b'<DOMDocument xmlns="http://ns.adobe.com/xfl/2008/" xflVersion="2.1">'
       b'<timelines><DOMTimeline name="Scene 1"><layers/></DOMTimeline></timelines>'
       b'</DOMDocument>')
SYM = (b'<DOMSymbolItem xmlns="http://ns.adobe.com/xfl/2008/" name="sym">'
       b'<timeline><DOMTimeline name="sym"><layers/></DOMTimeline></timeline>'
       b'</DOMSymbolItem>')
META = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"></x:xmpmeta>'
PUB = b'<flash_publish xmlns="http://ns.adobe.com/xfl/2008/"/>'


def make_fla(path, add_null=False):
    dom = DOM + (b"\x00" if add_null else b"")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("DOMDocument.xml", dom)
        z.writestr("LIBRARY/sym.xml", SYM)
        z.writestr("META-INF/metadata.xml", META)
        z.writestr("PublishSettings.xml", PUB)
        z.writestr("mimetype", "application/vnd.adobe.xfl")
        z.writestr("anim.xfl", "PROXY-CS5")


def local_entry(name, data):
    n = name.encode()
    crc = zlib.crc32(data) & 0xFFFFFFFF
    return struct.pack("<4sHHHHHIIIHH", b"PK\x03\x04", 20, 0x0800, 0, 0, 0,
                       crc, len(data), len(data), len(n), 0) + n + data


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def _p(self, name):
        return os.path.join(self.dir, name)

    def test_saglam_fla(self):
        p = self._p("good.fla")
        make_fla(p)
        diag = diagnose_file(p)
        self.assertEqual(diag.verdict, "saglam")
        self.assertEqual(diag.error_count, 0)
        r = FlaModule().repair(p)
        self.assertTrue(r.success)
        self.assertTrue(r.verified)
        self.assertIn("0 hata", r.message)

    def test_null_baytli_fla_temizlenir(self):
        p = self._p("nulls.fla")
        make_fla(p, add_null=True)
        r = FlaModule().repair(p)
        self.assertTrue(r.success, r.operations)
        self.assertTrue(r.verified)
        with zipfile.ZipFile(r.output_path) as z:
            self.assertNotIn(b"\x00", z.read("DOMDocument.xml"))

    def test_sifir_dolu_dosya_kurtarilamaz(self):
        p = self._p("zero.fla")
        blob = (local_entry("anim.xfl", b"PROXY-CS5")
                + local_entry("LIBRARY/", b"")
                + local_entry("META-INF/", b"")
                + local_entry("publishtemplates/", b""))
        with open(p, "wb") as fh:
            fh.write(blob + b"\x00" * 100000)
        diag = diagnose_file(p)
        self.assertEqual(diag.verdict, "kurtarilamaz")
        self.assertGreater(diag.zero_ratio, 0.9)
        self.assertIn("DOMDocument.xml", diag.missing_required)
        r = FlaModule().repair(p)
        self.assertFalse(r.success)
        self.assertIn("KURTARILAMAZ", r.message)
        self.assertIsNone(r.output_path)

    def test_kesik_fla_kismen_kurtarilir(self):
        p = self._p("cut.fla")
        make_fla(p)
        with open(p, "rb") as fh:
            data = fh.read()
        with open(p, "wb") as fh:
            fh.write(data[: int(len(data) * 0.55)])
        diag = diagnose_file(p)
        self.assertIn(diag.verdict, ("kismen", "kurtarilamaz"))
        r = FlaModule().repair(p)
        self.assertIsNotNone(r.output_path)
        self.assertTrue(os.path.exists(r.output_path))

    def test_kesik_zip_kurtarma(self):
        p = self._p("arc.zip")
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for i in range(5):
                z.writestr(f"f{i}.txt", ("satir %d\n" % i) * 20)
        with open(p, "rb") as fh:
            data = fh.read()
        with open(p, "wb") as fh:
            fh.write(data[: int(len(data) * 0.5)])
        r = ArchiveModule().repair(p)
        self.assertTrue(r.output_path and os.path.exists(r.output_path))
        self.assertGreaterEqual(len(r.operations), 1)

    def test_tani_modulu(self):
        p = self._p("x.fla")
        make_fla(p)
        r = DiagnoseModule().repair(p)
        self.assertTrue(r.success)
        self.assertTrue(any("TANI" in line for line in r.operations))


if __name__ == "__main__":
    unittest.main()
