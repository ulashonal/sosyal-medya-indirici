# Dosya Düzenleyici

Bir klasördeki dosyaları türlerine göre alt klasörlere ayıran küçük bir Python aracı
(ör. İndirilenler klasörünü toparlamak için).

| Klasör | Uzantı örnekleri |
|---|---|
| Resimler | jpg, png, gif, webp, heic |
| Videolar | mp4, mkv, mov |
| Muzik | mp3, wav, flac |
| Belgeler | pdf, docx, txt, md |
| Tablolar | xlsx, csv |
| Sunumlar | pptx |
| Arsivler | zip, rar, 7z |
| Programlar | exe, msi |
| Kod | py, js, html, json |
| Diger | geri kalan her şey |

## Kullanım

Gereken tek şey Python 3.9+; ek paket yok.

Önce **deneme modunda** neyin nereye taşınacağını gör (hiçbir şey taşınmaz):

```powershell
python dosya_duzenleyici.py "$env:USERPROFILE\Downloads"
```

Plan uygunsa gerçekten taşı:

```powershell
python dosya_duzenleyici.py "$env:USERPROFILE\Downloads" --uygula
```

## Güvenlik

- Varsayılan mod sadece plan gösterir.
- Aynı adlı dosya varsa üzerine yazmaz; `ad (1).uzanti` olarak taşır.
- Sadece klasörün en üst seviyesindeki dosyalara dokunur; alt klasörler ve
  gizli (`.` ile başlayan) dosyalar atlanır.

## Testler

```powershell
python -m unittest -v
```

Kategoriler ve uzantılar `dosya_duzenleyici.py` içindeki `CATEGORIES` sözlüğünden değiştirilebilir.

---

# X Fotoğraf İndirici

