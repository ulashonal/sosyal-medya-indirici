# Dosya Düzenleyici

Klasördeki dosyaları uzantıya göre alt klasörlere taşıyan tek dosyalık Python aracı.

- Ana kod: `dosya_duzenleyici.py` (sadece standart kütüphane, ek bağımlılık yok).
- `x_foto_indir.py`: X profil fotoğraflarını gallery-dl ile indirir (`python -m pip install --user gallery-dl`). Testler ağa çıkmamalı; çerez/şifre değerleri asla okunmamalı ya da loglanmamalı.
- `tiktok_video_photo_download.py`: TikTok profil videolarını yt-dlp, fotoğraf gönderilerini (`--tur gorsel|hepsi`) gallery-dl ile indirir (`python -m pip install --user -U "yt-dlp[default,curl-cffi]"`). Testler ağa çıkmamalı.
- Testler: `tests/` altında `unittest`; çalıştırma: `python -m unittest -v`.
- Varsayılan davranış deneme modu olmalı; dosya taşıyan her yeni özellik `--uygula` olmadan hiçbir şeyi değiştirmemeli.
- Hiçbir durumda var olan bir dosyanın üzerine yazılmamalı.
- Değişiklikten sonra testleri çalıştır.
