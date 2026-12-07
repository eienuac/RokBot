import time
import random
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti

class GorevGorevi:
    def __init__(self, port, stop_event=None, goz=None, eller=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)

    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket=f"Görev-{self.port}")

    def baslat(self):
        self.log("📜 Görev kontrolü başlatılıyor...", "GÖREV")
        
        # 1. Şehre Dön (Eğer haritadaysak)
        if not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)
            rastgele_bekle(1.5, 2.5)

        # 2. Ana Ekranda Görev İkonunu Bul
        gorev_ikon = self.goz.ekranda_resim_bul("gorev_butonu.png", threshold=0.7)
        if not gorev_ikon:
            self.log("Tamamlanmış görev bulunamadı.", "BİLGİ")
            return False

        self.log("🎁 Tamamlanmış görevler var, menüye giriliyor...", "EYLEM")
        self.eller.insansi_tikla(gorev_ikon["x"], gorev_ikon["y"], genislik=40, yukseklik=40)
        rastgele_bekle(2.0, 3.0)

        # 3. Menü içindeki tüm 'Al' butonlarını bul ve tıkla
        alinan_gorev_sayisi = 0
        for _ in range(10): # En fazla 3 sayfa/deneme
            if self.stop_event and self.stop_event.is_set():
                break
                
            al_butonlari = self.goz.ekranda_coklu_bul("gorev_al_butonu.png", threshold=0.75)
            if not al_butonlari:
                break
                
            for btn in al_butonlari:
                if self.stop_event and self.stop_event.is_set():
                    break
                self.eller.insansi_tikla(btn["x"], btn["y"], genislik=40, yukseklik=20)
                rastgele_bekle(1.5, 3.0) # İnsan hızıyla topla
                alinan_gorev_sayisi += 1
            
            rastgele_bekle(1.0, 1.5) # Liste yenilenmesi için kısa bekleme

        if alinan_gorev_sayisi > 0:
            self.log(f"Toplam {alinan_gorev_sayisi} görev ödülü alındı.", "BAŞARILI")
        else:
            self.log("Görev menüsüne girildi ama alınacak ödül bulunamadı.", "UYARI")

        # 4. Menüden çık
        for _ in range(2):
            # Menü zaten kapandıysa (şehirdeysek) dur: aksi halde şehirde boşa tıklayıp bir bina açabiliyordu
            if self.goz.sehirde_miyim():
                break
            carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.8, force=True)
            if carpi:
                self.eller.insansi_tikla(carpi["x"], carpi["y"])
                rastgele_bekle(1.0, 1.5)
            else:
                self.log("Çarpı butonu bulunamadı, menüden çıkmak için boşa tıklanıyor...", "UYARI")
                self.eller.insansi_tikla(random.randint(150, 700), random.randint(200, 500)) # Güvenli boş alan
                rastgele_bekle(1.0, 1.5)
        
        return True
