import time
import os
import json
import random
import re
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, log_normal_suresi
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti, kapatma_butonu_bul


class KaynakToplayici:
    def __init__(self, port, hedef_kaynak, max_level=6, min_level=1, stop_event=None, goz=None, eller=None, hedef_kaynak_2=None):
        self.port = str(port)
        self.hedef = hedef_kaynak
        self.hedef_2 = hedef_kaynak_2
        self.max_level = max_level
        self.min_level = min_level
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)
        # Tüm kıtalar dışarıdaysa ilk dönecek kıtanın zamanı (+5-10 dk pay); bilinmiyorsa None
        self.sonraki_kontrol = None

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

    def _arama_menusu_ac(self):
        """Haritada arama menüsünü açıp kaynak ikonuna basar. hedef_x,hedef_y döner."""
        hedef_k = self.hedef.lower()
        kaynak_buton_isimleri = {
            "gıda": "search_icon_food.png", "odun": "search_icon_wood.png", 
            "taş": "search_icon_stone.png", "altın": "search_icon_gold.png"
        }
        yedek_koordinatlar = {
            "gıda": (660, 950), "odun": (960, 950), "taş": (1230, 950), "altın": (1530, 950)
        }
        hedef_x, hedef_y = yedek_koordinatlar.get(hedef_k, yedek_koordinatlar["odun"])

        # Arama butonuna bas
        self.log("Arama menüsü açılıyor...", "EYLEM")
        # Sabit koordinata KÖR basma: haritaya geçilememişse (80,820) şehirde inşa çekicine, kaynak ikonu
        # koordinatları da binalara denk geliyor (bir kez Gözetleme Kulesi yükseltme penceresini açtı).
        arama_btn = None
        for _ in range(3):
            arama_btn = self.goz.ekranda_resim_bul("arama_butonu.png", threshold=0.7, force=True)
            if arama_btn:
                break
            rastgele_bekle(0.8, 1.2)
        if not arama_btn:
            self.log("Arama butonu bulunamadı (haritada değiliz?), toplama iptal.", "UYARI")
            return None
        self.eller.insansi_tikla(arama_btn["x"], arama_btn["y"], genislik=arama_btn["w"], yukseklik=arama_btn["h"])
        rastgele_bekle(0.7, 1.2)

        # Kaynak ikonuna bas
        ikon_adi = kaynak_buton_isimleri.get(hedef_k)
        ikon_pos = None
        for _ in range(3):
            ikon_pos = self.goz.ekranda_resim_bul(ikon_adi, threshold=0.7, force=True) if ikon_adi else None
            if ikon_pos:
                break
            rastgele_bekle(0.6, 1.0)
        if not ikon_pos:
            self.log("Arama panelinde kaynak simgesi bulunamadı, toplama iptal.", "UYARI")
            return None
        self.eller.insansi_tikla(ikon_pos["x"], ikon_pos["y"], genislik=ikon_pos["w"], yukseklik=ikon_pos["h"])
        hedef_x, hedef_y = ikon_pos["x"], ikon_pos["y"]
        
        rastgele_bekle(0.7, 1.2)
        return hedef_x, hedef_y

    def _seviye_butonlari(self, hedef_x):
        """Arama panelindeki - ve + butonlarının merkezlerini bulur.
        Şablon bulunamazsa kaynak ikonuna göre tahmini koordinat döner (canlı ölçüm: ikon x -211 / +210, y 630)."""
        eksi = self.goz.ekranda_resim_bul("rss_eksi_butonu.png", threshold=0.85, force=True)
        arti = self.goz.ekranda_resim_bul("rss_arti_butonu.png", threshold=0.85, force=True)
        if eksi and arti:
            return (eksi["x"], eksi["y"]), (arti["x"], arti["y"])
        self.log("+/- butonları görselle bulunamadı, tahmini koordinat kullanılıyor.", "UYARI")
        return (hedef_x - 211, 630), (hedef_x + 210, 630)

    def _panel_seviyesi_oku(self):
        """Paneldeki 'Seviye: N' yazısını OCR ile okur. Yazı kaydırıcıyla birlikte kaydığı için
        - ve + butonları arasındaki satırın tamamı taranır. Okunamazsa None döner."""
        eksi, arti = self.eksi_koord, self.arti_koord
        for deneme in range(4):  # Panel açılırken / harita yüklenirken OCR boş dönebilir, birkaç kez dene
            if deneme > 0:
                time.sleep(0.6 * random.uniform(0.85, 1.2))
            self.goz.ekran_goruntusu_al(force=True)  # OCR eski (önbellekteki) ekranı okumasın
            # lang='eng': Türkçe model "6" rakamını sık sık "b" okuyor (canlı testte 4/4), İngilizce okumuyor
            metin = self.goz.bolgesel_yazi_oku(eksi[0] - 30, eksi[1] - 62, arti[0] + 30, eksi[1] - 20, lang='eng') or ""
            # Önce "Seviye: N" kalıbı (6→b, 8→B karışmasına toleranslı), yoksa satırdaki ilk sayı
            bulunan = re.search(r'[Ss]e\w*\W{1,3}([0-9bB]{1,2})', metin) or re.search(r'(\d+)', metin)
            if bulunan:
                seviye = int(bulunan.group(1).replace('b', '6').replace('B', '8'))
                if 1 <= seviye <= 10:
                    return seviye
        return None

    def _butona_bas(self, koord, sayi):
        for _ in range(sayi):
            self.eller.insansi_tikla(merkez_x=koord[0], merkez_y=koord[1], genislik=30, yukseklik=30, hizli_mod=True)
            time.sleep(log_normal_suresi(0.35, 0.55))

    def _seviye_ayarla(self, hedef_x, hedef_y, hedef_seviye=None):
        """Kaynak arama seviyesini ayarla: Paneldeki seviyeyi okur, gerektiği kadar +/- basar ve sonucu doğrular.
        Her kıtada çağrılır; seviye zaten doğruysa hiç tıklamaz. Dosyadaki kayda güvenilmez
        (panel elle, karakter değişimiyle veya seviye düşürmeyle farklı olabilir)."""
        hedef = hedef_seviye if hedef_seviye is not None else self.max_level
        self.eksi_koord, self.arti_koord = self._seviye_butonlari(hedef_x)

        for deneme in range(3):
            mevcut = self._panel_seviyesi_oku()
            if mevcut is None:
                if deneme == 0:
                    # Yazı okunamadı: eski yöntem — en alta in (en az 9 eksi, seviye en fazla 8), sonra hedefe çık
                    self.log("Panel seviyesi okunamadı, seviye sıfırlanıp hedefe çıkılıyor...", "UYARI")
                    self._butona_bas(self.eksi_koord, random.randint(9, 12))
                    self._butona_bas(self.arti_koord, max(0, hedef - 1))
                    continue
                self.log("Panel seviyesi doğrulanamadı, mevcut haliyle devam ediliyor.", "UYARI")
                break

            if mevcut == hedef:
                if deneme == 0:
                    self.log(f"Panel zaten Seviye {hedef}, +/- gerekmiyor.", "BİLGİ")
                else:
                    self.log(f"Seviye {hedef} ayarlandı ve doğrulandı.", "BAŞARILI")
                break

            fark = hedef - mevcut
            self.log(f"Panel Seviye {mevcut}, hedef {hedef}: {'+' if fark > 0 else '-'}{abs(fark)} basılıyor...", "EYLEM")
            self._butona_bas(self.arti_koord if fark > 0 else self.eksi_koord, abs(fark))
            time.sleep(0.4 * random.uniform(0.85, 1.2))  # Panel güncellensin
        else:
            self.log(f"3 denemede Seviye {hedef} doğrulanamadı!", "UYARI")

        self.panel_seviye = hedef
        self._seviye_kaydet(hedef)

    def _kaynak_bul_ve_topla_tikla(self, hedef_x, hedef_y, guncel_seviye):
        """Ara butonuna bas, kaynak bul, topla butonuna tıkla. True/False döner."""
        ara_butonu_x = hedef_x
        ara_butonu_y = 740

        self.log(f"Seviye {guncel_seviye} {self.hedef} aranıyor...", "EYLEM")
        self.eller.insansi_tikla(merkez_x=ara_butonu_x, merkez_y=ara_butonu_y, genislik=100, yukseklik=40)
        
        # Kamera kayması (Pan) için yeterli süre bekle (Kullanıcı isteği: 2.5 saniye civarı)
        rastgele_bekle(2.0, 2.6)

        # Şimdi topla butonunu ara
        # force=True: Önceki aramada bulunamadıysa 25sn "yok" sayılmasın ve Ara öncesi eski ekran kullanılmasın
        buton_koordinati = self.goz.ekranda_resim_bul("topla_butonu.png", threshold=0.70, force=True)

        # Oyuncu gibi: arada bir ilk bulunan kaynağı beğenmeyip aramayı tekrarlar, bir sonrakini toplar
        # (her kıtada birebir aynı istek sırası olmasın)
        if buton_koordinati and not getattr(self, "_ikinci_bakis_yapildi", False) and random.random() < 0.15:
            self._ikinci_bakis_yapildi = True
            self.log("Bu kaynak yerine bir başkasına bakılıyor (arama tekrarlanıyor)...", "EYLEM")
            rastgele_bekle(0.8, 2.0, bilgi_ver=False)
            arama = self._arama_menusu_ac()
            if not arama:
                return False
            hedef_x, hedef_y = arama
            self.eller.insansi_tikla(merkez_x=hedef_x, merkez_y=ara_butonu_y, genislik=100, yukseklik=40)
            rastgele_bekle(2.0, 2.6)
            buton_koordinati = self.goz.ekranda_resim_bul("topla_butonu.png", threshold=0.70, force=True)

        if buton_koordinati:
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
            return True
        
        return False

    def _kita_gonder(self):
        """Ordu seçim ekranında kıtayı seç ve intikale gönder.
        
        Dönüş: True=gönderildi, 'DOLU'=asker yok, False=başarısız
        """
        # 1. Yeni Kıtalar butonunu bekle (Max 3 sn)
        self.log("Ordu seçim ekranı bekleniyor...", "EYLEM")
        start_yeni = time.time()
        yeni_kitalar = None
        
        while time.time() - start_yeni < 3.0:
            # force=True: Bulunamayan resimler 25sn "yok" listesine girer; bekleme döngüsünde ekrana gerçekten bak
            yeni_kitalar = self.goz.ekranda_resim_bul("yeni_kitalar_butonu.png", threshold=0.65, force=True)
            if yeni_kitalar:
                break
            time.sleep(0.6 * random.uniform(0.85, 1.2))

        # Eğer "Yeni Kıtalar" yoksa ama ordu ekranı zaten açıksa (İntikal et varsa)
        if not yeni_kitalar:
            varmis_mi = self.goz.ekranda_resim_bul("intikal_et_butonu_2.png", threshold=0.70, force=True)
            if varmis_mi:
                self.log("Yeni Kıtalar butonu yok ama Ordu Ekranı zaten açık! Devam ediliyor...", "BAŞARILI")
                yeni_kitalar = {"x": 0, "y": 0}

        if not yeni_kitalar:
            self.log("Ordu seçim ekranı açılamadı.", "UYARI")
            return False

        if yeni_kitalar["x"] > 0:
            rastgele_bekle(0.5, 1.2, bilgi_ver=False)
            self.log(f"Yeni Kıtalar bulundu (%{yeni_kitalar.get('guven', 0)*100:.2f})", "BAŞARILI")
            self.eller.insansi_tikla(
                merkez_x=yeni_kitalar["x"], 
                merkez_y=yeni_kitalar["y"],
                genislik=yeni_kitalar.get("w", 0),
                yukseklik=yeni_kitalar.get("h", 0),
                standart_sapma=25
            )
        
        # Animasyon için bekle
        rastgele_bekle(1.5, 2.5)
        
        # 2. İntikal Et butonunu bekle (Max 4 sn)
        # Eşik 0.55 → 0.70: Düşük eşikte "Donanım Yükle" gibi diğer sarı butonlarla karışıyordu
        start_intikal = time.time()
        intikal = None
        while time.time() - start_intikal < 4.0:
            intikal = self.goz.ekranda_resim_bul("intikal_et_butonu_2.png", threshold=0.70, force=True)
            if intikal: break
            time.sleep(0.5 * random.uniform(0.85, 1.2))

        if not intikal:
            # Sabit koordinata kör tıklama kaldırıldı: yanlış pencere (Donanım Yükle) açıp "DOLU" sanılmasına yol açıyordu.
            # Başarısız say; baslat() menüyü kapatır, bir sonraki döngüde tekrar denenir.
            self.log("İntikal butonu bulunamadı, bu kıta gönderilemedi (kör tıklama yapılmıyor).", "UYARI")
            return False

        self.log(f"İntikal butonu bulundu (Benzerlik: %{intikal.get('guven', 0)*100:.2f}), tıklanıyor...", "EYLEM")
        self.eller.insansi_tikla(
            merkez_x=intikal["x"], 
            merkez_y=intikal["y"],
            genislik=intikal.get("w", 0),
            yukseklik=intikal.get("h", 0),
            standart_sapma=25,
            basili_tut_ms=180
        )
        rastgele_bekle(1.5, 2.0)
        
        # İkinci kez intikal et kontrolü (bazen ilk tıklama kaçar)
        intikal_tekrar = self.goz.ekranda_resim_bul("intikal_et_butonu_2.png", threshold=0.70, force=True)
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
        
        # Hala aynı ekranda mıyız? (Birim yoksa menü kapanmaz)
        hala_ekranda_mi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.65, force=True)
        if not hala_ekranda_mi:
            hala_ekranda_mi = self.goz.ekranda_resim_bul("intikal_et_butonu_2.png", threshold=0.70, force=True)
            
        if hala_ekranda_mi:
            self.log("Asker kalmadığı için intikal yapılamadı.", "UYARI")
            return "DOLU"

        self.log(">>> KITA TOPLAMAYA ÇIKTI! <<<", "BAŞARILI")
        return True

    def toplama_surelerini_oku(self, kita_durumu=None, asker_yok=False):
        """
        Tüm kıtalar dışarıdaysa 'Kıtalar' penceresini açıp kalan süreleri okur ("Toplama 03:34:41").
        İlk dönecek kıtanın süresi + 5-10 dk pay -> self.sonraki_kontrol (bot o zamana kadar toplamaya bakmaz).
        Boşta kıta varsa ya da süre okunamazsa None kalır (normal toplama beklemesi).
        asker_yok=True: boş kıta sırası var ama gönderecek asker kalmadı; o sıra kıta dönmeden dolamaz,
        bu yüzden yine dışarıdaki kıtaların süreleri okunur (yoksa bot birkaç dakikada bir boşuna haritaya çıkar).
        Yürüyüş (kaynağa giden) satırları sayılmaz: onların toplaması saatler sürer.
        """
        self.sonraki_kontrol = None
        try:
            if not kita_durumu:
                kita_durumu = self.goz.kita_sayisi_oku()
            if not kita_durumu:
                self.log("Kıta sayısı okunamadı, kıta süreleri okunmayacak (normal toplama beklemesi).", "BİLGİ")
                return None
            if kita_durumu[0] < kita_durumu[1] and not asker_yok:
                return None  # Boşta kıta var: normal bekleme
            if kita_durumu[0] == 0:
                return None  # Dışarıda hiç kıta yok: okunacak süre yok
            disarida, toplam = kita_durumu

            ikon = self.goz.ekranda_resim_bul("kita_paneli_ikon.png", threshold=0.85, force=True)
            if not ikon:
                self.log("Kıta paneli simgesi bulunamadı, kıta süreleri okunmayacak.", "BİLGİ")
                return None
            self.eller.insansi_tikla(ikon["x"], ikon["y"], genislik=20, yukseklik=20)
            rastgele_bekle(1.5, 2.0)

            sureler = []

            def oku():
                self.goz.ekran_goruntusu_al(force=True)
                metin = self.goz.bolgesel_yazi_oku(730, 280, 1390, 975, lang='tur') or ""
                for satir in metin.splitlines():
                    if re.search(r'y[uü]r[uü]|intikal', satir, re.IGNORECASE):
                        continue
                    for sa, dk, sn in re.findall(r'(\d{1,2}):(\d{2}):(\d{2})', satir):
                        sureler.append(int(sa) * 3600 + int(dk) * 60 + int(sn))

            oku()
            if toplam > 3:
                # Pencerede 3 kıta görünüyor, kalanlar için aşağı kaydır
                self.eller.insansi_kaydir(960, 880, 960, 420)
                rastgele_bekle(0.8, 1.2)
                oku()

            # Pencere sol alttaki harita butonunu örtmüyor: "şehirde miyim" pencere açıkken de evet der.
            # Bu yüzden çarpı ekrandan kaybolana kadar kapat (kaydırma ataleti ilk dokunuşu yutabiliyor).
            rastgele_bekle(0.6, 0.9)
            for _ in range(3):
                kapat = kapatma_butonu_bul(self.goz, threshold=0.7)
                if not kapat:
                    break
                self.eller.insansi_tikla(kapat["x"], kapat["y"])
                rastgele_bekle(1.2, 1.6)
            else:
                self.log("Kıtalar penceresi kapanmadı, garantili dönüş deneniyor.", "UYARI")
                self._sehre_don_garanti()
            if not self.goz.sehirde_miyim():
                self._sehre_don_garanti()

            if not sureler:
                self.log("Kıta süreleri okunamadı, normal toplama beklemesi kullanılacak.", "BİLGİ")
                return None
            en_kisa = min(sureler)
            pay = random.randint(20, 60)  # boşa bekleme yok: bitişin hemen ardından
            self.sonraki_kontrol = time.time() + en_kisa + pay
            benzersiz = sorted(set(sureler))
            self.log(f"⏱️ Kıta süreleri: {', '.join(f'{s_ // 60} dk' for s_ in benzersiz)}. İlk dönecek kıta için "
                     f"{time.strftime('%H:%M', time.localtime(self.sonraki_kontrol))}'de tekrar bakılacak "
                     f"(+{pay} sn pay).", "BİLGİ")
            return self.sonraki_kontrol
        except Exception as e:
            self.log(f"Kıta süreleri okunurken hata: {e}", "UYARI")
            return None

    def _carpi_kapat(self):
        """Açık menüyü çarpı ile kapatır."""
        # Çarpı yoksa hiçbir yere basma: eski (1150,65) yedeği şehirde kaynak çubuğuna denk gelip
        # "Kaynakları Yenile" (eşya kullanma) penceresini açıyordu.
        carpi = kapatma_butonu_bul(self.goz, threshold=0.7)
        if carpi:
            self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
            rastgele_bekle(1.0, 1.5)

    def _sehre_don_garanti(self):
        """Şehre dönüşü garanti eder."""
        sehir = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.65)
        if sehir:
            self.eller.insansi_tikla(sehir["x"], sehir["y"])
        else:
            self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=40, yukseklik=40)
        rastgele_bekle(1.5, 2.0)

    def baslat(self, haritadan_devam=False):
        """Tüm boşta kıtaları art arda toplamaya gönderir. Kıta kalmayınca şehre döner.
        
        Akış:
        1. Haritaya geç (ilk sefer)
        2. Arama menüsünü aç → Kaynak bul → Topla butonuna bas
        3. Kıtayı gönder (İntikal Et)
        4. Ekranı temizle → Tekrar arama menüsünü aç → 2. adıma dön
        5. Asker kalmayınca çarpıya bas → Şehre dön
        
        Dönüş: True=en az 1 kıta gönderildi, False=hiç kaynak bulunamadı, "DOLU"=asker yok
        """
        self.log(f"--- KITA GÖNDERME PROTOKOLÜ: {self.hedef.upper()} ---", "GÖREV")

        # 0. ADIM: Kaç kıta dışarıda? (Sağ üstteki "3/5" yazısı)
        bos_kita = None
        toplam = None
        kita_durumu = self.goz.kita_sayisi_oku()
        if kita_durumu:
            disarida, toplam = kita_durumu
            bos_kita = toplam - disarida
            if bos_kita <= 0:
                self.log(f"Tüm kıtalar dışarıda ({disarida}/{toplam}), haritaya çıkılmıyor.", "BİLGİ")
                self.toplama_surelerini_oku(kita_durumu)
                return "DOLU"
            self.log(f"Dışarıda {disarida}/{toplam} kıta var, {bos_kita} kıta gönderilecek.", "BİLGİ")
        else:
            self.log("Kıta paneli görünmüyor (dışarıda kıta yok ya da okunamadı), ilk kıtadan sonra tekrar okunacak.", "BİLGİ")

        # 1. ADIM: Haritaya geçiş
        if not haritadan_devam:
            if not self.goz.sehirde_miyim():
                self.log("Zaten haritadayız.", "BİLGİ")
            else:
                self.log("Şehirden haritaya geçiliyor...", "EYLEM")
                map_btn = self.goz.ekranda_resim_bul("map_butonu.png", threshold=0.75)
                if map_btn:
                    self.eller.insansi_tikla(map_btn["x"], map_btn["y"], genislik=map_btn["w"], yukseklik=map_btn["h"])
                else:
                    self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=50, yukseklik=50) 
                rastgele_bekle(2.5, 3.5)
                # Geçişi doğrula: hâlâ şehirdeysek (ya da bir pencere açıldıysa) haritada sanıp kör basma
                for deneme in range(4):
                    if not self.goz.sehirde_miyim() and not kapatma_butonu_bul(self.goz, threshold=0.7):
                        break
                    if deneme == 1 and self.goz.sehirde_miyim():
                        # Şehirde bir bina seçiliyken ilk dokunuş yalnızca seçimi kaldırıyor: bir kez daha bas
                        self.log("Haritaya geçilemedi, harita butonuna tekrar basılıyor...", "EYLEM")
                        self.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=40, yukseklik=40)
                    rastgele_bekle(1.2, 1.6)
                else:
                    self.log("Haritaya geçilemedi (hâlâ şehirde ya da açık pencere var), toplama iptal.", "UYARI")
                    self._sehre_don_garanti()
                    return False

        gonderilen_kita = 0
        asker_kalmadi = False  # boş kıta sırası var ama gönderecek asker kalmadı
        max_kita = bos_kita if bos_kita else 5  # Okunamadıysa güvenlik sınırı: sonsuz döngüye girmemek için

        while gonderilen_kita < max_kita:
            if self.stop_event and self.stop_event.is_set():
                break

            # 2. ADIM: Arama menüsünü aç
            arama = self._arama_menusu_ac()
            if not arama:
                self._carpi_kapat()
                break
            hedef_x, hedef_y = arama

            # 3. ADIM: Seviyeyi oku ve max_level'e ayarla (her kıtada; zaten doğruysa tıklamaz)
            self._seviye_ayarla(hedef_x, hedef_y)

            # 4. ADIM: Kaynak bul ve topla butonuna tıkla
            guncel_seviye = self.max_level
            max_deneme = (self.max_level - self.min_level) + 1
            if max_deneme < 1: max_deneme = 1

            kaynak_bulundu = False
            for deneme in range(max_deneme):
                if deneme > 0:
                    # Seviye düşür: kör eksi tıklaması yerine paneli okuyup bir alt seviyeye ayarla
                    guncel_seviye -= 1
                    if guncel_seviye < self.min_level:
                        self.log(f"Minimum seviyeye ({self.min_level}) ulaşıldı.", "UYARI")
                        break
                    # Ara'dan sonra panel kapandıysa (kamera kaydı ama Topla görülmedi) yeniden aç
                    if not self.goz.ekranda_resim_bul("rss_eksi_butonu.png", threshold=0.85, force=True):
                        self.log("Arama paneli kapanmış, yeniden açılıyor...", "UYARI")
                        arama = self._arama_menusu_ac()
                        if not arama:
                            break
                        hedef_x, hedef_y = arama
                    # Panel artık bu seviyede, sonraki kıtada _seviye_ayarla geri yükseltir
                    self._seviye_ayarla(hedef_x, hedef_y, hedef_seviye=guncel_seviye)

                if self._kaynak_bul_ve_topla_tikla(hedef_x, hedef_y, guncel_seviye):
                    kaynak_bulundu = True
                    break
                else:
                    self.log(f"Seviye {guncel_seviye} kaynak algılanamadı.", "UYARI")

            if not kaynak_bulundu:
                self.log("Tüm seviyeler denendi, kaynak bulunamadı.", "UYARI")
                if self.hedef_2:
                    self.log(f"Alternatif hedefe ({self.hedef_2.upper()}) geçiliyor...", "BİLGİ")
                    self.hedef = self.hedef_2
                    self.hedef_2 = None  # Sadece bir kere değiştir
                    self.seviye_ayarlandi = False # Yeni kaynak için seviye sıfırlansın
                    
                    # Arama popup'ını kapatıp döngüyü tekrar başlat
                    bos_x = random.randint(150, 400)
                    bos_y = random.randint(200, 450)
                    self.eller.insansi_tikla(merkez_x=bos_x, merkez_y=bos_y, genislik=30, yukseklik=30)
                    rastgele_bekle(1.0, 1.5)
                    continue
                else:
                    # Alternatif hedef de yoksa bitir
                    bos_x = random.randint(150, 400)
                    bos_y = random.randint(200, 450)
                    self.eller.insansi_tikla(merkez_x=bos_x, merkez_y=bos_y, genislik=30, yukseklik=30)
                    rastgele_bekle(1.0, 1.5)
                    break

            # 5. ADIM: Kıtayı gönder
            sonuc = self._kita_gonder()
            
            if sonuc is True:
                gonderilen_kita += 1
                self.log(f"✅ {gonderilen_kita}. kıta gönderildi! Sıradaki kıta kontrol ediliyor...", "BAŞARILI")
                
                # İntikal sonrası ekranı kontrol et — sonraki kıta için hazırla
                rastgele_bekle(1.5, 2.5)
                # Sadece açık bir pencere/popup kaldıysa kapat; ekran temizse gereksiz tıklama yapma
                carpi = kapatma_butonu_bul(self.goz)
                if carpi:
                    self.log("İntikal sonrası açık pencere kaldı, kapatılıyor...", "EYLEM")
                    self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                    rastgele_bekle(0.5, 0.8)

                # Kıta sayısını yeniden oku (hiç kıta dışarıda değilken panel görünmez, ilk kıta çıkınca görünür)
                kita_durumu = self.goz.kita_sayisi_oku()
                if kita_durumu:
                    disarida, toplam = kita_durumu
                    if disarida >= toplam:
                        self.log(f"Tüm kıtalar dışarıda ({disarida}/{toplam}).", "BİLGİ")
                        break
                    max_kita = gonderilen_kita + (toplam - disarida)
                    self.log(f"Dışarıda {disarida}/{toplam} kıta, {toplam - disarida} kıta daha gönderilecek.", "BİLGİ")
                # Döngü başına dön → arama menüsünü tekrar aç
                continue
                
            elif sonuc == "DOLU":
                self.log("Boşta asker kalmadı, tüm kıtalar gönderildi.", "BİLGİ")
                asker_kalmadi = True
                self._carpi_kapat()
                break
            else:
                # False — bir şeyler ters gitti
                self.log("Kıta gönderilemedi, işlem durduruluyor.", "UYARI")
                self._carpi_kapat()
                break

        # SON ADIM: Şehre dön
        self.log(f"Toplam {gonderilen_kita} kıta gönderildi. Şehre dönülüyor...", "BİLGİ")
        self._sehre_don_garanti()
        rastgele_bekle(1.0, 1.5)  # Şehir ve kıta paneli yüklensin
        son_durum = self.goz.kita_sayisi_oku()
        if not son_durum and toplam and gonderilen_kita >= max_kita:
            son_durum = (toplam, toplam)  # Boştaki kıtaların hepsi gönderildi: hepsi dışarıda
        self.asker_kalmadi = asker_kalmadi
        self.toplama_surelerini_oku(son_durum, asker_yok=asker_kalmadi)

        if gonderilen_kita > 0:
            return True
        return False