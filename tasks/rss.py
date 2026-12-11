import time
import os
import json
import random
import re
import math
import cv2
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, log_normal_suresi, oynat, seri_basis_arasi
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti, kapatma_butonu_bul


# ── Aramasız (haritadan) kaynak seçme ──────────────────────────────────
HARITA_KAYNAK_SABLONLARI = {"gıda": "harita_kaynak_gida.png", "odun": "harita_kaynak_odun.png",
                            "taş": "harita_kaynak_tas.png", "altın": "harita_kaynak_altin.png"}
HARITA_KAYNAK_ESIGI = 0.65            # gerçek kaynaklar 0.76-1.00, zemin/şehir/ordu en çok 0.53 çıktı (seviye görünümü değiştirmiyor)
HARITA_ALANI = (170, 210, 1730, 900)  # üst çubuk, sol simgeler, sağ kıta paneli ve alt sohbet dışında kalan harita
ARAMA_PANELI = (200, 520, 1720, 1080)  # alttaki arama paneli (kapatırken buraya dokunulmaz)
HARITADAN_SECME_OLASILIGI = 0.5       # her kıtada önce ekranda görünen kaynaklara bakma ihtimali
PENCERE_TURLERI = (("ekin", "gıda"), ("tomruk", "odun"), ("altın", "altın"), ("altin", "altın"),
                   ("taş", "taş"), ("tas", "taş"))


def etiket_sade(metin):
    """İttifak etiketini karşılaştırmak için sadeleştirir: "[SEA']", OCR'ın okuduğu "(SEA'|" ve "sea" → "SEA"."""
    return re.sub(r"[^0-9A-Z]", "", (metin or "").upper().replace("İ", "I"))


