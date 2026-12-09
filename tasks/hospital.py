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

# İyileşmiş asker balonu (hastanenin üstünde yeşil zeminli, üst üste asker kartları). Asker resmi birlik tipine göre
# değiştiği için maskeli şablon: yalnızca altın çerçeve ve yeşil zemin karşılaştırılır.
IYILESEN_ESIGI = 0.88          # balon olan ekranlar >= 0.91, olmayanlar <= 0.75
Q_MENU_GENISLIK = 480          # Q menüsü açıkken sol taraftaki bu alanda balon aranmaz


class HastaneGorevi:
    def __init__(self, port, stop_event=None, karakter_adi=None, goz=None, eller=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.karakter_adi = karakter_adi
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)

    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket=f"Hastane-{self.port}")

    def fresh_bul(self, template, threshold=0.7):
        """Cooldown cache'i baypas ederek taze screenshot üzerinden arama yapar."""
        if hasattr(self.goz, 'bulunamayan_resimler'):
            self.goz.bulunamayan_resimler.pop(template, None)
        self.goz.ekran_goruntusu_al(force=True)
        return self.goz.ekranda_resim_bul(template, threshold=threshold)

    # ------------------------------------------------------------ İyileşmiş askerleri toplama
    def _iyilesen_balonlari(self, img, q_acik=False):
        klasor = self.goz.template_klasoru
        t = cv2.imread(os.path.join(klasor, "hastane_iyilesen.png"))
        m = cv2.imread(os.path.join(klasor, "hastane_iyilesen_maske.png"), 0)
        if img is None or t is None or m is None:
            return []
        tk = cv2.resize(t, None, fx=0.5, fy=0.5)
        mk = cv2.resize(m, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_NEAREST)
        r = cv2.matchTemplate(cv2.resize(img, (960, 540)), tk, cv2.TM_CCOEFF_NORMED, mask=mk)
        r = np.nan_to_num(r, nan=0, posinf=0, neginf=0)
        bulunan = []
        for _ in range(6):
            _, v, _, (x, y) = cv2.minMaxLoc(r)
            if v < IYILESEN_ESIGI:
                break
            r[max(0, y - 30):y + 30, max(0, x - 30):x + 30] = 0
            cx, cy = x * 2 + t.shape[1] // 2 - 20, y * 2 + t.shape[0] // 2   # öndeki kart
            if q_acik and cx < Q_MENU_GENISLIK:
                continue
            bulunan.append((cx, cy))
        return bulunan

    def _balonlara_bas(self, q_acik=False):
        n = 0
        for _ in range(4):
            balonlar = self._iyilesen_balonlari(self.goz.ekran_goruntusu_al(force=True), q_acik)
            if not balonlar:
                break
            x, y = balonlar[0]
            self.eller.insansi_tikla(x, y, genislik=60, yukseklik=70)
            n += 1
            rastgele_bekle(1.5, 2.2)
        return n

    def _q_iyilestirme_tamamlandi(self):
        """Q menüsünde Birim İyileştirme bölümündeki 'Tamamlandı' satırının konumu (yoksa None).
        Menü kapalıysa açar, liste kaymışsa en üste kaydırır, bölüm kapalıysa açar."""
        from tasks.training import EgitimGorevi
        ust = lambda: self.fresh_bul("birim_iyilestirme_baslik.png", threshold=0.85)
        if not (ust() or self.fresh_bul("insa_kuyruklari_baslik.png", threshold=0.85)):
            q = self.fresh_bul("q_butonu.png", threshold=0.75)
            if not q:
                return None
            self.eller.insansi_tikla(q["x"], q["y"], genislik=q.get("w", 0), yukseklik=q.get("h", 0))
            rastgele_bekle(1.5, 2.0)
        baslik = ust()
        for _ in range(2):
            if baslik:
                break
            self.eller.insansi_kaydir(230, 330, 230, 880, duration_ms=random.randint(400, 650))
            rastgele_bekle(1.0, 1.4)
            baslik = ust()
        if not baslik:
            return None   # bu karakterde iyileştirme bölümü yok (hastanede kimse yok)
        sonraki = self.fresh_bul("insa_kuyruklari_baslik.png", threshold=0.85)
        if sonraki and 0 < sonraki["y"] - baslik["y"] < 80:
            self.log("Q menüsünde 'Birim İyileştirme' bölümü kapalı, açılıyor...", "EYLEM")
            self.eller.insansi_tikla(baslik["x"], baslik["y"], genislik=baslik.get("w", 0), yukseklik=baslik.get("h", 0))
            rastgele_bekle(1.0, 1.5)
            baslik = ust()
            if not baslik:
                return None
        img = self.goz.ekran_goruntusu_al(force=True)
        y1, y2 = baslik["y"] + 88, baslik["y"] + 114
        hsv = cv2.cvtColor(img[y1:y2, 130:440], cv2.COLOR_BGR2HSV)
        yesil = float((cv2.inRange(hsv, (40, 120, 120), (80, 255, 255)) > 0).mean())
        return (280, baslik["y"] + 76) if yesil > 0.5 else None   # Tamamlandı ~0.68, Boşta 0

    def _q_kapat(self):
        k = self.fresh_bul("kapat_butonu.png", threshold=0.7)
        if k and (self.fresh_bul("birim_iyilestirme_baslik.png", 0.85) or self.fresh_bul("insa_kuyruklari_baslik.png", 0.85)):
            self.eller.insansi_tikla(k["x"], k["y"], genislik=k.get("w", 0), yukseklik=k.get("h", 0))
            rastgele_bekle(0.8, 1.2)

    def iyilesenleri_topla(self):
        """İyileşen askerleri toplar: ekrandaki balonlara basar; Q menüsünde 'İyileşen Kıta: Tamamlandı' varsa satıra
        basıp kameranın gittiği hastanedeki balonu toplar (birden çok hastane olabilir). Dönüş: toplanan balon sayısı."""
        toplanan = self._balonlara_bas()
        for _ in range(4):
            satir = self._q_iyilestirme_tamamlandi()
            if not satir:
                break
            self.log("Q menüsü: iyileşen kıta tamamlanmış, hastaneye gidiliyor...", "EYLEM")
            self.eller.insansi_tikla(satir[0], satir[1], genislik=260, yukseklik=60)
            rastgele_bekle(1.8, 2.5)
            n = self._balonlara_bas(q_acik=True)
            if not n:
                self.log("Hastaneye gidildi ama iyileşen asker balonu bulunamadı.", "UYARI")
                break
            toplanan += n
        self._q_kapat()
        if toplanan:
            self.log("✅ İyileşen askerler toplandı.", "BAŞARILI")
        return toplanan

    def baslat(self):
        self.log("🏥 Hastane kontrolü başlatılıyor...", "GÖREV")
        
        # 1. Şehre Dön (Eğer haritadaysak)
        if not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)
            rastgele_bekle(2.0, 3.0)

        # İyileşmiş askerler hastanede bekliyorsa önce onları al
        self.iyilesenleri_topla()
        if not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)
            rastgele_bekle(1.5, 2.5)

        # 2. Hastane İkonlarını Tara (Yaralı simgesi / + sembolü)
        hastane = self.fresh_bul("hospital_injured.png", threshold=0.7)
        if not hastane:
            self.log("Yaralı asker simgesi bulunamadı, hastane temiz.", "BAŞARILI")
            return True

        self.log("🚑 Hastane simgesi bulundu! Toplama ihtimaline karşı ilk tıklama yapılıyor...", "EYLEM")
        self.eller.insansi_tikla(hastane["x"], hastane["y"], genislik=40, yukseklik=40)
        rastgele_bekle(1.5, 2.0)
        
        self.log("Kamera sıfırlanıyor (Olası toplamadan sonra)...", "EYLEM")
        sehre_don_garanti(self.eller, self.goz, self.log)
        rastgele_bekle(2.0, 3.0)

        # Tekrar + sembolünü (Yaralı simgesini) ara
        hastane = self.fresh_bul("hospital_injured.png", threshold=0.7)
        if not hastane:
            self.log("Toplama sonrası yaralı asker kalmadı, hastane temiz.", "BAŞARILI")
            return True

        self.log("🚑 Yaralı askerler için hastaneye giriliyor (+ sembolüne tekrar tıklanıyor)...", "EYLEM")
        self.eller.insansi_tikla(hastane["x"], hastane["y"], genislik=40, yukseklik=40)
        rastgele_bekle(2.5, 3.5)

        # 3. İyileştir Butonuna Bas
        iyilestir = self.fresh_bul("hospital_heal_button.png", threshold=0.7)
        if iyilestir:
            self.log("İyileştirme başlatılıyor...", "EYLEM")
            self.eller.insansi_tikla(iyilestir["x"], iyilestir["y"], genislik=150, yukseklik=50)
            rastgele_bekle(1.5, 2.5)

            # Kaynak yetersizse Hızlı Yenile / çantadaki paketlerle tamamla ve tekrar bas
            from utils.kaynak_paketi import kaynak_eksikse_tamamla

            def iyilestir_tekrar():
                btn = self.fresh_bul("hospital_heal_button.png", threshold=0.7)
                if not btn:
                    return False
                self.log("Kaynak tamamlandı, İyileştir'e tekrar basılıyor...", "EYLEM")
                self.eller.insansi_tikla(btn["x"], btn["y"], genislik=150, yukseklik=50)
                return True

            if not kaynak_eksikse_tamamla(self.goz, self.eller, self.log, iyilestir_tekrar):
                self.log("İyileştirme için kaynak tamamlanamadı, hastane işlemi iptal.", "UYARI")
                for _ in range(3):
                    carpi = self.fresh_bul("carpi_butonu.png", threshold=0.8)
                    if not carpi:
                        break
                    self.eller.insansi_tikla(carpi["x"], carpi["y"], genislik=carpi["w"], yukseklik=carpi["h"])
                    rastgele_bekle(1.0, 1.5)
                return True

            # 4. İttifak Yardımı İste
            # Menüyü kapat → hastane binasına tekrar tıkla → yardım eli ara
            carpi_yd = self.fresh_bul("carpi_butonu.png", threshold=0.7)
            if carpi_yd:
                self.eller.insansi_tikla(carpi_yd["x"], carpi_yd["y"],
                                         genislik=carpi_yd["w"], yukseklik=carpi_yd["h"])
                rastgele_bekle(1.0, 1.5)
            
            # Yardım eli balonu hastane binasının üstünde çıkar: binaya dokunulmaz (bina menüsü açılır, orada el yok),
            # yalnızca hastanenin çevresinde aranır. Ekranın başka yerindeki benzerliğe basılmaz.
            rastgele_bekle(1.0, 1.8)
            yardim_eli = self.fresh_bul("help_hand.png", threshold=0.75)
            if yardim_eli and abs(yardim_eli["x"] - hastane["x"]) < 220 and -260 < yardim_eli["y"] - hastane["y"] < 160:
                self.log("🤝 Yardım eli bulundu, basılıyor...", "EYLEM")
                self.eller.insansi_tikla(yardim_eli["x"], yardim_eli["y"], genislik=yardim_eli["w"], yukseklik=yardim_eli["h"])
                rastgele_bekle(0.5, 1.0)
                self.log("🤝 İttifak yardımı istendi.", "BAŞARILI")
            else:
                self.log("🤝 Hastanenin üstünde yardım eli yok (yardım zaten istenmiş olabilir).", "BİLGİ")
        else:
            self.log("İyileştir butonu bulunamadı!", "UYARI")

        # Menüden çık
        self.log("Hastane işlemi tamamlandı.", "BİLGİ")
        for _ in range(2):
            carpi = self.fresh_bul("carpi_butonu.png", threshold=0.8)
            if carpi:
                self.eller.insansi_tikla(carpi["x"], carpi["y"],
                                         genislik=carpi["w"], yukseklik=carpi["h"])
                rastgele_bekle(1.0, 1.5)
        
        return True
