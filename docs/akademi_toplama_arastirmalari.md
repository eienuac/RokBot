# Akademi – Toplamayı hızlandıran ekonomi araştırmaları

## Kapsam: Tekerlek'e kadar (kullanıcı kararı, 11.12.2026)

### Oyunda doğrulanan ağaç (asos1, akademi 10, 11.12.2026)

Akademi binasına dokununca bina menüsü açılır; mavi deney şişesi düğmesi araştırma ekranını açar.
Ekranın solunda iki sekme var: üstteki Ekonomik Teknoloji, alttaki Askeri Teknoloji. Pencere başlığı "EKONOMİK TEKNOLOJİ".
Ağaç yatay kayar. Boşta duran akademinin üstünde gri "Araştır" etiketi görünür; bu etikete dokunmak hiçbir şey açmaz.

```
Taş Ocağı (1) ─┬─ Sulama (5) ──┬─ Orak (5)                  [gıda toplama hızı]
               │               └─┐
               │                 ├─ Taş İşçiliği (5) ── Metalürji (1) ─┬─ Yontma (5) ──────── El Arabası (5)            [taş toplama hızı]
               └─ Testere (5) ──┬┘                                     ├─ Yazı (5) ── Çok Katmanlı Yapı (5) ─┬─ Tekerlek (5)  [kıta yükü]
                                └─ El Baltası (5)  [odun toplama hızı] │                                     └─ Mücevherat (1)
                                                                       └─ Metal İşçiliği (5) ── Ağır Tortu Madenciliği (5)  [altın toplama hızı]
```

Adlar oyundaki Türkçe adlardır; parantez içindeki sayı en yüksek seviyedir. Taş İşçiliği hem Sulama'ya hem Testere'ye bağlı.

**Tekerlek'e giden zorunlu yol:** Taş Ocağı → Sulama + Testere → Taş İşçiliği → Metalürji → Yazı → Çok Katmanlı Yapı → Tekerlek.
Bu yol için siteye göre en az akademi 10 gerekiyor (Metalürji).

**Kapsamdaki toplama araştırmaları:** Tekerlek (kıta yükü +%15), Orak (gıda), El Baltası (odun), El Arabası (taş), Ağır Tortu Madenciliği (altın). Her biri en fazla +%15.

### Ayrıntı penceresi (oyunda görüldü)

- Başlıkta araştırmanın adı; sağda "Seviye X → X+1", etkisi (ör. "Kıta Yükü %0,0 + %1,0") ve güç.
- Açılabiliyorsa "Gereksinimler" satırında gıda/odun/taş/altın miktarları ile iki düğme var: **ANINDA** (sarı, elmas harcar, **asla basılmaz**) ve **ARAŞTIR** (mavi, altında süre yazar; örn. Yazı Sv1: 1 sa 54 dk).
- Ön koşulu açılmamışsa düğme yok; "Önce ön koşul teknolojilerini aç." yazıyor.
- (i) düğmesi seviye tablosunu açıyor (yalnızca etki ve güç). Akademi seviyesi koşulu bu tabloda görünmüyor.
- Oyunda bu tabloya göre Tekerlek seviyeleri: +%1, +%2, +%3, +%4, +%5 (toplam %15).

### asos1'in durumu (11.12.2026)

Taş Ocağı 1/1, Sulama 5/5, Testere 5/5, Orak 5/5, Taş İşçiliği 5/5, El Baltası 5/5, Metalürji 1/1 tamam.
Yontma, Yazı ve Metal İşçiliği açılabilir durumda (0/5). El Arabası, Çok Katmanlı Yapı, Ağır Tortu Madenciliği, Tekerlek ve Mücevherat kilitli.

---

# Site verisi (gamesguideinfo.com, ağacın tamamı)

