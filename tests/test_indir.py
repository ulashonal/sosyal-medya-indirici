"""indir için testler (ağa çıkmaz; platform scriptlerinin main'i sahtelenir)."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import indir  # noqa: E402


class PlatformTest(unittest.TestCase):
    def test_platform_tespiti(self):
        for link, beklenen in [
            ("https://x.com/ornek", "X"),
            ("https://twitter.com/ornek", "X"),
            ("x.com/ornek", "X"),
            ("https://www.tiktok.com/@ornek", "TikTok"),
            ("https://vm.tiktok.com/ZMabc/", "TikTok"),
            ("https://www.instagram.com/ornek/", "Instagram"),
            ("https://www.youtube.com/@ornek", "YouTube"),
            ("https://youtu.be/dQw4w9WgXcQ", "YouTube"),
            ("https://music.youtube.com/watch?v=dQw4w9WgXcQ", "YouTube"),
        ]:
            with self.subTest(link=link):
                self.assertEqual(indir.detect_platform(link).name, beklenen)

    def test_bilinmeyen_ya_da_eksik_link(self):
        for link in ["", "ornek", "@ornek", "https://vimeo.com/1", "https://notx.com/a"]:
            with self.subTest(link=link):
                with self.assertRaises(ValueError):
                    indir.detect_platform(link)

    def test_gruplama_sirayi_korur(self):
        groups, errors = indir.group_links([
            "https://www.instagram.com/bir/",
            "https://x.com/iki",
            "https://vimeo.com/1",
            "https://www.instagram.com/uc/",
        ])
        self.assertEqual([p.name for p in groups], ["Instagram", "X"])
        self.assertEqual(groups[indir.PLATFORMS[2]], ["https://www.instagram.com/bir/", "https://www.instagram.com/uc/"])
        self.assertEqual(len(errors), 1)


class MainTest(unittest.TestCase):
    def run_main(self, argv, codes=None):
        """Her platformun main'ini sahteler; çağrılan argümanları döndürür."""
        codes = codes or {}
        calls = {}
        patches = []
        for platform in indir.PLATFORMS:
            def fake(args, name=platform.name):
                calls[name] = args
                return codes.get(name, 0)
            patches.append(mock.patch.object(platform.module, "main", side_effect=fake))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            code = indir.main(argv)
        return code, calls, out.getvalue(), err.getvalue()

    def test_her_platform_kendi_linkleriyle_cagrilir(self):
        code, calls, _, _ = self.run_main([
            "https://x.com/bir", "https://youtu.be/dQw4w9WgXcQ", "https://x.com/iki",
        ])
        self.assertEqual(code, 0)
        self.assertEqual(set(calls), {"X", "YouTube"})
        self.assertEqual(calls["X"], ["https://x.com/bir", "https://x.com/iki"])
        self.assertEqual(calls["YouTube"], ["https://youtu.be/dQw4w9WgXcQ"])

    def test_ortak_secenekler_aktarilir(self):
        code, calls, _, _ = self.run_main([
            "https://www.instagram.com/bir/", "--deneme", "--limit", "5",
            "--tarayici", "chrome", "--hedef", "D:/Arsiv",
        ])
        self.assertEqual(code, 0)
        self.assertEqual(calls["Instagram"], [
            "https://www.instagram.com/bir/", "--deneme", "--limit", "5",
            "--tarayici", "chrome", "--hedef", str(Path("D:/Arsiv") / "Instagram"),
        ])

    def test_verilmeyen_secenekler_aktarilmaz(self):
        # Böylece her script kendi varsayılanını (ör. tarayıcı, klasör) kullanır
        _, calls, _, _ = self.run_main(["https://www.tiktok.com/@bir"])
        self.assertEqual(calls["TikTok"], ["https://www.tiktok.com/@bir"])

    def test_cookie_dosyasi_aktarilir(self):
        with tempfile.TemporaryDirectory() as tmp:
            cookie = Path(tmp) / "c.txt"
            cookie.touch()
            _, calls, _, _ = self.run_main(["https://x.com/bir", "--cookie-dosyasi", str(cookie)])
        self.assertEqual(calls["X"], ["https://x.com/bir", "--cookie-dosyasi", str(cookie)])

    def test_liste_dosyasi(self):
        with tempfile.TemporaryDirectory() as tmp:
            liste = Path(tmp) / "linkler.txt"
            liste.write_text("# yorum\nhttps://x.com/bir\nhttps://www.instagram.com/iki/\n", encoding="utf-8")
            code, calls, _, _ = self.run_main(["--liste", str(liste)])
        self.assertEqual(code, 0)
        self.assertEqual(calls["X"], ["https://x.com/bir"])
        self.assertEqual(calls["Instagram"], ["https://www.instagram.com/iki/"])

    def test_en_kotu_cikis_kodu_doner(self):
        code, calls, out, _ = self.run_main(
            ["https://x.com/bir", "https://www.instagram.com/iki/"], codes={"X": 2, "Instagram": 0}
        )
        self.assertEqual(code, 2)
        self.assertEqual(set(calls), {"X", "Instagram"})  # biri hata verse de diğeri çalışır

    def test_ctrl_c_sonrakileri_durdurur(self):
        code, calls, _, _ = self.run_main(
            ["https://x.com/bir", "https://www.instagram.com/iki/"], codes={"X": 130}
        )
        self.assertEqual(code, 130)
        self.assertEqual(set(calls), {"X"})

    def test_bilinmeyen_link_raporlanir_digerleri_calisir(self):
        code, calls, _, err = self.run_main(["https://vimeo.com/1", "https://x.com/bir"])
        self.assertEqual(code, 1)
        self.assertIn("vimeo", err)
        self.assertEqual(set(calls), {"X"})

    def test_hic_gecerli_link_yoksa_1(self):
        code, calls, _, _ = self.run_main(["ornek"])
        self.assertEqual(code, 1)
        self.assertEqual(calls, {})

    def test_link_yoksa_hata(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            indir.main([])

    def test_olmayan_liste_1(self):
        code, calls, _, _ = self.run_main(["--liste", "olmayan.txt"])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
