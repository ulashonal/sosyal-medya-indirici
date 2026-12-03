"""youtube_indir için testler (ağa çıkmaz). Çalıştırma: python -m unittest -v"""

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import youtube_indir as yt  # noqa: E402

VIDEO_ID = "dQw4w9WgXcQ"


class LinkTest(unittest.TestCase):
    def test_video_linkleri(self):
        beklenen = f"https://www.youtube.com/watch?v={VIDEO_ID}"
        for link in [
            f"https://www.youtube.com/watch?v={VIDEO_ID}",
            f"https://youtube.com/watch?v={VIDEO_ID}&t=42s",
            f"https://m.youtube.com/watch?v={VIDEO_ID}",
            f"https://www.youtube.com/watch?v={VIDEO_ID}&list=PL123",  # listedeki tek video
            f"https://youtu.be/{VIDEO_ID}",
            f"https://youtu.be/{VIDEO_ID}?si=abc",
            f"youtu.be/{VIDEO_ID}",
            f"  https://www.youtube.com/watch?v={VIDEO_ID}  ",
        ]:
            with self.subTest(link=link):
                self.assertEqual(yt.parse_link(link), beklenen)

    def test_shorts(self):
        self.assertEqual(
            yt.parse_link(f"https://www.youtube.com/shorts/{VIDEO_ID}?feature=share"),
            f"https://www.youtube.com/shorts/{VIDEO_ID}",
        )

    def test_oynatma_listesi(self):
        self.assertEqual(
            yt.parse_link("https://www.youtube.com/playlist?list=PLabc_DEF-123"),
            "https://www.youtube.com/playlist?list=PLabc_DEF-123",
        )

    def test_kanal_varsayilan_videolar_sekmesi(self):
        for link, beklenen in [
            ("https://www.youtube.com/@OrnekKanal", "https://www.youtube.com/@OrnekKanal/videos"),
            ("https://www.youtube.com/@OrnekKanal/featured", "https://www.youtube.com/@OrnekKanal/videos"),
            ("youtube.com/@Ornek.Kanal-1/", "https://www.youtube.com/@Ornek.Kanal-1/videos"),
            ("https://www.youtube.com/channel/UCabcdefghijklmnopqrstuv",
             "https://www.youtube.com/channel/UCabcdefghijklmnopqrstuv/videos"),
            ("https://www.youtube.com/c/OrnekKanal", "https://www.youtube.com/c/OrnekKanal/videos"),
            ("https://www.youtube.com/user/OrnekKanal", "https://www.youtube.com/user/OrnekKanal/videos"),
        ]:
            with self.subTest(link=link):
                self.assertEqual(yt.parse_link(link), beklenen)

    def test_kanal_sekmesi_korunur(self):
        for sekme in ("videos", "shorts", "streams"):
            with self.subTest(sekme=sekme):
                self.assertEqual(
                    yt.parse_link(f"https://www.youtube.com/@OrnekKanal/{sekme}"),
                    f"https://www.youtube.com/@OrnekKanal/{sekme}",
                )

    def test_gecersiz_linkler(self):
        for link in [
            "",
            "OrnekKanal",
            "@OrnekKanal",
            "https://vimeo.com/123",
            "https://www.youtube.com/",
            "https://www.youtube.com/watch",
            "https://www.youtube.com/watch?v=kisa",
            "https://www.youtube.com/results?search_query=kedi",
            "https://www.youtube.com/playlist",
            "https://youtu.be/",
            "https://www.youtube.com/feed/subscriptions",
        ]:
            with self.subTest(link=link):
                with self.assertRaises(ValueError):
                    yt.parse_link(link)


