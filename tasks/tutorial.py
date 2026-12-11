"""
Yeni karakter oluşturma ve oyunun başlangıç eğitimini (tutorial) geçme.

1) karakter_olustur(): Profil -> Ayarlar -> Karakterler -> Yeni Karakter Yarat -> listedeki ilk (en yeni) krallık
   -> EVET. Medeniyet ekranında Maya varsayılan seçili gelmez: alttaki medeniyet şeridi sola kaydırılıp "Maya"
   yazısı OCR ile bulunur, seçilir, başlıkta "Maya" görülünce ONAYLA. Giriş videosu ATLA ile geçilir.
2) egitimi_gec(): Eğitim boyunca ekranda iki şey olur:
   - Danışman/köylü diyalog kutusu (sağ altta ">" oku): kutuya dokunulur.
   - Gri ok işareti: gösterdiği yere dokunulur. Ok her yöne dönebildiği için şablon 15 derecede bir döndürülerek
     aranır; dokunulan nokta, okun ucunun gösterdiği yönde 60 px ilerisi (olmazsa 130, 200).
   Elmaslı turuncu butona (ANINDA/satın al: turuncu zemin + kırmızı elmas) asla dokunulmaz.
   Ne diyalog ne ok görünürse birkaç kez beklenir; hâlâ yoksa eğitim bitmiş sayılır (görev paneli ve tam arayüz
   açılmıştır). 5555'te asos/Maya karakteriyle ~25 dakikada bitti (2026-12-11).
"""
import os
import time

import cv2
import numpy as np
import pytesseract

from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, oynat

KLASOR = "egitim"
DIYALOG_DOKUN = (1100, 950)
ISARET_ESIK = 0.9
ASAGI_BONUS = 0.04            # aşağı bakan ok en sık olanı; parlak buton üstünde skoru biraz düşüyor
ILERI = (60, 130, 200)

# Karakter oluşturma ekranlarının sabit yerleri (1920x1080)
PROFIL = (70, 60)
AYARLAR = (1628, 900)
KARAKTERLER = (519, 560)
YENI_KARAKTER = (606, 403)
KRALLIKLAR = [(600, 560), (1310, 560), (600, 700), (1310, 700)]   # listede ilk dört (en yeni ilk)
EVET = (1220, 767)
ONAYLA = (1626, 752)
ATLA = (1813, 38)
MEDENIYET_YAZI = [(0, 1028, 1920, 1078), (0, 998, 1920, 1048)]   # şeritteki medeniyet adları (medeniyet ekranı)
MEDENIYET_BASLIK = (820, 60, 1250, 140)  # seçili medeniyetin adı (panelin üstü)
MEDENIYET = "maya"


