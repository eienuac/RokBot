import time
import random
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti


class KesifciGorevi:
    def __init__(self, port, stop_event=None, goz=None, eller=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)

    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket=self.port)

    def stop_kontrol(self):
        if self.stop_event and self.stop_event.is_set():
            self.log("Durdurma sinyali (Keşif içinde), çıkılıyor...", "UYARI")
            return True
        return False

    def baslat(self):
        self.log("--- KEŞİFÇİ PROTOKOLÜ ---", "GÖREV")
        if self.stop_kontrol(): return
        
        # [GÜVENLİK] Göreve başlamadan önce ekranı temizle ve şehirde olduğundan emin ol
        # Diğer görevlerde olduğu gibi bu adım takılmaları önler.
        sehre_don_garanti(self.eller, self.goz, self.log)
        rastgele_bekle(1.5, 2.5)
        
        # Kullanıcının talebi üzerine: Bir kez gönderilse bile tekrar kontrol et (Tur döngüsü)
        for tur in range(1, 4): 
            if self.stop_kontrol(): break
            
            # Öncelikle sağdaki küçük ikonlara bak (Tetikleyici)
            bosta_mi = self.goz.ekranda_resim_bul("kesif_tamamlandi.png", threshold=0.65)
            if bosta_mi is None:
                bosta_mi = self.goz.ekranda_resim_bul("kesif_tamamlandi2.png", threshold=0.65)
                
            # Eğer sağda ikon yoksa ama bu 2. veya 3. turumuzsa, yine de içeri girip bak (Hidden Slot Kontrolü)
            if bosta_mi is None and tur == 1:
                self.log("Şu an sağ menüde boşta keşifçi görünmüyor.", "BİLGİ")
                return # İlk turda yoksa gerçekten yoktur

            self.log(f"Keşifçi kontrolü yapılıyor (Tur: {tur})...", "EYLEM")
            
            # Kampa binasına tıkla (Sadece görsel eşleme ile)
            # Kullanıcı talebi: Sabit koordinat kullanılmayacak, sadece templatesten bulunacak.
            kamp_bulunan = self.goz.ekranda_resim_bul("kesif_kampi.png", threshold=0.75)
            
            if kamp_bulunan:
                target_x, target_y = kamp_bulunan["x"], kamp_bulunan["y"]
                self.log(f"Keşif kampı görselle bulundu: ({target_x}, {target_y})", "BAŞARILI")
                self.eller.insansi_tikla(
                    merkez_x=target_x, 
                    merkez_y=target_y,
                    genislik=50, 
                    yukseklik=50
                )
                rastgele_bekle(2.0, 3.0)
            else:
                self.log("Keşif kampı binası görsel olarak bulunamadı! İşlem durduruluyor.", "UYARI")
                break

            if self.stop_kontrol(): return
            durbun = self.goz.ekranda_resim_bul("durbun_butonu.png", threshold=0.55)
            if durbun is not None:
                self.log(f"Dürbün butonu bulundu! (Güven: {durbun['guven']:.2f})", "BAŞARILI")
                # Butonun sağ tarafı kısıtlı olduğu için 35 piksel sola kaydırarak tıklıyoruz
                tiklama_x = durbun["x"] - 35
                self.log(f"Butonun 35px soluna tıklanıyor: X={tiklama_x}", "EYLEM")
                self.eller.insansi_tikla(
                    merkez_x=tiklama_x, 
                    merkez_y=durbun["y"],
                    genislik=durbun.get("w", 0) // 2, # Sol tarafa odaklandığımız için alanı küçültelim
                    yukseklik=durbun.get("h", 0)
                )
                rastgele_bekle(2.0, 3.0)

                # --- MAĞARA KEŞFİ KONTROLÜ ---
                sis_tamam_mi = self.goz.ekranda_resim_bul("kesif_100.png", threshold=0.8)
                if sis_tamam_mi:
                    self.log("Sis keşfi %100, Mağaralar sekmesine geçiliyor...", "BİLGİ")
                    self.eller.insansi_tikla(merkez_x=1125, merkez_y=325, genislik=100, yukseklik=35) # Mağaralar sekmesi
                    rastgele_bekle(1.5, 2.0)
                    
                    git_butonlari = self.goz.ekranda_coklu_bul("kesif_git.png")
                    if git_butonlari:
                        # Sırayla farklı mağaralara gitmek için tur sayısını kullanıyoruz
                        index = (tur - 1) % len(git_butonlari)
                        hedef_buton = git_butonlari[index]
                        
                        self.log(f"Mağaraya gidiliyor (Sıra: {index + 1}/{len(git_butonlari)})...", "EYLEM")
                        self.eller.insansi_tikla(
                             merkez_x=hedef_buton["x"], 
                             merkez_y=hedef_buton["y"],
                             genislik=hedef_buton.get("w", 0),
                             yukseklik=hedef_buton.get("h", 0)
                        )
                        rastgele_bekle(3.5, 4.5) # Harita kayması beklemesi
                        
                        incele_butonu = self.goz.ekranda_resim_bul("kesif_incele.png")
                        if incele_butonu:
                            self.log("Mağara inceleniyor...", "EYLEM")
                            self.eller.insansi_tikla(merkez_x=incele_butonu["x"], merkez_y=incele_butonu["y"])
                            rastgele_bekle(1.5, 2.5)
                            
                            gonder_butonu = self.goz.ekranda_resim_bul("kesif_gonder.png")
                            if gonder_butonu:
                                # --- KRİTİK GÜNCELLEME: BOŞTA KEŞİFÇİ KONTROLÜ ---
                                self.log("Gönder basmadan önce son kez boşta keşifçi kontrolü yapılıyor...", "GİZLİ")
                                bosta_mi_son = self.goz.ekranda_resim_bul("kesif_tamamlandi.png", threshold=0.55)
                                if bosta_mi_son is None:
                                    bosta_mi_son = self.goz.ekranda_resim_bul("kesif_tamamlandi2.png", threshold=0.55)
                                
                                if bosta_mi_son:
                                    self.log("Boşta keşifçi onaylandı, gönderiliyor...", "BİLGİ")
                                    self.eller.insansi_tikla(
                                        merkez_x=gonder_butonu["x"], 
                                        merkez_y=gonder_butonu["y"],
                                        genislik=gonder_butonu.get("w", 0),
                                        yukseklik=gonder_butonu.get("h", 0)
                                    )
                                    self.log(">>> Mağara keşfi için keşifçi gönderildi! <<<", "BAŞARILI")
                                    rastgele_bekle(1.5, 2.0)
                                else:
                                    self.log("HATA: Gönder ekranında boşta keşifçi bulunamadı! Menü kapatılıyor.", "UYARI")
                                    # Sol tarafa boşluğa tıklayarak menüyü kapat (Rastgele geniş alan)
                                    self.eller.insansi_tikla(merkez_x=200, merkez_y=500, genislik=100, yukseklik=250)
                                    rastgele_bekle(1.2, 1.8)
                                    # Şehre dön (Sadece haritadaysak)
                                    if self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.75):
                                        self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=30, yukseklik=30)
                                        rastgele_bekle(2.0, 3.0)
                                    continue # Döngü devam etsin, belki başka boşta vardır
                                # ------------------------------------------------
                                
                                # Ekranı Temizle
                                rastgele_bekle(1.5, 2.5)
                                # [DÜZELTME] Mağara sonrası şehre dön (Sadece haritadaysak)
                                if self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.75):
                                    self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=30, yukseklik=30)
                                    rastgele_bekle(2.0, 3.0)
                                continue # DEVAM ET (Belki başka boşta vardır)
                # --- MAĞARA KONTROLÜ BİTTİ ---

                if self.stop_kontrol(): return
                kesfet_1 = self.goz.ekranda_resim_bul("kesfet_butonu.png")
                if kesfet_1 is not None:
                    # KARAR GECİKMESİ
                    rastgele_bekle(0.7, 1.5, bilgi_ver=False)
                    self.eller.insansi_tikla(merkez_x=kesfet_1["x"], merkez_y=kesfet_1["y"])
                    rastgele_bekle(2.5, 3.5)

                    if self.stop_kontrol(): return
                    kesfet_2 = self.goz.ekranda_resim_bul("kesfet_butonu.png")
                    if kesfet_2 is not None:
                        self.eller.insansi_tikla(merkez_x=kesfet_2["x"], merkez_y=kesfet_2["y"])
                        rastgele_bekle(1.5, 2.0)

                        if self.stop_kontrol(): return
                        gonder = self.goz.ekranda_resim_bul("gonder_butonu.png")
                        if gonder is not None:
                            # SON KONTROL GECİKMESİ
                            rastgele_bekle(0.6, 1.3, bilgi_ver=False)
                            self.eller.insansi_tikla(
                                merkez_x=gonder["x"], 
                                merkez_y=gonder["y"],
                                genislik=gonder.get("w", 0),
                                yukseklik=gonder.get("h", 0)
                            )
                            self.log(">>> Keşifçi yola çıktı <<<", "BAŞARILI")
                            # Ekranı Temizle
                            rastgele_bekle(1.5, 2.5)
                            # [DÜZELTME] Keşif sonrası şehre dön (Sadece haritadaysak)
                            if self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.75):
                                self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=30, yukseklik=30)
                                rastgele_bekle(2.0, 3.0)
                            continue # DEVAM ET (Belki başka boşta vardır)
                else:
                    self.log("Dürbün butonu (Scout menüsü) açılmadı, tur atlanıyor.", "UYARI")
            
            # Eğer hiçbir şey bulamadıysak veya döngü bittiyse ekranı temizleyelim
            self.log(f"Keşif kontrolü tamamlandı (Tur: {tur}). Ekran temizleniyor...", "BİLGİ")
            
            # 1. Görsel Kapatma Butonlarını Ara (Çarpı veya Kapat)
            kapat = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.7)
            if not kapat:
                kapat = self.goz.ekranda_resim_bul("kapat_butonu.png", threshold=0.7)
            
            if kapat:
                self.log("Kapatma butonu bulundu, menü kapatılıyor.", "EYLEM")
                self.eller.insansi_tikla(merkez_x=kapat["x"], merkez_y=kapat["y"])
                rastgele_bekle(1.5, 2.0)
            else:
                # 2. Buton yoksa, sadece haritadaysak (sehir butonu görünüyorsa) şehre dön
                if self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.75):
                    self.log("Haritada olduğumuz tespit edildi, şehre dönülüyor.", "EYLEM")
                    self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=40, yukseklik=40)
                    rastgele_bekle(2.0, 3.0)
                else:
                    # Şehirdeyiz ama menü açık olabilir, boş bir alana tıkla
                    self.log("Ekranı temizlemek için boş alana tıklanıyor.", "GİZLİ")
                    from utils import dokunma
                    nokta = dokunma.duz_nokta(self.goz.ekran_goruntusu_al(force=True))
                    if nokta:  # yalnızca düz zemine (binaya basıp başka pencere açmasın)
                        self.eller.insansi_tikla(nokta[0], nokta[1], genislik=30, yukseklik=30)
                    rastgele_bekle(1.0, 1.5)
            
            break
        
        self.log("Keşifçi protokolü bu döngülük sona erdi.", "GÖREV")