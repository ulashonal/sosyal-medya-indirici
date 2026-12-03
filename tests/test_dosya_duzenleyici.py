"""dosya_duzenleyici için testler. Çalıştırma: python -m unittest -v"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import dosya_duzenleyici as dd  # noqa: E402


class DosyaDuzenleyiciTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def make(self, *names):
        for name in names:
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x", encoding="utf-8")

    def test_kategori_uzantiya_gore_belirlenir(self):
        self.assertEqual(dd.category_for(Path("tatil.JPG")), "Resimler")
        self.assertEqual(dd.category_for(Path("rapor.pdf")), "Belgeler")
        self.assertEqual(dd.category_for(Path("bilinmeyen.xyz")), "Diger")
        self.assertEqual(dd.category_for(Path("uzantisiz")), "Diger")

    def test_deneme_modu_hicbir_seyi_tasimaz(self):
        self.make("a.jpg", "b.pdf")
        exit_code = dd.main([str(self.folder)])
        self.assertEqual(exit_code, 0)
        self.assertTrue((self.folder / "a.jpg").exists())
        self.assertFalse((self.folder / "Resimler").exists())

    def test_uygula_dosyalari_tasir(self):
        self.make("a.jpg", "b.pdf", "c.zip", "d.xyz")
        exit_code = dd.main([str(self.folder), "--uygula"])
        self.assertEqual(exit_code, 0)
        self.assertTrue((self.folder / "Resimler" / "a.jpg").exists())
        self.assertTrue((self.folder / "Belgeler" / "b.pdf").exists())
        self.assertTrue((self.folder / "Arsivler" / "c.zip").exists())
        self.assertTrue((self.folder / "Diger" / "d.xyz").exists())
        self.assertFalse((self.folder / "a.jpg").exists())

    def test_ayni_adli_dosyanin_ustune_yazilmaz(self):
        self.make("foto.png", "Resimler/foto.png")
        dd.main([str(self.folder), "--uygula"])
        self.assertTrue((self.folder / "Resimler" / "foto.png").exists())
        self.assertTrue((self.folder / "Resimler" / "foto (1).png").exists())

    def test_alt_klasor_ve_gizli_dosyalar_atlanir(self):
        self.make(".gizli.txt", "altklasor/icerde.jpg")
        self.assertEqual(dd.plan_moves(self.folder), [])

    def test_olmayan_klasor_hata_verir(self):
        self.assertEqual(dd.main([str(self.folder / "yok")]), 1)


if __name__ == "__main__":
    unittest.main()
