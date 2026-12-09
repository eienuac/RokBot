import time
import random
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti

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

    def baslat(self):
        self.log("🏥 Hastane kontrolü başlatılıyor...", "GÖREV")
        
        # 1. Şehre Dön (Eğer haritadaysak)
        if not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)
            rastgele_bekle(2.0, 3.0)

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
