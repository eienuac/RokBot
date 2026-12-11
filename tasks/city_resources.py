"""
Şehirdeki kaynak binalarının (tarla, keresteci, taş ocağı, altın madeni) üstünde biriken kaynak balonlarını toplar.

Oyuncu gibi arada bir yapılır: bir toplamadan sonra bir sonraki 3-8 saat arası rastgele bir zamana kurulur
(günde ~3-8 kez). Balonlar şablonla bulunur (gündüz ve gece 0.93-1.00, balonsuz ekranlarda eşleşme yok);
her dokunuştan sonra ekran yeniden okunur, çünkü bir balona dokunmak aynı türden başka balonları da toplayabilir.
Kamera önce sabit başlangıç görünümüne alınır; ara sıra güneye kaydırılıp oradaki tarlalara da bakılır.
"""
import os
import random
import time

import cv2
import numpy as np

from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from utils.sehir_haritasi import SehirHaritasi, _arayuzde

SABLON_KLASORU = "sehir_kaynak"
TURLER = ("gida", "odun", "tas", "altin")   # altin.png henüz yok: görülünce eklenecek
ESIK = 0.85
ARALIK_SAAT = (3.0, 8.0)        # iki toplama arası: günde ~3-8 kez
ILK_GECIKME_SAAT = (0.2, 3.0)   # karakter ilk kez görüldüğünde


def sonraki_zaman(ilk=False):
    a, b = ILK_GECIKME_SAAT if ilk else ARALIK_SAAT
    return time.time() + random.uniform(a, b) * 3600


class SehirKaynakGorevi:
    def __init__(self, port, stop_event=None, goz=None, eller=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.goz = goz
        self.eller = eller
        self.harita = SehirHaritasi(self.port, goz, eller, stop_event, log=self.log)
        self.sablonlar = {}
        for t in TURLER:
            yol = os.path.join(goz.template_klasoru, SABLON_KLASORU, f"{t}.png")
            if os.path.exists(yol):
                self.sablonlar[t] = cv2.imread(yol)
        self.toplanan = 0

    def log(self, mesaj, tur="GÖREV"):
        log_yaz(mesaj, tur, etiket=f"Kaynak-{self.port}")

    def dur(self):
        return bool(self.stop_event and self.stop_event.is_set())

    def balonlar(self, img):
        """Ekrandaki kaynak balonları: [(tür, x, y, güven)], güvene göre sıralı."""
        bulunan = []
        for tur, s in self.sablonlar.items():
            r = cv2.matchTemplate(img, s, cv2.TM_CCOEFF_NORMED)
            ys, xs = np.where(r >= ESIK)
            for y, x in sorted(zip(ys, xs), key=lambda p: -r[p[0], p[1]]):
                cx, cy = int(x + s.shape[1] // 2), int(y + s.shape[0] // 2)
                if _arayuzde(cx, cy):
                    continue
                if all(abs(cx - b[1]) > 40 or abs(cy - b[2]) > 40 for b in bulunan):
                    bulunan.append((tur, cx, cy, float(r[y, x])))
        return sorted(bulunan, key=lambda b: -b[3])

    def _gorunumdekileri_topla(self):
        for _ in range(12):
            if self.dur():
                return
            img = self.goz.ekran_goruntusu_al(force=True)
            bl = self.balonlar(img)
            if not bl:
                return
            # En güvenilirlerden biri, her seferinde aynı sırayla değil
            tur, x, y, _ = random.choice(bl[:3])
            self.eller.insansi_tikla(merkez_x=x, merkez_y=y, genislik=30, yukseklik=30)
            self.toplanan += 1
            rastgele_bekle(0.9, 1.6)
            if not self.harita._sehirde():
                self.log("Dokunuş bir pencere açtı, kapatılıyor.", "UYARI")
                if not self.harita._sehre_kurtar():
                    return

    def baslat(self):
        self.log("--- ŞEHİR KAYNAKLARI TOPLANIYOR ---", "GÖREV")
        if self.harita.kanonik_gorunum() is None:
            self.log("Şehre dönülemedi, kaynak toplama atlandı.", "UYARI")
            return
        self._gorunumdekileri_topla()
        # Güneydeki tarla/kerestecilere ara sıra bak (hepsi başlangıç görünümüne sığmayabiliyor)
        if not self.dur() and random.random() < 0.6:
            img, kayma = self.harita.kaydir_ve_olc(self.goz.ekran_goruntusu_al(force=True), 0, -random.randint(300, 380))
            if img is not None:
                self._gorunumdekileri_topla()
            self.harita.kanonik_gorunum()
        self.log(f"Şehir kaynakları toplandı ({self.toplanan} balon).", "BAŞARILI")
