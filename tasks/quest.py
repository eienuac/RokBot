import os
import time
import random

import cv2
import numpy as np

from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti
from utils import dokunma

# Görevler penceresi (1920x1080)
LISTE_ALANI = (260, 230, 1660, 990)        # görev kartlarının kaydığı alan
AL_SUTUNU = (1380, 1640)                    # AL / GİT düğmelerinin x aralığı
ALT_KENAR = (930, 995)                      # listenin alt kenarı: yarım kalan düğme burada görünür
SEKMELER = [(140, 270), (148, 478)]         # soldaki sekmeler (Dönüş/Ana görevler, Günlük görevler)
AL_ESIGI = 0.75
SANDIKLAR_X = (540, 793, 1067, 1325, 1568)  # Günlük Hedefler: 20/40/60/80/100 puan sandıkları
SANDIK_Y = 285
PARLAMA_ESIGI = 0.15                        # sandığın üstündeki sarı parlama oranı (alınabilir: ~0.25, değil: <0.05)
MAX_KAYDIRMA = 12


class GorevGorevi:
    def __init__(self, port, stop_event=None, goz=None, eller=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)
        self.al_sablonu = cv2.imread(os.path.join(self.goz.template_klasoru, "gorev_al_butonu.png"))
        self.alinan = 0

    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket=f"Görev-{self.port}")

    def _durdu(self):
        return bool(self.stop_event and self.stop_event.is_set())

    def _ekran(self):
        return self.goz.ekran_goruntusu_al(force=True)

    def _menu_acik(self, img=None):
        img = self._ekran() if img is None else img
        return bool(self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.75, force=True)) and not self.goz.sehirde_miyim()

    def _al_butonlari(self, img):
        """Tamamen görünen yeşil AL düğmeleri (yukarıdan aşağı)."""
        if img is None or self.al_sablonu is None:
            return []
        x1, y1, x2, y2 = LISTE_ALANI
        bolge = img[y1:y2, x1:x2]
        sonuc = cv2.matchTemplate(bolge, self.al_sablonu, cv2.TM_CCOEFF_NORMED)
        h, w = self.al_sablonu.shape[:2]
        noktalar = []
        while True:
            _, guven, _, (px, py) = cv2.minMaxLoc(sonuc)
            if guven < AL_ESIGI:
                break
            noktalar.append((x1 + px + w // 2, y1 + py + h // 2))
            sonuc[max(0, py - h):py + h, max(0, px - w):px + w] = -1
        return sorted(noktalar, key=lambda p: p[1])

    @staticmethod
    def _altta_yarim_al(img):
        """Listenin alt kenarında yarısı görünen yeşil (AL) düğme var mı."""
        if img is None:
            return False
        parca = img[ALT_KENAR[0]:ALT_KENAR[1], AL_SUTUNU[0]:AL_SUTUNU[1]]
        hsv = cv2.cvtColor(parca, cv2.COLOR_BGR2HSV)
        yesil = cv2.inRange(hsv, (40, 120, 120), (80, 255, 255))
        return float((yesil > 0).mean()) > 0.08

    def _listeyi_kaydir(self):
        """Listeyi yukarı iter (aşağıdaki kartlar görünür). Dönüş: liste hareket etti mi."""
        once = self._ekran()
        x = random.randint(700, 1200)
        self.eller.insansi_kaydir(x, random.randint(780, 860), x, random.randint(380, 460),
                                  duration_ms=random.randint(450, 750))
        rastgele_bekle(1.0, 1.6)
        sonra = self._ekran()
        x1, y1, x2, y2 = LISTE_ALANI
        return dokunma.degisim_orani(once[y1:y2, x1:x2], sonra[y1:y2, x1:x2]) > 0.03

    def _parlayan_sandiklar(self, img):
        if img is None:
            return []
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        return [x for x in SANDIKLAR_X
                if float((cv2.inRange(hsv[220:262, x - 80:x + 80], (15, 40, 200), (40, 255, 255)) > 0).mean()) > PARLAMA_ESIGI]

    def _sandiklari_al(self):
        """Günlük Hedefler'de dolan puan sandıklarını alır (bir dokunuş dolu olanların hepsini açar)."""
        for _ in range(3):
            parlayan = self._parlayan_sandiklar(self._ekran())
            if not parlayan:
                return
            self.eller.insansi_tikla(parlayan[0], SANDIK_Y, genislik=90, yukseklik=70)
            self.alinan += 1
            rastgele_bekle(2.0, 3.0)
            # "TEBRİKLER" ödül penceresi: Görevler penceresinin dışına (sağdaki karanlık alana) dokununca kapanır
            self.eller.insansi_tikla(random.randint(1710, 1840), random.randint(480, 820))
            rastgele_bekle(1.2, 1.8)
        self.log("Sandıklar parlamaya devam ediyor, bırakılıyor.", "UYARI")

    def _sekmeyi_topla(self):
        """Açık sekmedeki tüm AL'ları alır; altta yarım kalan ya da aşağıda kalan için listeyi kaydırır."""
        for _ in range(MAX_KAYDIRMA):
            if self._durdu():
                return
            img = self._ekran()
            butonlar = self._al_butonlari(img)
            if butonlar:
                x, y = butonlar[0]
                self.eller.insansi_tikla(x, y, genislik=120, yukseklik=40)
                self.alinan += 1
                rastgele_bekle(1.5, 2.8)   # ödül animasyonu + liste yenilenmesi
                continue
            # Görünen AL yok: altta yarım kalmış olabilir ya da listenin aşağısında başka var
            yarim = self._altta_yarim_al(img)
            if not self._listeyi_kaydir():
                if yarim:
                    self.log("Altta yarım kalan AL var ama liste kaymıyor.", "UYARI")
                return  # listenin sonu

    def baslat(self):
        self.log("📜 Görev kontrolü başlatılıyor...", "GÖREV")

        if not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)
            rastgele_bekle(1.5, 2.5)

        gorev_ikon = self.goz.ekranda_resim_bul("gorev_butonu.png", threshold=0.7, force=True)
        if not gorev_ikon:
            self.log("Görev ikonu bulunamadı.", "UYARI")
            return False

        self.eller.insansi_tikla(gorev_ikon["x"], gorev_ikon["y"], genislik=40, yukseklik=40)
        rastgele_bekle(2.0, 3.0)
        if not self._menu_acik():
            self.log("Görev menüsü açılmadı.", "UYARI")
            return False

        sekmeler = list(SEKMELER)
        for i, (sx, sy) in enumerate(sekmeler):
            if self._durdu():
                break
            if i > 0:
                self.eller.insansi_tikla(sx, sy, genislik=90, yukseklik=110)
                rastgele_bekle(1.5, 2.5)
                self._sandiklari_al()
            self._sekmeyi_topla()

        if self.alinan:
            self.log(f"Toplam {self.alinan} görev ödülü alındı.", "BAŞARILI")
        else:
            self.log("Alınacak görev ödülü yok.", "BİLGİ")

        # Menüden çık
        for _ in range(3):
            if self.goz.sehirde_miyim():
                break
            carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.75, force=True)
            if carpi:
                self.eller.insansi_tikla(carpi["x"], carpi["y"], genislik=carpi.get("w", 0), yukseklik=carpi.get("h", 0))
            else:
                sehre_don_garanti(self.eller, self.goz, self.log)
            rastgele_bekle(1.0, 1.5)
        return True
