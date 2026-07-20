from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi


class EgitimGorevi:
    def __init__(self, port, stop_event=None, goz=None, eller=None, bina_koordinatlari=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)
        self.bina_koord = bina_koordinatlari or {}

    def log(self, mesaj, tur="GÖREV"):
        log_yaz(mesaj, tur, etiket=f"Eğitim-{self.port}")

    def stop_kontrol(self):
        if self.stop_event and self.stop_event.is_set():
            self.log("Durdurma sinyali (Eğitim içinde), çıkılıyor...", "UYARI")
            return True
        return False

    def fresh_bul(self, template, threshold=0.7):
        """Cooldown cache'i baypas ederek taze screenshot üzerinden arama yapar."""
        if hasattr(self.goz, 'bulunamayan_resimler'):
            self.goz.bulunamayan_resimler.pop(template, None)
        self.goz.ekran_goruntusu_al(force=True)
        return self.goz.ekranda_resim_bul(template, threshold=threshold)

    def baslat(self):
        self.log("--- ASKER EĞİTİM PROTOKOLÜ BAŞLADI ---")
        if self.stop_kontrol(): return

        # 1. Sol menüyü aç (Q butonu)
        q_koord = self.fresh_bul("q_butonu.png", threshold=0.75)
        if q_koord:
            self.log("Q butonu bulundu, tıklanıyor...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=q_koord["x"], merkez_y=q_koord["y"],
                                     genislik=q_koord.get("w", 0), yukseklik=q_koord.get("h", 0))
            rastgele_bekle(1.5, 2.0)
        else:
            self.log("Q butonu bulunamadı!", "UYARI")
            rastgele_bekle(1.0, 1.5)

        # Tamamlanmış asker template listesi
        tamamlanan_askerler = [
            "kilic_tamamlandi.png",
            "yay_tamamlandi.png",
            "suvari_tamamlandi.png",
            "kocbasi_tamamlandi.png",
        ]

        # Asker tipi butonları (eğitim menüsünde hangi birliği seçeceğiz)
        tum_butonlar = [
            "kilic_buton.png",
            "yay_buton.png",
            "suvari_buton.png",
            "kocbasi_buton.png",
        ]

        # 2. Birden fazla tamamlanan asker olabileceği için döngüye alıyoruz
        while True:
            if self.stop_kontrol(): break

            # --- Tamamlanan askeri bul ---
            bulunan_koordinat = None
            bulunan_resim = None

            for resim in tamamlanan_askerler:
                if self.stop_kontrol(): break
                koordinat = self.fresh_bul(resim, threshold=0.75)
                if koordinat:
                    bulunan_resim = resim
                    bulunan_koordinat = koordinat
                    break

            if not bulunan_koordinat:
                # Hiçbir tamamlanmış asker bulunamadı, menüyü kapat ve çık
                self.log("Tamamlanmış asker bulunamadı, menü kapatılıyor.", "BİLGİ")
                kapat_koord = self.fresh_bul("kapat_butonu.png", threshold=0.7)
                if kapat_koord:
                    self.eller.insansi_tikla(merkez_x=kapat_koord["x"], merkez_y=kapat_koord["y"],
                                             genislik=kapat_koord.get("w", 0), yukseklik=kapat_koord.get("h", 0))
                rastgele_bekle(0.5, 1.0)
                break

            # --- Tamamlanan askere tıkla (sol menüdeki ikon) ---
            self.log(f"Eğitimi tamamlanan asker bulundu ({bulunan_resim})! "
                     f"(Güven: {bulunan_koordinat['guven']:.2f}) Tıklanıyor...", "BAŞARILI")
            self.eller.insansi_tikla(merkez_x=bulunan_koordinat["x"], merkez_y=bulunan_koordinat["y"],
                                     genislik=bulunan_koordinat.get("w", 0),
                                     yukseklik=bulunan_koordinat.get("h", 0))
            rastgele_bekle(1.5, 2.0)
            if self.stop_kontrol(): break

            # --- Ekranın ortasına tıkla (binayı seç / topla) - 2 kere ---
            merkez_x = 960
            merkez_y = 533

            self.log(f"Ekranın ortasına tıklanıyor (1/2): ({merkez_x}, {merkez_y})", "EYLEM")
            self.eller.insansi_tikla(merkez_x=merkez_x, merkez_y=merkez_y, genislik=150, yukseklik=150)
            rastgele_bekle(1.5, 2.0)
            if self.stop_kontrol(): break

            self.log(f"Ekranın ortasına tıklanıyor (2/2): ({merkez_x}, {merkez_y})", "EYLEM")
            self.eller.insansi_tikla(merkez_x=merkez_x, merkez_y=merkez_y, genislik=150, yukseklik=150)
            rastgele_bekle(1.5, 2.0)
            if self.stop_kontrol(): break

            # --- Asker tipi butonunu bul ve tıkla ---
            buton_koordinat = None
            buton_resim = None
            for btn_resim in tum_butonlar:
                if self.stop_kontrol(): break
                koordinat = self.fresh_bul(btn_resim, threshold=0.7)
                if koordinat:
                    buton_koordinat = koordinat
                    buton_resim = btn_resim
                    break

            if buton_koordinat:
                self.log(f"Asker tipi butonu bulundu ({buton_resim}), tıklanıyor...", "EYLEM")
                self.eller.insansi_tikla(merkez_x=buton_koordinat["x"], merkez_y=buton_koordinat["y"],
                                         genislik=buton_koordinat.get("w", 0),
                                         yukseklik=buton_koordinat.get("h", 0))
                rastgele_bekle(1.5, 2.0)
                if self.stop_kontrol(): break

                # --- Eğit butonunu bul ve tıkla ---
                egit_koordinat = self.fresh_bul("egit_buton.png", threshold=0.7)
                if egit_koordinat:
                    self.log("Eğit butonu bulundu, tıklanıyor...", "BAŞARILI")
                    self.eller.insansi_tikla(merkez_x=egit_koordinat["x"], merkez_y=egit_koordinat["y"],
                                             genislik=egit_koordinat.get("w", 0),
                                             yukseklik=egit_koordinat.get("h", 0))
                    rastgele_bekle(1.0, 1.5)
                    self.log("Eğitim başarıyla başlatıldı!", "BAŞARILI")
                else:
                    self.log("Eğit butonu bulunamadı! Eğitim zaten devam ediyor olabilir.", "UYARI")
            else:
                self.log("Asker tipi butonu bulunamadı, menü açılmamış olabilir.", "UYARI")

            if self.stop_kontrol(): break

            # --- Menüyü kapat ve Q menüsünü tekrar aç (bir sonraki asker için) ---
            kapat_koord = self.fresh_bul("kapat_butonu.png", threshold=0.7)
            if kapat_koord:
                self.log("Menü kapatılıyor...", "EYLEM")
                self.eller.insansi_tikla(merkez_x=kapat_koord["x"], merkez_y=kapat_koord["y"],
                                         genislik=kapat_koord.get("w", 0),
                                         yukseklik=kapat_koord.get("h", 0))
                rastgele_bekle(0.8, 1.2)

            # Q menüsünü tekrar aç (bir sonraki tamamlanan askeri aramak için)
            q_koord = self.fresh_bul("q_butonu.png", threshold=0.75)
            if q_koord:
                self.eller.insansi_tikla(merkez_x=q_koord["x"], merkez_y=q_koord["y"],
                                         genislik=q_koord.get("w", 0), yukseklik=q_koord.get("h", 0))
            rastgele_bekle(1.5, 2.0)

        self.log("--- ASKER EĞİTİM PROTOKOLÜ TAMAMLANDI ---")