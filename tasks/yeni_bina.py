"""
Yeni bina kurma: Belediye Binası yükseldikçe sol alttaki inşa (çekiç) menüsünde yeni binalar açılır
(ikinci tarla, altın madeni, hastane...). Çekiçte yeni bir kırmızı sayı belirince menü açılır; Ekonomik ve Askeri
sekmelerinde kurulabilir (açık mavi, altında "İnşa Edildi a/b" yazan) kartlar sırayla kurulur.

Akış (oyundan doğrulandı, 2026-12-13):
- Karta basınca kamera boş bir yere gider, bina yeşil zeminle gösterilir; üstünde kırmızı X ve yeşil ✓ çıkar.
- ✓ bazen üstteki etkinlik simgelerinin altında kalır: o zaman harita (binanın uzağından) aşağı kaydırılır.
- ✓'ye basınca bina birkaç saniyede kurulur (Seviye 1). Tek inşaatçı başka binayı yükseltirken de kurulabildi.

Güvenlik: yalnızca kart, ✓, X ve kapatma düğmelerine basılır. ✓'den sonra beklenmedik bir pencere açılırsa
(ör. elmasla bitirme önerisi) yalnızca X ile kapatılır ve durulur. Dekoratif sekmeye girilmez.
"""
import random
import time

import cv2
import numpy as np

from utils.humanizer import rastgele_bekle, log_normal_suresi
from utils.navigation import kapatma_butonu_bul, sehre_don_garanti

K = "gezinme/"
# Sekme etiketleri (sol sütun) ve kırmızı sayının etikete göre yeri
SEKMELER = [("Ekonomik", K + "insa_ekonomik_sekme.png"), ("Askeri", K + "insa_askeri_sekme.png")]
HUD_ALT = 250  # bunun üstündeki ✓'ye basılmaz (etkinlik simgeleri üstünü örter)


def _kirmizi_mi(img, x, y, yari=14):
    """(x, y) çevresinde kırmızı rozet (sayı balonu) var mı."""
    h, w = img.shape[:2]
    p = img[max(0, y - yari):min(h, y + yari), max(0, x - yari):min(w, x + yari)].astype(int)
    if p.size == 0:
        return False
    b, g, r = p[..., 0], p[..., 1], p[..., 2]
    return ((r > 190) & (g < 90) & (b < 90)).mean() > 0.25


