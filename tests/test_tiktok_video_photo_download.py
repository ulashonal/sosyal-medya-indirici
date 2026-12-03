"""tiktok_video_photo_download için testler (ağa çıkmaz). Çalıştırma: python -m unittest -v"""

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tiktok_video_photo_download as tt  # noqa: E402


class KullaniciAdiTest(unittest.TestCase):
    def test_gecerli_bicimler(self):
        for link in [
            "https://www.tiktok.com/@ornek.hesap_1",
            "https://tiktok.com/@ornek.hesap_1",
            "www.tiktok.com/@ornek.hesap_1",
            "tiktok.com/@ornek.hesap_1",
            "https://www.tiktok.com/@ornek.hesap_1?lang=tr",
            "https://www.tiktok.com/@ornek.hesap_1/video/7300000000000000000",
            "https://m.tiktok.com/@ornek.hesap_1/",
            "@ornek.hesap_1",
            "ornek.hesap_1",
            "  https://www.tiktok.com/@ornek.hesap_1  ",
        ]:
            with self.subTest(link=link):
                self.assertEqual(tt.parse_username(link), "ornek.hesap_1")

    def test_gecersiz_linkler(self):
        for link in [
            "",
            "https://instagram.com/ornek",
            "https://www.tiktok.com/",
            "https://www.tiktok.com/explore",
            "https://www.tiktok.com/@",
            "@bu_ad_yirmi_dort_karakterden_uzun",
            "@gecersiz-ad",
            "@noktayla.biter.",
        ]:
            with self.subTest(link=link):
                with self.assertRaises(ValueError):
                    tt.parse_username(link)


class KomutTest(unittest.TestCase):
    def test_varsayilan_komut(self):
        cmd = tt.build_command("ornek", Path("C:/Indir"))
        self.assertIn("https://www.tiktok.com/@ornek", cmd)
        cikti = cmd[cmd.index("-o") + 1]
        self.assertTrue(cikti.startswith(str(Path("C:/Indir/ornek"))))
        self.assertIn("--no-overwrites", cmd)
        self.assertIn("--download-archive", cmd)
        self.assertNotIn("--cookies", cmd)
        self.assertNotIn("--cookies-from-browser", cmd)
        self.assertNotIn("--simulate", cmd)
        self.assertNotIn("--playlist-items", cmd)

    def test_tarayici_cerezi(self):
        cmd = tt.build_command("ornek", Path("C:/Indir"), browser="firefox")
        self.assertEqual(cmd[cmd.index("--cookies-from-browser") + 1], "firefox")

    def test_cookie_dosyasi_tarayicinin_yerine_gecer(self):
        cmd = tt.build_command("ornek", Path("C:/Indir"), browser="firefox", cookie_file=Path("c.txt"))
        self.assertIn("--cookies", cmd)
        self.assertNotIn("--cookies-from-browser", cmd)

    def test_secenekler(self):
        cmd = tt.build_command("ornek", Path("C:/Indir"), limit=20, simulate=True)
        self.assertEqual(cmd[cmd.index("--playlist-items") + 1], "1:20")
        self.assertIn("--simulate", cmd)

    def test_gecersiz_link_hata_kodu_verir(self):
        self.assertEqual(tt.main(["https://instagram.com/ornek"]), 1)

    def test_gecersiz_limit_hata_kodu_verir(self):
        self.assertEqual(tt.main(["@ornek", "--limit", "0"]), 1)


