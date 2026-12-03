"""arac_guncelle için testler (ağa çıkmaz, pip çalıştırmaz).

Çalıştırma: python -m unittest tests.test_arac_guncelle -v
"""

import contextlib
import importlib.metadata
import io
import json
import subprocess
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import arac_guncelle as ag  # noqa: E402

REPO_DIR = str(Path(ag.__file__).resolve().parent)
PIP_PREFIX = [sys.executable, "-m", "pip", "install", "--user", "-U"]
TEST_CMD = [sys.executable, "-m", "unittest"]


def fake_version(installed: dict):
    """importlib.metadata.version yerine geçen sahte fonksiyon."""

    def _version(dist):
        if installed.get(dist) is None:
            raise importlib.metadata.PackageNotFoundError(dist)
        return installed[dist]

    return _version


def fake_latest(latest: dict):
    """fetch_latest_version yerine geçen sahte fonksiyon (istisna da verilebilir)."""

    def _fetch(name):
        value = latest[name]
        if isinstance(value, Exception):
            raise value
        return value

    return _fetch


def run_main(argv, installed, latest, returncodes=None):
    """main'i sahte sürümler ve sahte subprocess ile çalıştırır.

    (çıkış kodu, stdout, stderr, subprocess.run çağrıları) döndürür.
    """
    codes = list(returncodes or [])

    def _run(cmd, *args, **kwargs):
        code = codes.pop(0) if codes else 0
        return subprocess.CompletedProcess(cmd, code)

    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(ag.importlib.metadata, "version", side_effect=fake_version(installed)), \
            mock.patch.object(ag, "fetch_latest_version", side_effect=fake_latest(latest)), \
            mock.patch.object(ag.subprocess, "run", side_effect=_run) as run_mock, \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ag.main(argv)
    return code, out.getvalue(), err.getvalue(), run_mock.call_args_list


def called_cmd(call):
    return list(call.args[0])


def called_cwd(call):
    return call.kwargs.get("cwd")


class SurumKarsilastirmaTest(unittest.TestCase):
    def test_sayisal_karsilastirma(self):
        self.assertTrue(ag.needs_update("1.32.21", "1.32.22"))
        self.assertTrue(ag.needs_update("1.9.0", "1.10.0"))
        self.assertFalse(ag.needs_update("1.32.22", "1.32.22"))
        self.assertFalse(ag.needs_update("1.33.0", "1.32.22"))

    def test_ek_parcali_surum(self):
        self.assertTrue(ag.needs_update("2026.11.23", "2026.11.23.1"))
        self.assertFalse(ag.needs_update("2026.11.23.1", "2026.11.23"))

    def test_ayristirilamayan_surum_metin_karsilastirmasina_duser(self):
        self.assertTrue(ag.needs_update("1.0rc1", "1.0"))
        self.assertTrue(ag.needs_update("1.0", "1.0.post1"))
        self.assertFalse(ag.needs_update("1.0rc1", "1.0rc1"))

    def test_parse_version(self):
        self.assertEqual(ag.parse_version("2026.11.23"), (2026, 11, 23))
        with self.assertRaises(ValueError):
            ag.parse_version("1.0rc1")