class YeniBina:
    def __init__(self, goz, eller, log, stop_event=None):
        self.goz, self.eller, self.log = goz, eller, log
        self.stop_event = stop_event

    # ── yardımcılar ──────────────────────────────────────────────
    def _dur(self):
        return bool(self.stop_event and self.stop_event.is_set())

    def _bul(self, ad, esik=0.8):
        return self.goz.ekranda_resim_bul(ad, threshold=esik, force=True)

    def _bas(self, x, y, gen=40, yuk=40):
        self.eller.insansi_tikla(int(x), int(y), genislik=gen, yukseklik=yuk)

    def _ekran(self):
        return self.goz.ekran_goruntusu_al(force=True)

    def _cekic(self):
        return self._bul(K + "insa_cekic.png", 0.85)

    def _rozet_var(self, cekic, img=None):
        img = self._ekran() if img is None else img
        return _kirmizi_mi(img, cekic["x"] + 55, cekic["y"] - 50)

    def rozet_imzasi(self, img=None):
        """Çekiçteki kırmızı sayının küçük gri görüntüsü (16x16, liste); rozet yoksa None.
        Çekiçte kurulacak bina olmasa da sayı kalabilir (ör. Şehirlik'teki kırmızı nokta): o yüzden
        "bina yokken görülen" rozet saklanır, menü yalnızca rozet ondan farklılaşınca açılır."""
        cekic = self.goz.ekranda_resim_bul(K + "insa_cekic.png", threshold=0.85)
        if not cekic:
            return None
        img = self._ekran() if img is None else img
        x, y = cekic["x"] + 55, cekic["y"] - 50
        if not _kirmizi_mi(img, x, y):
            return None
        kirpim = cv2.cvtColor(img[y - 13:y + 13, x - 13:x + 13], cv2.COLOR_BGR2GRAY)
        return cv2.resize(kirpim, (16, 16), interpolation=cv2.INTER_AREA).flatten().astype(int).tolist()

    @staticmethod
    def ayni_rozet(a, b):
        if a is None or b is None or len(a) != len(b):
            return False
        return float(np.abs(np.array(a) - np.array(b)).mean()) < 12

    def _menu_acik(self):
        return self._bul(SEKMELER[0][1], 0.8) or self._bul(SEKMELER[1][1], 0.8)

    def _menuyu_ac(self):
        cekic = self._cekic()
        if not cekic:
            return False
        self._bas(cekic["x"], cekic["y"], 60, 60)
        rastgele_bekle(1.2, 2.0)
        return bool(self._menu_acik())

    def _menuyu_kapat(self):
        """İnşa menüsünü karartılmış üst kısma dokunarak kapatır (kartlara dokunmak inşaatı başlatır)."""
        if self._menu_acik():
            self._bas(random.uniform(400, 1200), random.uniform(200, 380), 60, 60)
            rastgele_bekle(0.8, 1.4)

    def _sekmeye_gec(self, sablon):
        """Sekmeye basar; sekmede kırmızı sayı yoksa False (kurulacak bina yok)."""
        etiket = self._bul(sablon, 0.8)
        if not etiket:
            return False
        img = self._ekran()
        if not _kirmizi_mi(img, etiket["x"] - 58, etiket["y"] - 134):
            return False
        self._bas(etiket["x"], etiket["y"] - 80, 60, 60)
        rastgele_bekle(1.0, 1.6)
        return True

    def _kurulabilir_kartlar(self, img):
        """Ekrandaki kurulabilir kartlar: "İnşa Edildi" etiketinin yerleri (soldan sağa)."""
        import os
        yol = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "vision", "templates", K, "insa_edildi_etiketi.png")
        sablon = cv2.imread(yol)
        if sablon is None:
            return []
        bolge = img[900:1060, 170:1920]
        r = cv2.matchTemplate(bolge, sablon, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(r > 0.85)
        noktalar = []
        for x, y in sorted(zip(xs, ys), key=lambda p: (-r[p[1], p[0]])):
            cx, cy = int(x + sablon.shape[1] / 2 + 170), int(y + sablon.shape[0] / 2 + 900)
            if all(abs(cx - nx) > 150 for nx, _ in noktalar):
                noktalar.append((cx, cy))
        return sorted(noktalar)

    def _kart_bilgisi(self, img, ex, ey):
        """Kartın adı ve "a/b" sayısı (günlük için; okunamazsa boş)."""
        try:
            from utils.toplama_raporu import _ocr
            sayi_k = img[ey + 22:ey + 64, ex - 10:ex + 85]
            maske = (sayi_k.min(axis=2) > 200).astype(np.uint8) * 255
            sayi = _ocr(255 - maske, "--psm 7 -c tessedit_char_whitelist=0123456789/").replace(" ", "")
            ad_k = cv2.cvtColor(img[ey - 205:ey - 160, ex - 330:ex + 90], cv2.COLOR_BGR2GRAY)
            _, ad_bw = cv2.threshold(ad_k, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            ad = _ocr(ad_bw, "--psm 7", lang="tur", olcek=2)
            return ad.strip(" |"), sayi
        except Exception:
            return "", ""

    def _kamerayi_sifirla(self):
        """Harita düğmesiyle çıkıp şehre geri döner (seçimi bırakır, kamerayı sıfırlar)."""
        for _ in range(2):
            d = self._bul("map_butonu_new.png", 0.75) or self._bul("sehir_butonu_new.png", 0.75)
            if d:
                self._bas(d["x"], d["y"], 35, 35)
                rastgele_bekle(2.5, 3.5)
        if not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)

    def _yerlestir(self):
        """Karta basıldıktan sonra ✓'yi bulup basar. Kurulduysa True."""
        for deneme in range(4):
            if self._dur():
                break
            onay = self._bul(K + "insa_onay.png", 0.8)
            iptal = self._bul(K + "insa_iptal.png", 0.8)
            if onay and onay["y"] >= HUD_ALT:
                time.sleep(log_normal_suresi(0.4, 1.5))
                self._bas(onay["x"], onay["y"], 50, 50)
                rastgele_bekle(2.0, 3.0)
                if self._bul(K + "insa_onay.png", 0.8):
                    return False
                # Kurulum yerine bir pencere açıldıysa (inşaatçı/kaynak yetersiz vb.) yalnızca X ile kapat
                kapat = kapatma_butonu_bul(self.goz, threshold=0.7)
                if kapat:
                    self.log("Yeni bina: ✓'den sonra pencere açıldı, kapatılıyor.", "UYARI")
                    self._bas(kapat["x"], kapat["y"], 30, 30)
                    rastgele_bekle(1.0, 1.5)
                    return False
                return True
            if not onay and not iptal and deneme == 0:
                return False  # yerleştirme ekranı açılmadı
            # ✓ üstteki simgelerin altında: haritayı binanın uzağından aşağı kaydır
            ref = onay or iptal
            x0 = 1500 if (ref and ref["x"] < 960) else 420
            self.eller.insansi_kaydir(x0 + random.randint(-40, 40), 380 + random.randint(-30, 30),
                                      x0 + random.randint(-40, 40), 650 + random.randint(-30, 30),
                                      random.randint(450, 700))
            rastgele_bekle(0.8, 1.4)
        iptal = self._bul(K + "insa_iptal.png", 0.8)
        if iptal:
            self._bas(iptal["x"], iptal["y"], 40, 40)
            rastgele_bekle(1.0, 1.5)
        return False

    # ── ana iş ───────────────────────────────────────────────────
    def kur(self, en_cok=6, bos_imza=None):
        """Çekiçte yeni bir kırmızı sayı varsa kurulabilir binaları kurar. Dönüş: kurulan bina sayısı.
        bos_imza: daha önce "kurulacak bina yok" görülen rozet; aynıysa menü açılmaz.
        Bittikten sonra self.bos_imza o anki rozettir (kurulacak bina kalmadıysa), yoksa None."""
        kurulan = 0
        self.bos_imza = bos_imza
        bitti = False
        try:
            if not self.goz.sehirde_miyim():
                return 0
            imza = self.rozet_imzasi()
            if imza is None:
                self.bos_imza = None
                return 0
            if self.ayni_rozet(imza, bos_imza):
                return 0
            time.sleep(log_normal_suresi(0.8, 4.0))  # bildirimi fark etme
            for _ in range(en_cok):
                if self._dur():
                    break
                if not self._menuyu_ac():
                    break
                kart = None
                for _ad, sablon in SEKMELER:
                    if not self._sekmeye_gec(sablon):
                        continue
                    for kaydir in range(4):
                        img = self._ekran()
                        kartlar = self._kurulabilir_kartlar(img)
                        if kartlar:
                            kart = (img, kartlar[0])
                            break
                        self.eller.insansi_kaydir(1500, 650, 600, 650, random.randint(450, 700))
                        rastgele_bekle(0.8, 1.3)
                    if kart:
                        break
                if not kart:
                    self._menuyu_kapat()
                    bitti = True
                    break
                img, (ex, ey) = kart
                ad, sayi = self._kart_bilgisi(img, ex, ey)
                time.sleep(log_normal_suresi(0.6, 2.0))  # kartı okur
                self._bas(ex - 120, ey - 330, 160, 120)  # kartın resmi
                rastgele_bekle(1.5, 2.3)
                if self._yerlestir():
                    kurulan += 1
                    self.log(f"🏗️ Yeni bina kuruldu: {ad or 'bina'} ({sayi or '?'})", "BAŞARILI")
                    self._kamerayi_sifirla()
                else:
                    self.log(f"Yeni bina yerleştirilemedi: {ad or 'bina'}", "UYARI")
                    break
                cekic = self._cekic()
                if not cekic or not self._rozet_var(cekic):
                    bitti = True
                    break
        except Exception as e:
            self.log(f"Yeni bina hatası: {e}", "HATA")
        finally:
            self._menuyu_kapat()
            if not self.goz.sehirde_miyim():
                kapat = kapatma_butonu_bul(self.goz, threshold=0.7)
                if kapat:
                    self._bas(kapat["x"], kapat["y"], 30, 30)
                    rastgele_bekle(1.0, 1.5)
                if not self.goz.sehirde_miyim():
                    sehre_don_garanti(self.eller, self.goz, self.log)
            if bitti and self.goz.sehirde_miyim():
                self.bos_imza = self.rozet_imzasi()
        return kurulan
