import time
import random
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, log_normal_suresi
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti


class BarbarAvcisi:
    def __init__(self, port, stop_event=None, goz=None, eller=None, hedef_level=6, rss_callback=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)
        self.hedef_level = hedef_level
        self.rss_callback = rss_callback
        self.seviye_ayarlandi = False
        self.rss_gonderildi = False

    def fresh_bul(self, template_adi, threshold=0.65):
        """Soğuma listesini ve cache'i temizleyip taze screenshot ile arar."""
        # Soğuma listesinden bu resmi sil (8 sn bekleme bypass)
        if template_adi in self.goz.bulunamayan_resimler:
            del self.goz.bulunamayan_resimler[template_adi]
        # Taze screenshot al (cache bypass)
        self.goz.ekran_goruntusu_al(force=True)
        return self.goz.ekranda_resim_bul(template_adi, threshold=threshold)

    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket=f"Barbar-{self.port}")

    def stop_kontrol(self):
        return self.stop_event and self.stop_event.is_set()

    def bosa_tikla(self):
        # Sol/orta alandaki güvenli geniş boşluğa rastgele tıkla
        random_x = random.randint(150, 700)
        random_y = random.randint(200, 500)
        self.eller.insansi_tikla(random_x, random_y)
        rastgele_bekle(0.2, 0.4)

    def sehre_don(self):
        return sehre_don_garanti(self.eller, self.goz, self.log)

    def ap_dolu_mu(self):
        """AP dolum ikonunu kontrol eder."""
        sonuc = self.goz.ekranda_resim_bul("ap_dolum.png", threshold=0.75)
        return sonuc is not None

    def baslat(self):
        """Ana barbar avlanma döngüsü. AP bitene kadar tekrar eder."""
        self.log("--- BARBAR AVLANMA SİSTEMİ BAŞLATILDI ---", "GÖREV")

        # ADIM 0: AP Kontrolü
        if not self.ap_dolu_mu():
            self.log("AP dolu değil, barbar avı atlanıyor.", "BİLGİ")
            return False

        self.log("✅ AP DOLU! Barbar avına çıkılıyor...", "BAŞARILI")
        


        saldiri_sayisi = 0
        ilk_saldiri = True  # İlk saldırıda yeni kıtalar, sonrakiler caocao

        while not self.stop_kontrol():
            if ilk_saldiri:
                # İlk saldırı: Tam akış (harita → ara → bul → saldır → yeni kıtalar)
                sonuc = self._ilk_saldiri()
            else:
                # Tekrar saldırılar: caocao'yu bekle → caocao'ya tıkla → intikal et
                sonuc = self._tekrar_saldiri()

            if sonuc == "AP_BITTI":
                self.log(f"AP bitti! Toplam {saldiri_sayisi} saldırı yapıldı.", "BAŞARILI")
                self.sehre_don()
                return True
            elif sonuc == "KITA_YOK":
                self.log(f"Boşta kıta kalmadı! Toplam {saldiri_sayisi} saldırı yapıldı.", "UYARI")
                self.sehre_don()
                return True
            elif sonuc == "KITA_OLDU":
                self.log(f"Kıta öldü! Toplam {saldiri_sayisi} saldırı. Hastane gerekli.", "UYARI")
                # Hastane protokolü çalıştır
                from tasks.hospital import HastaneGorevi
                hastane = HastaneGorevi(port=self.port, stop_event=self.stop_event, goz=self.goz, eller=self.eller)
                hastane.baslat()
                try:
                    from utils.cooldown_tracker import CooldownTracker
                    CooldownTracker(self.port).guncelle("hastane")
                except:
                    pass
                # AP doluysa kıtayı tekrar gönder (ilk saldırı akışıyla — seviye zaten ayarlı)
                if self.ap_dolu_mu():
                    self.log("AP hala dolu, kıta tekrar gönderiliyor (ilk saldırı akışı)...", "BAŞARILI")
                    ilk_saldiri = True
                    continue
                else:
                    self.log("AP yetersiz, barbar avı sonlandırılıyor.", "UYARI")
                    self.sehre_don()
                    return True
            elif sonuc == "ZAMAN_ASIMI":
                self.log("5 dakika geçtiği için barbar avı sonlandırılıyor.", "UYARI")
                self.sehre_don()
                return True
            elif sonuc is True:
                saldiri_sayisi += 1
                if ilk_saldiri and self.rss_callback and not self.rss_gonderildi:
                    self.log("İlk saldırı gönderildi, boşta kıta varsa RSS'e gönderiliyor...", "BİLGİ")
                    self.rss_callback()
                    self.rss_gonderildi = True
                ilk_saldiri = False  # Artık sonraki saldırılar caocao üzerinden
                self.log(f"⚔️ Saldırı #{saldiri_sayisi} gönderildi! Sonuç bekleniyor...", "BAŞARILI")
            else:
                self.log(f"Saldırı başarısız, döngüden çıkılıyor. Toplam: {saldiri_sayisi}", "UYARI")
                self.sehre_don()
                return False

        return False

    def _ilk_saldiri(self):
        """İlk barbar saldırısı: Tam akış (harita → arama → barbar → seviye → ara → saldır → yeni kıtalar → intikal)."""

        # ADIM 1: Haritaya geç
        self.log("Haritaya geçiliyor...", "EYLEM")
        map_btn = self.fresh_bul("map_butonu.png", threshold=0.75)
        if map_btn:
            self.eller.insansi_tikla(map_btn["x"], map_btn["y"],
                                     genislik=map_btn["w"], yukseklik=map_btn["h"])
        else:
            self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=50, yukseklik=50)
        rastgele_bekle(1.2, 1.8)

        if self.stop_kontrol(): return False

        # ADIM 2: Arama butonuna tıkla
        self.log("Arama menüsü açılıyor...", "EYLEM")
        arama = self.fresh_bul("arama_butonu.png", threshold=0.7)
        if arama:
            self.eller.insansi_tikla(arama["x"], arama["y"],
                                     genislik=arama["w"], yukseklik=arama["h"])
        else:
            self.eller.insansi_tikla(merkez_x=80, merkez_y=820, genislik=50, yukseklik=50)
        
        # Arama menüsü açma animasyonu için bekle
        rastgele_bekle(1.2, 1.8)

        if self.stop_kontrol(): return False

        # ADIM 3: Barbar ikonuna tıkla
        self.log("Barbar sekmesi seçiliyor...", "EYLEM")
        
        # Eğer 'Ara' butonu zaten ekrandaysa, Barbar sekmesi halihazırda seçilidir (tekrar tıklarsak kapanır!)
        if self.fresh_bul("barbar_ara_butonu.png", threshold=0.75):
            self.log("Barbar sekmesi zaten aktif, tıklama atlanıyor.", "BİLGİ")
        else:
            barbar_ikon = self.fresh_bul("search_icon_barbar.png", threshold=0.7)
            if barbar_ikon:
                self.eller.insansi_tikla(barbar_ikon["x"], barbar_ikon["y"],
                                         genislik=barbar_ikon["w"], yukseklik=barbar_ikon["h"])
            else:
                self.log("Barbar ikonu bulunamadı!", "UYARI")
                self.bosa_tikla()
                return False
        
        # Sekme geçiş animasyonu için bekle
        rastgele_bekle(1.2, 1.8)
        if self.stop_kontrol(): return False

        # ADIM 4: Seviyeyi hedefe ayarla
        if not self.seviye_ayarlandi:
            # Kullanıcının belirttiği kesin koordinatlar (Anti-cheat için jitter'lı tıklanacak)
            eksi_x, eksi_y = 195, 630
            arti_x, arti_y = 615, 635

            import os
            import re
            
            # Önce ekrandaki mevcut seviyeyi OCR ile okumaya çalış (X: 250-550, Y: 600-660 arası)
            self.log("Mevcut barbar seviyesi ekrandan okunuyor...", "EYLEM")
            okunan_text = self.goz.bolgesel_yazi_oku(250, 600, 550, 670, lang='eng')
            okunan_level = None
            
            # OCR sonucundan sadece sayıları al
            sayilar = re.findall(r'\d+', okunan_text)
            if sayilar:
                try:
                    # En mantıklı sayıyı al (genelde tek bir sayı okunur)
                    for s in sayilar:
                        val = int(s)
                        if 1 <= val <= 150: # Barbar levelleri genelde bu aralıktadır
                            okunan_level = val
                            break
                except:
                    pass

            state_file = f"barbar_state_{self.port}.txt"
            son_level = None

            if okunan_level is not None:
                self.log(f"Ekranda okunan mevcut barbar seviyesi: {okunan_level}", "BAŞARILI")
                son_level = okunan_level
            elif os.path.exists(state_file):
                self.log("Ekranda okunamadı, kayıtlı state dosyasından bakılıyor...", "BİLGİ")
                try:
                    with open(state_file, "r") as f:
                        son_level = int(f.read().strip())
                except:
                    pass
            
            if son_level == self.hedef_level:
                self.log(f"Barbar seviyesi zaten {self.hedef_level} olarak ayarlı, değişiklik yapılmıyor.", "BİLGİ")
            elif son_level is not None:
                fark = self.hedef_level - son_level
                if fark > 0:
                    self.log(f"Hedef seviye {self.hedef_level}, eskisinden {fark} yüksek. {fark} kez + basılıyor.", "EYLEM")
                    for _ in range(fark):
                        if self.stop_kontrol(): return False
                        self.eller.insansi_tikla(arti_x, arti_y, genislik=40, yukseklik=40, hizli_mod=True)
                        time.sleep(log_normal_suresi(0.35, 0.55))
                else:
                    abs_fark = abs(fark)
                    self.log(f"Hedef seviye {self.hedef_level}, eskisinden {abs_fark} düşük. {abs_fark} kez - basılıyor.", "EYLEM")
                    for _ in range(abs_fark):
                        if self.stop_kontrol(): return False
                        self.eller.insansi_tikla(eksi_x, eksi_y, genislik=40, yukseklik=40, hizli_mod=True)
                        time.sleep(log_normal_suresi(0.35, 0.55))
                
                # Yeni seviyeyi kaydet
                try:
                    with open(state_file, "w") as f:
                        f.write(str(self.hedef_level))
                except:
                    pass
            else:
                # Ekranda okunamadıysa ve ilk kez çalışıyorsa (veya dosya yoksa) garanti olsun diye sıfırla ve ayarla
                eksi_basma = random.randint(24, 30)
                self.log(f"Barbar seviyesi bilinemiyor, sıfırlanacak ({eksi_basma} kez eksi)...", "EYLEM")
                for i in range(eksi_basma):
                    if self.stop_kontrol(): return False
                    self.eller.insansi_tikla(eksi_x, eksi_y, genislik=40, yukseklik=40, hizli_mod=True)
                    time.sleep(log_normal_suresi(0.30, 0.50))  # Jitter'lı ve insan hızı

                arti_basma = max(0, self.hedef_level - 1)
                self.log(f"Barbar seviyesi ayarlanıyor: +{arti_basma} (Hedef: {self.hedef_level})", "EYLEM")
                for i in range(arti_basma):
                    if self.stop_kontrol(): return False
                    self.eller.insansi_tikla(arti_x, arti_y, genislik=40, yukseklik=40, hizli_mod=True)
                    time.sleep(log_normal_suresi(0.35, 0.55))
                
                # Yeni seviyeyi kaydet
                try:
                    with open(state_file, "w") as f:
                        f.write(str(self.hedef_level))
                except:
                    pass
            
            self.seviye_ayarlandi = True
        else:
            self.log(f"Seviye zaten {self.hedef_level} olarak ayarlı, tekrar ayarlanmıyor.", "BİLGİ")

        if self.stop_kontrol(): return False

        # ADIM 5: Ara butonuna tıkla
        self.log("Barbar aranıyor...", "EYLEM")
        ara = self.fresh_bul("barbar_ara_butonu.png", threshold=0.7)
        if ara:
            self.eller.insansi_tikla(ara["x"], ara["y"], genislik=ara.get("w", 60), yukseklik=ara.get("h", 40))
        else:
            self.log("Ara butonu bulunamadı, varsayılan konuma tıklanıyor.", "UYARI")
            self.eller.insansi_tikla(470, 740, genislik=100, yukseklik=40)
        
        rastgele_bekle(1.5, 2.0)

        if self.stop_kontrol(): return False

        # ADIM 6: Saldır butonuna tıkla
        saldir = self._saldir_butonunu_bul()
        if not saldir:
            return False

        self.eller.insansi_tikla(saldir["x"], saldir["y"],
                                 genislik=saldir["w"], yukseklik=saldir["h"])
        rastgele_bekle(0.8, 1.2)

        if self.stop_kontrol(): return False

        # AP kontrolü (kullan_butonu2 = AP satın alma ekranı)
        ap_sonuc = self._ap_kontrol()
        if ap_sonuc:
            return ap_sonuc

        # ADIM 7-8-9: Ordu seç ve gönder
        return self._ordu_sec_ve_gonder(is_first=True)

    def _tekrar_saldiri(self):
        """Tekrar saldırı: caocao_tamamlandi.png görünene kadar bekle → yeni barbar ara.
        Eğer caocao_tamamlandi görünmezse (kıta öldü) ve AP doluysa → ilk saldırı akışına yönlendir."""

        # caocao_tamamlandi.png görünene kadar bekle (ordu savaşı bitirdi/döndü demek)
        self.log("⏳ Ordu dönüşü bekleniyor (caocao_tamamlandi.png)...", "EYLEM")
        caocao_ready = self._buton_bekle("caocao_tamamlandi.png", timeout=300.0, interval=4.0)

        if not caocao_ready:
            # caocao_tamamlandi görünmedi → kıta öldü veya şehre döndü
            self.log("Ordu 5 dakika içinde boşa çıkmadı. Kıta muhtemelen öldü.", "UYARI")
            # Şehre dön ve hastane çalıştır
            self.sehre_don()
            from tasks.hospital import HastaneGorevi
            hastane = HastaneGorevi(port=self.port, stop_event=self.stop_event, goz=self.goz, eller=self.eller)
            hastane.baslat()
            try:
                from utils.cooldown_tracker import CooldownTracker
                CooldownTracker(self.port).guncelle("hastane")
            except:
                pass
            # AP hala doluysa kıtayı tekrar gönder
            if self.ap_dolu_mu():
                self.log("AP hala dolu, kıta tekrar gönderiliyor...", "BAŞARILI")
                return "KITA_OLDU"
            else:
                self.log("AP yetersiz, barbar avı sonlandırılıyor.", "UYARI")
                return "AP_BITTI"

        if self.stop_kontrol(): return False

        self.log("🎯 Ordu boşa çıktı! Yeni barbar aranıyor...", "BAŞARILI")
        rastgele_bekle(0.3, 0.6)

        # Arama menüsü aç
        arama = self.fresh_bul("arama_butonu.png", threshold=0.7)
        if not arama:
            self.eller.insansi_tikla(merkez_x=80, merkez_y=820, genislik=50, yukseklik=50)
        else:
            self.eller.insansi_tikla(arama["x"], arama["y"], genislik=arama["w"], yukseklik=arama["h"])
        
        # Arama menüsünün açılma animasyonu için bekleme süresini artırdık
        rastgele_bekle(1.2, 1.8)

        if self.stop_kontrol(): return False

        # Barbar sekmesi
        barbar_ikon = self.fresh_bul("search_icon_barbar.png", threshold=0.7)
        if barbar_ikon:
            self.eller.insansi_tikla(barbar_ikon["x"], barbar_ikon["y"], genislik=barbar_ikon["w"], yukseklik=barbar_ikon["h"])
        else:
            # Belki zaten barbar sekmesindedir, küçük bir ihtimalle varsayılan yere tıklayalım
            self.eller.insansi_tikla(150, 740, genislik=50, yukseklik=50)
        
        # Animasyonun tamamlanması ve Ara butonunun belirmesi için bekleme süresini artırdık
        rastgele_bekle(1.2, 1.8)

        # Sonraki turlarda seviye zaten ayarlı, +/- basmaya gerek yok
        self.log(f"Seviye zaten {self.hedef_level} olarak ayarlı, atlanıyor.", "BİLGİ")

        # Ara
        ara = self.fresh_bul("barbar_ara_butonu.png", threshold=0.7)
        if ara:
            self.eller.insansi_tikla(ara["x"], ara["y"], genislik=ara["w"], yukseklik=ara["h"])
        else:
            self.log("Ara butonu bulunamadı, varsayılan konuma tıklanıyor.", "UYARI")
            self.eller.insansi_tikla(470, 740, genislik=100, yukseklik=40)
            
        rastgele_bekle(1.5, 2.0)

        # Saldır
        saldir = self._saldir_butonunu_bul()
        if not saldir:
            return False

        self.eller.insansi_tikla(saldir["x"], saldir["y"], genislik=saldir["w"], yukseklik=saldir["h"])
        rastgele_bekle(0.6, 1.0)

        # AP kontrolü (kullan_butonu2 = AP satın alma ekranı)
        ap_sonuc = self._ap_kontrol()
        if ap_sonuc:
            return ap_sonuc

        # Ordu seç ve gönder
        return self._ordu_sec_ve_gonder(is_first=False)

    def _ordu_sec_ve_gonder(self, is_first=True):
        """Ordu seçme ve gönderme ekranını yönetir.
        1. deneme: caocao → intikal kontrol
        2. deneme: yeni_kitalar fallback → intikal kontrol  
        3. deneme: yeni_kitalar fallback → intikal kontrol
        """
        self.log("Ordu seçiliyor...", "EYLEM")
        
        for deneme in range(4):
            if self.stop_kontrol(): return False
            
            secildi = False
            
            # 1. Önce Gerçek Cao Cao'yu ara (Çoklu bulma ile)
            self.goz.ekran_goruntusu_al(force=True)
            
            # İki template'i de ara
            tum_caocaolar = self.goz.ekranda_coklu_bul("caocao_tamamlandi.png", threshold=0.67)
            if not tum_caocaolar:
                tum_caocaolar = self.goz.ekranda_coklu_bul("caocao_tamamlandi2.png", threshold=0.67)
            if not tum_caocaolar:
                tum_caocaolar = self.goz.ekranda_coklu_bul("caocao.png", threshold=0.67)
            
            # Bulunan tüm eşleşmeleri logla (Debug için çok iyi olur)
            for c in tum_caocaolar:
                self.log(f"Eşleşme bulundu: X:{c['x']} Güven:{c['guven']:.2f}", "BİLGİ")
            
            # Sadece en sağdaki ordu kuyruk panelindekileri (X > 1750) filtrele
            gercek_caocaolar = [c for c in tum_caocaolar if c["x"] > 1750]
            gercek_caocaolar.sort(key=lambda x: x["guven"], reverse=True)
            
            if gercek_caocaolar:
                caocao = gercek_caocaolar[0]
                self.log(f"Gercek caocao bulundu (Guven: {caocao['guven']:.2f}, X:{caocao['x']}, Y:{caocao['y']}), tiklanıyor...", "BAŞARILI")
                
                # Caocao'nun gerçek koordinatlarına tıkla (2 kere basıyor seçim için)
                hedef_x = caocao["x"]
                hedef_y = caocao["y"]
                
                self.eller.insansi_tikla(hedef_x, hedef_y, genislik=caocao.get("w", 30), yukseklik=caocao.get("h", 30))
                time.sleep(0.2) # Küçük bir ara
                self.eller.insansi_tikla(hedef_x, hedef_y, genislik=caocao.get("w", 30), yukseklik=caocao.get("h", 30))
                secildi = True
            else:
                self.log("Sağ panelde caocao bulunamadı.", "BİLGİ")
            
            # 2. Eğer caocao bulunamadıysa yeni_kitalar fallback
            if not secildi:
                yeni = self.fresh_bul("yeni_kitalar_butonu.png", threshold=0.60)
                if yeni:
                    self.log(f"Yeni kitalar goruldu (Koord: {yeni['x']},{yeni['y']}), tiklanıyor (Deneme {deneme+1})...", "BİLGİ")
                    self.eller.insansi_tikla(yeni["x"], yeni["y"], genislik=yeni["w"], yukseklik=yeni["h"])
                    secildi = True
                else:
                    # Belki de İntikal menüsü doğrudan açılmıştır (Kıta yokken Saldır'a basınca direkt açılır)
                    intikal_var_mi = self.fresh_bul("barbar_intikal_et.png", threshold=0.60)
                    if not intikal_var_mi:
                        intikal_var_mi = self.fresh_bul("intikal_et_butonu.png", threshold=0.60)
                    
                    if intikal_var_mi:
                        self.log(f"İntikal butonu DOĞRUDAN bulundu (Deneme {deneme+1}), yeni kıta menüsü zaten açık.", "BİLGİ")
                        secildi = True
                    else:
                        # Hiçbiri bulunamadı, ekranın ortasına tıkla (menü açmak/kapatmak için)
                        self.log(f"Ne caocao ne yeni_kitalar ne de intikal bulunamadı (Deneme {deneme+1}), boşa tıklanıyor...", "UYARI")
                        self.eller.insansi_tikla(merkez_x=960, merkez_y=500, genislik=30, yukseklik=30)
            
            if secildi:
                rastgele_bekle(1.5, 2.0)
            else:
                rastgele_bekle(0.5, 0.8)
                continue
            
            # 2. İntikal butonunun çıkıp çıkmadığını kontrol et
            intikal = self.fresh_bul("barbar_intikal_et.png", threshold=0.60)
            if not intikal:
                intikal = self.fresh_bul("intikal_et_butonu.png", threshold=0.60)
                
            if intikal:
                self.log(f"Intikal butonu cikti (Koord: {intikal['x']},{intikal['y']}), basilıyor...", "BAŞARILI")
                self.eller.insansi_tikla(intikal["x"], intikal["y"], genislik=intikal["w"], yukseklik=intikal["h"])
                rastgele_bekle(0.8, 1.2)

                # 3. Gerçekten gönderildi mi?
                if self.stop_event:
                    self.stop_event.wait(1)
                else:
                    time.sleep(1)
                hala_var = self.fresh_bul("barbar_intikal_et.png", threshold=0.60)
                if not hala_var:
                    hala_var = self.fresh_bul("intikal_et_butonu.png", threshold=0.60)
                
                if not hala_var:
                    msg = "İLK" if is_first else "TEKRAR"
                    self.log(f">>> {msg} BARBAR SALDIRISI GÖNDERİLDİ! <<<", "BAŞARILI")
                    
                    return True
                else:
                    self.log("İntikal butonuna basıldı ama hala ekranda, tekrar deneniyor...", "UYARI")
            
            self.log(f"İntikal butonu henüz gelmedi, ordu seçimi tekrar deneniyor (Deneme {deneme+1}/4)...", "BİLGİ")
            time.sleep(0.5)

        self.log("Ordu gönderimi başarısız oldu!", "HATA")
        self._ekrani_temizle()
        return "KITA_YOK"

    def _saldir_butonunu_bul(self, timeout=8.0, _tekrar_arama=False):
        """Saldır butonunu timeout süresince arar (cache bypass).
        Eğer saldır yerine barbar_ara_butonu2 (ARA) çıkarsa: tıkla → seviye artırmadan tekrar ara → saldır bekle.
        """
        self.log("Saldırı başlatılıyor...", "EYLEM")
        start = time.time()
        while time.time() - start < timeout:
            if self.stop_kontrol(): return None
            saldir = self.fresh_bul("barbar_saldir_butonu.png", threshold=0.65)
            if saldir: return saldir

            if time.time() - start > 3.0 and time.time() - start < 4.0:
                self.eller.insansi_tikla(merkez_x=960, merkez_y=540, genislik=60, yukseklik=60)
                rastgele_bekle(0.5, 0.8)
            time.sleep(0.5)

        # Saldır butonu bulunamadı → barbar_ara_butonu2 (ARA) var mı?
        if not _tekrar_arama:
            ara_butonu2 = self.fresh_bul("barbar_ara_butonu2.png", threshold=0.65)
            if ara_butonu2:
                self.log("Saldır yerine ARA butonu görüldü, tekrar arama yapılıyor...", "UYARI")
                self.eller.insansi_tikla(ara_butonu2["x"], ara_butonu2["y"],
                                         genislik=ara_butonu2["w"], yukseklik=ara_butonu2["h"])
                rastgele_bekle(1.2, 1.8)

                # + basmadan direkt barbar_ara_butonu.png'ya bas
                ara = self.fresh_bul("barbar_ara_butonu.png", threshold=0.7)
                if ara:
                    self.log("Tekrar ara butonuna basılıyor (seviye değiştirilmeden)...", "EYLEM")
                    self.eller.insansi_tikla(ara["x"], ara["y"],
                                             genislik=ara["w"], yukseklik=ara["h"])
                    rastgele_bekle(1.2, 1.8)
                    # Saldır butonunu bir kez daha bekle (tekrar_arama=True → sonsuz döngü yok)
                    return self._saldir_butonunu_bul(timeout=8.0, _tekrar_arama=True)
                else:
                    self.log("Tekrar ara butonu bulunamadı!", "HATA")
            else:
                self.log("Saldır butonu bulunamadı!", "HATA")
        else:
            self.log("Saldır butonu bulunamadı! (Tekrar arama sonrası)", "HATA")

        self.bosa_tikla()
        return None

    def _buton_bekle(self, template, timeout=3.0, interval=0.3):
        """Belirli bir template'i timeout süresince bekler (cache bypass)."""
        start = time.time()
        esik = 0.50 if template == "caocao.png" else 0.65
        
        while time.time() - start < timeout:
            if self.stop_kontrol(): return None
            sonuc = self.fresh_bul(template, threshold=esik)
            if sonuc: return sonuc
            
            if template == "caocao_tamamlandi.png":
                sonuc2 = self.fresh_bul("caocao_tamamlandi2.png", threshold=esik)
                if sonuc2: return sonuc2

            time.sleep(log_normal_suresi(interval * 0.8, interval * 1.5))
        return None

    def _ap_kontrol(self):
        """Saldır sonrası AP kontrolü.
        kullan_butonu2 (AP satın alma ekranı) veya carpi görünürse AP bitmiş demektir.
        Uygun geri dönüş protokolünü uygular.
        """
        # 1. kullan_butonu2 var mı? (AP satın alma/kullanma ekranı)
        kullan2 = self.fresh_bul("kullan_butonu2.png", threshold=0.7)
        if kullan2:
            self.log("AP yetersiz! (kullan_butonu2 tespit edildi)", "UYARI")
            return self._ap_bitti_protokolu()

        # 2. Eski yöntem: carpi butonu kontrolü
        carpi = self.fresh_bul("carpi_butonu.png", threshold=0.8)
        if carpi:
            self.log("AP yetersiz! (çarpı tespit edildi)", "UYARI")
            self.eller.insansi_tikla(carpi["x"], carpi["y"])
            rastgele_bekle(0.3, 0.5)
            return "AP_BITTI"

        return None  # AP yeterli, devam et

    def _ap_bitti_protokolu(self):
        """AP bittiğinde uygulanan geri dönüş protokolü.
        Akış: çarpıya bas → boşa tıkla → caocao_tamamlandi'ya tıkla → geri_don_butonu'na tıkla
        """
        # 1. Çarpıya bas (AP satın alma ekranını kapat)
        carpi = self.fresh_bul("carpi_butonu.png", threshold=0.7)
        if carpi:
            self.eller.insansi_tikla(carpi["x"], carpi["y"])
            rastgele_bekle(0.5, 0.8)

        # 2. Boşa 1 kez tıkla (menüyü temizle)
        self.bosa_tikla()
        rastgele_bekle(0.3, 0.5)

        # 3. caocao_tamamlandi veya caocao'ya tıkla (sağ panelden)
        if not self._caocao_sag_panelde_bul_ve_tikla():
            self.log("AP bitti akışı: Sağ panelde caocao bulunamadı!", "UYARI")

        # 4. geri_don_butonu'na tıkla
        geri_don = self.fresh_bul("geri_don_butonu.png", threshold=0.65)
        if geri_don:
            self.log("Kıta geri çağırılıyor...", "EYLEM")
            self.eller.insansi_tikla(geri_don["x"], geri_don["y"])
            rastgele_bekle(1.0, 1.5)
        else:
            self.log("Geri dön butonu bulunamadı, boşa tıklanıyor.", "UYARI")
            self.bosa_tikla()

        return "AP_BITTI"

    def _kita_geri_cagir(self):
        """Canı düşük kıtayı geri çağırır.
        Akış: caocao_tamamlandi'ya tıkla → geri_don_butonu'na tıkla → şehre dön
        """
        # 1. caocao_tamamlandi veya caocao'ya tıkla (sağ panelden)
        if not self._caocao_sag_panelde_bul_ve_tikla():
            self.log("Geri çağırma akışı: Sağ panelde caocao bulunamadı!", "UYARI")

        # 2. geri_don_butonu'na tıkla
        geri_don = self.fresh_bul("geri_don_butonu.png", threshold=0.65)
        if geri_don:
            self.log("Kıta geri çağırılıyor (can düşük)...", "EYLEM")
            self.eller.insansi_tikla(geri_don["x"], geri_don["y"])
            rastgele_bekle(1.0, 1.5)
        else:
            self.log("Geri dön butonu bulunamadı.", "UYARI")
            self.bosa_tikla()

        # 3. Şehre dön
        self.sehre_don()
        return "CAN_DUSUK"

    def _caocao_sag_panelde_bul_ve_tikla(self):
        """Sağ paneldeki (X > 1500) caocao veya caocao_tamamlandi'yi bulup tıklar.
        Eğer bulunamazsa, genel ordu slotu koordinatlarına (X: 1860, Y: 265) tıklayarak yedek seçme yapar.
        """
        self.goz.ekran_goruntusu_al(force=True)
        tum_caocaolar = self.goz.ekranda_coklu_bul("caocao_tamamlandi.png", threshold=0.67)
        if not tum_caocaolar:
            tum_caocaolar = self.goz.ekranda_coklu_bul("caocao_tamamlandi2.png", threshold=0.67)
        if not tum_caocaolar:
            tum_caocaolar = self.goz.ekranda_coklu_bul("caocao.png", threshold=0.67)
        gercek_caocaolar = [c for c in tum_caocaolar if c["x"] > 1750]
        gercek_caocaolar.sort(key=lambda x: x["guven"], reverse=True)
        
        if gercek_caocaolar:
            caocao = gercek_caocaolar[0]
            self.log(f"Sağ panelde caocao bulundu (X:{caocao['x']}, Y:{caocao['y']}), tıklanıyor...", "EYLEM")
            self.eller.insansi_tikla(caocao["x"], caocao["y"], genislik=caocao.get("w", 30), yukseklik=caocao.get("h", 30))
            rastgele_bekle(1.0, 1.5)
            return True
        else:
            self.log("Sağ panelde Cao Cao şablonu bulunamadı, varsayılan birinci ordu slotuna tıklanıyor (X: 1860, Y: 265)...", "UYARI")
            self.eller.insansi_tikla(merkez_x=1860, merkez_y=265, genislik=20, yukseklik=20)
            rastgele_bekle(1.0, 1.5)
            return True

    def _sag_panelde_kirmizi_can_var_mi(self):
        """Sağ paneldeki can barı bölgesinde (X: 1888-1902, Y: 150-900) kırmızı renk yoğunluğu kontrolü yapar."""
        import cv2
        import numpy as np
        
        img = self.goz.ekran_goruntusu_al(force=True)
        if img is None:
            return False
            
        # Can barı şeridini kırp (X: 1888-1902 arası dikey şerit - Geri çağır butonunu dışarıda bırakır)
        crop = img[150:900, 1888:1902]
        
        # HSV renk uzayına çevir
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        
        # Kırmızı renk için HSV aralıkları
        alt_kirmizi1 = np.array([0, 80, 80])
        ust_kirmizi1 = np.array([12, 255, 255])
        alt_kirmizi2 = np.array([168, 80, 80])
        ust_kirmizi2 = np.array([180, 255, 255])
        
        mask1 = cv2.inRange(hsv, alt_kirmizi1, ust_kirmizi1)
        mask2 = cv2.inRange(hsv, alt_kirmizi2, ust_kirmizi2)
        mask = mask1 | mask2
        
        # Kontur analizi ile dikey ince can barı şeklini ara
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        # Sağ paneldeki olası ordu can barı Y-koordinat aralıkları
        valid_y_ranges = [(250, 325), (400, 475), (550, 625), (700, 775), (850, 900)]
        
        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            abs_y = y + 150
            ratio = float(h) / w if w > 0 else 0
            
            # Y koordinatı geçerli bir can barı slotunda mı? (Geri kalan UI gürültülerini engeller)
            in_range = any(low <= abs_y <= high for low, high in valid_y_ranges)
            
            if in_range and 1 <= w <= 6 and 3 <= h <= 65:
                # Dikey ince bar filtresi (Kısa kırmızı canlar için oran esnetilir)
                if h < 6 or ratio >= 1.0:
                    self.log(f"❤️‍🩹 Kritik kırmızı can barı doğrulandı -> Konum: ({x+1888},{abs_y}), Genişlik: {w}, Yükseklik: {h}, Oran: {ratio:.2f}", "UYARI")
                    return True
                
        return False

    def _ekrani_temizle(self):
        """Açık menüleri kapatır."""
        for _ in range(3):
            carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.7)
            if carpi:
                self.eller.insansi_tikla(carpi["x"], carpi["y"])
                rastgele_bekle(0.3, 0.5)
            else:
                break
        self.bosa_tikla()
