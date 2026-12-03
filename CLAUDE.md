# Dosya Düzenleyici

Klasördeki dosyaları uzantıya göre alt klasörlere taşıyan tek dosyalık Python aracı.

- Ana kod: `dosya_duzenleyici.py` (sadece standart kütüphane, ek bağımlılık yok).
- `x_foto_indir.py`: X profil fotoğraflarını gallery-dl ile indirir (`python -m pip install --user gallery-dl`). Testler ağa çıkmamalı; çerez/şifre değerleri asla okunmamalı ya da loglanmamalı.
- `tiktok_video_photo_download.py`: TikTok profil videolarını yt-dlp, fotoğraf gönderilerini (`--tur gorsel|hepsi`) gallery-dl ile indirir (`python -m pip install --user -U "yt-dlp[default,curl-cffi]"`). Testler ağa çıkmamalı.
- `instagram_indir.py`: Instagram profil gönderilerini ve Reels'i gallery-dl ile indirir (yalnızca profil linki kabul eder; Reels `reels\`, diğerleri `gonderiler\` altına). Testler ağa çıkmamalı; çerez/şifre değerleri asla okunmamalı ya da loglanmamalı.
- `youtube_indir.py`: YouTube video/liste/kanal indirir (yt-dlp); `--ses` ile m4a. ffmpeg yoksa tek parça (≤360p) iner; JS çalışma ortamı olarak deno yoksa Node.js kullanılır. Testler ağa çıkmamalı.
- `indirici_ortak.py`: Dört indiricinin ortak parçaları (seçenekler, link listesi, doğrulama, çalıştırma döngüsü, özet). İndiricilerde ortak davranış değişecekse burada değiştir.
- `indir.py`: Tek giriş noktası; linkin sitesine göre ilgili indiricinin `main`'ini çağırır.
- `kopya_bul.py`: Aynı içerikli dosyaları bulur; `--uygula` ile kopyaları sadece Geri Dönüşüm Kutusu'na taşır (kalıcı silme yok). Testlerde geri dönüşüm fonksiyonu sahtelenmeli.
- `arac_guncelle.py`: gallery-dl/yt-dlp için PyPI'de yeni sürüm kontrolü; `--uygula` ile günceller ve testleri çalıştırır. Testlerde ağ ve pip sahtelenmeli.
- Testler: `tests/` altında `unittest`; çalıştırma: `python -m unittest -v`.
- Varsayılan davranış deneme modu olmalı; dosya taşıyan her yeni özellik `--uygula` olmadan hiçbir şeyi değiştirmemeli.
- Hiçbir durumda var olan bir dosyanın üzerine yazılmamalı.
- Değişiklikten sonra testleri çalıştır.

## Agent skills

### Issue tracker

Issue'lar GitHub Issues'ta tutulur (`gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Varsayılan beş etiket: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Tek bağlamlı (single-context): kökte `CONTEXT.md` ve `docs/adr/`. See `docs/agents/domain.md`.