Linki verilen X (Twitter) profilindeki fotoğrafları (videolar ve retweetler hariç)
`İndirilenler\X\<kullanıcı adı>` klasörüne indirir. İndirmeyi
[gallery-dl](https://github.com/mikf/gallery-dl) yapar.

Kurulum (bir kez): `python -m pip install --user gallery-dl`

## Kullanım

X fotoğrafları sadece giriş yapmış kullanıcılara gösterir. Script, X'e giriş yaptığın
tarayıcının çerezlerini kullanır; şifre istemez.

```powershell
python x_foto_indir.py https://x.com/kullanici
```

Birden fazla profil sırayla indirilebilir:

```powershell
python x_foto_indir.py https://x.com/ad1 https://x.com/ad2 "@ad3"
python x_foto_indir.py --liste linkler.txt
```

`linkler.txt` her satırda bir link içerir; boş satırlar ve `#` ile başlayan satırlar atlanır,
aynı profil iki kez yazılırsa bir kez indirilir.

| Seçenek | Ne yapar |
|---|---|
| `--tarayici chrome` | X'e giriş yaptığın tarayıcı (varsayılan `firefox`) |
| `--cookie-dosyasi cookies.txt` | Tarayıcı yerine dışa aktarılmış çerez dosyası |
| `--limit 50` | En fazla 50 fotoğraf |
| `--zip` | Hepsini tek ZIP dosyasına koy |
| `--hedef D:\Fotolar` | Farklı ana klasör |
| `--deneme` | İndirmeden ne bulunduğunu göster |

- Tekrar çalıştırınca daha önce indirilenleri atlar, sadece yenileri indirir.
- İstekler arasında 1–2,5 sn bekler (hesabın kısıtlanmasın diye).
- **Chrome/Edge:** Windows'ta bu tarayıcıların çerezleri şifreli olduğu için okunamayabilir.
  Öyle olursa Firefox'ta X'e giriş yapıp `--tarayici firefox` kullan ya da bir
  "cookies.txt" eklentisiyle x.com çerezlerini dışa aktarıp `--cookie-dosyasi` ver.

> Not: X'in kullanım şartları otomatik veri çekmeyi kısıtlar ve fotoğraflar sahiplerine
> aittir. Kişisel arşiv için kullan, izinsiz yeniden paylaşma.

---

# TikTok Video İndirici

Linki verilen TikTok profilindeki videoları ve istenirse fotoğraf gönderilerindeki
görselleri `İndirilenler\TikTok\<kullanıcı adı>` klasörüne indirir. Videoları
[yt-dlp](https://github.com/yt-dlp/yt-dlp), görselleri [gallery-dl](https://github.com/mikf/gallery-dl) indirir.

Kurulum (bir kez): `python -m pip install --user -U "yt-dlp[default,curl-cffi]"`

## Kullanım

Herkese açık profiller için giriş gerekmez.

```powershell
python tiktok_video_photo_download.py https://www.tiktok.com/@kullanici
```

Önce ne bulunduğunu görmek için (hiçbir şey indirmez):

```powershell
python tiktok_video_photo_download.py "@kullanici" --deneme --limit 10
```

Birden fazla profil sırayla indirilebilir:

```powershell
python tiktok_video_photo_download.py "@ad1" "@ad2" https://www.tiktok.com/@ad3
```

PowerShell'de `@` ile başlayan adları tırnak içinde yaz (`"@ad"`); tırnaksız `@ad` PowerShell tarafından
başka bir şey sanılır ve script'e boş gelir.

```powershell
python tiktok_video_photo_download.py --liste linkler.txt
```

| Seçenek | Ne yapar |
|---|---|
| `--tur gorsel` | Sadece fotoğraf gönderilerindeki (slayt) görseller; `hepsi` ikisini de indirir (varsayılan `video`) |
| `--limit 20` | Profil başına en yeni 20 gönderi |
| `--tarayici firefox` | Gerekirse TikTok'a giriş yaptığın tarayıcının çerezleri |
| `--cookie-dosyasi cookies.txt` | Tarayıcı yerine dışa aktarılmış çerez dosyası |
| `--hedef D:\Videolar` | Farklı ana klasör |
| `--deneme` | İndirmeden bulunan videoları listele |

- Dosya adları `tarih_videoID.mp4` biçimindedir; var olan dosyanın üzerine yazılmaz.
- Görseller `TikTok\<kullanıcı adı>\gorseller` klasörüne `tarih_gönderiID_sıra.jpg` adıyla iner.
  Görseller için gallery-dl de gerekir: `python -m pip install --user -U gallery-dl`
- Tekrar çalıştırınca daha önce indirilenleri atlar, sadece yenileri indirir.
- İstekler arasında bekler (engellenmemek için).
- TikTok sık değiştiği için hata alırsan önce yt-dlp'yi güncelle (yukarıdaki kurulum komutu).

> Not: Videolar sahiplerine aittir ve TikTok'un kullanım şartları otomatik indirmeyi
> kısıtlar. Kişisel arşiv için kullan, izinsiz yeniden paylaşma.

---

# Instagram İndirici

Linki verilen Instagram profilindeki gönderileri (fotoğraflar, kaydırmalı gönderiler,
videolar) ve Reels'leri `İndirilenler\Instagram\<kullanıcı adı>` klasörüne indirir.
Hikayeler, öne çıkanlar ve etiketlendiği gönderiler indirilmez. İndirmeyi
[gallery-dl](https://github.com/mikf/gallery-dl) yapar.

Kurulum (bir kez): `python -m pip install --user -U gallery-dl`

## Kullanım

Instagram profilleri sadece giriş yapmış kullanıcılara gösterir. Script, Instagram'a giriş
yaptığın tarayıcının çerezlerini kullanır; şifre istemez. Sadece profil linki kabul edilir
(düz kullanıcı adı, `@ad` ya da gönderi linki kabul edilmez).

```powershell
python instagram_indir.py https://www.instagram.com/kullanici/
```

Önce ne bulunduğunu görmek için (hiçbir şey indirmez):

```powershell
python instagram_indir.py https://www.instagram.com/kullanici/ --deneme --limit 10
```

Birden fazla profil sırayla indirilebilir:

```powershell
python instagram_indir.py https://www.instagram.com/ad1/ https://www.instagram.com/ad2/
python instagram_indir.py --liste linkler.txt
```

| Seçenek | Ne yapar |
|---|---|
| `--tarayici chrome` | Instagram'a giriş yaptığın tarayıcı (varsayılan `firefox`) |
| `--cookie-dosyasi cookies.txt` | Tarayıcı yerine dışa aktarılmış çerez dosyası |
| `--limit 20` | Profil başına en yeni 20 gönderi (kaydırmalı gönderi 1 sayılır) |
| `--hedef D:\Instagram` | Farklı ana klasör |
| `--deneme` | İndirmeden bulunanları listele |

- Reels (tek videolu gönderiler) `reels`, diğer gönderiler `gonderiler` alt klasörüne iner.
- Dosya adları `tarih_gönderiKodu_sıra.uzantı` biçimindedir (ör. `20261201_C0abc123_1.jpg`);
  var olan dosyanın üzerine yazılmaz.
- Tekrar çalıştırınca daha önce indirilenleri atlar, sadece yenileri indirir.
- İstekler arasında rastgele 6–12 sn bekler; Instagram çok hızlı istek atan hesabı geçici
  olarak kilitleyebilir. Büyük profiller bu yüzden uzun sürer.
- `--limit`: Profile sabitlenmiş gönderiler (en fazla 3) listenin başında geldiği için
  onlar da sayılır; `--limit 10` eski sabitlenmiş gönderileri içerebilir.
- Gizli (takip etmediğin) ya da bulunamayan profil atlanır, liste devam eder; sonda sorun
  çıkan profiller ve olası nedenleri yazılır.
- **Chrome/Edge:** Çerezler okunamazsa Firefox'ta Instagram'a giriş yapıp varsayılan
  `--tarayici firefox` ile kullan ya da instagram.com çerezlerini dışa aktarıp `--cookie-dosyasi` ver.

> Not: Gönderiler sahiplerine aittir ve Instagram'ın kullanım şartları otomatik veri çekmeyi
> kısıtlar. Kişisel arşiv için kullan, izinsiz yeniden paylaşma.

---

# YouTube İndirici

Linki verilen YouTube videosunu, Shorts'u, oynatma listesini ya da kanalı
`İndirilenler\YouTube\<kanal adı>` klasörüne indirir. İndirmeyi
[yt-dlp](https://github.com/yt-dlp/yt-dlp) yapar.

Kurulum (bir kez): `python -m pip install --user -U "yt-dlp[default,curl-cffi]"`

## Kullanım

```powershell
python youtube_indir.py https://www.youtube.com/watch?v=VIDEO
python youtube_indir.py https://www.youtube.com/@kanal --limit 10
python youtube_indir.py https://www.youtube.com/playlist?list=LISTE --ses
python youtube_indir.py --liste linkler.txt --deneme
```

| Seçenek | Ne yapar |
|---|---|
| `--ses` | Sadece sesi indir (m4a, `ses` alt klasörüne) |
| `--limit 10` | Kanal ya da liste başına en yeni 10 video |
| `--tarayici firefox` | Yaş kısıtlamalı videolar için giriş yaptığın tarayıcının çerezleri |
| `--cookie-dosyasi cookies.txt` | Tarayıcı yerine dışa aktarılmış çerez dosyası |
| `--hedef D:\Videolar` | Farklı ana klasör |
| `--deneme` | İndirmeden bulunan videoları listele |

- Kanal linki verilirse sadece **Videolar** sekmesi iner; Shorts ya da canlı yayınlar için
  linki `.../@kanal/shorts` ya da `.../@kanal/streams` olarak ver.
- Linkteki `&list=...` yok sayılır; listenin tamamı için `playlist?list=...` linkini ver.
- Dosya adları `tarih_başlık_[videoID].uzantı` biçimindedir; var olan dosyanın üzerine yazılmaz.
- Tekrar çalıştırınca daha önce indirilenleri atlar. Ses ayrı kayıt tutar; videosu inmiş
  bir videonun sesi de ayrıca indirilebilir.
- **ffmpeg:** Kuruluysa videolar en fazla 1080p iner. Kurulu değilse tek parça (genelde
  en fazla 360p) iner ve script uyarır. Kurmak için: `winget install Gyan.FFmpeg`
- **JavaScript:** yt-dlp, YouTube için deno ya da Node.js ister. deno yoksa Node.js
  otomatik kullanılır.

> Not: Videolar sahiplerine aittir ve YouTube'un kullanım şartları indirmeyi kısıtlar.
> Kişisel arşiv için kullan, izinsiz yeniden paylaşma.

---

# Tek Komutla İndirme (`indir.py`)

X, TikTok, Instagram ve YouTube linklerini karışık verebilirsin; her link kendi
indiricisine gönderilir.

```powershell
python indir.py https://x.com/ad https://www.instagram.com/ad/ https://youtu.be/VIDEO
python indir.py --liste linkler.txt --deneme
```

- Ortak seçenekler aktarılır: `--deneme`, `--limit`, `--tarayici`, `--cookie-dosyasi`, `--hedef`.
- `--hedef D:\Arsiv` verilirse her site kendi alt klasörüne iner (`D:\Arsiv\Instagram` gibi);
  verilmezse her script kendi varsayılanını (`İndirilenler\<Site>`) kullanır.
- Platformu anlamak için tam link gerekir (`@ad` ya da düz kullanıcı adı olmaz).
- Siteye özel seçenekler (`--tur`, `--zip`, `--ses`) için ilgili scripti doğrudan kullan.
- Bir sitede sorun çıksa da diğerleri çalışır; Ctrl+C hepsini durdurur.

---

# Kopya Bulucu

Klasörlerdeki içeriği birebir aynı dosyaları bulur (ör. farklı yerlere iki kez inmiş
fotoğraflar). Sadece standart kütüphane kullanır.

Önce **deneme modunda** neyin kopya olduğunu gör (hiçbir şey değişmez):

```powershell
python kopya_bul.py "$env:USERPROFILE\Downloads"
```

Uygunsa kopyaları Geri Dönüşüm Kutusu'na taşı:

```powershell
python kopya_bul.py "$env:USERPROFILE\Downloads" --uygula
```

- Her grupta **en eski** dosya saklanır, diğerleri kopya sayılır.
- Kalıcı silme yapılmaz; kopyalar Geri Dönüşüm Kutusu'na gider, oradan geri alınabilir.
- Taşımadan hemen önce iki dosyanın hâlâ aynı olduğu yeniden kontrol edilir.
- Alt klasörler de taranır. Gizli (`.` ile başlayan) dosya/klasörler (ör. indirme kayıtları),
  kısayol bağlantıları ve boş dosyalar atlanır. `--min-boyut 1048576` ile 1 MB'tan küçükler atlanır.
- Birden fazla klasör verilebilir; iç içe klasörler iki kez sayılmaz.

---

# Araç Güncelleme Kontrolü

İndiriciler gallery-dl ve yt-dlp'ye dayanır; bu araçlar sık değişir ve bozulmaların en
yaygın nedenidir. Script kurulu sürümleri PyPI'deki en son sürümlerle karşılaştırır.

```powershell
python arac_guncelle.py
```

Güncellemek ve ardından testleri çalıştırmak için:

```powershell
python arac_guncelle.py --uygula
```

- Testler güncellemeden sonra bozulursa önceki sürüme dönme komutu yazılır.
- Çıkış kodları: `0` her şey güncel, `1` hata, `2` (sadece deneme modunda) güncelleme var.

Her pazartesi 10:00'da otomatik güncellemek istersen (isteğe bağlı, Görev Zamanlayıcı'ya
bir görev ekler):

```powershell
schtasks /Create /SC WEEKLY /D MON /ST 10:00 /TN "Arac Guncelle" /TR 'py \"C:\claude proje\arac_guncelle.py\" --uygula'
```

Sonuç Görev Zamanlayıcı'da "Son Çalıştırma Sonucu" olarak görünür (`0x0` başarılı).
Görevi kaldırmak için: `schtasks /Delete /TN "Arac Guncelle"`
