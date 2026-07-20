import time
import os
import json
import random
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, log_normal_suresi
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti


class KaynakToplayici:
    def __init__(self, port, hedef_kaynak, max_level=6, min_level=1, stop_event=None, goz=None, eller=None):
        self.port = str(port)
        self.hedef = hedef_kaynak
        self.max_level = max_level
        self.min_level = min_level
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)

    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket=self.port)

    def _seviye_dosyasi(self):
        return f"rss_level_state_{self.port}.json"

    def _kayitli_seviye_oku(self):
        """Disk üzerinden son kullanılan kaynak arama seviyesini okur."""
        dosya = self._seviye_dosyasi()
        if os.path.exists(dosya):
            try:
                with open(dosya, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                return data.get(self.hedef, None)
            except:
                pass
        return None

    def _seviye_kaydet(self, seviye):
        """Son kullanılan kaynak arama seviyesini diske yazar."""
        dosya = self._seviye_dosyasi()
        data = {}
        if os.path.exists(dosya):
            try:
                with open(dosya, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            except:
                pass
        data[self.hedef] = seviye
        try:
            with open(dosya, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except:
            pass

    def sehre_don(self):
        return sehre_don_garanti(self.eller, self.goz, self.log)

    def sehre_don_intikal_sonrasi(self):
        # Boş alan tıklaması (Geniş bir alana yayıyoruz)
        self.eller.insansi_tikla(merkez_x=90, merkez_y=980, genislik=40, yukseklik=40) 
        rastgele_bekle(0.5, 0.8)
        self.eller.insansi_tikla(merkez_x=90, merkez_y=980, genislik=40, yukseklik=40)
        return True

    def baslat(self, haritadan_devam=False):
        self.log(f"--- KITA GÖNDERME PROTOKOLÜ: {self.hedef.upper()} ---", "GÖREV")

        # 1. ADIM: Haritaya geçiş
        if not haritadan_devam:
            if not self.goz.sehirde_miyim():
                self.log("Zaten haritadayız, haritaya geçiş adımı atlanıyor.", "BİLGİ")
            else:
                self.log("Şehirden haritaya geçiliyor...", "EYLEM")
                map_btn = self.goz.ekranda_resim_bul("map_butonu.png", threshold=0.75)
                if map_btn:
                    self.eller.insansi_tikla(map_btn["x"], map_btn["y"], genislik=map_btn["w"], yukseklik=map_btn["h"])
                else:
                    self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=50, yukseklik=50) 
                rastgele_bekle(2.5, 3.5)

        guncel_seviye = self.max_level
        max_deneme = (self.max_level - self.min_level) + 1
        if max_deneme < 1: max_deneme = 1

        self.kaynak_buton_isimleri = {
            "gıda": "search_icon_food.png", "odun": "search_icon_wood.png", 
            "taş": "search_icon_stone.png", "altın": "search_icon_gold.png"
        }
        self.yedek_koordinatlar = {
            "gıda": (660, 950), "odun": (960, 950), "taş": (1230, 950), "altın": (1530, 950)
        }
        hedef_k = self.hedef.lower()
        hedef_x, hedef_y = self.yedek_koordinatlar.get(hedef_k, self.yedek_koordinatlar["odun"])

        for deneme in range(max_deneme):
            if deneme == 0:
                self.eller.insansi_tikla(merkez_x=80, merkez_y=820, genislik=50, yukseklik=50)
                rastgele_bekle(0.7, 1.2)
                
                ikon_adi = self.kaynak_buton_isimleri.get(hedef_k)
                ikon_pos = self.goz.ekranda_resim_bul(ikon_adi, threshold=0.7) if ikon_adi else None
                
                if ikon_pos:
                    self.eller.insansi_tikla(ikon_pos["x"], ikon_pos["y"], genislik=ikon_pos["w"], yukseklik=ikon_pos["h"])
                    hedef_x, hedef_y = ikon_pos["x"], ikon_pos["y"]
                else:
                    self.eller.insansi_tikla(merkez_x=hedef_x, merkez_y=hedef_y, genislik=80, yukseklik=80)
                
                rastgele_bekle(0.7, 1.2)
                # Seviye ayarı: Bellekteki son seviyeye göre +/- bas veya atla
                if not getattr(self, 'seviye_ayarlandi', False):
                    kayitli = self._kayitli_seviye_oku()
                    
                    if kayitli is not None and kayitli == self.max_level:
                        # Bellekteki seviye hedefle aynı, +/- basmaya gerek yok
                        self.log(f"Seviye zaten bellekte {kayitli} (hedef: {self.max_level}), +/- atlanıyor.", "BİLGİ")
                    else:
                        # Seviyeyi güvenli şekilde ayarlamak için önce sıfırlıyoruz (Level 1'e çek)
                        eksi_butonu_x = hedef_x - 180
                        eksi_butonu_y = 640
                        eksi_basma_sayisi = random.randint(5, 10)
                        self.log(f"Seviye sıfırlanıyor ({eksi_basma_sayisi} kez eksi)...", "EYLEM")
                        for _ in range(eksi_basma_sayisi):
                            self.eller.insansi_tikla(merkez_x=eksi_butonu_x, merkez_y=eksi_butonu_y, genislik=20, yukseklik=20, hizli_mod=True)
                            time.sleep(log_normal_suresi(0.35, 0.55))
                        
                        # Şimdi hedef max_level'e getir
                        arti_butonu_x = hedef_x + 180
                        arti_butonu_y = 640
                        arti_sayisi = max(0, self.max_level - 1)
                        self.log(f"Seviye ayarlanıyor: +{arti_sayisi} basılacak (Hedef: {self.max_level})", "EYLEM")
                        for _ in range(arti_sayisi):
                            self.eller.insansi_tikla(merkez_x=arti_butonu_x, merkez_y=arti_butonu_y, genislik=30, yukseklik=30, hizli_mod=True)
                            time.sleep(log_normal_suresi(0.35, 0.55))
                        
                        # Seviyeyi belleğe kaydet
                        self._seviye_kaydet(self.max_level)
                        self.log(f"Seviye {self.max_level} belleğe kaydedildi.", "BİLGİ")
                    
                    self.seviye_ayarlandi = True
                else:
                    self.log(f"Seviye zaten ayarlı (Hedef: {self.max_level}), +/- geçiliyor.", "BİLGİ")

            ara_butonu_x = hedef_x
            ara_butonu_y = 740
            eksi_butonu_x = hedef_x - 180
            eksi_butonu_y = 640

            if deneme > 0:
                self.eller.insansi_tikla(merkez_x=eksi_butonu_x, merkez_y=eksi_butonu_y, genislik=40, yukseklik=40, hizli_mod=True)
                rastgele_bekle(0.4, 0.6)
                guncel_seviye -= 1
                # Seviye düşüşünü belleğe kaydet
                self._seviye_kaydet(guncel_seviye)
                if guncel_seviye < self.min_level:
                    self.log(f"Minimum seviyeye ({self.min_level}) ulaşıldı, arama durduruluyor.", "UYARI")
                    break

            self.log(f"Seviye {guncel_seviye} {self.hedef} aranıyor...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=ara_butonu_x, merkez_y=ara_butonu_y, genislik=100, yukseklik=40)
            rastgele_bekle(2.0, 3.0)

            # Eşik değerini %70 yaparak algılamayı güçlendiriyoruz
            buton_koordinati = self.goz.ekranda_resim_bul("topla_butonu.png", threshold=0.70)
            
            if buton_koordinati:
                # KARAR GECİKMESİ: Butonu bulduktan sonra 0.8 - 2.5 sn arası 'okuma' beklemesi
                rastgele_bekle(0.8, 2.5, bilgi_ver=False)
                
                guven = buton_koordinati.get("guven", 0)
                self.log(f"Topla butonu bulundu (Benzerlik: %{guven*100:.2f})! Tıklanıyor...", "BAŞARILI")
                self.eller.insansi_tikla(
                    merkez_x=buton_koordinati["x"], 
                    merkez_y=buton_koordinati["y"],
                    genislik=buton_koordinati.get("w", 0),
                    yukseklik=buton_koordinati.get("h", 0),
                    standart_sapma=25
                )
                rastgele_bekle(2.0, 3.0) 
                
                # 1. Yeni Kıtalar butonunu bekle (Max 3 sn)
                self.log("Ordu seçim ekranı bekleniyor...", "EYLEM")
                start_yeni = time.time()
                yeni_kitalar = None
                max_guven_yeni = 0
                
                while time.time() - start_yeni < 3.0:
                    yeni_kitalar = self.goz.ekranda_resim_bul("yeni_kitalar_butonu.png", threshold=0.65)
                    if yeni_kitalar:
                        break
                    # En yüksek benzerliği takip et (Debug için)
                    temp_yeni = self.goz.ekranda_resim_bul("yeni_kitalar_butonu.png", threshold=0.10)
                    if temp_yeni and temp_yeni.get("guven", 0) > max_guven_yeni:
                        max_guven_yeni = temp_yeni["guven"]
                    time.sleep(0.6)

                # Eğer "Yeni Kıtalar" yoksa ama ekran zaten ordu seçimindeyse (İntikal et varsa) devam et
                if not yeni_kitalar:
                    varmis_mi = self.goz.ekranda_resim_bul("intikal_et_butonu.png", threshold=0.65)
                    if varmis_mi:
                        self.log("Yeni Kıtalar butonu yok ama Ordu Ekranı zaten açık! Devam ediliyor...", "BAŞARILI")
                        yeni_kitalar = {"x": 0, "y": 0} # Geçici obje

                if yeni_kitalar:
                    if yeni_kitalar["x"] > 0:
                        # KISA DURAKSAMA: Ordu ekranına odaklanma
                        rastgele_bekle(0.5, 1.2, bilgi_ver=False)
                        self.log(f"Yeni Kıtalar bulundu (%{yeni_kitalar.get('guven', 0)*100:.2f})", "BAŞARILI")
                        self.eller.insansi_tikla(
                            merkez_x=yeni_kitalar["x"], 
                            merkez_y=yeni_kitalar["y"],
                            genislik=yeni_kitalar.get("w", 0),
                            yukseklik=yeni_kitalar.get("h", 0),
                            standart_sapma=25
                        )
                    rastgele_bekle(1.5, 2.5)
                    
                    # 2. İntikal Et butonunu bekle (Max 4 sn)
                    start_intikal = time.time()
                    intikal = None
                    max_guven_intikal = 0
                    while time.time() - start_intikal < 2.0:
                        intikal = self.goz.ekranda_resim_bul("intikal_et_butonu.png", threshold=0.65)
                        if intikal: break
                        temp_int = self.goz.ekranda_resim_bul("intikal_et_butonu.png", threshold=0.10)
                        if temp_int and temp_int.get("guven", 0) > max_guven_intikal:
                            max_guven_intikal = temp_int["guven"]
                        time.sleep(0.5)

                    if intikal:
                        self.eller.insansi_tikla(
                            merkez_x=intikal["x"], 
                            merkez_y=intikal["y"],
                            genislik=intikal.get("w", 0),
                            yukseklik=intikal.get("h", 0),
                            standart_sapma=25,
                            basili_tut_ms=180
                        )
                        # Tıklama sonrası kontrol için bekle
                        rastgele_bekle(1.5, 2.0)
                        
                        # İkinci kez intikal et kontrolü
                        intikal_tekrar = self.goz.ekranda_resim_bul("intikal_et_butonu.png", threshold=0.60)
                        if intikal_tekrar:
                            self.log("İntikal butonu hala ekranda, tekrar tıklanıyor...", "UYARI")
                            self.eller.insansi_tikla(
                                merkez_x=intikal_tekrar["x"], 
                                merkez_y=intikal_tekrar["y"],
                                genislik=intikal_tekrar.get("w", 0),
                                yukseklik=intikal_tekrar.get("h", 0),
                                standart_sapma=25,
                                basili_tut_ms=180
                            )
                            rastgele_bekle(1.5, 2.0)
                        
                        # Hala aynı ekranda mıyız? (Birim yoksa menü kapanmaz, çarpı ekranda kalır)
                        hala_ekranda_mi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.65)
                        if not hala_ekranda_mi:
                            # Yedek olarak intikal et butonunu düşük threshold ile ara
                            hala_ekranda_mi = self.goz.ekranda_resim_bul("intikal_et_butonu.png", threshold=0.55)
                            
                        if hala_ekranda_mi:
                            self.log("Asker kalmadığı için intikal yapılamadı. Çarpıya basılıp şehre dönülüyor...", "UYARI")
                            
                            # 1. Çarpı butonu ile kapatmayı dene
                            carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.65)
                            if carpi:
                                self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                            else:
                                self.eller.insansi_tikla(merkez_x=1150, merkez_y=65, genislik=30, yukseklik=30)
                            
                            rastgele_bekle(1.5, 2.0)
                            # 2. Şehre dön
                            sehir = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.65)
                            if sehir:
                                self.eller.insansi_tikla(sehir["x"], sehir["y"])
                            else:
                                self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=40, yukseklik=40)
                            rastgele_bekle(1.5, 2.0)
                            return "DOLU"

                        self.log(">>> KITA TOPLAMAYA ÇIKTI! <<<", "BAŞARILI")
                        return True
                    else:
                        self.log("Kıta gönderilemiyor (Boşta kıta yok veya buton bulunamadı), çarpıya basılıp şehre dönülüyor...", "UYARI")
                        # 1. Çarpı butonu ile kapatmayı dene
                        carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.65)
                        if carpi:
                            self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                        else:
                            self.eller.insansi_tikla(merkez_x=1150, merkez_y=65, genislik=30, yukseklik=30)
                        
                        rastgele_bekle(1.5, 2.0)
                        # 2. Şehre dön
                        sehir = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.65)
                        if sehir:
                            self.eller.insansi_tikla(sehir["x"], sehir["y"])
                        else:
                            self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=40, yukseklik=40)
                        rastgele_bekle(1.5, 2.0)
                        return "DOLU"
                else:
                    self.log("Ordu seçim ekranı tam yüklenemedi veya boşta kıta yok. Çarpıya basılıyor...", "UYARI")
                    # 1. Çarpı butonu ile kapatmayı dene
                    carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.65)
                    if carpi:
                        self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                    else:
                        self.eller.insansi_tikla(merkez_x=1150, merkez_y=65, genislik=30, yukseklik=30)
                    
                    rastgele_bekle(1.5, 2.0)
                    # 2. Şehre dön
                    sehir = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.65)
                    if sehir:
                        self.eller.insansi_tikla(sehir["x"], sehir["y"])
                    else:
                        self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=40, yukseklik=40)
                    rastgele_bekle(1.5, 2.0)
                    return "DOLU"
            else:
                self.log(f"Seviye {guncel_seviye} kaynak henüz algılanamadı.", "UYARI")
        
        self.log("Tüm seviyeler denendi, kaynak bulunamadı. Pop-up kapatılıyor.", "UYARI")
        # Pop-up'ı kapatmak için sol boş alana tıkla
        bos_x = random.randint(150, 400)
        bos_y = random.randint(200, 450)
        self.eller.insansi_tikla(merkez_x=bos_x, merkez_y=bos_y, genislik=30, yukseklik=30)
        rastgele_bekle(1.0, 1.5)
        
        return False