Kaynak: gamesguideinfo.com Rise of Kingdoms ekonomi ağacı (28 teknolojinin sayfası, 11.12.2026'da okundu).
Site bu ağacın verisini "eksik" olarak işaretliyor. Etki yüzdeleri ve seviye sayıları tutarlı.
**Ön koşul ve akademi seviyesi sütunlarında bozuk satırlar var**, bunlar oyunda doğrulanmalı.
Örneğin Sickle Sv1 için "Akademi 23 + 7 teknoloji" yazıyor, oysa Sickle ağacın ikinci sütununda.
Süreler indirimsiz "orijinal süre"dir.

## Toplamaya doğrudan etki eden teknolojiler

| Teknoloji (oyundaki TR adı oyunda doğrulanacak) | Etki | Seviye | Max etki | Açılması için (site) |
|---|---|---|---|---|
| Sickle (Orak) | Gıda toplama hızı | 5 | %15 | Irrigation 1 |
| Handaxe (El Baltası) | Odun toplama hızı | 5 | %15 | Handsaw 1 |
| Handcart (El Arabası) | Taş toplama hızı | 5 | %15 | Chisel 1 |
| Placer Mining | Altın toplama hızı | 5 | %15 | Metalworking 1 |
| Wheel (Tekerlek) | Birlik yük kapasitesi | 5 | %15 | Multilayer Structure 1 |
| Scythe (Tırpan) | Gıda toplama hızı | 10 | %35 | Plow 1, Akademi 18 |
| Whipsaw | Odun toplama hızı | 10 | %35 | Sawmill 1 |
| Stone Saw (Taş Testeresi) | Taş toplama hızı | 10 | %35 | Open Pit Quarry 1 (Sv10: Akademi 25) |
| Shaft Mining | Altın toplama hızı | 10 | %35 | Coinage 1 |
| Machinery (Makine) | Tüm kaynaklarda toplama hızı | 10 | %25 | Mathematics 1 (Sv10: Shaft Mining 10 + Stone Saw 10) |
| Carriage (Araba) | Birlik yük kapasitesi | 10 | %25 | Machinery 1 (Sv9-10: Akademi 22; Sv10: Coinage 9 + Open Pit Quarry 9) |
| Jewelry | Elmas toplamayı açar | 1 | – | Multilayer Structure 1 |
| Cutting and Polishing | Elmas toplama hızı | 10 | %35 | Machinery 1, Akademi 25 |

Ağacın toplamı: her kaynak için +%50 toplama hızı (%15 + %35), Machinery'den ayrıca +%25. Yük kapasitesi +%40 (Wheel %15 + Carriage %25).

## Zorunlu ara teknolojiler (toplamaya etkisi yok ama yol üstünde)

Quarrying (taş toplamayı açar) → Handsaw + Irrigation → Masonry (bina hızı) → Metallurgy (altın toplamayı açar, **Akademi 10**)
→ Metalworking, Writing (araştırma hızı), Chisel → Multilayer Structure → Jewelry → Plow + Sawmill (**Akademi 18**)
→ Engineering → Mathematics (**Akademi 18**) → Coinage, Open Pit Quarry, Machinery → Carriage

Yalnızca Machinery Sv1'e ulaşmak için en az 13 teknoloji açılmalı ve akademi en az 18 olmalı.

## Siteye göre süreler (bilinenler)

- Scythe Sv1→10 toplam yaklaşık 27,7 gün.
- Carriage Sv1→10 toplam yaklaşık 41,6 gün.
- Shaft Mining toplam yaklaşık 29,3 gün.
- Stone Saw toplam yaklaşık 20,3 gün.
- Machinery Sv10 tek başına 10 gün.
- İlk sütunlardaki teknolojiler dakikalar ile saatler arasında sürüyor.

## Oyunda doğrulanacaklar

- Her teknolojinin oyundaki Türkçe adı ve ağaçtaki yeri (bot görüntüden tanıyacak).
- Her seviyenin gerçek ön koşulları ve akademi seviyesi.
- Her karakterin akademi seviyesi ve açık olan araştırmaları.

## Botun kullandığı ekranlar (oyunda doğrulandı, 2026-12-11)

- **Q satırının üç durumu:** "Boşta" · "1. Sv. Yazı / Kalan Süre: 01:53:59" (mavi çubuk, beyaz süre) · yeşil "Tamamlandı" çubuğu.
- **Tamamlandı:** Satıra dokununca kamera akademiye gider; sonuç, akademinin üstündeki araştırma balonuna dokununca toplanır (güç artar, satır "Boşta" olur).
- **Meşgul satıra dokunma:** Kamera akademiye gider ve bina menüsü (i / hızlandır / araştır) açılır.
- **Menüleri kapatma:**
  - Bina menüsü geri tuşuyla kapanmaz; şehirde geri tuşu "Oyundan çıkılsın mı?" sorusunu açar. Bot geri tuşunu hiç kullanmıyor.
  - Bina menüsü boş zemine dokunarak, Q menüsü sağ kenarındaki "<" okuyla kapatılıyor.
- **İttifak yardımı:** Araştırma başlayınca akademinin üstünde yardım eli balonu çıkar; basınca HIZLANDIR penceresinde sayaç "0/14" olur.
- **HIZLANDIR penceresi:**
  - Üstte araştırmaya özel hızlandırıcılar (5 dk, 60 dk …), sonra genel hızlandırıcılar, en altta sarı **SATIN AL (elmas)** satırları.
  - KULLAN'a her basış 1 adet kullanır. Ardından solunda "xN" baloncuğu çıkar; ona basınca süreyi bitirecek N adet birden kullanılır.
- **Bina seviyesi şartı:** Yazı 3. seviye için **Akademi 11. Sv.** gerekiyor. Pencerede ARAŞTIR yerine GİT düğmesi ve altında kırmızı "Akademi 11. Sv." yazar.
