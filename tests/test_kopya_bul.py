"""kopya_bul için testler. Çalıştırma: python -m unittest tests.test_kopya_bul -v

Gerçek Geri Dönüşüm Kutusu'na asla dokunulmaz: send_to_recycle_bin her
--uygula testinde mock'lanır.
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import kopya_bul as kb  # noqa: E402


class KopyaBulTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name).resolve()

    def tearDown(self):
        self._tmp.cleanup()

    def make(self, name, content=b"ayni icerik", mtime=None):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path.resolve()

    def run_main(self, argv):
        """main'i çalıştırır; (çıkış kodu, stdout, stderr) döndürür."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = kb.main(argv)
        return code, out.getvalue(), err.getvalue()

    def groups_for(self, *folders, min_size=1):
        files = kb.find_files([Path(f) for f in folders], min_size=min_size)
        return kb.find_duplicates(files)

    def snapshot(self):
        """Klasördeki tüm dosyaların (yol, içerik) kümesi."""
        return {
            (str(p), p.read_bytes()) for p in self.folder.rglob("*") if p.is_file()
        }

    # --- Tespit ---

    def test_farkli_alt_klasorlerdeki_ayni_dosyalar_gruplanir(self):
        a = self.make("a/foto.jpg")
        b = self.make("b/c/kopya.jpg")
        self.make("tek.txt", b"benzersiz icerik")
        groups = self.groups_for(self.folder)
        self.assertEqual(len(groups), 1)
        self.assertEqual({groups[0].keep, *groups[0].copies}, {a, b})
        self.assertEqual(len(groups[0].copies), 1)

    def test_ayni_boyut_farkli_icerik_gruplanmaz(self):
        self.make("x.bin", b"aaaa")
        self.make("y.bin", b"aaab")
        self.assertEqual(self.groups_for(self.folder), [])

    def test_ilk_64kb_ayni_sonu_farkli_dosyalar_gruplanmaz(self):
        bas = b"x" * (64 * 1024)
        self.make("buyuk1.bin", bas + b"son1")
        self.make("buyuk2.bin", bas + b"son2")
        self.assertEqual(self.groups_for(self.folder), [])

    def test_buyuk_ayni_dosyalar_gruplanir(self):
        icerik = os.urandom(200 * 1024)
        self.make("b1.bin", icerik)
        self.make("alt/b2.bin", icerik)
        groups = self.groups_for(self.folder)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].size, 200 * 1024)

    def test_bos_dosyalar_yok_sayilir(self):
        self.make("bos1.txt", b"")
        self.make("bos2.txt", b"")
        self.assertEqual(self.groups_for(self.folder), [])

    def test_min_boyut_kucuk_dosyalari_atlar(self):
        self.make("k1.txt", b"kisa")
        self.make("k2.txt", b"kisa")
        self.assertEqual(self.groups_for(self.folder, min_size=5), [])
        self.assertEqual(len(self.groups_for(self.folder, min_size=4)), 1)

    def test_gizli_dosya_ve_klasorler_yok_sayilir(self):
        self.make("gorunur.txt")
        self.make(".gizli.txt")
        self.make(".indirilenler.sqlite3")
        self.make(".gizliklasor/icerde.txt")
        self.make("alt/.gizli2/derin.txt")
        files = kb.find_files([self.folder])
        self.assertEqual(files, [self.folder / "gorunur.txt"])
        self.assertEqual(self.groups_for(self.folder), [])

    def test_sembolik_baglantilar_atlanir(self):
        hedef = self.make("gercek.txt")
        link = self.folder / "baglanti.txt"
        try:
            link.symlink_to(hedef)
        except (OSError, NotImplementedError):
            self.skipTest("Bu sistemde sembolik bağlantı oluşturulamıyor")
        self.assertEqual(kb.find_files([self.folder]), [hedef])

    @unittest.skipUnless(sys.platform == "win32", "junction sadece Windows'ta var")
    def test_junction_klasorleri_izlenmez(self):
        import _winapi

        gercek = self.make("gercek.txt")
        with tempfile.TemporaryDirectory() as disari:
            dis_klasor = Path(disari).resolve()
            (dis_klasor / "dis.txt").write_bytes(b"ayni icerik")
            _winapi.CreateJunction(str(dis_klasor), str(self.folder / "baglanti"))
            try:
                self.assertEqual(kb.find_files([self.folder]), [gercek])
            finally:
                os.rmdir(self.folder / "baglanti")  # sadece bağlantıyı kaldırır

    def test_tekrarlanan_ve_ic_ice_klasorler_cift_sayilmaz(self):
        a = self.make("a/1.txt")
        b = self.make("a/alt/2.txt")
        files = kb.find_files([self.folder, self.folder / "a", self.folder / "a"])
        self.assertEqual(sorted(files), sorted([a, b]))
        groups = kb.find_duplicates(files)
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0].copies), 1)

    def test_ic_ice_klasor_argumanlari_cikti_ozetinde_cift_sayilmaz(self):
        self.make("a/1.txt")
        self.make("a/alt/2.txt")
        code, out, _ = self.run_main(
            [str(self.folder), str(self.folder / "a"), str(self.folder)]
        )
        self.assertEqual(code, 0)
        self.assertEqual(out.count("KOPYA"), 1)
        self.assertIn("1 kopya grubu", out)

    # --- Saklanacak dosya seçimi ---

    def test_en_eski_dosya_saklanir(self):
        yeni = self.make("aaa/yeni.txt", mtime=2_000_000_000)
        eski = self.make("zzz/cok/derin/eski.txt", mtime=1_000_000_000)
        orta = self.make("orta.txt", mtime=1_500_000_000)
        group = self.groups_for(self.folder)[0]
        self.assertEqual(group.keep, eski)
        self.assertEqual(set(group.copies), {yeni, orta})

    def test_esit_zamanda_en_kisa_yol_sonra_alfabetik(self):
        uzun = self.make("uzunklasor/b.txt", mtime=1_000_000_000)
        kisa_b = self.make("b.txt", mtime=1_000_000_000)
        kisa_a = self.make("a.txt", mtime=1_000_000_000)
        group = self.groups_for(self.folder)[0]
        self.assertEqual(group.keep, kisa_a)
        self.assertEqual(set(group.copies), {kisa_b, uzun})

    # --- Deneme modu ---

    def test_deneme_modu_hicbir_seyi_degistirmez(self):
        self.make("a.txt", mtime=1_000_000_000)
        self.make("alt/b.txt", mtime=2_000_000_000)
        once = self.snapshot()
        with mock.patch.object(kb, "send_to_recycle_bin") as recycle:
            code, out, _ = self.run_main([str(self.folder)])
        self.assertEqual(code, 0)
        recycle.assert_not_called()
        self.assertEqual(self.snapshot(), once)
        self.assertIn("SAKLANACAK", out)
        self.assertIn("KOPYA", out)
        self.assertIn("--uygula", out)

    def test_kopya_yoksa_basariyla_biter(self):
        self.make("tek.txt")
        code, out, _ = self.run_main([str(self.folder)])
        self.assertEqual(code, 0)
        self.assertIn("Kopya dosya bulunamadı", out)

    # --- --uygula ---

    def test_uygula_sadece_kopyalari_geri_donusume_gonderir(self):
        eski = self.make("eski.txt", mtime=1_000_000_000)
        k1 = self.make("alt/k1.txt", mtime=1_500_000_000)
        k2 = self.make("alt2/k2.txt", mtime=2_000_000_000)
        self.make("benzersiz.txt", b"baska")
        with mock.patch.object(kb, "_is_windows", return_value=True), \
                mock.patch.object(kb, "send_to_recycle_bin") as recycle:
            code, _, _ = self.run_main([str(self.folder), "--uygula"])
        self.assertEqual(code, 0)
        cagrilanlar = {Path(c.args[0]) for c in recycle.call_args_list}
        self.assertEqual(cagrilanlar, {k1, k2})
        self.assertNotIn(eski, cagrilanlar)

    def test_tarama_sonrasi_icerigi_degisen_kopya_atlanir(self):
        self.make("eski.txt", b"AAAA", mtime=1_000_000_000)
        degisecek = self.make("alt/yeni.txt", b"AAAA", mtime=2_000_000_000)
        saglam = self.make("alt/yeni2.txt", b"AAAA", mtime=2_100_000_000)

        gercek_find = kb.find_duplicates

        def find_sonra_degistir(files):
            groups = gercek_find(files)
            degisecek.write_bytes(b"BBBB")  # aynı boyut, farklı içerik
            return groups

        with mock.patch.object(kb, "_is_windows", return_value=True), \
                mock.patch.object(kb, "find_duplicates", side_effect=find_sonra_degistir), \
                mock.patch.object(kb, "send_to_recycle_bin") as recycle:
            code, out, err = self.run_main([str(self.folder), "--uygula"])
        cagrilanlar = {Path(c.args[0]) for c in recycle.call_args_list}
        self.assertEqual(cagrilanlar, {saglam})
        self.assertEqual(code, 2)
        self.assertIn("ATLANDI", out + err)
        self.assertIn(str(degisecek), out + err)

    def test_saklanan_dosya_silinmisse_kopya_atlanir(self):
        eski = self.make("eski.txt", mtime=1_000_000_000)
        self.make("alt/yeni.txt", mtime=2_000_000_000)

        gercek_find = kb.find_duplicates

        def find_sonra_sil(files):
            groups = gercek_find(files)
            eski.unlink()
            return groups

        with mock.patch.object(kb, "_is_windows", return_value=True), \
                mock.patch.object(kb, "find_duplicates", side_effect=find_sonra_sil), \
                mock.patch.object(kb, "send_to_recycle_bin") as recycle:
            code, _, _ = self.run_main([str(self.folder), "--uygula"])
        recycle.assert_not_called()
        self.assertEqual(code, 2)

    def test_basarisiz_geri_donusum_raporlanir_ve_digerleri_devam_eder(self):
        self.make("eski.txt", mtime=1_000_000_000)
        bozuk = self.make("alt/k1.txt", mtime=1_500_000_000)
        iyi = self.make("alt/k2.txt", mtime=2_000_000_000)

        def recycle(path):
            if Path(path) == bozuk:
                raise OSError("erişim reddedildi")

        with mock.patch.object(kb, "_is_windows", return_value=True), \
                mock.patch.object(kb, "send_to_recycle_bin", side_effect=recycle) as m:
            code, out, err = self.run_main([str(self.folder), "--uygula"])
        self.assertEqual(code, 2)
        self.assertEqual({Path(c.args[0]) for c in m.call_args_list}, {bozuk, iyi})
        self.assertIn(str(bozuk), err)
        self.assertIn("erişim reddedildi", err)

    def test_windows_disinda_uygula_reddedilir(self):
        self.make("a.txt")
        self.make("b.txt")
        once = self.snapshot()
        with mock.patch.object(kb, "_is_windows", return_value=False), \
                mock.patch.object(kb, "send_to_recycle_bin") as recycle:
            code, _, err = self.run_main([str(self.folder), "--uygula"])
        self.assertEqual(code, 1)
        self.assertIn("HATA", err)
        recycle.assert_not_called()
        self.assertEqual(self.snapshot(), once)

    # --- Doğrulama hataları ---

    def test_olmayan_klasor_hata_verir(self):
        self.make("a.txt")
        code, _, err = self.run_main([str(self.folder), str(self.folder / "yok")])
        self.assertEqual(code, 1)
        self.assertIn("HATA:", err)

    def test_klasor_yerine_dosya_verilirse_hata(self):
        dosya = self.make("a.txt")
        code, _, err = self.run_main([str(dosya)])
        self.assertEqual(code, 1)
        self.assertIn("HATA:", err)

    def test_gecersiz_min_boyut_hata_verir(self):
        code, _, err = self.run_main([str(self.folder), "--min-boyut", "0"])
        self.assertEqual(code, 1)
        self.assertIn("HATA:", err)

    # --- Yardımcılar ---

    def test_boyut_okunabilir_bicimde_yazilir(self):
        self.assertEqual(kb.format_size(500), "500 bayt")
        self.assertEqual(kb.format_size(1536), "1,5 KB")
        self.assertEqual(kb.format_size(5 * 1024 * 1024), "5,0 MB")
        self.assertEqual(kb.format_size(3 * 1024 ** 3), "3,0 GB")


if __name__ == "__main__":
    unittest.main()
