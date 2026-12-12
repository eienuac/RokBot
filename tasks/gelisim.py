"""
Hesabı ilerletme: toplama komutanlarını geliştirme, Han'ın ücretsiz sandıkları, VIP günlük sandığı.

Güvenlik kuralları (elmas / gerçek para / anahtar harcatmamak için):
  - Han: yalnızca MAVİ "AÇ" düğmesine basılır (ücretsiz). Turuncu "AÇ + anahtar" ve "TEKRAR AÇ"a
    asla basılmaz. Mavilik düğmenin pikselinden de doğrulanır.
  - VIP: yalnızca yeşil "HER GÜN ÜCRETSİZ / AL" ve günlük puan sandığının "AL"ına basılır. Yeşil "+",
    "ÖZEL" sandığın fiyat düğmesi ve oklar asla.
  - Komutan: yalnızca "HIZLI SEVİYE" (Bilgi Kitabı harcar) ve beceri "YÜKSELT" (komutanın kendi heykeli;
    yalnız sahip olunan >= gereken ise). Tek tek "KULLAN", yıldız yükseltme, "+" (satın alma) ve
    evrensel heykel "Kullan"a asla basılmaz.
  - Her ekran şablonla doğrulanır; doğrulanamazsa başka yere dokunmadan çıkılır.
Şablonlar: vision/templates/gelisim/
"""
import random
import re
import time

import cv2
import numpy as np

from utils.humanizer import rastgele_bekle, log_normal_suresi, oynat
from utils.navigation import kapatma_butonu_bul, sehre_don_garanti

G = "gelisim/"
GZ = "gezinme/"

# Komutan listesi (sol sütun) portreleri
KOMUTAN_KUTULARI = [(110, 300), (293, 300), (110, 510), (293, 510), (110, 715), (293, 715)]


def _mavi_mi(img, x, y):
    """Han'ın ücretsiz (mavi) AÇ düğmesi mi: turuncu (anahtarlı) düğmede kırmızı kanal yüksek olur."""
    if img is None:
        return False
    parca = img[max(0, y - 6):y + 6, max(0, x - 30):x + 30].reshape(-1, 3).astype(int)
    b, g, r = np.median(parca, axis=0)
    return b > 180 and r < 90