class AgIslemleriTest(unittest.TestCase):
    def test_pypi_surumu_okunur(self):
        body = json.dumps({"info": {"version": "1.32.22"}}).encode()
        with mock.patch.object(ag.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value = io.BytesIO(body)
            self.assertEqual(ag.fetch_latest_version("gallery-dl"), "1.32.22")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://pypi.org/pypi/gallery-dl/json")
        self.assertEqual(request.get_header("User-agent"), "arac-guncelle/1.0")
        self.assertEqual(urlopen.call_args.kwargs.get("timeout"), 10)

    def test_kurulu_olmayan_paket_none(self):
        with mock.patch.object(ag.importlib.metadata, "version", side_effect=fake_version({})):
            self.assertIsNone(ag.installed_version("gallery-dl"))

    def test_ag_hatasi_bir_araci_etkiler_digeri_kontrol_edilir(self):
        body = json.dumps({"info": {"version": "2026.11.23"}}).encode()

        def _urlopen(request, timeout=None):
            if "gallery-dl" in request.full_url:
                raise urllib.error.URLError("bağlantı yok")
            response = mock.MagicMock()
            response.__enter__.return_value = io.BytesIO(body)
            return response

        installed = {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(ag.urllib.request, "urlopen", side_effect=_urlopen) as urlopen, \
                mock.patch.object(ag.importlib.metadata, "version", side_effect=fake_version(installed)), \
                mock.patch.object(ag.subprocess, "run") as run_mock, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ag.main([])
        self.assertEqual(code, 1)
        self.assertEqual(urlopen.call_count, 2)
        run_mock.assert_not_called()
        self.assertIn("kontrol edilemedi", out.getvalue())
        self.assertIn("güncel", out.getvalue())
        self.assertIn("HATA:", err.getvalue())


class DenemeModuTest(unittest.TestCase):
    def test_hepsi_guncel(self):
        code, out, _, calls = run_main(
            [],
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
        )
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertIn("gallery-dl", out)
        self.assertIn("yt-dlp", out)
        self.assertNotIn("--uygula", out)

    def test_guncelleme_var(self):
        code, out, _, calls = run_main(
            [],
            {"gallery-dl": "1.32.21", "yt-dlp": "2026.11.23"},
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
        )
        self.assertEqual(code, 2)
        self.assertEqual(calls, [])
        self.assertIn("güncelleme var", out)
        self.assertIn("--uygula", out)

    def test_kurulu_degil_gosterilir(self):
        code, out, _, calls = run_main(
            [],
            {"gallery-dl": "1.32.22", "yt-dlp": None},
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
        )
        self.assertEqual(code, 2)
        self.assertEqual(calls, [])
        self.assertIn("kurulu değil", out)

    def test_ag_hatasi_cikis_1(self):
        code, out, err, calls = run_main(
            [],
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
            {"gallery-dl": urllib.error.URLError("zaman aşımı"), "yt-dlp": "2026.11.23"},
        )
        self.assertEqual(code, 1)
        self.assertEqual(calls, [])
        self.assertIn("kontrol edilemedi", out)
        self.assertIn("gallery-dl", err)


class UygulaModuTest(unittest.TestCase):
    def test_sadece_eski_arac_guncellenir_sonra_testler(self):
        code, out, _, calls = run_main(
            ["--uygula"],
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23.1"},
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 2)
        self.assertEqual(called_cmd(calls[0]), PIP_PREFIX + ["yt-dlp[default,curl-cffi]"])
        self.assertEqual(called_cmd(calls[1]), TEST_CMD)
        self.assertEqual(called_cwd(calls[1]), REPO_DIR)

    def test_kurulu_olmayan_kurulur(self):
        code, _, _, calls = run_main(
            ["--uygula"],
            {"gallery-dl": None, "yt-dlp": "2026.11.23"},
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
        )
        self.assertEqual(code, 0)
        self.assertEqual([called_cmd(c) for c in calls], [PIP_PREFIX + ["gallery-dl"], TEST_CMD])

    def test_iki_arac_da_eski(self):
        code, _, _, calls = run_main(
            ["--uygula"],
            {"gallery-dl": "1.32.21", "yt-dlp": "2026.11.22"},
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            [called_cmd(c) for c in calls],
            [PIP_PREFIX + ["gallery-dl"], PIP_PREFIX + ["yt-dlp[default,curl-cffi]"], TEST_CMD],
        )

    def test_hepsi_guncelse_pip_ve_test_calismaz(self):
        code, _, _, calls = run_main(
            ["--uygula"],
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
        )
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])

    def test_testler_basarisizsa_geri_donus_komutu(self):
        code, out, err, calls = run_main(
            ["--uygula"],
            {"gallery-dl": "1.32.21", "yt-dlp": "2026.11.23"},
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
            returncodes=[0, 1],
        )
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 2)
        self.assertIn('python -m pip install --user "gallery-dl==1.32.21"', out + err)

    def test_pip_hatasi(self):
        code, _, err, calls = run_main(
            ["--uygula"],
            {"gallery-dl": "1.32.21", "yt-dlp": "2026.11.23"},
            {"gallery-dl": "1.32.22", "yt-dlp": "2026.11.23"},
            returncodes=[1],
        )
        self.assertEqual(code, 1)
        self.assertEqual([called_cmd(c) for c in calls], [PIP_PREFIX + ["gallery-dl"]])
        self.assertIn("HATA:", err)

    def test_ag_hatasi_olan_arac_guncellenmez(self):
        code, _, _, calls = run_main(
            ["--uygula"],
            {"gallery-dl": "1.32.21", "yt-dlp": "2026.11.22"},
            {"gallery-dl": OSError("ağ yok"), "yt-dlp": "2026.11.23"},
        )
        self.assertEqual(code, 1)
        self.assertEqual(
            [called_cmd(c) for c in calls],
            [PIP_PREFIX + ["yt-dlp[default,curl-cffi]"], TEST_CMD],
        )


if __name__ == "__main__":
    unittest.main()
