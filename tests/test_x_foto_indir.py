"""x_foto_indir için testler (ağa çıkmaz). Çalıştırma: python -m unittest -v"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import x_foto_indir as xf  # noqa: E402


class KullaniciAdiTest(unittest.TestCase):
    def test_gecerli_bicimler(self):
        for link in [
            "https://x.com/ornek_hesap",
            "https://twitter.com/ornek_hesap",
            "x.com/ornek_hesap",
            "https://x.com/ornek_hesap/media",
            "https://x.com/ornek_hesap?lang=tr",
            "https://mobile.twitter.com/ornek_hesap/",
            "@ornek_hesap",
            "ornek_hesap",
            "  https://x.com/ornek_hesap  ",
        ]:
            with self.subTest(link=link):
                self.assertEqual(xf.parse_username(link), "ornek_hesap")

    def test_gecersiz_linkler(self):
        for link in [
            "",
            "https://instagram.com/ornek",
            "https://x.com/",
            "https://x.com/home",
            "https://x.com/search?q=kedi",
            "https://x.com/bu_ad_on_bes_karakterden_uzun",
            "@gecersiz-ad",
        ]:
            with self.subTest(link=link):
                with self.assertRaises(ValueError):
                    xf.parse_username(link)


class KomutTest(unittest.TestCase):
    def test_varsayilan_komut(self):
        cmd = xf.build_command("ornek", Path("C:/Indir"), browser="firefox")
        self.assertIn("https://x.com/ornek/media", cmd)
        self.assertEqual(cmd[cmd.index("-D") + 1], str(Path("C:/Indir/ornek")))
        self.assertEqual(cmd[cmd.index("--cookies-from-browser") + 1], "firefox")
        self.assertIn("videos=false", cmd)
        self.assertIn("--download-archive", cmd)
        self.assertNotIn("--zip", cmd)
        self.assertNotIn("--simulate", cmd)

    def test_cookie_dosyasi_tarayicinin_yerine_gecer(self):
        cmd = xf.build_command("ornek", Path("C:/Indir"), browser="firefox", cookie_file=Path("c.txt"))
        self.assertIn("--cookies", cmd)
        self.assertNotIn("--cookies-from-browser", cmd)

    def test_secenekler(self):
        cmd = xf.build_command("ornek", Path("C:/Indir"), limit=20, as_zip=True, simulate=True)
        self.assertEqual(cmd[cmd.index("--range") + 1], "1-20")
        self.assertIn("--zip", cmd)
        self.assertIn("--simulate", cmd)

    def test_gecersiz_link_hata_kodu_verir(self):
        self.assertEqual(xf.main(["https://instagram.com/ornek"]), 1)

    def test_gecersiz_limit_hata_kodu_verir(self):
        self.assertEqual(xf.main(["@ornek", "--limit", "0"]), 1)


class TopluLinkTest(unittest.TestCase):
    def test_tekrarlar_ve_gecersizler_ayiklanir(self):
        usernames, errors = xf.collect_usernames(
            ["https://x.com/bir", "@iki", "https://x.com/BIR/media", "https://instagram.com/uc"]
        )
        self.assertEqual(usernames, ["bir", "iki"])
        self.assertEqual(len(errors), 1)

    def test_liste_dosyasi_okunur(self):
        with tempfile.TemporaryDirectory() as tmp:
            liste = Path(tmp) / "linkler.txt"
            liste.write_text(
                "﻿# yorum satırı\nhttps://x.com/bir\n\n  @iki  \n", encoding="utf-8"
            )
            self.assertEqual(xf.read_link_file(liste), ["https://x.com/bir", "@iki"])

    def test_link_yoksa_hata(self):
        with self.assertRaises(SystemExit):
            xf.main([])

    def test_olmayan_liste_dosyasi_hata_kodu_verir(self):
        self.assertEqual(xf.main(["--liste", "olmayan_dosya.txt"]), 1)


class DenemeKayitTest(unittest.TestCase):
    """Deneme modu indirme kaydı oluşturmamalı; varsa okuyup sadece yenileri göstermeli."""

    def test_kayit_yoksa_deneme_kayit_vermez(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = xf.build_command("ornek", Path(tmp), simulate=True)
            self.assertNotIn("--download-archive", cmd)
            self.assertFalse((Path(tmp) / "ornek").exists())

    def test_kayit_varsa_deneme_onu_kullanir(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "ornek" / ".indirilenler.sqlite3"
            archive.parent.mkdir(parents=True)
            archive.touch()
            cmd = xf.build_command("ornek", Path(tmp), simulate=True)
            self.assertEqual(cmd[cmd.index("--download-archive") + 1], str(archive))

    def test_gercek_indirmede_kayit_her_zaman_verilir(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = xf.build_command("ornek", Path(tmp))
            self.assertIn("--download-archive", cmd)


if __name__ == "__main__":
    unittest.main()
