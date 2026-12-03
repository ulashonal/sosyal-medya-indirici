"""instagram_indir için testler (ağa çıkmaz). Çalıştırma: python -m unittest -v"""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import instagram_indir as ig  # noqa: E402


def option_value(cmd: list[str], name: str) -> str:
    """'-o ad=değer' seçeneklerinden istenen adın değerini döndürür."""
    for i, part in enumerate(cmd):
        if part == "-o" and cmd[i + 1].startswith(name + "="):
            return cmd[i + 1][len(name) + 1:]
    raise AssertionError(f"-o {name}=... komutta yok: {cmd}")


class KullaniciAdiTest(unittest.TestCase):
    def test_gecerli_profil_linkleri(self):
        for link in [
            "https://www.instagram.com/ornek.hesap",
            "https://www.instagram.com/ornek.hesap/",
            "https://instagram.com/ornek.hesap",
            "http://instagram.com/ornek.hesap",
            "instagram.com/ornek.hesap",
            "www.instagram.com/ornek.hesap/",
            "https://m.instagram.com/ornek.hesap/",
            "https://www.instagram.com/ornek.hesap/?igsh=abc123",
            "https://www.instagram.com/ornek.hesap/reels/",
            "https://www.instagram.com/ornek.hesap/tagged/",
            "  https://www.instagram.com/ornek.hesap/  ",
        ]:
            with self.subTest(link=link):
                self.assertEqual(ig.parse_username(link), "ornek.hesap")

    def test_profil_linki_olmayanlar_reddedilir(self):
        for link in [
            "",
            "ornek",  # düz kullanıcı adı kabul edilmez
            "@ornek",  # @ad biçimi kabul edilmez
            "https://x.com/ornek",
            "https://www.instagram.com/",
            "https://www.instagram.com/p/C0abc123/",
            "https://www.instagram.com/reel/C0abc123/",
            "https://www.instagram.com/reels/C0abc123/",
            "https://www.instagram.com/tv/C0abc123/",
            "https://www.instagram.com/explore/",
            "https://www.instagram.com/stories/ornek/",
            "https://www.instagram.com/accounts/login/",
            "https://www.instagram.com/ornek/p/C0abc123/",
            "https://www.instagram.com/ornek/reel/C0abc123/",
            "https://www.instagram.com/gecersiz-ad/",
            "https://www.instagram.com/iki..nokta/",
            "https://www.instagram.com/nokta.ile.biter./",
            "https://www.instagram.com/" + "a" * 31 + "/",
        ]:
            with self.subTest(link=link):
                with self.assertRaises(ValueError):
                    ig.parse_username(link)


class KomutTest(unittest.TestCase):
    def setUp(self):
        self.target = Path("C:/Indir/Instagram")

    def test_varsayilan_komut(self):
        cmd = ig.build_command("ornek", self.target, browser="firefox")
        self.assertIn("https://www.instagram.com/ornek/posts/", cmd)
        self.assertEqual(cmd[cmd.index("-d") + 1], str(self.target))
        self.assertEqual(cmd[cmd.index("--cookies-from-browser") + 1], "firefox")
        self.assertEqual(
            cmd[cmd.index("--download-archive") + 1],
            str(self.target / "ornek" / ".indirilenler.sqlite3"),
        )
        self.assertEqual(cmd[cmd.index("--sleep-request") + 1], "6.0-12.0")
        self.assertEqual(cmd[cmd.index("-f") + 1], "{date:%Y%m%d}_{post_shortcode}_{num}.{extension}")
        self.assertEqual(option_value(cmd, "skip"), "true")
        self.assertNotIn("--zip", cmd)
        self.assertNotIn("--simulate", cmd)
        self.assertNotIn("--cookies", cmd)
        with self.assertRaises(AssertionError):
            option_value(cmd, "max-posts")

    def test_reels_ve_gonderiler_ayri_klasore(self):
        cmd = ig.build_command("ornek", self.target, browser="firefox")
        directory = json.loads(option_value(cmd, "directory"))
        self.assertEqual(directory, {
            "type == 'reel'": ["ornek", "reels"],
            "": ["ornek", "gonderiler"],
        })

    def test_cookie_dosyasi_tarayicinin_yerine_gecer(self):
        cmd = ig.build_command("ornek", self.target, browser="firefox", cookie_file=Path("c.txt"))
        self.assertEqual(cmd[cmd.index("--cookies") + 1], "c.txt")
        self.assertNotIn("--cookies-from-browser", cmd)

    def test_limit_gonderi_sayisidir(self):
        cmd = ig.build_command("ornek", self.target, browser="firefox", limit=20)
        self.assertEqual(option_value(cmd, "max-posts"), "20")
        self.assertNotIn("--range", cmd)

    def test_deneme_modu(self):
        cmd = ig.build_command("ornek", self.target, browser="firefox", simulate=True)
        self.assertIn("--simulate", cmd)