class KaynakToplayici:
    def __init__(self, port, hedef_kaynak, max_level=6, min_level=1, stop_event=None, goz=None, eller=None, hedef_kaynak_2=None,
                 ittifak_etiketi=""):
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
        # İttifak arazisi tercihi (toplama hızı bonusu): bu etiket(ler)in arazisindeki kaynaklar seçilir. Boşsa kapalı.
        # Virgülle birden fazla yazılabilir (karakterler farklı ittifaklardaysa).
        self.ittifak_etiketleri = {e for e in (etiket_sade(p) for p in re.split(r"[,;\s]+", ittifak_etiketi or "")) if e}
        self._ikinci_bakis_yapildi = False
        # Bu turda kıta gönderilen kaynaklar: harita koordinatı ve (kamera kaymadıysa) ekrandaki yeri.
        # Kıta yoldayken pencere hâlâ "Toplayıcı: Yok" gösteriyor; hatırlanmazsa sonraki kıta da aynı kaynağa gidiyordu.
        self._gonderilen_konumlar = set()
        self._gonderilen_ekran = []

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
        self.eller.insansi_tikla(arama_btn["x"], arama_btn["y"], genislik=arama_btn["w"], yukseklik=arama_btn["h"],
                                 iskalama=True)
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
                time.sleep(oynat(0.6))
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
        for sira in range(sayi):
            self.eller.insansi_tikla(merkez_x=koord[0], merkez_y=koord[1], genislik=30, yukseklik=30, hizli_mod=True)
            time.sleep(seri_basis_arasi(sira))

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
            adet = abs(fark)
            # Ara sıra bir fazla basılır (parmak hızlı gitti); sonraki turda okunup geri düzeltilir
            if deneme == 0 and random.random() < 0.10 and 1 <= hedef + (1 if fark > 0 else -1) <= 8:
                adet += 1
            self._butona_bas(self.arti_koord if fark > 0 else self.eksi_koord, adet)
            time.sleep(oynat(0.4))  # Panel güncellensin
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

        if buton_koordinati and self.ittifak_etiketleri:
            # İttifak arazisi tercihi: bulunan kaynak bizim arazide değilse iki kez daha aranır, yine yoksa bu toplanır
            for tekrar in range(3):
                bilgi = self._kaynak_penceresi_oku(buton_koordinati)
                if bilgi["sahip"] in self.ittifak_etiketleri:
                    self.log(f"Kaynak ittifak arazisinde ([{bilgi['sahip']}]), toplama hızı bonusu alınacak.", "BİLGİ")
                    break
                if tekrar == 2:
                    self.log("İttifak arazisinde kaynak bulunamadı, bulunan kaynak toplanacak.", "BİLGİ")
                    break
                self.log(f"Kaynak ittifak arazisinde değil (sahip: {bilgi['sahip'] or 'yok'}), başkasına bakılıyor...", "EYLEM")
                buton_koordinati = self._aramayi_tekrarla(ara_butonu_y)
                if not buton_koordinati:
                    break
        elif buton_koordinati and not self._ikinci_bakis_yapildi and random.random() < 0.15:
            # Oyuncu gibi: arada bir ilk bulunan kaynağı beğenmeyip aramayı tekrarlar, bir sonrakini toplar
            # (her kıtada birebir aynı istek sırası olmasın)
            self._ikinci_bakis_yapildi = True
            self.log("Bu kaynak yerine bir başkasına bakılıyor (arama tekrarlanıyor)...", "EYLEM")
            buton_koordinati = self._aramayi_tekrarla(ara_butonu_y)

        if buton_koordinati:
            # Arama kıtamızın zaten gittiği kaynağı gösterirse (kıta yolda, "Toplayıcı: Yok") bir sonrakine bakılır
            for tekrar in range(3):
                bilgi = self._kaynak_penceresi_oku(buton_koordinati)
                if not (bilgi["konum"] and bilgi["konum"] in self._gonderilen_konumlar):
                    break
                if tekrar == 2:
                    self.log("Arama hep kıtamızın gittiği kaynağı gösteriyor, bu seviye geçiliyor.", "UYARI")
                    return False
                self.log("Bu kaynağa zaten kıtamız gidiyor, arama tekrarlanıyor...", "EYLEM")
                buton_koordinati = self._aramayi_tekrarla(ara_butonu_y)
                if not buton_koordinati:
                    return False
            if bilgi["konum"]:
                self._gonderilen_konumlar.add(bilgi["konum"])
            # Arama kaynağı hep ekranın ortasına getirir: kamera kaymadıkça haritadan seçimde ona dokunulmaz
            self._gonderilen_ekran = [(920, 500)]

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
            time.sleep(oynat(0.6))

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
            time.sleep(oynat(0.5))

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

    def _aramayi_tekrarla(self, ara_butonu_y):
        """Arama menüsünü yeniden açıp Ara'ya basar: oyun bir sonraki kaynağa götürür. Topla düğmesi ya da None."""
        rastgele_bekle(0.8, 2.0, bilgi_ver=False)
        arama = self._arama_menusu_ac()
        if not arama:
            return None
        self.eller.insansi_tikla(merkez_x=arama[0], merkez_y=ara_butonu_y, genislik=100, yukseklik=40)
        rastgele_bekle(2.0, 2.6)
        return self.goz.ekranda_resim_bul("topla_butonu.png", threshold=0.70, force=True)

    # ── Kaynak penceresi ve aramasız seçim ────────────────────────────
    @staticmethod
    def _pencere_alani(topla):
        """Kaynak penceresinin ekrandaki alanı (Topla düğmesine göre): x1, y1, x2, y2."""
        return topla["x"] - 370, topla["y"] - 470, topla["x"] + 380, topla["y"] + 100

    def _kaynak_penceresi_oku(self, topla, img=None):
        """Açık kaynak penceresini okur. Satırlar Topla düğmesine göre hep aynı yerde (pencere düğümün
        solunda da sağında da açılsa). Dönüş: {"seviye": 6, "tur": "odun", "toplayici_bos": True,
        "sahip": "SEA" (arazinin ittifakı) ya da None, "ham": okunan satırlar}"""
        if img is None:
            img = self.goz.ekran_goruntusu_al(force=True)
        if img is None:
            return {"seviye": None, "tur": None, "toplayici_bos": False, "sahip": None, "ham": ()}
        yuk, gen = img.shape[:2]
        tx, ty = topla["x"], topla["y"]

        def satir(dy1, dy2, dx1=-100, dx2=330):
            x1, x2 = max(0, tx + dx1), min(gen, tx + dx2)
            y1, y2 = max(0, ty + dy1), min(yuk, ty + dy2)
            if x2 - x1 < 50 or y2 - y1 < 20:
                return ""
            return " ".join(self.goz.bolgesel_yazi_oku(x1, y1, x2, y2, img=img).split())

        baslik, toplayici, sahip = satir(-368, -323), satir(-258, -213), satir(-213, -168)
        konum = re.search(r"X\D{0,3}(\d{1,4})\D{1,4}(\d{1,4})", satir(-436, -404, -140, 140))
        seviye = re.search(r"(\d+)", baslik)
        kucuk = baslik.lower()
        tur = next((t for anahtar, t in PENCERE_TURLERI if anahtar in kucuk), None)
        toplayici_degeri = re.sub(r"(?i)^\W*toplay\S*", "", toplayici).strip()
        sahip_degeri = re.sub(r"(?i)^\W*sahip", "", sahip).strip()
        yok_mu = lambda d: bool(re.fullmatch(r"\W*yok\W*", d.lower()))
        return {
            "seviye": int(seviye.group(1)) if seviye else None,
            "tur": tur,
            "toplayici_bos": yok_mu(toplayici_degeri),
            "sahip": None if (not sahip_degeri or yok_mu(sahip_degeri)) else (etiket_sade(sahip_degeri) or None),
            "konum": (int(konum.group(1)), int(konum.group(2))) if konum else None,
            "ham": (baslik, toplayici, sahip),
        }

    def _kaynak_uygun_degil(self, bilgi, alt_seviye):
        """Okunan kaynak penceresine göre neden toplanmayacağı; uygunsa None."""
        if bilgi.get("konum") and bilgi["konum"] in self._gonderilen_konumlar:
            return "bu kaynağa zaten kıtamız gidiyor"
        if bilgi["tur"] and bilgi["tur"] != self.hedef.lower():
            return f"tür {bilgi['tur']}"
        if bilgi["seviye"] is None:
            return "seviye okunamadı"
        if not (alt_seviye <= bilgi["seviye"] <= self.max_level):
            return f"seviye {bilgi['seviye']}"
        if not bilgi["toplayici_bos"]:
            return "başkası topluyor"
        if self.ittifak_etiketleri and bilgi["sahip"] not in self.ittifak_etiketleri:
            return f"ittifak arazisi değil, sahip: {bilgi['sahip'] or 'yok'}"
        return None

    def _bos_zemine_dokun(self, haric=None):
        """Açık pencereyi kapatmak için haritada boş bir yere (düz çimen/kum) dokunur. Rastgele "boş" sanılan
        nokta bazen barbar ya da şehir çıkıp onun penceresini açıyordu: adaylardan dokusu en düz olanlardan biri
        seçilir; pencere (haric) ve menüler dışarıda tutulur."""
        img = self.goz.ekran_goruntusu_al(force=True)
        x1, y1, x2, y2 = HARITA_ALANI
        adaylar = []
        if img is not None:
            for _ in range(60):
                x, y = random.randint(x1 + 40, x2 - 40), random.randint(y1 + 40, y2 - 40)
                if haric and haric[0] - 40 <= x <= haric[2] + 40 and haric[1] - 40 <= y <= haric[3] + 40:
                    continue
                parca = img[y - 40:y + 40, x - 40:x + 40].reshape(-1, 3)
                adaylar.append((float(parca.std(axis=0).mean()), x, y))
        if adaylar:
            adaylar.sort()
            _, x, y = random.choice(adaylar[:3])
        else:
            x, y = random.randint(150, 400), random.randint(200, 450)
        self.eller.insansi_tikla(merkez_x=x, merkez_y=y, genislik=30, yukseklik=30)
        rastgele_bekle(0.8, 1.3, bilgi_ver=False)

    def _haritadaki_kaynaklar(self, haric_noktalar=()):
        """Ekranda görünen hedef türdeki kaynak noktaları [(x, y, w, h, guven)]. Ekran ortasına yakın olanlar önde,
        ama biraz karışık (hep en yakındaki seçilmesin)."""
        sablon_adi = HARITA_KAYNAK_SABLONLARI.get(self.hedef.lower())
        img = self.goz.ekran_goruntusu_al(force=True)
        sablon = cv2.imread(os.path.join(self.goz.template_klasoru, sablon_adi)) if sablon_adi else None
        if img is None or sablon is None:
            return []
        sy, sx = sablon.shape[:2]
        sonuc = cv2.matchTemplate(img, sablon, cv2.TM_CCOEFF_NORMED)
        bulunan = []
        for _ in range(12):
            _, guven, _, (x, y) = cv2.minMaxLoc(sonuc)
            if guven < HARITA_KAYNAK_ESIGI:
                break
            sonuc[max(0, y - sy // 2):y + sy // 2 + 1, max(0, x - sx // 2):x + sx // 2 + 1] = -1
            cx, cy = x + sx // 2, y + sy // 2
            if not (HARITA_ALANI[0] <= cx <= HARITA_ALANI[2] and HARITA_ALANI[1] <= cy <= HARITA_ALANI[3]):
                continue  # menü/çubuk altında kalan kaynağa dokunulmaz
            if any(abs(cx - hx) < 60 and abs(cy - hy) < 60 for hx, hy in haric_noktalar):
                continue
            bulunan.append((cx, cy, sx, sy, float(guven)))
        bulunan.sort(key=lambda k: math.hypot(k[0] - 960, k[1] - 540) * random.uniform(0.7, 1.3))
        return bulunan

    def _haritada_kaydir(self):
        """Yakında uygun kaynak yoksa haritayı bir parça kaydırıp çevreye bakar."""
        x1 = int(min(1600, max(320, random.gauss(960, 150))))
        y1 = int(min(800, max(300, random.gauss(560, 100))))
        aci = random.uniform(0, 2 * math.pi)
        uzunluk = random.randint(300, 550)
        x2 = int(min(1700, max(200, x1 + uzunluk * math.cos(aci))))
        y2 = int(min(880, max(220, y1 + uzunluk * math.sin(aci))))
        self.eller.insansi_kaydir(x1, y1, x2, y2, duration_ms=random.randint(350, 750))
        rastgele_bekle(1.0, 1.8, bilgi_ver=False)

    def _haritadan_kaynak_sec(self):
        """Aramasız toplama: ekranda görünen hedef türdeki bir kaynağa dokunur, penceresini okur, uygunsa Topla'ya
        basar. Uygun: seviye en az max_level-1 (min_level'in altına inmeden), toplayan yok, ittifak tercihi açıksa
        arazi bizim ittifakın. Ekranda uygun yoksa haritayı bir-iki kez kaydırıp bakar.
        Dönüş: True = Topla'ya basıldı (ordu ekranı açılıyor), False = arama ile devam edilmeli."""
        if self.hedef.lower() not in HARITA_KAYNAK_SABLONLARI:
            return False
        alt_seviye = max(self.min_level, self.max_level - 1)
        bakilanlar, dokunma = list(self._gonderilen_ekran), 0
        for ekran in range(random.choice((1, 2, 2, 3))):
            if self.stop_event and self.stop_event.is_set():
                return False
            if ekran > 0:
                self.log("Yakında uygun kaynak yok, haritada etrafa bakılıyor...", "EYLEM")
                self._haritada_kaydir()
                bakilanlar, self._gonderilen_ekran = [], []  # kamera kaydı, önceki ekran konumları geçersiz
            for _ in range(3):
                adaylar = self._haritadaki_kaynaklar(bakilanlar)
                if not adaylar or dokunma >= 5:
                    break
                x, y, sx, sy, _ = adaylar[0]
                bakilanlar.append((x, y))
                dokunma += 1
                once = self.goz.ekran_goruntusu_al(force=True)
                if not self.eller.insansi_tikla(merkez_x=x, merkez_y=y, genislik=int(sx * 0.6),
                                                yukseklik=int(sy * 0.6), iskalama=True):
                    continue
                rastgele_bekle(0.9, 1.5, bilgi_ver=False)
                topla = self.goz.ekranda_resim_bul("topla_butonu.png", threshold=0.70, force=True)
                if not topla:
                    # Kaynak penceresi açılmadı (üstünde ordu vardı ya da başka bir şey açıldı): açılan şeyi kapat.
                    # Hiçbir şey açılmadıysa boş zemine dokunulmaz (haritada o kare "Işınla" penceresini açar).
                    self.eller.ekrani_geri_getir(once, kacin=(x, y), goz=self.goz)
                    continue
                bilgi = self._kaynak_penceresi_oku(topla)
                neden = self._kaynak_uygun_degil(bilgi, alt_seviye)
                if neden:
                    self.log(f"Haritadaki kaynak atlandı ({neden}).", "BİLGİ")
                    if not self.eller.ekrani_geri_getir(once, kacin=(x, y), goz=self.goz):
                        self._bos_zemine_dokun(haric=self._pencere_alani(topla))
                    continue
                if bilgi["konum"]:
                    self._gonderilen_konumlar.add(bilgi["konum"])
                self._gonderilen_ekran.append((x, y))
                arazi = f" (ittifak arazisinde, [{bilgi['sahip']}])" if self.ittifak_etiketleri else ""
                self.log(f"Haritada Seviye {bilgi['seviye']} {self.hedef} bulundu{arazi}, aramadan toplanıyor...", "BAŞARILI")
                rastgele_bekle(0.6, 2.0, bilgi_ver=False)
                self.eller.insansi_tikla(merkez_x=topla["x"], merkez_y=topla["y"], genislik=topla.get("w", 0),
                                         yukseklik=topla.get("h", 0), standart_sapma=25)
                rastgele_bekle(2.0, 3.0)
                return True
        return False

    def _arama_ile_kaynak_bul(self):
        """Arama menüsüyle kaynak bulup Topla'ya basar (max_level'den min_level'e doğru iner).
        Dönüş: True = Topla'ya basıldı, "TEKRAR" = alternatif hedefe geçildi (döngü baştan), False = bitir."""
        # Arama menüsünü aç
        arama = self._arama_menusu_ac()
        if not arama:
            self._carpi_kapat()
            return False
        hedef_x, hedef_y = arama

        # Seviyeyi oku ve max_level'e ayarla (her kıtada; zaten doğruysa tıklamaz)
        self._seviye_ayarla(hedef_x, hedef_y)

        # Kaynak bul ve topla butonuna tıkla
        guncel_seviye = self.max_level
        max_deneme = (self.max_level - self.min_level) + 1
        if max_deneme < 1: max_deneme = 1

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
                return True
            self.log(f"Seviye {guncel_seviye} kaynak algılanamadı.", "UYARI")

        self.log("Tüm seviyeler denendi, kaynak bulunamadı.", "UYARI")
        if self.hedef_2:
            self.log(f"Alternatif hedefe ({self.hedef_2.upper()}) geçiliyor...", "BİLGİ")
            self.hedef = self.hedef_2
            self.hedef_2 = None  # Sadece bir kere değiştir
            self.seviye_ayarlandi = False  # Yeni kaynak için seviye sıfırlansın
            self._bos_zemine_dokun(haric=ARAMA_PANELI)  # arama panelini kapat
            return "TEKRAR"
        self._bos_zemine_dokun(haric=ARAMA_PANELI)
        return False

    def baslat(self, haritadan_devam=False):
        """Tüm boşta kıtaları art arda toplamaya gönderir. Kıta kalmayınca şehre döner.
        
        Akış:
        1. Haritaya geç (ilk sefer)
        2. Ekranda görünen uygun kaynağa dokun ya da arama menüsünü aç → Kaynak bul → Topla butonuna bas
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
                    self.eller.insansi_tikla(map_btn["x"], map_btn["y"], genislik=map_btn["w"], yukseklik=map_btn["h"],
                                             iskalama=True)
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

            # 2. ADIM: Kaynak bul ve Topla'ya bas. Ara sıra (ittifak tercihi açıksa her kıtada) önce ekranda görünen
            # kaynaklara bakılır, aramaya ancak yakında uygun kaynak yoksa geçilir (oyuncular ikisini de yapar).
            if not ((self.ittifak_etiketleri or random.random() < HARITADAN_SECME_OLASILIGI)
                    and self._haritadan_kaynak_sec()):
                bulundu = self._arama_ile_kaynak_bul()
                if bulundu == "TEKRAR":
                    continue
                if not bulundu:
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