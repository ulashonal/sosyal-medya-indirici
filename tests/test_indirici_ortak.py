"""indirici_ortak için testler (ağa çıkmaz). Çalıştırma: python -m unittest -v"""

import argparse
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import indirici_ortak as ortak  # noqa: E402


def parse_upper(link: str) -> str:
    """Test için basit ayrıştırıcı: 'x' ile başlamayanları reddeder."""
    if not link.startswith("x"):
        raise ValueError(f"geçersiz: {link}")
    return link


def make_parser(**kwargs) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    options = dict(
        link_help="linkler",
        default_target=Path("C:/Indir/Test"),
        target_help="hedef",
        default_browser=None,
        browser_help="tarayıcı",
        limit_help="limit",
    )
    options.update(kwargs)
    ortak.add_common_arguments(parser, **options)
    return parser


class ToplamaTest(unittest.TestCase):
    def test_tekrarlar_buyuk_kucuk_harf_duyarsiz_atilir(self):
        items, errors = ortak.collect_unique(["xBir", "xbir", "yanlis", "xIki"], parse_upper)
        self.assertEqual(items, ["xBir", "xIki"])
        self.assertEqual(errors, ["geçersiz: yanlis"])

    def test_buyuk_kucuk_harf_duyarli_secenek(self):
        items, _ = ortak.collect_unique(["xAbc", "xabc", "xAbc"], parse_upper, case_sensitive=True)
        self.assertEqual(items, ["xAbc", "xabc"])

    def test_liste_dosyasi_okunur(self):
        with tempfile.TemporaryDirectory() as tmp:
            liste = Path(tmp) / "linkler.txt"
            liste.write_text("\ufeff# yorum\nxbir\n\n  xiki  \n", encoding="utf-8")
            self.assertEqual(ortak.read_link_file(liste), ["xbir", "xiki"])


class KayitArgumaniTest(unittest.TestCase):
    def test_gercek_indirmede_her_zaman_verilir(self):
        archive = Path("C:/olmayan/kayit.sqlite3")
        self.assertEqual(ortak.archive_args(archive, simulate=False), ["--download-archive", str(archive)])

    def test_denemede_kayit_yoksa_verilmez(self):
        self.assertEqual(ortak.archive_args(Path("C:/olmayan/kayit.sqlite3"), simulate=True), [])

    def test_denemede_kayit_varsa_verilir(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "kayit.sqlite3"
            archive.touch()
            self.assertEqual(ortak.archive_args(archive, simulate=True), ["--download-archive", str(archive)])


class CerezArgumaniTest(unittest.TestCase):
    def test_cookie_dosyasi_tarayicinin_yerine_gecer(self):
        self.assertEqual(ortak.cookie_args("firefox", Path("c.txt")), ["--cookies", "c.txt"])

    def test_tarayici(self):
        self.assertEqual(ortak.cookie_args("firefox", None), ["--cookies-from-browser", "firefox"])

    def test_hicbiri(self):
        self.assertEqual(ortak.cookie_args(None, None), [])


class HazirlikTest(unittest.TestCase):
    def prepare(self, argv, **kwargs):
        parser = make_parser(**kwargs)
        args = parser.parse_args(argv)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            result = ortak.prepare(args, parser, parse_upper)
        return result, err.getvalue()

    def test_gecerli_girdiler(self):
        result, _ = self.prepare(["xbir", "yanlis"])
        self.assertEqual(result, (["xbir"], ["geçersiz: yanlis"]))

    def test_hic_gecerli_yoksa_1(self):
        result, err = self.prepare(["yanlis"])
        self.assertEqual(result, 1)
        self.assertIn("HATA: geçersiz: yanlis", err)

    def test_link_yoksa_cikar(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.prepare([])

    def test_olmayan_liste_1(self):
        result, err = self.prepare(["--liste", "olmayan.txt"])
        self.assertEqual(result, 1)
        self.assertIn("Liste dosyası bulunamadı", err)

    def test_gecersiz_limit_1(self):
        result, _ = self.prepare(["xbir", "--limit", "0"])
        self.assertEqual(result, 1)

    def test_olmayan_cookie_dosyasi_1(self):
        result, _ = self.prepare(["xbir", "--cookie-dosyasi", "olmayan_cookie.txt"])
        self.assertEqual(result, 1)

    def test_liste_ve_linkler_birlesir(self):
        with tempfile.TemporaryDirectory() as tmp:
            liste = Path(tmp) / "l.txt"
            liste.write_text("xiki\n", encoding="utf-8")
            result, _ = self.prepare(["xbir", "--liste", str(liste)])
        self.assertEqual(result, (["xbir", "xiki"], []))

    def test_varsayilan_tarayici(self):
        parser = make_parser(default_browser="firefox")
        self.assertEqual(parser.parse_args(["xbir"]).tarayici, "firefox")
        self.assertIsNone(make_parser().parse_args(["xbir"]).tarayici)

    def test_secilen_cerez_kaynagi(self):
        parser = make_parser(default_browser="firefox")
        self.assertEqual(ortak.browser_choice(parser.parse_args(["xbir"])), "firefox")
        args = parser.parse_args(["xbir", "--cookie-dosyasi", "c.txt"])
        self.assertIsNone(ortak.browser_choice(args))


class CalistirmaTest(unittest.TestCase):
    def run_jobs(self, jobs, returncodes, errors=()):
        results = [subprocess.CompletedProcess([], code) for code in returncodes]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(ortak.subprocess, "run", side_effect=results) as run, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ortak.run_and_report(jobs, list(errors), hints="- ipucu satırı")
        return code, run, out.getvalue(), err.getvalue()

    def job(self, title, steps=1):
        return ortak.Job(
            label="Profil",
            title=title,
            folder=Path("C:/Indir") / title,
            steps=[(f"Adım {i}" if steps > 1 else None, ["komut", title, str(i)]) for i in range(steps)],
        )

    def test_hepsi_basarili(self):
        code, run, out, err = self.run_jobs([self.job("@bir"), self.job("@iki")], [0, 0])
        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 2)
        self.assertIn("2/2", out)
        self.assertIn("Bitti.", out)
        self.assertEqual(err, "")

    def test_sorunlu_is_atlanir_ve_raporlanir(self):
        code, run, out, err = self.run_jobs([self.job("@bir"), self.job("@iki"), self.job("@uc")], [0, 1, 0])
        self.assertEqual(code, 2)
        self.assertEqual(run.call_count, 3)
        self.assertIn("2/3", out)
        self.assertIn("@iki", err)
        self.assertNotIn("@bir", err)
        self.assertIn("- ipucu satırı", err)

    def test_cok_adimli_iste_bir_adim_hata_verirse_is_sorunlu(self):
        code, run, out, err = self.run_jobs([self.job("@bir", steps=2)], [1, 0])
        self.assertEqual(code, 2)
        self.assertEqual(run.call_count, 2)  # ilk adım hata verse de ikincisi çalışır
        self.assertIn("--- Adım 0 ---", out)
        self.assertIn("--- Adım 1 ---", out)

    def test_girdi_hatasi_varsa_1(self):
        code, _, _, _ = self.run_jobs([self.job("@bir")], [0], errors=["geçersiz"])
        self.assertEqual(code, 1)

    def test_ctrl_c_130(self):
        with mock.patch.object(ortak.subprocess, "run", side_effect=KeyboardInterrupt) as run, \
                contextlib.redirect_stdout(io.StringIO()):
            code = ortak.run_and_report([self.job("@bir"), self.job("@iki")], [], hints="")
        self.assertEqual(code, 130)
        self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
