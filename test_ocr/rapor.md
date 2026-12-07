# OCR Değerlendirme Raporu

Yöntemler:
- **Eski**: `bolgesel_yazi_oku`'nun ilk hali (adaptif eşik, psm 11)
- **A**: botun şu anki `bolgesel_yazi_oku` fonksiyonu (Otsu, alçak bölgede psm 7)
- **B**: Otsu eşik + koyu zeminde ters çevirme + tek satır (psm 7)
- **C**: B + sadece rakam ve `./:KMg` (yalnızca sayı bölgeleri)

"Kullanılabilir": sayılarda rakamlar birebir aynı; yazılarda tam eşleşme ya da %90 üstü benzerlik.

## Özet

| Yöntem | Tümü kullanılabilir | Sayılar | Yazılar | Tam eşleşme | Ort. benzerlik |
|---|---|---|---|---|---|
| Eski | 28/67 (%42) | 8/39 (%21) | 20/28 (%71) | 16/67 (%24) | %66 |
| A | 65/67 (%97) | 37/39 (%95) | 28/28 (%100) | 54/67 (%81) | %97 |
| B | 65/67 (%97) | 37/39 (%95) | 28/28 (%100) | 54/67 (%81) | %97 |
| C | 36/39 (%92) | 36/39 (%92) | - | 21/39 (%54) | %82 |

## Bölge bölge

