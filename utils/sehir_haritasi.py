"""
Şehir haritası: karakterin şehrindeki binaların yerlerini çıkarır, kaydeder ve bota binaya gitmeyi sağlar.

Sabit başlangıç ("kanonik görünüm"): Haritaya çıkıp şehre dönünce kamera her seferinde aynı yere ve en uzak
yakınlaştırmaya gelir (oyunda doğrulandı: belediye binası eşleşmesi 1.00, kaydırmadan sonra da). Bina
koordinatları bu görünüme göre "şehir koordinatı"dır: kanonik görünümde ekranda (x, y)'de duran nokta; ekranın
dışında kalan binalarda değerler eksi ya da ekrandan büyük olabilir.

Kaydırma: Yavaş kaydırma kamerayı ±15 px içinde aynı yere götürür; gerçek kayma, önceki görüntüden alınan bir
parçanın yeni görünümde aranmasıyla ölçülür. Oyun kamerayı yatayda ~+370 / -320 px'ten öteye bırakmıyor (öteye
kaydırılınca ilk dokunuşta geri çekiyor).

Tarama: Her görünümde yalnızca GUVENLI bölgeye 100 px aralıkla dokunulur (kenara yakın nesne seçilince oyun kamerayı
kaydırıyor, adı da üstteki simgelerin altında kalıyor). Seçilen binanın üstünde mavi şerit içinde adı ve "Seviye N"
çıkar; şerit renkle bulunur, yazı OCR ile okunur. Toplanacak kaynağı/askeri olan binaya ilk dokunuş yalnızca toplar,
bu yüzden etiket çıkmazsa aynı noktaya bir kez daha dokunulur. Menü, menünün dışında düz zemine dokunarak kapatılır;
dokunuşun açtığı pencere çarpıdan, tam ekran sayfa geri okundan kapatılır.

Kayıt: sehir_haritasi_<port>_<karakter>.json
"""
import os
import json
import time
import random
import re

import cv2
import numpy as np

from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from utils.navigation import kapatma_butonu_bul
from utils import dokunma

SABLON = "sehir"
KANONIK_MERKEZ = (960, 540)

# Görünümler: (ad, içeriğin kanonik görünüme göre kayması dx, dy). dx > 0: şehrin batısı görünür, dy > 0: kuzeyi.
# Oyun kamerayı yatayda kanonik görünümden ~+370 / -320 px'ten öteye bırakmıyor (öteye kaydırılınca ilk
# dokunuşta geri çekiyor); dikeyde sınır ölçülmedi, aşılırsa kayma ölçülüp hesaba katılıyor. Her görünümde
# yalnızca GUVENLI bölgeye dokunulur.
GORUNUMLER = [
    ("merkez", 0, 0),
    ("bati", 360, 0), ("dogu", -320, 0),
    ("kuzey", 0, 400), ("kuzey_bati", 360, 400), ("kuzey_dogu", -320, 400),
    ("guney", 0, -350), ("guney_bati", 360, -350), ("guney_dogu", -320, -350),
    ("uzak_kuzey", 0, 760), ("uzak_kuzey_bati", 360, 760), ("uzak_kuzey_dogu", -320, 760),
]
# Ekranın kenarına yakın bir nesne seçilince oyun kamerayı kaydırıp hafifçe yakınlaştırıyor (adı da üstteki
# simgelerin altında kalıyor). Bu bölgenin içindeki nesnelerde kamera kıpırdamıyor.
GUVENLI = (230, 360, 1560, 780)
YOK_SAYILAN = {"Yol"}
KUCUK_KAYMA = 30    # bu kadarlık kamera kaymasında görünüm yeniden kurulmaz
TEK_KAYDIRMA = 500   # bir parmak hareketinde en fazla bu kadar kaydırılır

# Dokunulmayacak arayüz bölgeleri (x1, y1, x2, y2)
ARAYUZ = [
    (0, 0, 580, 165),        # avatar, güç, VIP, saat
    (0, 165, 200, 420),      # Q, posta, görev
    (0, 700, 210, 1080),     # inşaat ve harita düğmeleri
    (180, 955, 1920, 1080),  # sohbet
    (560, 0, 1920, 265),     # kaynak çubuğu, etkinlik simgeleri ve sayaçları (Rüya Çeşmesi gibi tam ekran açar)
    (1740, 190, 1920, 560),  # komutan paneli
    (1740, 880, 1920, 1080), # sağ alt menü
]
IZGARA = 100
HUCRE = 80   # aynı şehir hücresine iki kez dokunulmaz