class KomutTest(unittest.TestCase):
    def setUp(self):
        self.target = Path("C:/Indir/YouTube")
        self.url = f"https://www.youtube.com/watch?v={VIDEO_ID}"

    def test_ffmpeg_varken_video(self):
        cmd = yt.build_command(self.url, self.target, has_ffmpeg=True)
        self.assertEqual(cmd[1:3], ["-m", "yt_dlp"])
        self.assertIn(self.url, cmd)
        self.assertEqual(cmd[cmd.index("-f") + 1], "bv*[height<=1080]+ba/b[height<=1080]/b")
        self.assertEqual(cmd[cmd.index("--merge-output-format") + 1], "mp4")
        self.assertEqual(
            cmd[cmd.index("-o") + 1],
            str(self.target / "%(channel,uploader|Bilinmeyen)s" / "%(upload_date)s_%(title).80B_[%(id)s].%(ext)s"),
        )
        self.assertIn("--no-overwrites", cmd)
        self.assertEqual(cmd[cmd.index("--download-archive") + 1], str(self.target / ".indirilenler.txt"))
        self.assertNotIn("--simulate", cmd)
        self.assertNotIn("--cookies-from-browser", cmd)

    def test_ffmpeg_yokken_tek_dosya_format(self):
        cmd = yt.build_command(self.url, self.target, has_ffmpeg=False)
        self.assertEqual(cmd[cmd.index("-f") + 1], "b[ext=mp4]/b")
        self.assertNotIn("--merge-output-format", cmd)

    def test_ses_modu_ffmpeg_gerektirmez(self):
        cmd = yt.build_command(self.url, self.target, audio=True, has_ffmpeg=False)
        self.assertEqual(cmd[cmd.index("-f") + 1], "ba[ext=m4a]/ba")
        self.assertNotIn("-x", cmd)
        self.assertEqual(
            cmd[cmd.index("-o") + 1],
            str(self.target / "%(channel,uploader|Bilinmeyen)s" / "ses"
                / "%(upload_date)s_%(title).80B_[%(id)s].%(ext)s"),
        )
        # Ses ayrı kayıt tutar; aynı video önce görüntülü indirildiyse ses yine iner
        self.assertEqual(cmd[cmd.index("--download-archive") + 1], str(self.target / ".indirilenler_ses.txt"))

    def test_secenekler(self):
        cmd = yt.build_command(
            self.url, self.target, browser="firefox", limit=5, has_ffmpeg=True
        )
        self.assertEqual(cmd[cmd.index("--cookies-from-browser") + 1], "firefox")
        self.assertEqual(cmd[cmd.index("--playlist-items") + 1], "1:5")

    def test_cookie_dosyasi(self):
        cmd = yt.build_command(self.url, self.target, browser="firefox", cookie_file=Path("c.txt"))
        self.assertEqual(cmd[cmd.index("--cookies") + 1], "c.txt")
        self.assertNotIn("--cookies-from-browser", cmd)

    def test_js_calisma_ortami(self):
        cmd = yt.build_command(self.url, self.target, js_runtime="node")
        self.assertEqual(cmd[cmd.index("--js-runtimes") + 1], "node")
        # deno yt-dlp'nin varsayılanı; ayrıca belirtilmez
        self.assertNotIn("--js-runtimes", yt.build_command(self.url, self.target, js_runtime="deno"))
        self.assertNotIn("--js-runtimes", yt.build_command(self.url, self.target))

    def test_deneme_kayit_olusturmaz(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = yt.build_command(self.url, Path(tmp), simulate=True)
            self.assertIn("--simulate", cmd)
            self.assertNotIn("--download-archive", cmd)
            (Path(tmp) / ".indirilenler.txt").touch()
            cmd = yt.build_command(self.url, Path(tmp), simulate=True)
            self.assertIn("--download-archive", cmd)


class MainTest(unittest.TestCase):
    def run_main(self, argv, returncodes=(), has_ffmpeg=True, runtimes=("node",)):
        results = [subprocess.CompletedProcess([], code) for code in returncodes]
        out, err = io.StringIO(), io.StringIO()
        available = set(runtimes) | ({"ffmpeg"} if has_ffmpeg else set())

        def sahte_which(name):
            return name if name in available else None

        with mock.patch.object(yt.subprocess, "run", side_effect=results) as run, \
                mock.patch.object(yt.shutil, "which", side_effect=sahte_which), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = yt.main(argv)
        return code, run, out.getvalue(), err.getvalue()

    def test_tekrarlanan_link_bir_kez(self):
        code, run, _, _ = self.run_main(
            [f"https://youtu.be/{VIDEO_ID}", f"https://www.youtube.com/watch?v={VIDEO_ID}"], [0]
        )
        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 1)

    def test_buyuk_kucuk_harf_farkli_videolar_ayri(self):
        code, run, _, _ = self.run_main(
            ["https://youtu.be/abcdefghijk", "https://youtu.be/ABCDEFGHIJK"], [0, 0]
        )
        self.assertEqual(run.call_count, 2)

    def test_ffmpeg_yoksa_uyari(self):
        code, run, out, err = self.run_main([f"https://youtu.be/{VIDEO_ID}"], [0], has_ffmpeg=False)
        self.assertEqual(code, 0)
        self.assertIn("ffmpeg", err)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("-f") + 1], "b[ext=mp4]/b")

    def test_ses_modunda_ffmpeg_uyarisi_yok(self):
        code, _, _, err = self.run_main([f"https://youtu.be/{VIDEO_ID}", "--ses"], [0], has_ffmpeg=False)
        self.assertEqual(code, 0)
        self.assertNotIn("ffmpeg", err)

    def test_sorunlu_link_raporlanir(self):
        code, run, out, err = self.run_main(
            ["https://youtu.be/abcdefghijk", "https://youtu.be/bbcdefghijk"], [1, 0]
        )
        self.assertEqual(code, 2)
        self.assertEqual(run.call_count, 2)
        self.assertIn("abcdefghijk", err)

    def test_node_kullanilir(self):
        _, run, _, err = self.run_main([f"https://youtu.be/{VIDEO_ID}"], [0], runtimes=("node",))
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--js-runtimes") + 1], "node")
        self.assertNotIn("JavaScript", err)

    def test_deno_once_gelir(self):
        _, run, _, _ = self.run_main([f"https://youtu.be/{VIDEO_ID}"], [0], runtimes=("deno", "node"))
        self.assertNotIn("--js-runtimes", run.call_args.args[0])

    def test_js_calisma_ortami_yoksa_uyari(self):
        code, _, _, err = self.run_main([f"https://youtu.be/{VIDEO_ID}"], [0], runtimes=())
        self.assertEqual(code, 0)
        self.assertIn("JavaScript", err)

    def test_gecersiz_link_1(self):
        code, run, _, _ = self.run_main(["OrnekKanal"])
        self.assertEqual(code, 1)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