class EgitimGorevi:
    def __init__(self, port, stop_event=None, goz=None, eller=None, krallik_sira=0):
        self.port = str(port)
        self.krallik_sira = krallik_sira  # her krallıkta en fazla 2 karakter olabiliyor
        self.stop_event = stop_event
        self.goz = goz
        self.eller = eller
        k = os.path.join(goz.template_klasoru, KLASOR)
        self.diyalog = cv2.imread(os.path.join(k, "diyalog_ok.png"))
        isaret = cv2.imread(os.path.join(k, "isaret.png"))
        maske = cv2.imread(os.path.join(k, "isaret_maske.png"), 0)
        self._donuk_hazirla(isaret, maske)

    def log(self, mesaj, tur="GÖREV"):
        log_yaz(mesaj, tur, etiket=f"Eğitim-{self.port}")

    def dur(self):
        return bool(self.stop_event and self.stop_event.is_set())

    def _ekran(self):
        return self.goz.ekran_goruntusu_al(force=True)

    def _dokun(self, x, y, g=20):
        self.eller.insansi_tikla(merkez_x=int(x), merkez_y=int(y), genislik=g, yukseklik=g)

    # ---------------- karakter oluşturma ----------------
    def _yazi_bul(self, img, bolge, aranan):
        """Bölgede aranan yazının merkezini döndürür. Koyu yazı, açık (beyaz/sarı) yazı ve ters gri denenir."""
        x1, y1, x2, y2 = bolge
        kirp = img[y1:y2, x1:x2]
        gri = cv2.resize(cv2.cvtColor(kirp, cv2.COLOR_BGR2GRAY), None, fx=2, fy=2)
        hsv = cv2.resize(cv2.cvtColor(kirp, cv2.COLOR_BGR2HSV), None, fx=2, fy=2)
        acik = cv2.bitwise_not(cv2.inRange(hsv, (0, 0, 200), (180, 90, 255)))      # beyaz yazı -> siyah
        sari = cv2.bitwise_not(cv2.inRange(hsv, (15, 80, 170), (40, 255, 255)))    # sarı yazı -> siyah
        otsu = cv2.threshold(gri, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        for resim in (gri, acik, otsu, cv2.bitwise_not(otsu), cv2.bitwise_not(gri), sari):
            veri = pytesseract.image_to_data(resim, lang="tur", config="--psm 11", output_type=pytesseract.Output.DICT)
            for i, kelime in enumerate(veri["text"]):
                if aranan in kelime.lower().replace("i̇", "i"):
                    return (x1 + (veri["left"][i] + veri["width"][i] // 2) // 2,
                            y1 + (veri["top"][i] + veri["height"][i] // 2) // 2)
        return None

    def _seritte_bul(self, img, ad):
        """Medeniyet şeridinde adı arar (seçili olanın yazısı biraz yukarıda durur)."""
        for bolge in MEDENIYET_YAZI:
            yer = self._yazi_bul(img, bolge, ad)
            if yer:
                return yer
        return None

    def medeniyet_sec(self):
        """Alttaki şeritte Maya'yı bulup seçer (önce sola kaydırarak, bulamazsa geri). Başlıkta Maya görülünce True."""
        for deneme in range(12):
            if self.dur():
                return False
            img = self._ekran()
            if self._yazi_bul(img, MEDENIYET_BASLIK, MEDENIYET):
                return True
            yer = self._seritte_bul(img, MEDENIYET)
            if yer:
                self._dokun(yer[0], yer[1] - 55, 30)   # yazının üstündeki simge
                rastgele_bekle(1.2, 1.8)
                continue
            # İlk 6 denemede sola (şerit sağa ilerler), sonra geri
            if deneme < 6:
                self.eller.insansi_kaydir(1500, 985, 500, 985)
            else:
                self.eller.insansi_kaydir(500, 985, 1500, 985)
            rastgele_bekle(1.0, 1.5)
        return False

    def _yaziya_dokun(self, aranan, dy=0, bolge=None, deneme=4):
        """Ekranda aranan yazıyı OCR ile bulup (dy kadar yukarı/aşağısına) dokunur. Bulursa True."""
        for _ in range(deneme):
            if self.dur():
                return False
            img = self._ekran()
            yer = self._yazi_bul(img, bolge or (0, 0, img.shape[1], img.shape[0]), aranan)
            if yer:
                self._dokun(yer[0], yer[1] + dy, 16)
                rastgele_bekle(2.5, 3.2)
                return True
            time.sleep(oynat(1.5))
        self.log(f"'{aranan}' yazısı bulunamadı.", "HATA")
        return False

    def karakter_olustur(self):
        """Listedeki en yeni krallıkta yeni karakter açar, Maya'yı seçer, giriş videosunu atlar.
        Ayarlar ekranındaki simgelerin yeri karaktere göre değiştiği için adımlar yazıdan bulunur."""
        self.log("--- YENİ KARAKTER OLUŞTURULUYOR ---")
        # Profil sayfası zaten açık değilse sol üstteki portreye dokun
        if not self._yazi_bul(self._ekran(), (1300, 200, 1750, 270), "medeniyet"):
            self._dokun(*PROFIL)
            rastgele_bekle(2.5, 3.2)
        if not (self._yaziya_dokun("ayarlar", dy=-60, bolge=(0, 780, 1920, 1000))
                and self._yaziya_dokun("karakterler", dy=-90, bolge=(150, 150, 1750, 1000))
                and self._yaziya_dokun("yarat", bolge=(250, 300, 1700, 700))):
            return False
        # Krallık listesi: ilk satırlar en yeni krallıklar
        if not self._yazi_bul(self._ekran(), (250, 480, 1700, 900), "krall"):
            self.log("Krallık listesi açılmadı.", "HATA")
            return False
        self._dokun(*KRALLIKLAR[self.krallik_sira], 40)
        rastgele_bekle(2.5, 3.2)
        # Onay penceresi: başlık okunur, EVET sabit yerinde (mavi üstüne mavi yazı OCR'da okunmuyor)
        if not self._yazi_bul(self._ekran(), (650, 160, 1270, 250), "yarat"):
            self.log("Karakter yarat onay penceresi açılmadı.", "HATA")
            return False
        self._dokun(*EVET, 40)
        rastgele_bekle(3.0, 4.0)
        # Yükleme + hoş geldin yazısı: medeniyet şeridi gelene kadar bekle
        for _ in range(30):
            if self.dur():
                return False
            img = self._ekran()
            if self._seritte_bul(img, "roma") or self._seritte_bul(img, MEDENIYET):
                break
            time.sleep(oynat(3))
        if not self.medeniyet_sec():
            self.log("Maya bulunamadı, karakter oluşturma durdu (elle seçilmeli).", "HATA")
            return False
        self._dokun(*ONAYLA, 40)
        self.log("Maya seçildi ve onaylandı.", "BAŞARILI")
        # Giriş videosu: ATLA görünene kadar birkaç kez dene
        for _ in range(8):
            time.sleep(oynat(4))
            if self._yazi_bul(self._ekran(), (1700, 0, 1920, 80), "atla"):
                self._dokun(*ATLA, 10)
                break
        return True

    # ---------------- eğitimi geçme ----------------
    def _donuk_hazirla(self, isaret, maske):
        h, w = isaret.shape[:2]
        D = int(np.hypot(w, h)) + 4
        u, a = (D - h) // 2, (D - w) // 2
        pt = cv2.copyMakeBorder(isaret, u, D - h - u, a, D - w - a, cv2.BORDER_CONSTANT, value=0)
        pm = cv2.copyMakeBorder(maske, u, D - h - u, a, D - w - a, cv2.BORDER_CONSTANT, value=0)
        uc = np.array([D / 2, u + h, 1.0])
        self._D = D
        self.donuk = []
        for aci in range(0, 360, 15):
            M = cv2.getRotationMatrix2D((D / 2, D / 2), aci, 1.0)
            t = cv2.warpAffine(pt, M, (D, D))
            m = cv2.warpAffine(pm, M, (D, D), flags=cv2.INTER_NEAREST)
            ux, uy = M @ uc
            self.donuk.append((aci, cv2.resize(t, None, fx=.5, fy=.5),
                               cv2.resize(m, None, fx=.5, fy=.5, interpolation=cv2.INTER_NEAREST), ux, uy))

    def _diyalog_var(self, img):
        r = cv2.matchTemplate(img, self.diyalog, cv2.TM_CCOEFF_NORMED)
        return cv2.minMaxLoc(r)[1] >= 0.8

    def isaret_bul(self, img):
        """Ok işareti: (uç_x, uç_y, yön_x, yön_y) ya da None."""
        k = cv2.resize(img, None, fx=.5, fy=.5)
        en = None
        for aci, t, m, ux, uy in self.donuk:
            r = cv2.matchTemplate(k, t, cv2.TM_CCOEFF_NORMED, mask=m)
            r[~np.isfinite(r)] = 0
            _, v, _, p = cv2.minMaxLoc(r)
            if aci == 0:
                v += ASAGI_BONUS
            if en is None or v > en[0]:
                en = (v, p, ux, uy)
        v, p, ux, uy = en
        if v < ISARET_ESIK:
            return None
        tx, ty = p[0] * 2 + ux, p[1] * 2 + uy
        cx, cy = p[0] * 2 + self._D / 2, p[1] * 2 + self._D / 2
        d = np.hypot(tx - cx, ty - cy)
        return int(tx), int(ty), (tx - cx) / d, (ty - cy) / d

    @staticmethod
    def elmasli_buton(img, x, y):
        """Turuncu zemin + kırmızı elmas simgesi: ANINDA / satın al butonu."""
        c = img[max(0, y - 45):y + 45, max(0, x - 150):x + 150]
        if c.size == 0:
            return False
        h = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
        turuncu = (cv2.inRange(h, (8, 150, 180), (28, 255, 255)) > 0).mean()
        kirmizi = int((cv2.inRange(h, (0, 170, 120), (5, 255, 255)) > 0).sum()
                      + (cv2.inRange(h, (172, 170, 120), (180, 255, 255)) > 0).sum())
        return turuncu > 0.25 and kirmizi > 120

    def egitimi_gec(self, en_fazla_adim=600):
        """Eğitim bitene kadar diyalogları geçer ve okları izler. Bittiyse True."""
        self.log("--- EĞİTİM GEÇİLİYOR ---")
        bos = 0
        for _ in range(en_fazla_adim):
            if self.dur():
                return False
            img = self._ekran()
            if self._diyalog_var(img):
                self._dokun(*DIYALOG_DOKUN, 60)
                bos = 0
                time.sleep(oynat(2.2))
                continue
            uc = self.isaret_bul(img)
            if uc:
                bos = 0
                ilerledi = False
                for ileri in ILERI:
                    x, y = int(uc[0] + uc[2] * ileri), int(uc[1] + uc[3] * ileri)
                    if not (0 <= x < 1920 and 0 <= y < 1080):
                        break
                    if self.elmasli_buton(img, x, y):
                        self.log(f"Elmaslı butona dokunulmadı ({x},{y}).", "UYARI")
                        continue
                    self._dokun(x, y, 10)
                    time.sleep(oynat(2.5))
                    img2 = self._ekran()
                    u2 = self.isaret_bul(img2)
                    if not u2 or abs(u2[0] - uc[0]) > 30 or abs(u2[1] - uc[1]) > 30 or self._diyalog_var(img2):
                        ilerledi = True
                        break
                    img = img2
                if not ilerledi:
                    self.log("Ok yerinden oynamadı, eğitim burada takıldı.", "HATA")
                    return False
                continue
            bos += 1
            if bos >= 4:
                self.log("Diyalog da ok da kalmadı: eğitim bitti.", "BAŞARILI")
                return True
            time.sleep(oynat(2))
        return False

    def baslat(self):
        return self.karakter_olustur() and self.egitimi_gec()