class TopluLinkTest(unittest.TestCase):
    def test_tekrarlar_ve_gecersizler_ayiklanir(self):
        usernames, errors = ig.collect_usernames([
            "https://www.instagram.com/bir/",
            "https://instagram.com/iki",
            "https://www.instagram.com/BIR/reels/",
            "@uc",
        ])
        self.assertEqual(usernames, ["bir", "iki"])
        self.assertEqual(len(errors), 1)

    def test_liste_dosyasi_okunur(self):
        with tempfile.TemporaryDirectory() as tmp:
            liste = Path(tmp) / "linkler.txt"
            liste.write_text(
                "\ufeff# yorum satırı\nhttps://instagram.com/bir\n\n  https://instagram.com/iki  \n",
                encoding="utf-8",
            )
            self.assertEqual(
                ig.read_link_file(liste),
                ["https://instagram.com/bir", "https://instagram.com/iki"],
            )


class MainTest(unittest.TestCase):
    def run_main(self, argv, returncodes=None):
        """main'i çalıştırır; subprocess.run sahte, gerçek indirme yapılmaz."""
        results = [subprocess.CompletedProcess([], code) for code in (returncodes or [])]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(ig.subprocess, "run", side_effect=results) as run, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ig.main(argv)
        return code, run, out.getvalue(), err.getvalue()

    def test_link_yoksa_hata(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            ig.main([])

    def test_gecersiz_link_hata_kodu_verir(self):
        code, run, _, _ = self.run_main(["@ornek"])
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_gecersiz_limit_hata_kodu_verir(self):
        code, run, _, _ = self.run_main(["https://instagram.com/ornek", "--limit", "0"])
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_olmayan_liste_dosyasi_hata_kodu_verir(self):
        code, _, _, _ = self.run_main(["--liste", "olmayan_dosya.txt"])
        self.assertEqual(code, 1)

    def test_olmayan_cookie_dosyasi_hata_kodu_verir(self):
        code, run, _, _ = self.run_main(
            ["https://instagram.com/ornek", "--cookie-dosyasi", "olmayan_cookie.txt"]
        )
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_varsayilan_tarayici_firefox(self):
        code, run, _, _ = self.run_main(["https://instagram.com/ornek"], [0])
        self.assertEqual(code, 0)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--cookies-from-browser") + 1], "firefox")

    def test_sorunlu_profil_atlanir_ve_raporlanir(self):
        code, run, out, err = self.run_main(
            ["https://instagram.com/bir", "https://instagram.com/iki", "https://instagram.com/uc"],
            [0, 1, 0],
        )
        self.assertEqual(run.call_count, 3)  # hata olsa da liste devam eder
        self.assertEqual(code, 2)
        self.assertIn("2/3", out)
        self.assertIn("@iki", err)
        self.assertNotIn("@bir", err)
        self.assertIn("gizli", err)

    def test_ctrl_c_durdurur(self):
        out = io.StringIO()
        with mock.patch.object(ig.subprocess, "run", side_effect=KeyboardInterrupt), \
                contextlib.redirect_stdout(out):
            code = ig.main(["https://instagram.com/bir", "https://instagram.com/iki"])
        self.assertEqual(code, 130)


class DenemeKayitTest(unittest.TestCase):
    """Deneme modu indirme kaydı oluşturmamalı; varsa okuyup sadece yenileri göstermeli."""

    def test_kayit_yoksa_deneme_kayit_vermez(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = ig.build_command("ornek", Path(tmp), simulate=True)
            self.assertNotIn("--download-archive", cmd)
            self.assertFalse((Path(tmp) / "ornek").exists())

    def test_kayit_varsa_deneme_onu_kullanir(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "ornek" / ".indirilenler.sqlite3"
            archive.parent.mkdir(parents=True)
            archive.touch()
            cmd = ig.build_command("ornek", Path(tmp), simulate=True)
            self.assertEqual(cmd[cmd.index("--download-archive") + 1], str(archive))

    def test_gercek_indirmede_kayit_her_zaman_verilir(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = ig.build_command("ornek", Path(tmp))
            self.assertIn("--download-archive", cmd)


if __name__ == "__main__":
    unittest.main()