def _ocr_kesir(img, kutu):
    """'a/b' biçimindeki yazıyı okur. Dönüş: (a, b) ya da None."""
    from utils.kaynak_paketi import _tesseract, _ocr_hazirla
    x1, y1, x2, y2 = kutu
    gri = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    metin = _tesseract(_ocr_hazirla(gri), "--psm 7 -c tessedit_char_whitelist=0123456789/")
    m = re.fullmatch(r"(\d+)/(\d+)", metin or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


class Gelisim:
    def __init__(self, goz, eller, log):
        self.goz = goz
        self.eller = eller
        self.log = log

    # ── yardımcılar ──────────────────────────────────────────────────────
    def _bul(self, ad, esik=0.8):
        return self.goz.ekranda_resim_bul(ad, threshold=esik, force=True)

    def _bas(self, x, y, gen=40, yuk=40):
        self.eller.insansi_tikla(int(x), int(y), genislik=gen, yukseklik=yuk)

    def _ekran(self):
        return self.goz.ekran_goruntusu_al(force=True)

    def _bak(self, a, b):
        time.sleep(log_normal_suresi(a, b))

    def _sehre_don(self):
        for _ in range(4):
            if self.goz.sehirde_miyim() and not kapatma_butonu_bul(self.goz):
                return
            dugme = kapatma_butonu_bul(self.goz) or self._bul("geri_butonu.png", 0.8)
            if not dugme:
                break
            self._bas(dugme["x"], dugme["y"], 40, 40)
            rastgele_bekle(1.0, 1.8)
        if not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)

    def _ag_kesildiyse(self):
        """'Ağ bağlantısı kesildi' penceresi çıktıysa ONAYLA'ya basıp bekler. Dönüş: çıktı mı."""
        if self._bul("ag_baglanti_kesildi.png", 0.8):
            onay = self._bul("ag_onayla_butonu.png", 0.8)
            self._bas(onay["x"], onay["y"], 120, 40) if onay else self._bas(960, 712, 120, 40)
            time.sleep(oynat(10))
            return True
        return False

    # ── VIP günlük sandığı ───────────────────────────────────────────────
    def vip_sandigi_al(self):
        """VIP ekranındaki 'Her gün ücretsiz' sandığı ve günlük puan sandığını alır.
        Dönüş: bir şey alındı mı."""
        if not self.goz.sehirde_miyim():
            return False
        self.log("👑 VIP ekranına bakılıyor...", "GİZLİ")
        self._bas(random.uniform(205, 255), random.uniform(88, 108), 30, 20)
        rastgele_bekle(1.5, 2.5)
        if not self._bul(G + "vip_baslik.png", 0.8):
            self.log("VIP ekranı açılamadı.", "UYARI")
            self._sehre_don()
            return False
        alindi = False
        self._bak(1.5, 5)
        al = self._bul(G + "vip_ucretsiz_al.png", 0.85)
        if al:
            self._bas(al["x"], al["y"], 110, 40)
            time.sleep(oynat(3.0))
            self._ag_kesildiyse()
            if self._bul(G + "tebrikler.png", 0.75):
                self._bak(1.5, 5)
                self._bas(random.uniform(700, 1220), random.uniform(950, 1010), 60, 20)
                rastgele_bekle(1.0, 1.8)
            self.log("👑 VIP günlük ücretsiz sandığı alındı.", "BİLGİ")
            alindi = True
        puan = self._bul(G + "vip_puan_al.png", 0.85)
        if puan:
            self._bas(puan["x"], puan["y"], 90, 16)
            time.sleep(oynat(2.0))
            self._ag_kesildiyse()
            if self._bul(G + "gunluk_puan_odulu.png", 0.75):
                self._bak(1.5, 4)
                self._bas(random.uniform(700, 1220), random.uniform(960, 1030), 60, 20)
                rastgele_bekle(1.0, 1.8)
            self.log("👑 VIP günlük puan ödülü alındı.", "BİLGİ")
            alindi = True
        self._sehre_don()
        return alindi

    # ── Han (taverna) ücretsiz sandıkları ────────────────────────────────
    def _hani_ac(self):
        """Şehirde Han'ı bulup sandık ekranını açar. Dönüş: açıldı mı."""
        if not self.goz.sehirde_miyim():
            return False
        hedef = None
        balon = self._bul(G + "taverna_al_balonu.png", 0.8)
        if balon:
            hedef = (balon["x"] - 8, balon["y"] + 75)
        else:
            # Bayrak açık farkla eşleşir (ikinci en iyi ~0.36); kamera biraz kayınca 0.78'e düşebiliyor
            bayrak = self._bul(G + "taverna_bayrak.png", 0.7)
            if bayrak:
                hedef = (bayrak["x"] - 85, bayrak["y"] + 40)
        if not hedef:
            self.log("🍺 Han şehir ekranında görülmedi, sonra bakılacak.", "GİZLİ")
            return False
        self._bas(hedef[0], hedef[1], 50, 30)
        rastgele_bekle(1.0, 1.8)
        if not self._bul(G + "han_baslik.png", 0.8):
            # Yanlış bina seçildi: boş çimene basıp seçimi bırak
            self.log("🍺 Han'a basıldı ama Han penceresi açılmadı.", "GİZLİ")
            self._bas(random.uniform(1550, 1700), random.uniform(600, 680), 40, 40)
            rastgele_bekle(0.6, 1.2)
            return False
        kesfet = self._bul(G + "han_kesfet_dugmesi.png", 0.8)
        if not kesfet:
            self._bas(random.uniform(1550, 1700), random.uniform(600, 680), 40, 40)
            return False
        self._bas(kesfet["x"], kesfet["y"], 50, 50)
        rastgele_bekle(1.5, 2.5)
        return bool(self._bul(G + "han_gumus_baslik.png", 0.8))

    def _sandigi_ac(self, x):
        """x sütunundaki (gümüş ~612, altın ~1353) mavi AÇ düğmesine basar, ödülü ONAYLA ile kapatır.
        Dönüş: açıldı mı."""
        img = self._ekran()
        if not _mavi_mi(img, x, 885):
            return False
        self._bas(x + random.uniform(-60, 60), random.uniform(885, 925), 40, 20)
        time.sleep(oynat(3.0))
        if self._ag_kesildiyse():
            return False
        for _ in range(3):  # komutan tanıtımı (altın sandık) ardından ödül ekranı
            onay = self._bul(G + "han_onayla.png", 0.85)
            if onay:
                self._bak(1.5, 5)
                self._bas(onay["x"], onay["y"], 120, 30)
                rastgele_bekle(1.2, 2.0)
                return True
            kom = self._bul(G + "han_komutan_onayla.png", 0.85)
            if kom:
                self._bak(2, 6)
                self._bas(kom["x"], kom["y"], 100, 30)
                rastgele_bekle(1.5, 2.5)
                continue
            time.sleep(oynat(1.5))
        return True

    def han_sandiklari_al(self):
        """Han'daki ücretsiz gümüş ve altın sandıkları açar. Dönüş: kaç sandık açıldı."""
        if not self._hani_ac():
            return 0
        self.log("🍺 Han'a bakılıyor (ücretsiz sandıklar)...", "GİZLİ")
        self._bak(1, 4)
        acilan = 0
        if self._sandigi_ac(1353):
            self.log("🍺 Ücretsiz altın sandık açıldı.", "BİLGİ")
            acilan += 1
        if self._bul(G + "han_gumus_baslik.png", 0.8) and self._sandigi_ac(612):
            self.log("🍺 Ücretsiz gümüş sandık açıldı.", "BİLGİ")
            acilan += 1
        self._bak(1, 3)
        self._sehre_don()
        return acilan

    # ── Toplama komutanlarını geliştirme ─────────────────────────────────
    def _imza(self, img):
        """Ayrıntı panelindeki komutan adının küçük gri görüntüsü (aynı komutanı ikinci kez işlememek için)."""
        g = cv2.cvtColor(img[160:215, 1290:1700], cv2.COLOR_BGR2GRAY)
        return cv2.resize(g, (64, 10)).astype(int)

    def _seviye_atla(self, en_cok):
        """Ayrıntı ekranında: seviye sınırda değilse HIZLI SEVİYE ile en çok en_cok kez seviye atlatır."""
        sev = _ocr_kesir(self._ekran(), (1405, 365, 1510, 408))
        if not sev or sev[0] >= sev[1]:
            return 0
        ok = self._bul(G + "komutan_yukselt_oku.png", 0.8)
        if not ok:
            return 0
        self._bas(ok["x"], ok["y"], 40, 30)
        rastgele_bekle(1.2, 2.0)
        if not self._bul(G + "komutan_yukseltme_baslik.png", 0.8):
            self._sehre_don()
            return -1
        atlanan = 0
        for _ in range(en_cok):
            hizli = self._bul(G + "hizli_seviye_butonu.png", 0.85)
            if not hizli or not self._bul(G + "hizli_seviye_metni.png", 0.8):
                break
            self._bak(0.8, 3)
            self._bas(hizli["x"], hizli["y"], 120, 30)
            time.sleep(oynat(2.2))
            if self._ag_kesildiyse() or not self._bul(G + "komutan_yukseltme_baslik.png", 0.8):
                break
            atlanan += 1
            sev = (sev[0] + 1, sev[1])
            if sev[0] >= sev[1]:
                break
        x = kapatma_butonu_bul(self.goz)
        if x:
            self._bas(x["x"], x["y"], 30, 30)
            rastgele_bekle(0.8, 1.5)
        return atlanan

    def _beceri_yukselt(self):
        """Ayrıntı ekranından beceri ekranına geçer; komutanın kendi heykeli yetiyorsa bir kez YÜKSELT'e basar."""
        bec = self._bul(G + "beceriler_butonu.png", 0.8)
        if not bec:
            return False
        self._bas(bec["x"], bec["y"], 120, 40)
        rastgele_bekle(1.8, 2.8)
        if not self._bul(G + "beceri_heykel_cubugu.png", 0.6) and not self._bul(G + "beceri_yukselt_butonu.png", 0.8):
            self._sehre_don()
            return False
        self._bak(1.5, 5)
        yukseltildi = False
        img = self._ekran()
        kesir = _ocr_kesir(img, (1110, 955, 1225, 1005))
        yuk = self._bul(G + "beceri_yukselt_butonu.png", 0.85)
        if kesir and kesir[1] > 0 and kesir[0] >= kesir[1] and yuk:
            self._bas(yuk["x"], yuk["y"], 140, 40)
            time.sleep(oynat(3.5))
            self._ag_kesildiyse()
            # Yükseltme animasyonu: boş bir yere basıp geçilir
            if not self._bul(G + "beceri_yukselt_butonu.png", 0.85):
                self._bas(random.uniform(800, 1100), random.uniform(160, 260), 60, 40)
                rastgele_bekle(1.2, 2.0)
            yukseltildi = True
        geri = self._bul("geri_butonu.png", 0.8)
        if geri:
            self._bas(geri["x"], geri["y"], 40, 40)
            rastgele_bekle(1.2, 2.0)
        return yukseltildi

    def toplama_komutanlarini_gelistir(self, en_fazla_sayfa=5, hepsi=False):
        """Komutan listesini gezer; 'Toplama' etiketli komutanlara HIZLI SEVİYE ve (heykel yetiyorsa)
        beceri yükseltmesi yapar. hepsi=True: hesapta toplama komutanı yokken sahip olunan bütün komutanlar
        geliştirilir (sahip olunmayanda seviye/beceri düğmesi olmadığından adımlar kendiliğinden atlanır).
        Dönüş: (seviye atlama sayısı, beceri yükseltme sayısı); self.toplama_komutani_goruldu da ayarlanır."""
        self.toplama_komutani_goruldu = False
        from tasks.gezinme import Gezinme
        gez = Gezinme(self.goz, self.eller, self.log)
        if not gez._menu_dugmesi("menu_komutan.png") or not self._bul(GZ + "komutan_baslik.png", 0.75):
            self.log("Komutan ekranı açılamadı.", "UYARI")
            self._sehre_don()
            return 0, 0
        self.log("⚔️ " + ("Toplama komutanı yok, sahip olunan komutanlar geliştiriliyor..." if hepsi
                         else "Toplama komutanları geliştiriliyor..."), "BİLGİ")
        gorulen, seviye, beceri = [], 0, 0
        onceki_liste = None
        for sayfa in range(en_fazla_sayfa):
            liste = cv2.cvtColor(self._ekran()[200:960, 20:390], cv2.COLOR_BGR2GRAY)
            if onceki_liste is not None and np.abs(liste.astype(int) - onceki_liste.astype(int)).mean() < 4:
                break  # liste kaymadı: sona gelindi
            onceki_liste = liste
            for (x, y) in KOMUTAN_KUTULARI:
                self._bas(x, y, 50, 50)
                rastgele_bekle(1.0, 1.6)
                img = self._ekran()
                imza = self._imza(img)
                if any(np.abs(imza - o).mean() < 6 for o in gorulen):
                    continue
                gorulen.append(imza)
                toplamaci = bool(self._bul(G + "komutan_toplama_etiketi.png", 0.85))
                # Sahip olunan komutanın ayrıntısında BECERİLER düğmesi olur (alınmamışta ÇAĞIR)
                if toplamaci and self._bul(G + "beceriler_butonu.png", 0.8):
                    self.toplama_komutani_goruldu = True
                if not toplamaci and not hepsi:
                    continue
                self._bak(1, 4)
                n = self._seviye_atla(random.randint(1, 4))
                if n < 0:
                    return seviye, beceri
                seviye += n
                if random.random() < 0.9 and self._beceri_yukselt():
                    beceri += 1
                if not self._bul(GZ + "komutan_baslik.png", 0.75):
                    self._sehre_don()
                    return seviye, beceri
            self.eller.insansi_kaydir(200, int(random.uniform(800, 860)), 200, int(random.uniform(240, 300)),
                                      duration_ms=random.randint(700, 1100))
            rastgele_bekle(1.0, 1.6)
        self.log(f"⚔️ {'Komutanlar' if hepsi else 'Toplama komutanları'}: {seviye} seviye atlandı, {beceri} beceri yükseltildi.", "BİLGİ")
        self._sehre_don()
        gez._menuyu_kapat()
        return seviye, beceri