| # | Ekran | Bölge | Doğrusu | Eski okudu | A okudu | B okudu | C okudu |
|---|---|---|---|---|---|---|---|
| 1 | sehir | Güç | `21.403.945` | ✅ `21.403.945 p —>—”—>—` | ✅ `21.403.945` | ✅ `21.403.945` | ✅ `21.403.945` |
| 2 | sehir | Gıda | `19.0M` | ❌ `119.0M` | ✅ `19.0M` | ✅ `19.0M` | ✅ `19.0M` |
| 3 | sehir | Odun | `35.7M` | ❌ `e` | ✅ `35.7M` | ✅ `35.7M` | ✅ `35.7M` |
| 4 | sehir | Taş | `16.0M` | ✅ `16.0M)` | ✅ `16.0M` | ✅ `16.0M` | ✅ `16.0M` |
| 5 | sehir | Altın | `29.4M` | ❌ `(boş)` | ✅ `29.4M` | ✅ `29.4M` | ✅ `29.4M` |
| 6 | sehir | Elmas | `29.444` | ❌ `29,44)` | ✅ `29.444!` | ✅ `29.444!` | ✅ `29.444` |
| 7 | sehir | Kıta sayısı | `5/5` | ❌ `(boş)` | ✅ `5/5` | ✅ `5/5` | ✅ `5/5` |
| 8 | sehir | VIP | `VIP 12` | ❌ `MP 12` | ✅ `VIP 12` | ✅ `VIP 12` |  |
| 9 | sehir | Saat | `UTC 12/07 01:48` | ✅ `UTE 12/07 01:48` | ✅ `UTC 12/07 01:48` | ✅ `UTC 12/07 01:48` |  |
| 10 | sehir | Görev başlığı | `Medeniyet Diyarı` | ❌ `Medeniyet nDiyan;` | ✅ `Medeniyet Diyarı` | ✅ `Medeniyet Diyarı` |  |
| 11 | q_menusu | Bölüm başlığı | `Birim Eğitimi` | ✅ `Birim Eğitimi` | ✅ `Birim Eğitimi` | ✅ `Birim Eğitimi` |  |
| 12 | q_menusu | Birlik 1 adı | `Uzun Kılıç Ustası` | ✅ `Uzun Kılıç Ustası` | ✅ `Uzun Kılıç Ustası` | ✅ `Uzun Kılıç Ustası` |  |
| 13 | q_menusu | Birlik 1 durum | `Boşta` | ✅ `Boşta` | ✅ `Boşta` | ✅ `Boşta` |  |
| 14 | q_menusu | Birlik 2 adı | `Chu-Ko-Nu` | ✅ `Chu-Ko-Nu` | ✅ `Chu-Ko-Nu` | ✅ `Chu-Ko-Nu` |  |
| 15 | q_menusu | Birlik 3 adı | `Şövalye` | ✅ `Şövalye` | ✅ `Şövalye` | ✅ `Şövalye` |  |
| 16 | q_menusu | Birlik 4 adı | `Balista` | ✅ `Balista` | ✅ `Balista` | ✅ `Balista` |  |
| 17 | q_menusu | İnşa kuyruğu adı | `İnşa Kuyruğu 1` | ✅ `İnşa Kuyruğu 1` | ✅ `İnşa Kuyruğu 1` | ✅ `İnşa Kuyruğu 1` |  |
| 18 | q_menusu | İnşa kuyruğu durum | `Boşta` | ✅ `Boşta` | ✅ `Boşta` | ✅ `Boşta` |  |
| 19 | gorev_menusu | Menü başlığı | `Görevler` | ✅ `Görevler` | ✅ `Görevler` | ✅ `Görevler` |  |
| 20 | gorev_menusu | Görev adı | `Medeniyet Diyarı` | ✅ `Medeniyet Diyarı` | ✅ `Medeniyet Diyarı` | ✅ `Medeniyet Diyarı` |  |
| 21 | gorev_menusu | Görev ilerlemesi | `(0/5) Haritadaki 5 Barbar Kıtasını yen` | ✅ `(0/5) Haritadaki S5 Barbar Kıtasını yen` | ✅ `(0/5) Haritadaki 5 Barbar Kıtasını yen` | ✅ `(0/5) Haritadaki 5 Barbar Kıtasını yen` |  |
| 22 | gorev_menusu | GİT butonu | `GİT` | ✅ `GİT` | ✅ `GİT` | ✅ `GİT` |  |
| 23 | ordu_ekrani | Ordu birimleri | `Birimler: 19.166/178.500` | ❌ `BirimlerkL9*166/1781500` | ✅ `Birimler: 19.166/178.500` | ✅ `Birimler: 19.166/178.500` | ✅ `:19.166/178.500` |
| 24 | ordu_ekrani | Yük | `Yük: 477.233` | ❌ `Yük 41172828` | ✅ `Yük: 477.233` | ✅ `Yük: 477.233` | ✅ `:477.233` |
| 25 | ordu_ekrani | Toplam güç | `Toplam Güç: 77.255` | ❌ `Toplam GÜÇ: 77288` | ✅ `Toplam Güç: 77.255` | ✅ `Toplam Güç: 77.255` | ✅ `:77.255` |
| 26 | ordu_ekrani | Ordu başlığı | `Yeni Kıtalar` | ❌ `Yeni Kı talar NİN AZN` | ✅ `Yeni Kıtalar` | ✅ `Yeni Kıtalar` |  |
| 27 | ordu_ekrani | Sefer sayısı | `9/21` | ❌ `9 211` | ✅ `9/21` | ✅ `9/21` | ✅ `9/21` |
| 28 | ordu_ekrani | Hazır ordu birimi | `168.000` | ❌ `1687000` | ✅ `168.000` | ✅ `168.000` | ✅ `168.000` |
| 29 | piyade_egitimi | Eğitim başlığı | `PİYADE EĞİTİMİ` | ❌ `© PİYADE EĞİTİMİ Tİ amm` | ✅ `PİYADE EĞİTİMİ` | ✅ `PİYADE EĞİTİMİ` |  |
| 30 | piyade_egitimi | Birlik adı | `Uzun Kılıç Ustası` | ✅ `Uzun Kılıç Ustası` | ✅ `Uzun Kılıç Ustası` | ✅ `Uzun Kılıç Ustası` |  |
| 31 | piyade_egitimi | Mevcut asker | `361.289` | ❌ `3618239` | ✅ `361.289` | ✅ `361.289` | ✅ `361.289` |
| 32 | piyade_egitimi | Eğitilecek miktar | `1.600` | ✅ `1.600` | ✅ `1.600` | ✅ `1.600` | ✅ `1.600` |
| 33 | piyade_egitimi | Gıda maliyeti | `480.0K` | ❌ `460:0K4` | ✅ `480.0K` | ✅ `480.0K` | ✅ `480.0K` |
| 34 | piyade_egitimi | Eğitim süresi | `1 g 02:20:15` | ❌ `1l iYel02520: :` | ❌ `g 02:2045` | ❌ `g 02:2045` | ❌ `g 02:2045` |
| 35 | piyade_egitimi | Anında elmas | `1.798` | ❌ `215798` | ✅ `1.798` | ✅ `1.798` | ✅ `1.798` |
| 36 | kusatma_egitimi | Eğitim başlığı 2 | `KUŞATMA BİRİMİ EĞİTİMİ` | ✅ `KUŞATMA BİRİMİ EĞİTİMİ` | ✅ `KUŞATMA BİRİMİ EĞİTİMİ` | ✅ `KUŞATMA BİRİMİ EĞİTİMİ` |  |
| 37 | kusatma_egitimi | Birlik adı 2 | `Balista` | ✅ `Balista` | ✅ `Balista` | ✅ `Balista` |  |
| 38 | kusatma_egitimi | T1 asker sayısı | `207.438` | ❌ `201.438` | ✅ `207.438` | ✅ `207.438` | ✅ `207.438` |
| 39 | kusatma_egitimi | Taş maliyeti | `240.0K` | ✅ `240:0K` | ✅ `240.0K` | ✅ `240.0K` | ✅ `240.0K` |
| 40 | kusatma_egitimi | Altın maliyeti | `32.0K` | ❌ `3230K` | ✅ `32.0K` | ✅ `32.0K` | ✅ `32.0K` |
| 41 | arama_paneli | Arama seviyesi | `Seviye: 2` | ✅ `Zİ TN Seviye: 2 EN i puma \|` | ✅ `Seviye: 2 \|` | ✅ `Seviye: 2 \|` | ✅ `:2` |
| 42 | bina_secili | Bina adı (Han) | `Han` | ❌ `(boş)` | ✅ `Han` | ✅ `Han` |  |
| 43 | bina_secili | Bina seviyesi (Han) | `Seviye 25` | ❌ `(5. —.—. emme der edil, gi eyi ed` | ✅ `Seviye 25` | ✅ `Seviye 25` | ✅ `25` |
| 44 | akademi_secili | Bina adı (Akademi) | `Akademi` | ❌ `(boş)` | ✅ `Akademi` | ✅ `Akademi` |  |
| 45 | akademi_secili | Bina seviyesi (Akademi) | `Seviye 24` | ❌ `Ma m e` | ✅ `Seviye 24` | ✅ `Seviye 24` | ✅ `24` |
| 46 | kule_secili | Bina adı (Kule) | `Gözetleme Kulesi` | ✅ `Gözedleme Kulesi` | ✅ `Gözetleme Kulesi` | ✅ `Gözetleme Kulesi` |  |
| 47 | kule_secili | Bina seviyesi (Kule) | `Seviye 22` | ✅ `yi Seviye 22" Par` | ✅ `Seviye 22` | ✅ `Seviye 22` | ✅ `22` |
| 48 | yukseltme_sure | Yükseltme başlığı | `Gözetleme Kulesi Unsurunu 23. Seviyeye Yükselt` | ✅ `Gözetleme Kulesi Unsurunu 23. Seviyeye Yükselt SELA ll` | ✅ `Gözetleme Kulesi Unsurunu 23. Seviyeye Yükselt` | ✅ `Gözetleme Kulesi Unsurunu 23. Seviyeye Yükselt` |  |
| 49 | yukseltme_sure | Seviye geçişi | `Seviye 22 23` | ❌ `e).` | ✅ `Seviye 22 » 23` | ✅ `Seviye 22 » 23` | ✅ `22.23` |
| 50 | yukseltme_sure | Saldırı değeri | `144.000 + 8.000` | ❌ `A AS000K` | ✅ `144.000 8.000` | ✅ `144.000 8.000` | ✅ `144.0008.000` |
| 51 | yukseltme_sure | Sağlık değeri | `36.000 + 2.000` | ❌ `36100042000)` | ✅ `36.000 * 2.000` | ✅ `36.000 * 2.000` | ✅ `36.0002.000` |
| 52 | yukseltme_sure | Güç değeri | `151.716 + 60.673` | ❌ `YAL 6 04613` | ✅ `151.716 t 60.673` | ✅ `151.716 t 60.673` | ✅ `151.71660.673` |
| 53 | yukseltme_sure | Gıda maliyeti (bina) | `9.1M` | ❌ `DELİM` | ✅ `9.1IM` | ✅ `9.1IM` | ✅ `9.1M` |
| 54 | yukseltme_sure | Odun maliyeti | `9.1M` | ❌ `9ELM` | ✅ `9.1IM` | ✅ `9.1IM` | ✅ `9.1M` |
| 55 | yukseltme_sure | Taş maliyeti (bina) | `2.0M` | ❌ `22X0M` | ✅ `2.0M` | ✅ `2.0M` | ✅ `2.0M` |
| 56 | yukseltme_sure | Eşya maliyeti (kırmızı) | `x2.5K` | ❌ `(boş)` | ✅ `x2.5K` | ✅ `x2.5K` | ✅ `2.5K` |
| 57 | yukseltme_sure | Yükselt yazısı | `Yükselt` | ✅ `Yükselt` | ✅ `Yükselt` | ✅ `Yükselt` |  |
| 58 | yukseltme_sure | Yükseltme süresi | `3 g 2 sa 14 dk` | ❌ `3g2aaMdk` | ✅ `3g2sa14dk` | ✅ `3g2sa14dk` | ❌ `3g2514` |
| 59 | yukseltme_sure | Anında yazısı | `Anında` | ❌ `Anında Nm m am am` | ✅ `Anında` | ✅ `Anında` |  |
| 60 | yukseltme_sure | Anında elmas (bina) | `5.3K` | ❌ `(boş)` | ✅ `5.3K` | ✅ `5.3K` | ✅ `5.3K` |
| 61 | yukseltme_gereksinim | Yükseltme başlığı 2 | `Akademi Unsurunu 25. Seviyeye Yükselt` | ❌ `Akare “> — 10 Tall Unsurunu 25. Seviyeye Yükselt 0` | ✅ `Akademi Unsurunu 25. Seviyeye Yükselt` | ✅ `Akademi Unsurunu 25. Seviyeye Yükselt` |  |
| 62 | yukseltme_gereksinim | Seviye geçişi 2 | `Seviye 24 25` | ✅ `SEVİYE 24. >25` | ✅ `Seviye 24 » 25` | ✅ `Seviye 24 » 25` | ✅ `.24.25` |
| 63 | yukseltme_gereksinim | Araştırma bonusu | `%18 + %7` | ❌ `Y618 967` | ❌ `918 1907` | ❌ `918 1907` | ❌ `9181907` |
| 64 | yukseltme_gereksinim | Güç değeri 2 | `481.806 + 301.643` | ❌ `481600H250 1645)` | ✅ `481.806 301.643` | ✅ `481.806 301.643` | ✅ `481.806301.643` |
| 65 | yukseltme_gereksinim | Gıda maliyeti (kırmızı) | `26.8M` | ✅ `2.6*8W` | ✅ `26.8M` | ✅ `26.8M` | ✅ `26.8M` |
| 66 | yukseltme_gereksinim | Gereksinim seviyesi | `Seviye 25` | ❌ `(boş)` | ✅ `Seviye 25` | ✅ `Seviye 25` | ✅ `25` |
| 67 | yukseltme_gereksinim | Gereksinim binası | `Gözetleme Kulesi` | ✅ `Gözedleme Kulesi` | ✅ `Gözetleme Kulesi` | ✅ `Gözetleme Kulesi` |  |