class GorselKomutTest(unittest.TestCase):
    def test_varsayilan_gorsel_komutu(self):
        cmd = tt.build_image_command("ornek", Path("C:/Indir"))
        self.assertIn("gallery_dl", cmd)
        self.assertIn("https://www.tiktok.com/@ornek/posts", cmd)
        self.assertEqual(cmd[cmd.index("-D") + 1], str(Path("C:/Indir/ornek/gorseller")))
        self.assertIn("videos=false", cmd)
        self.assertIn("audio=false", cmd)
        self.assertIn("--download-archive", cmd)
        self.assertNotIn("--cookies", cmd)
        self.assertNotIn("--simulate", cmd)
        self.assertFalse(any(part.startswith("tiktok-range") for part in cmd))

    def test_gorsel_secenekleri(self):
        cmd = tt.build_image_command(
            "ornek", Path("C:/Indir"), browser="firefox", limit=15, simulate=True
        )
        self.assertEqual(cmd[cmd.index("--cookies-from-browser") + 1], "firefox")
        self.assertIn("tiktok-range=1-15", cmd)
        self.assertIn("--simulate", cmd)

    def test_gorsel_cookie_dosyasi(self):
        cmd = tt.build_image_command("ornek", Path("C:/Indir"), browser="firefox", cookie_file=Path("c.txt"))
        self.assertIn("--cookies", cmd)
        self.assertNotIn("--cookies-from-browser", cmd)


class TurSecimiTest(unittest.TestCase):
    """--tur seçeneğine göre hangi aracın çalıştırıldığını kontrol eder (ağa çıkmaz)."""

    def calistirilan_moduller(self, *extra):
        calls = []

        def sahte_run(cmd, *args, **kwargs):
            calls.append(cmd[2])  # [python, -m, MODUL, ...]
            return subprocess.CompletedProcess(cmd, 0)

        with mock.patch.object(tt.subprocess, "run", side_effect=sahte_run):
            with contextlib.redirect_stdout(io.StringIO()):
                code = tt.main(["@ornek", *extra])
        self.assertEqual(code, 0)
        return calls

    def test_varsayilan_sadece_video(self):
        self.assertEqual(self.calistirilan_moduller(), ["yt_dlp"])

    def test_gorsel(self):
        self.assertEqual(self.calistirilan_moduller("--tur", "gorsel"), ["gallery_dl"])

    def test_hepsi(self):
        self.assertEqual(self.calistirilan_moduller("--tur", "hepsi"), ["yt_dlp", "gallery_dl"])


class TopluLinkTest(unittest.TestCase):
    def test_tekrarlar_ve_gecersizler_ayiklanir(self):
        usernames, errors = tt.collect_usernames(
            ["https://www.tiktok.com/@bir", "@iki", "tiktok.com/@BIR", "https://instagram.com/uc"]
        )
        self.assertEqual(usernames, ["bir", "iki"])
        self.assertEqual(len(errors), 1)

    def test_liste_dosyasi_okunur(self):
        with tempfile.TemporaryDirectory() as tmp:
            liste = Path(tmp) / "linkler.txt"
            liste.write_text(
                "\ufeff# yorum satırı\nhttps://www.tiktok.com/@bir\n\n  @iki  \n", encoding="utf-8"
            )
            self.assertEqual(tt.read_link_file(liste), ["https://www.tiktok.com/@bir", "@iki"])

    def test_link_yoksa_hata(self):
        with self.assertRaises(SystemExit):
            tt.main([])

    def test_olmayan_liste_dosyasi_hata_kodu_verir(self):
        self.assertEqual(tt.main(["--liste", "olmayan_dosya.txt"]), 1)


class GorselDenemeKayitTest(unittest.TestCase):
    """Deneme modu indirme kaydı oluşturmamalı; varsa okuyup sadece yenileri göstermeli."""

    def test_kayit_yoksa_deneme_kayit_vermez(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = tt.build_image_command("ornek", Path(tmp), simulate=True)
            self.assertNotIn("--download-archive", cmd)
            self.assertFalse((Path(tmp) / "ornek").exists())

    def test_kayit_varsa_deneme_onu_kullanir(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "ornek" / "gorseller" / ".indirilenler.sqlite3"
            archive.parent.mkdir(parents=True)
            archive.touch()
            cmd = tt.build_image_command("ornek", Path(tmp), simulate=True)
            self.assertEqual(cmd[cmd.index("--download-archive") + 1], str(archive))

    def test_gercek_indirmede_kayit_her_zaman_verilir(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = tt.build_image_command("ornek", Path(tmp))
            self.assertIn("--download-archive", cmd)


if __name__ == "__main__":
    unittest.main()