def _arayuzde(x, y):
    return any(x1 <= x <= x2 and y1 <= y <= y2 for x1, y1, x2, y2 in ARAYUZ)


def dosya_yolu(port, karakter):
    return f"sehir_haritasi_{port}_{karakter}.json"


class SehirHaritasi:
    def __init__(self, port, goz, eller, stop_event=None, log=None):
        self.port = str(port)
        self.goz = goz
        self.eller = eller
        self.stop_event = stop_event
        self._log = log

    # ------------------------------------------------------------ yardımcılar
    def log(self, mesaj, tur="BİLGİ"):
        if self._log:
            self._log(mesaj, tur)
        else:
            log_yaz(mesaj, tur, etiket=f"Şehir-{self.port}")

    def dur(self):
        return bool(self.stop_event and self.stop_event.is_set())

    def _ekran(self):
        return self.goz.ekran_goruntusu_al(force=True)

    def _sablon(self, ad):
        return cv2.imread(os.path.join(self.goz.template_klasoru, SABLON, ad))

    def _bul(self, ad, esik=0.85):
        if hasattr(self.goz, "bulunamayan_resimler"):
            self.goz.bulunamayan_resimler.pop(ad, None)
        self.goz.ekran_goruntusu_al(force=True)
        return self.goz.ekranda_resim_bul(ad, threshold=esik)

    def kanonik_gorunum(self):
        """Haritaya çıkıp şehre döner: kamera sabit başlangıç konumuna gelir. Dönüş: ekran görüntüsü ya da None."""
        for _ in range(3):
            self._pencereleri_kapat()
            harita = self._bul("map_butonu_new.png", 0.7)
            if not harita:
                harita = self._bul("sehir_butonu_new.png", 0.7) or self._bul("sehir_butonu.png", 0.7)
                if not harita:
                    continue
                # Haritadayız: şehre dön
                self.eller.insansi_tikla(merkez_x=harita["x"], merkez_y=harita["y"], genislik=60, yukseklik=60)
                rastgele_bekle(2.5, 3.2)
                continue
            self.eller.insansi_tikla(merkez_x=harita["x"], merkez_y=harita["y"], genislik=60, yukseklik=60)
            rastgele_bekle(2.5, 3.2)
            sehir = self._bul("sehir_butonu_new.png", 0.7) or self._bul("sehir_butonu.png", 0.7) \
                or self._bul("map_butonu_new.png", 0.7)
            if not sehir:
                continue
            self.eller.insansi_tikla(merkez_x=sehir["x"], merkez_y=sehir["y"], genislik=60, yukseklik=60)
            rastgele_bekle(2.6, 3.4)
            if self.goz.sehirde_miyim():
                return self._ekran()
        return None

    def _kaydir(self, bas, son):
        """Parmakla kaydırma: dokunma cihazına doğrudan yazılır (öteki bütün dokunuşlar gibi).
        Android'in 'input swipe' komutu kullanılmaz: olayı enjekte edilmiş (sahte cihaz) olarak işaretler.
        Sonda durulup bırakıldığı için fırlatma olmaz; gerçek kayma görüntüyle ölçülür."""
        from utils import dokunma
        j = lambda v: v + random.randint(-12, 12)
        dokunma.etkinlik()
        self.eller.input_manager.human_swipe(j(bas[0]), j(bas[1]), j(son[0]), j(son[1]),
                                             duration_ms=random.randint(700, 1150))
        rastgele_bekle(1.3, 1.7)

    def kaydir_ve_olc(self, img, hx, hy):
        """İçeriği yaklaşık (hx, hy) kadar kaydırır (gerekirse birkaç parmak hareketiyle); her hareketin gerçek
        kaymasını bir önceki görüntüyle karşılaştırarak ölçer. Dönüş: (görüntü, (toplam_dx, toplam_dy)) ya da
        ölçülemezse (None, None). İçerik parmakla aynı yöne, parmak yolunun ~1.03 katı kadar kayar."""
        tx, ty = 0, 0
        kaymayan = 0
        for _ in range(8):
            kx, ky = hx - tx, hy - ty
            if abs(kx) < 25 and abs(ky) < 25:
                break
            ax = max(-TEK_KAYDIRMA, min(TEK_KAYDIRMA, kx)) if abs(kx) >= 25 else 0
            ay = max(-TEK_KAYDIRMA, min(TEK_KAYDIRMA, ky)) if abs(ky) >= 25 else 0
            px, py = int(ax / 1.03), int(ay / 1.03)
            # Parmak ekranın ortasında, arayüze değmeyecek şekilde başlar
            bx = 960 - px // 2
            by = 590 - py // 2
            if kaymayan:  # önceki hareket kaydırmadı: parmak başka bir yerden başlasın
                bx += random.randint(-90, 90)
                by += random.randint(-60, 60)
            self._kaydir((bx, by), (bx + px, by + py))
            yeni = self._ekran()
            (dx, dy), guven = self.kayma_olc(img, yeni, (ax, ay))
            if guven < 0.5:
                self.log(f"Kaydırma ölçülemedi (güven {guven:.2f}).", "UYARI")
                return None, None
            if abs(dx) + abs(dy) < 15:
                # Ekran yerinde durdu: hareket oyuna işlemedi (ya da şehrin kenarına gelindi)
                kaymayan += 1
                if kaymayan >= 3:
                    self.log("Şehir kaydırılamıyor (3 deneme): kenara gelinmiş olabilir.", "UYARI")
                    return None, None
                rastgele_bekle(0.4, 1.0)
                continue
            kaymayan = 0
            tx, ty = tx + dx, ty + dy
            img = yeni
        return img, (int(tx), int(ty))

    @staticmethod
    def kayma_olc(kanonik, img, tahmin):
        """Kanonik görüntüdeki içeriğin yeni görünümde ne kadar kaydığını ölçer. Dönüş: ((dx, dy), güven).
        İki görüntüde de aynı yerde duran parçalar (ittifak daveti, bildirim balonu gibi şehirle kaymayan
        arayüz) ölçüme alınmaz: yoksa kıpırdamayan pencere '0 kayma' diye yüksek güvenle eşleşir.
        Ekranın tamamı yerinde duruyorsa içerik gerçekten kaymamıştır: ((0, 0), 1.0)."""
        tx, ty = tahmin
        gri_k = cv2.cvtColor(kanonik, cv2.COLOR_BGR2GRAY)
        gri = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        # Yerinde duran pikseller (iki görüntüde aynı yerde aynı)
        sabit = np.abs(gri_k.astype(np.int16) - gri.astype(np.int16)) < 6
        # Önce kaydırmadan sonra ekranın ortasına gelmesi beklenen parça, sonra ekranın başka yerleri
        cx, cy = int(KANONIK_MERKEZ[0] - tx), int(KANONIK_MERKEZ[1] - ty)
        merkezler = [(cx, cy)] + [(x, y) for y in (380, 560, 760) for x in (520, 960, 1400)]
        en_iyi = ((0, 0), -1.0)
        sabit_sayisi, denenen = 0, 0
        for mx, my in merkezler:
            for w, h in ((360, 260), (260, 200)):
                # Parça, arayüz şeritlerinin dışında kalacak şekilde ekranın içine sabitlenir
                x1 = min(max(220, mx - w // 2), 1700 - w)
                y1 = min(max(220, my - h // 2), 940 - h)
                x2, y2 = x1 + w, y1 + h
                parca = gri_k[y1:y2, x1:x2]
                denenen += 1
                if sabit[y1:y2, x1:x2].mean() > 0.3:
                    sabit_sayisi += 1  # parçanın çoğu yerinden kıpırdamamış: sabit arayüz ya da kayma yok
                    continue
                r = cv2.matchTemplate(gri, parca, cv2.TM_CCOEFF_NORMED)
                _, v, _, (lx, ly) = cv2.minMaxLoc(r)
                if v > en_iyi[1]:
                    en_iyi = ((lx - x1, ly - y1), v)
            if en_iyi[1] >= 0.8:
                break
        if en_iyi[1] < 0 and sabit_sayisi == denenen:
            return (0, 0), 1.0
        return en_iyi

    def _sehirde(self):
        """Şehir ekranında mıyız (harita düğmesi görünüyor, üstte pencere yok)."""
        if hasattr(self.goz, "bulunamayan_resimler"):
            self.goz.bulunamayan_resimler.pop("map_butonu_new.png", None)
        return self.goz.sehirde_miyim()

    def _sehre_kurtar(self):
        """Dokunuş bir pencere ya da tam ekran sayfa açtıysa kapatır. Dönüş: şehre dönüldü mü."""
        for _ in range(4):
            if self._sehirde():
                return True
            self._pencereleri_kapat()
            if self._sehirde():
                return True
            geri = self._bul("geri_butonu.png", 0.8)
            if geri:
                self.log("Tam ekran sayfa açılmış, geri okuyla kapatılıyor.", "UYARI")
                self.eller.insansi_tikla(merkez_x=geri["x"], merkez_y=geri["y"], genislik=40, yukseklik=40)
                rastgele_bekle(1.5, 2.0)
        return self._sehirde()

    def _pencereleri_kapat(self):
        """Açık çarpılı pencere ve 'Oyundan çıkılsın mı?' sorusunu kapatır."""
        for _ in range(4):
            if self._bul("akademi/cikis_soru.png", 0.85):
                iptal = self._bul("akademi/cikis_iptal.png", 0.85)
                if iptal:
                    self.eller.insansi_tikla(merkez_x=iptal["x"], merkez_y=iptal["y"], genislik=200, yukseklik=50)
                    rastgele_bekle(1.0, 1.4)
                    continue
            carpi = kapatma_butonu_bul(self.goz, threshold=0.7)
            if not carpi:
                return
            self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
            rastgele_bekle(1.0, 1.4)

    # ------------------------------------------------------------ bina etiketi
    def etiket_oku(self, img=None):
        """Açık bina menüsünün etiketini okur. Dönüş: {"ad", "seviye", "x", "y"} (x, y: şeridin ortası, ekranda) ya da None."""
        img = self._ekran() if img is None else img
        if img is None:
            return None
        # Mavi isim şeridi renkle bulunur (uç şablonu, şeridin arkasındaki binaya göre 0.74'e kadar düşüyordu)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        m = cv2.inRange(hsv, (98, 150, 110), (116, 255, 255))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 25), np.uint8))
        n, _, st, _ = cv2.connectedComponentsWithStats(m)
        adaylar = [s_ for s_ in st[1:] if s_[2] >= 250 and 40 <= s_[3] <= 120]
        if not adaylar:
            return None
        bx, by, bw, bh, _ = max(adaylar, key=lambda s_: s_[4])
        sx, sy, sag_x = int(bx), int(by) + 5, int(bx + bw)
        ad = (self.goz.bolgesel_yazi_oku(sx + 45, sy + 5, sag_x - 45, sy + 52, lang="tur", img=img) or "").strip()
        orta = (sx + sag_x) // 2
        sev = self._beyaz_rakam_oku(img, orta - 120, sy + 60, orta + 120, sy + 100)
        e = re.search(r"(\d+)\s*$", sev or "")
        ad = re.sub(r"[^\wçğıöşüÇĞİÖŞÜ ]", "", ad).strip()
        # Bina adı en az 3 harf içerir (sayaç ya da sayı okumaları elenir)
        if sum(c.isalpha() for c in ad) < 3:
            return None
        return {"ad": ad, "seviye": int(e.group(1)) if e else None, "x": orta, "y": sy + 30}

    @staticmethod
    def _beyaz_rakam_oku(img, x1, y1, x2, y2):
        """Yarı saydam zemin üstündeki "Seviye 10" yazısından sayıyı okur. Tesseract burada 1'i 'l',
        0'ı 'U' okuyabiliyor: "Seviye"den sonraki kısımda bu harfler rakama çevrilir."""
        import pytesseract
        adaylar = []
        for alt in (180, 195, 210):
            try:
                hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
                m = cv2.inRange(hsv, (0, 0, alt), (180, 70, 255))
                m = cv2.resize(m, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
                m = cv2.copyMakeBorder(cv2.bitwise_not(m), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
                metin = pytesseract.image_to_string(m, lang="tur", config="--psm 7") or ""
            except Exception:
                continue
            e = re.search(r"[Ss]e[vy]i[yv]e\s*(\S+)", metin)
            if not e:
                continue
            # Tesseract bu yazıda 7'yi '/' okuyor
            kuyruk = e.group(1).translate(str.maketrans("lI|!iUOoDQ/", "11111000007"))
            sayi = re.match(r"\d+", kuyruk)
            if sayi:
                adaylar.append(sayi.group(0))
        # Bir eşikte son rakam kaybolabiliyor ("10" -> "1"): en uzun okuma alınır
        return max(adaylar, key=len) if adaylar else ""

    # ------------------------------------------------------------ tarama
    @staticmethod
    def kamera_kaymasi(once, simdi):
        """İki görüntü arasındaki kamera kayması: birkaç parçanın ±260 px içinde aranıp ortancası alınır
        (dokunulan nesnenin menüsü bazı parçaları örtebilir). Dönüş: ((dx, dy), uyan parça sayısı)."""
        a = cv2.cvtColor(once, cv2.COLOR_BGR2GRAY)
        b = cv2.cvtColor(simdi, cv2.COLOR_BGR2GRAY)
        sonuclar = []
        for px, py in ((480, 340), (1400, 340), (480, 760), (1400, 760), (960, 540)):
            p = a[py - 100:py + 100, px - 140:px + 140]
            x1, y1 = max(0, px - 400), max(0, py - 360)
            alan = b[y1:min(b.shape[0], py + 360), x1:min(b.shape[1], px + 400)]
            r = cv2.matchTemplate(alan, p, cv2.TM_CCOEFF_NORMED)
            _, v, _, (lx, ly) = cv2.minMaxLoc(r)
            if v >= 0.6:
                sonuclar.append((x1 + lx - (px - 140), y1 + ly - (py - 100)))
        if not sonuclar:
            return (0, 0), 0
        d = np.array(sonuclar)
        mx, my = int(np.median(d[:, 0])), int(np.median(d[:, 1]))
        uyan = int(((abs(d[:, 0] - mx) < 15) & (abs(d[:, 1] - my) < 15)).sum())
        return (mx, my), uyan

    def _gorunume_git(self, dx, dy):
        """Kanonik görünüme dönüp içeriği (dx, dy) kadar kaydırır. Dönüş: (görüntü, ölçülen (dx, dy)) ya da (None, None).
        Kanonik görüntü her seferinde yeniden alınır (gece/gündüz değişse de karşılaştırma tutar)."""
        kanonik = self.kanonik_gorunum()
        if kanonik is None:
            return None, None
        if dx == 0 and dy == 0:
            return kanonik, (0, 0)
        return self.kaydir_ve_olc(kanonik, dx, dy)

    def _menu_ac_mi(self, img):
        return dokunma.sablon_var_mi(img, os.path.join(self.goz.template_klasoru, SABLON, "menu_bilgi.png"), 0.85)

    def _secimi_kapat(self, img, etiket, bilgi):
        """Bina ya da süs menüsünü, menünün dışında düz zemine dokunarak kapatır."""
        for _ in range(3):
            if bilgi:
                bx, by = bilgi["x"], bilgi["y"]
                ust = min(by - 420, etiket["y"] - 60) if etiket else by - 420
                haric = (bx - 260, ust, bx + 800, by + 140)
            elif etiket:
                haric = (etiket["x"] - 420, etiket["y"] - 60, etiket["x"] + 420, etiket["y"] + 560)
            else:
                return True
            nokta = None
            for _ in range(6):
                n = dokunma.duz_nokta(img, haric=haric, aday=300)
                if n and not _arayuzde(*n):
                    nokta = n
                    break
            if not nokta:
                self.log("Menüyü kapatacak boş zemin bulunamadı.", "UYARI")
                return False
            self.eller.insansi_tikla(merkez_x=nokta[0], merkez_y=nokta[1], genislik=16, yukseklik=16)
            rastgele_bekle(0.8, 1.1)
            img = self._ekran()
            bilgi, etiket = self._menu_ac_mi(img), self.etiket_oku(img)
            if not bilgi and not etiket:
                return True
        return False

    def tara(self, karakter, gorunumler_listesi=None):
        """Şehri tarar, binaları kaydeder. Dönüş: kayıt sözlüğü ya da None."""
        denenen = set()
        kayitlar = []          # {"ad","seviye","etiket":(x,y) şehir, "dokunus":(x,y) şehir}
        gorunumler = {}
        gx1, gy1, gx2, gy2 = GUVENLI
        for ad, hx, hy in (gorunumler_listesi or GORUNUMLER):
            if self.dur():
                break
            img, kayma = self._gorunume_git(hx, hy)
            if img is None:
                continue
            dx, dy = kayma
            gorunumler[ad] = {"hedef": [hx, hy], "kayma": [dx, dy]}
            self.log(f"Görünüm '{ad}': kayma ({dx}, {dy})", "BİLGİ")
            once = img
            acik = None        # açık menünün kapladığı kutu (yanına dokunmadan önce kapatılır)
            noktalar = [(x + random.randint(-12, 12), y + random.randint(-12, 12))
                        for y in range(gy1, gy2 + 1, IZGARA) for x in range(gx1, gx2 + 1, IZGARA)]
            dokunus = 0
            for jx, jy in noktalar:
                if self.dur():
                    break
                hucre = (round((jx - dx) / HUCRE), round((jy - dy) / HUCRE))
                if hucre in denenen:
                    continue
                # Boş çimen: dokunmaya gerek yok
                if dokunma._sapma(once, jx, jy, 22) < 7.0:
                    denenen.add(hucre)
                    continue
                if acik and acik[0] - 60 <= jx <= acik[2] + 60 and acik[1] - 60 <= jy <= acik[3] + 60:
                    self._secimi_kapat(self._ekran(), *acik[4:])
                    acik = None
                wx, wy = jx - dx, jy - dy
                self.eller.insansi_tikla(merkez_x=jx, merkez_y=jy, genislik=6, yukseklik=6)
                dokunus += 1
                rastgele_bekle(1.0, 1.3)
                img = self._ekran()
                if not self._sehirde():
                    self.log(f"({jx}, {jy}) dokunuşu bir pencere açtı, kapatılıyor.", "BİLGİ")
                    acik = None
                    if not self._sehre_kurtar():
                        self.log("Şehre dönülemedi, tarama durduruluyor.", "HATA")
                        return None
                    img = self._ekran()
                etiket = self.etiket_oku(img)
                bilgi = self._menu_ac_mi(img)
                if not etiket and not bilgi and self._sehirde():
                    # Toplanacak kaynağı/askeri olan binaya (taş ocağı, kışla, tarla...) ilk dokunuş yalnızca
                    # toplar, binayı seçmez: aynı noktaya bir kez daha dokunulur
                    self.eller.insansi_tikla(merkez_x=jx, merkez_y=jy, genislik=6, yukseklik=6)
                    rastgele_bekle(1.0, 1.3)
                    img = self._ekran()
                    if not self._sehirde():
                        if not self._sehre_kurtar():
                            self.log("Şehre dönülemedi, tarama durduruluyor.", "HATA")
                            return None
                        img = self._ekran()
                    etiket = self.etiket_oku(img)
                    bilgi = self._menu_ac_mi(img)
                (ex, ey), uyan = self.kamera_kaymasi(once, img)
                kucuk = abs(ex) <= KUCUK_KAYMA and abs(ey) <= KUCUK_KAYMA
                if uyan >= 2 and kucuk:
                    denenen.add(hucre)
                    if etiket and etiket["ad"] not in YOK_SAYILAN:
                        kayitlar.append({"ad": etiket["ad"], "seviye": etiket["seviye"],
                                         "etiket": [etiket["x"] - dx - ex, etiket["y"] - dy - ey], "dokunus": [wx, wy]})
                        self.log(f"  ({wx}, {wy}) -> {etiket['ad']} Sv.{etiket['seviye']}", "BİLGİ")
                    if abs(ex) > 3 or abs(ey) > 3:
                        # Hafif kayma (alt sıradaki binalar ~14 px): görünüm yeniden kurulmaz, kayma hesaba katılır
                        if etiket or bilgi:
                            self._secimi_kapat(img, etiket, bilgi)
                        acik = None
                        once = self._ekran()
                        dx, dy = dx + ex, dy + ey
                        continue
                    if bilgi:
                        bx, by = bilgi["x"], bilgi["y"]
                        ust = min(by - 420, etiket["y"] - 60) if etiket else by - 420
                        acik = (bx - 260, ust, bx + 800, by + 140, etiket, bilgi)
                    elif etiket:
                        acik = (etiket["x"] - 420, etiket["y"] - 60, etiket["x"] + 420, etiket["y"] + 560, etiket, None)
                    else:
                        acik = None
                    continue
                # Kamera kaydı: ya seçilen nesne kenardaydı (oyun onu içeri alıyor) ya da görünüm oyunun kamera
                # sınırının dışındaydı (dokununca sınıra geri çekiyor). Kayma ölçülüp hesaba katılır; hücre
                # işaretlenmez, başka bir yerden yeniden denenir.
                if etiket or bilgi:
                    self._secimi_kapat(img, etiket, bilgi)
                acik = None
                if uyan >= 2:
                    if etiket and etiket["ad"] not in YOK_SAYILAN:
                        kayitlar.append({"ad": etiket["ad"], "seviye": etiket["seviye"],
                                         "etiket": [etiket["x"] - dx - ex, etiket["y"] - dy - ey],
                                         "dokunus": [wx + ex, wy + ey], "kaymali": True})
                        self.log(f"  ({wx}, {wy}) -> {etiket['ad']} Sv.{etiket['seviye']} (kamera kaydı)", "BİLGİ")
                    yeni = self._ekran()
                    (fx, fy), u2 = self.kamera_kaymasi(once, yeni)
                    if u2 >= 2:
                        dx, dy = dx + fx, dy + fy
                        once = yeni
                        surukleme = abs(dx - kayma[0]) + abs(dy - kayma[1])
                        if surukleme <= 450:
                            self.log(f"Kamera kaydı ({fx}, {fy}); hesaba katıldı, devam.", "BİLGİ")
                            continue
                self.log(f"Kamera kaydı ({ex}, {ey}, uyan {uyan}); görünüm yeniden kuruluyor.", "BİLGİ")
                img, kayma = self._gorunume_git(hx, hy)
                if img is None:
                    self.log(f"Görünüm '{ad}' yeniden kurulamadı, sonrakine geçiliyor.", "UYARI")
                    break
                dx, dy = kayma
                once = img
            if acik:
                self._secimi_kapat(self._ekran(), *acik[4:])
            self.log(f"Görünüm '{ad}' bitti ({dokunus} dokunuş): şimdiye kadar {len(kayitlar)} bina dokunuşu.", "BİLGİ")
        binalar = self._birlestir(kayitlar)
        veri = {"karakter": karakter, "tarih": time.strftime("%Y-%m-%d %H:%M"), "gorunumler": gorunumler,
                "binalar": binalar}
        with open(dosya_yolu(self.port, karakter), "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=2)
        self.kanonik_gorunum()
        self.log(f"✅ {karakter}: {len(binalar)} bina kaydedildi ({dosya_yolu(self.port, karakter)}).", "BAŞARILI")
        return veri

    @staticmethod
    def _birlestir(kayitlar):
        """Aynı binaya ait dokunuşları (aynı ad, etiketi 60 px içinde) birleştirir."""
        gruplar = []
        for k in kayitlar:
            for g in gruplar:
                if g["ad"] == k["ad"] and abs(g["etiket"][0] - k["etiket"][0]) < 70 and abs(g["etiket"][1] - k["etiket"][1]) < 70:
                    g["dokunuslar"].append(k["dokunus"])
                    if k["seviye"]:
                        g["seviyeler"].append(k["seviye"])
                    break
            else:
                gruplar.append({"ad": k["ad"], "etiket": list(k["etiket"]), "dokunuslar": [k["dokunus"]],
                                "seviyeler": [k["seviye"]] if k["seviye"] else []})
        binalar = []
        for g in gruplar:
            d = np.array(g["dokunuslar"])
            # Dokunulacak nokta: dokunuşların ortancası (binanın gövdesi)
            mx, my = np.median(d[:, 0]), np.median(d[:, 1])
            seviye = max(set(g["seviyeler"]), key=g["seviyeler"].count) if g["seviyeler"] else None
            binalar.append({"ad": g["ad"], "seviye": seviye, "x": int(mx), "y": int(my),
                            "etiket": [int(v) for v in g["etiket"]], "dokunus_sayisi": len(g["dokunuslar"])})
        binalar.sort(key=lambda b: (b["ad"], b["y"], b["x"]))
        return binalar
