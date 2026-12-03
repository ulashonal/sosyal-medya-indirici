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
