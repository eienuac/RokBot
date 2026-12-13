import time
import math
import random

from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, log_normal_suresi, tepki_gecikmesi, oynat
from utils.aktiflik import Sayac
from utils.cooldown_tracker import CooldownTracker
from utils.scheduler import OyunZamanlayici
from tasks.rss import KaynakToplayici
from tasks.scout import KesifciGorevi
from tasks.training import EgitimGorevi
from tasks.build import BinaGorevi
from tasks.barbar import BarbarAvcisi
from tasks.hospital import HastaneGorevi
from tasks.character_switch import KarakterGorevi
from tasks.gezinme import Gezinme
from tasks.gelisim import Gelisim
from utils.navigation import sehre_don_garanti, kapatma_butonu_bul
import os
import json

# Varsayılan bina koordinatları (1920x1080)
VARSAYILAN_BINA_KOORD = {
    "kisla":    [400, 246],
    "okculuk":  [461, 304],
    "suvari":   [728, 384],
    "kusatma":  [868, 462],
    "hastane":  [559, 160],
    "akademi":  [600, 300],
    "belediye": [960, 540],
}

VARSAYILAN_COOLDOWN = {
    "rss_dk":      60,
    "egitim_dk":   22,  # her bekleme için ayrıca oynatılır (_cooldown_sn)
    "bina_dk":     180,
    "karakter_dk": 90,
    "mola_dk":     45,
    "gorev_dk":    240,
    "hastane_dk":  15,
    "barbar_dk":   20, # AP kontrol sıklığı (dakika)
    "kesif_dk":    15, # Keşifçi kontrol sıklığı (dakika)
}


class BotMotoru:
    def __init__(self, ayarlar):
        self.ayarlar = ayarlar
        self.port = str(ayarlar.get("port", "5555"))
        self.hesap_adi = ayarlar.get("name", "Bilinmeyen Hesap")
        from vision.screen_reader import EkranOkuyucu
        from core.adb_client import EmulatorBaglantisi
        self.goz = EkranOkuyucu(port=self.port)
        self.eller = EmulatorBaglantisi(port=self.port)
        self.eller.goz = self.goz  # ıskalamanın sonucunu görmek için
        self.tracker = CooldownTracker(self.port)
        self.zamanlayici = OyunZamanlayici(self.port)

    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket=f"{self.hesap_adi} ({self.port})")

    def _cooldown_sn(self, anahtar):
        """Bekleme süresi (sn): ayardaki dakika x oynama çarpanı. Çarpan her bakışta yeniden çekilmez
        (çekilirse döngü her baktığında yeni bir zar atar ve iş hep erken tarafta tetiklenir): bir bekleme
        süresi boyunca sabit kalır, süre dolunca yenisi çekilir. Çarpan sağa çarpık (log-normal)."""
        aktif = self.get_aktif_karakter_adi()
        dakika = None
        if aktif:
            char_cd = self.karakter_ayarlarini_yukle(aktif).get("cooldownlar", {})
            if anahtar in char_cd:
                dakika = char_cd[anahtar]
        if dakika is None:
            dakika = self.ayarlar.get("cooldownlar", {}).get(anahtar, VARSAYILAN_COOLDOWN.get(anahtar, 60))
        onbellek = self.__dict__.setdefault("_cd_carpan", {})
        simdi = time.time()
        anahtar_k = (aktif, anahtar)
        kayit = onbellek.get(anahtar_k)
        if not kayit or simdi - kayit[1] > dakika * 60 * kayit[0]:
            kayit = (min(1.6, max(0.7, random.lognormvariate(0, 0.17))), simdi)
            onbellek[anahtar_k] = kayit
        return int(dakika * 60 * kayit[0])

    @staticmethod
    def _gec_fark(karakter, anahtar, zaman, olasilik=0.15):
        """Bitişi bilinen bir işin oyuncu tarafından ne zaman fark edileceği. Aynı iş (karakter, anahtar, zaman)
        için hep aynı sonucu verir: döngü her baktığında fikir değiştirmez. Çoğu zaman zaman olduğu gibi,
        ara sıra 8-60 dk geç."""
        if not zaman:
            return zaman
        r = random.Random(f"gec-{karakter}-{anahtar}-{int(zaman)}")
        if r.random() >= olasilik:
            return zaman
        return zaman + min(90.0, 8 + r.lognormvariate(math.log(15), 0.7)) * 60

    def _bina_kalan_sn(self):
        """Bina görevine kalan süre. Tüm inşaatçılar doluysa ilk boşalacak inşaatçının bitiş zamanını
        (süre + 5-10 dk pay) bekler; bilinmiyorsa normal bina beklemesini kullanır."""
        ad = self.get_aktif_karakter_adi()
        sonraki = self._gec_fark(ad, "insaat", self.karakter_ayarlarini_yukle(ad).get("insaat_sonraki_kontrol"))
        if sonraki:
            return max(0, sonraki - time.time())
        return self.tracker.kalan_sure_sn("bina", self._cooldown_sn("bina_dk"))

    def _egitim_kalan_sn(self):
        """Eğitim görevine kalan süre: Q menüsünden okunan ilk biten eğitimin zamanı (bu karakter için),
        yoksa normal eğitim beklemesi."""
        sonraki = self.karakter_ayarlarini_yukle(self.get_aktif_karakter_adi()).get("egitim_sonraki_kontrol")
        if sonraki:
            return max(0, sonraki - time.time())
        return self.tracker.kalan_sure_sn("egitim", self._cooldown_sn("egitim_dk"))

    def _rss_kalan_sn(self):
        """Toplama görevine kalan süre: Kıtalar penceresinden okunan ilk dönecek kıtanın zamanı (bu karakter için),
        yoksa normal toplama beklemesi."""
        sonraki = self.karakter_ayarlarini_yukle(self.get_aktif_karakter_adi()).get("rss_sonraki_kontrol")
        if sonraki:
            return max(0, sonraki - time.time())
        return self.tracker.kalan_sure_sn("rss", self._cooldown_sn("rss_dk"))

    def _akademi_kalan_sn(self):
        """Akademi görevine kalan süre: başlatılan araştırmanın bitişi ya da okunan kalan süre (bu karakter için).
        Kapsamdaki bütün araştırmalar bittiyse sonsuz; hiç bakılmadıysa hemen."""
        ad = self.get_aktif_karakter_adi()
        durum = self.karakter_ayarlarini_yukle(ad)
        if durum.get("akademi", {}).get("tamam"):
            return float("inf")
        sonraki = self._gec_fark(ad, "akademi", durum.get("akademi_sonraki_kontrol"))
        return max(0, sonraki - time.time()) if sonraki else 0

    def _sehir_kaynak_kalan_sn(self):
        """Şehir kaynak balonlarını toplamaya kalan süre (bu karakter için). Karakter ilk kez görülüyorsa
        rastgele bir ilk zaman kurulur; sonra her toplamadan sonra 3-8 saat arası rastgele (günde ~3-8 kez)."""
        from tasks.city_resources import sonraki_zaman
        ad = self.get_aktif_karakter_adi()
        sonraki = self.karakter_ayarlarini_yukle(ad).get("sehir_kaynak_sonraki")
        if not sonraki:
            sonraki = sonraki_zaman(ilk=True)
            self._karakter_ayari_yaz("sehir_kaynak_sonraki", sonraki)
        return max(0, sonraki - time.time())

    def _rss_suresi_bekleniyor(self):
        """Bu karakterde bütün kıtalar dışarıda ve dönüş zamanı biliniyorsa True (karakter döngüsü toplamayı beklemez)."""
        sonraki = self.karakter_ayarlarini_yukle(self.get_aktif_karakter_adi()).get("rss_sonraki_kontrol")
        return bool(sonraki and sonraki > time.time())

    def _egitim_suresi_bekleniyor(self):
        """Bu karakterde eğitimler sürüyor ve bitiş zamanı biliniyorsa True (karakter döngüsü eğitimi beklemez)."""
        sonraki = self.karakter_ayarlarini_yukle(self.get_aktif_karakter_adi()).get("egitim_sonraki_kontrol")
        return bool(sonraki and sonraki > time.time())

    def _oynanir(self, ad):
        """Kullanıcı bu karakterin oynanmasını kapatmadıysa True (char_state -> moduller.oynansin)."""
        return self.karakter_ayarlarini_yukle(ad).get("moduller", {}).get("oynansin", True) is not False

    def _oynanan_digerleri(self, aktif):
        """Aktif dışındaki, oynanması açık karakterler."""
        klasor = os.path.join("vision", "templates", "karakterler")
        try:
            adlar = [os.path.splitext(f)[0] for f in os.listdir(klasor) if f.lower().endswith(".png")]
        except Exception:
            return []
        return [ad for ad in adlar if ad != aktif and self._oynanir(ad)]

    def _diger_karakter_isi(self, aktif):
        """Diğer karakterlerden en erken işi olan: (karakter, kalan_sn). Eğitim bitişi ve kıta dönüşü bilinen
        karakterlere bakılır; bilinmeyenler sıradan karakter döngüsüyle ziyaret edilir. Yoksa None."""
        klasor = os.path.join("vision", "templates", "karakterler")
        try:
            adlar = [os.path.splitext(f)[0] for f in os.listdir(klasor) if f.lower().endswith(".png")]
        except Exception:
            return None
        moduller = self.ayarlar.get("moduller", {})
        simdi = time.time()
        en_iyi = None
        for ad in adlar:
            if ad == aktif or not self._oynanir(ad):
                continue
            durum = self.karakter_ayarlarini_yukle(ad)
            char_mod = durum.get("moduller", {})
            def acik(a): return bool(char_mod.get(a, False)) if a == "akademi_aktif" else char_mod.get(a, moduller.get(a, True))
            for anahtar, modul in (("egitim_sonraki_kontrol", "egitim_aktif"), ("rss_sonraki_kontrol", "rss_aktif"),
                                   ("akademi_sonraki_kontrol", "akademi_aktif")):
                zaman = durum.get(anahtar)
                if modul == "akademi_aktif" and durum.get("akademi", {}).get("tamam"):
                    continue
                if zaman and acik(modul):
                    # Öteki hesaba geçmeyi oyuncu daha sık unutur/erteler (%25)
                    kalan = self._gec_fark(ad, "gecis-" + anahtar, zaman, olasilik=0.25) - simdi
                    if en_iyi is None or kalan < en_iyi[1]:
                        en_iyi = (ad, kalan)
        return en_iyi

    def _bilinmeyen_karakterler(self, aktif):
        """Eğitim bitişi ya da kıta dönüşü bilinmeyen diğer karakterler (sıradan karakter döngüsüyle ziyaret edilir)."""
        klasor = os.path.join("vision", "templates", "karakterler")
        try:
            adlar = [os.path.splitext(f)[0] for f in os.listdir(klasor) if f.lower().endswith(".png")]
        except Exception:
            return []
        moduller = self.ayarlar.get("moduller", {})
        liste = []
        for ad in adlar:
            if ad == aktif or not self._oynanir(ad):
                continue
            durum = self.karakter_ayarlarini_yukle(ad)
            char_mod = durum.get("moduller", {})
            def acik(a): return char_mod.get(a, moduller.get(a, True))
            if (acik("egitim_aktif") and not durum.get("egitim_sonraki_kontrol")) or \
               (acik("rss_aktif") and not durum.get("rss_sonraki_kontrol")):
                liste.append(ad)
        return liste

    def _kaynak_hedefleri(self, hedef, hedef_2, rss_ayar):
        """Toplanacak kaynak türleri. "Türü ben seçerim" açıksa ayarlardaki türler; kapalıysa dönüşümlü
        (her seferinde bu karakterde bir önceki seferden farklı bir tür, yoksa bir başkası)."""
        if rss_ayar.get("tur_secimi", False):
            return hedef, hedef_2
        turler = ["gıda", "odun", "taş", "altın"]
        son = self.karakter_ayarlarini_yukle(self.get_aktif_karakter_adi()).get("son_kaynak")
        ana = random.choice([t for t in turler if t != son])
        yedek = random.choice([t for t in turler if t != ana])
        self._karakter_ayari_yaz("son_kaynak", ana)
        self.log(f"🔄 Kaynak türü dönüşümlü: bu sefer {ana} (bulunamazsa {yedek}).", "BİLGİ")
        return ana, yedek

    def _mola_oncesi_hazir_is_var(self):
        """Aktif karakterde süresi dolmuş eğitim veya toplama varsa True."""
        aktif = self.get_aktif_karakter_adi()
        char_mod = self.karakter_ayarlarini_yukle(aktif).get("moduller", {})
        moduller = self.ayarlar.get("moduller", {})
        def acik(a): return char_mod.get(a, moduller.get(a, True))
        return (acik("egitim_aktif") and self._egitim_kalan_sn() <= 0) or (acik("rss_aktif") and self._rss_kalan_sn() <= 0)

    def _toplama_raporlarini_oku(self, karakter, aralik_sn=2 * 3600):
        """Bu karakterin toplama raporlarını en fazla 2 saatte bir okuyup toplama_raporu_<port>.csv'ye ekler."""
        son = self.karakter_ayarlarini_yukle(karakter).get("rapor_son_okuma", 0)
        if time.time() - son < aralik_sn:
            return
        durum = self.karakter_ayarlarini_yukle(karakter)
        # Günde 1-2 kez SİSTEM postalarında oyunun uyarısı (üçüncü taraf yazılım / ceza) aranır
        sistem_zamani = time.time() >= durum.get("sistem_uyari_sonraki", 0)
        uyarilar = [] if sistem_zamani else None
        try:
            from utils.toplama_raporu import raporlari_oku
            sonuc = raporlari_oku(self.goz, self.eller, self.log, self.port, karakter, sistem_uyarilari=uyarilar)
            if sonuc is not None:
                self._karakter_ayari_yaz("rapor_son_okuma", time.time())
                if sistem_zamani:
                    self._karakter_ayari_yaz("sistem_uyari_sonraki", time.time() + random.uniform(10, 18) * 3600)
        except Exception as e:
            self.log(f"Toplama raporu okunurken hata: {e}", "HATA")
        if uyarilar:
            from utils.sistem_uyarisi import yeni_uyarilar
            yeniler, liste = yeni_uyarilar(uyarilar, durum.get("sistem_uyarilari_bildirilen"))
            self._karakter_ayari_yaz("sistem_uyarilari_bildirilen", liste)
            for u in yeniler:
                yas = "" if u["yas_saat"] is None else f" ({int(u['yas_saat'])} saat önce)"
                self.log(f"🚨 SİSTEM UYARISI ({karakter}): {u['baslik']} — {u['alt']}{yas}", "UYARI")
        self.kurtarma_kontrolu()

    def _unutkanlik(self, sonraki, is_adi):
        """Gerçek oyuncu her işi bittiği anda fark etmez: ara sıra (%12) 10-45 dk geç bakar.
        sonraki: işin bitiş zamanı (epoch) ya da None (bilinmiyor: dokunulmaz)."""
        if not sonraki or random.random() >= 0.15:
            return sonraki
        gecikme = min(90.0, 8 + random.lognormvariate(math.log(15), 0.7)) * 60
        self.log(f"🙈 Bu sefer {is_adi} {int(gecikme // 60)} dk geç fark edilecek (oyuncu hemen bakmadı).", "BİLGİ")
        return sonraki + gecikme

    def _karakter_ayari_yaz(self, anahtar, deger):
        aktif = self.get_aktif_karakter_adi()
        if not aktif:
            return
        dosya = f"char_state_{self.port}_{aktif}.json"
        try:
            veri = self.karakter_ayarlarini_yukle(aktif)
            veri[anahtar] = deger
            with open(dosya, 'w', encoding='utf-8') as f:
                json.dump(veri, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.log(f"Karakter ayarı yazılamadı ({anahtar}): {e}", "UYARI")

    def _bina_koord(self):
        return self.ayarlar.get("bina_koordinatlari", VARSAYILAN_BINA_KOORD)

    def _rss_ayarlari(self):
        return self.ayarlar.get("rss_ayarlari", {
            "hedef_kaynak": "gıda",
            "hedef_kaynak_2": "",
            "max_level": 5,
            "min_level": 2,
        })

    def ittifak_yardimi_kontrol_et(self):
        try:
            y, x = 680, 1880
            r, g, b = self.goz.piksel_rengi_al(x, y)
            if self.goz.renk_yakin_mi((r, g, b), (230, 0, 0), tolerans=40):
                self.log("🤝 İttifak yardımı talebi görüldü, basılıyor...", "SİSTEM")
                self.eller.insansi_tikla(merkez_x=1870, merkez_y=710, genislik=40, yukseklik=40)
                return True
        except:
            pass
        return False

    def ap_dolu_mu_kontrol(self):
        """AP dolum ikonunu kontrol eder (Barbar avı için)."""
        self.goz.ekran_goruntusu_al(force=True)
        sonuc = self.goz.ekranda_resim_bul("ap_dolum.png", threshold=0.75)
        return sonuc is not None

    def _uzun_bekleme_oncesi(self, sure_sn, uyku=False):
        """Uzun bekleme (derin uyku/mola) öncesi oyuncu telefonu bırakır: oyun arka plana alınır
        (oyun saatlerce ön planda girdisiz açık kalmaz). Gece uykusunda çoğu zaman oyun süreci de kapanır
        (telefon belleği boşaltır): sabah oyun baştan açılır. Kısa beklemelerde oyun açık kalır."""
        if sure_sn < 12 * 60 or random.random() >= 0.85:
            return
        kapat = uyku and sure_sn > 3 * 3600 and random.random() < 0.7
        if self.eller.oyunu_arka_plana_al(kapat=kapat):
            self._arka_planda = True
            self.log("Oyun kapatıldı (telefon bırakıldı)." if kapat else "Oyun arka plana alındı (telefon bırakıldı).",
                     "GİZLİ")

    def _oyuna_don(self):
        """Uzun beklemeden sonra oyun arka plandaysa açılır ve şehir yüklenene kadar beklenir."""
        if not getattr(self, "_arka_planda", False):
            return
        self._arka_planda = False
        # Ana ekranda simgeyi bulup basma süresi
        time.sleep(log_normal_suresi(1.0, 4.0))
        self.oyunu_yeniden_ac(max_bekleme_sn=180, sebep="Oyuna dönülüyor (arka plandan açılıyor)...")

    def oyunu_yeniden_ac(self, max_bekleme_sn=120, sebep=None):
        """Oyunu başlatır ve şehir görünene kadar bekler (girişteki danışman pencerelerini geçer)."""
        import time
        if sebep:
            self.log(sebep, "BİLGİ")
        else:
            self.log("Kurtarma Protokolü: Oyun ön planda değil (kapanmış ya da başka uygulama açık), oyun açılıyor...", "UYARI")
        self.eller.oyunu_ac()
        baslangic = time.time()
        while time.time() - baslangic < max_bekleme_sn:
            time.sleep(oynat(4))
            if self.eller.oyun_on_planda_mi() is False:
                self.eller.oyunu_ac()  # Açılış sırasında başka uygulama öne geçtiyse tekrar dene
                continue
            if self.goz.sehirde_miyim():
                self.log("Kurtarma Protokolü: Oyun açıldı, şehir yüklendi.", "BAŞARILI")
                return True
            # Simgeden açınca LDPlayer kendi "Top-Up" reklamını gösterir: yalnızca sağ üstteki X'e basılır
            if self.goz.ekranda_resim_bul("gezinme/ld_topup_baslik.png", threshold=0.85, force=True):
                carpi = self.goz.ekranda_resim_bul("gezinme/ld_topup_kapat.png", threshold=0.85, force=True)
                if carpi and carpi["x"] > 1300 and carpi["y"] < 300:
                    time.sleep(log_normal_suresi(0.8, 2.5))
                    self.eller.insansi_tikla(carpi["x"], carpi["y"], genislik=20, yukseklik=20)
                continue
            devam = self.goz.ekranda_resim_bul("danisman_devam_ok.png", threshold=0.9, force=True)
            if devam:
                self.eller.insansi_tikla(merkez_x=devam["x"], merkez_y=devam["y"], genislik=20, yukseklik=20)
        self.log(f"Kurtarma Protokolü: Oyun {max_bekleme_sn} sn içinde şehre yüklenemedi.", "HATA")
        return False

    def _ag_baglantisi_kontrol(self, max_bekleme_sn=90):
        """Bağlantı kesildi penceresi açıksa ONAYLA'ya basar ve şehir yüklenene kadar bekler.
        Pencere yoksa False, şehir yüklendiyse True döner."""
        import random
        import time
        if not (self.goz.ekranda_resim_bul("ag_baglanti_kesildi.png", threshold=0.8, force=True)
                or self.goz.ekranda_resim_bul("ag_onayla_butonu.png", threshold=0.85, force=True)):
            return False
        self.log("Kurtarma Protokolü: 'Ağ bağlantısı kesildi' penceresi açık, ONAYLA'ya basılıyor...", "UYARI")
        baslangic = time.time()
        while time.time() - baslangic < max_bekleme_sn:
            self.goz.ekran_goruntusu_al(force=True)
            onayla = self.goz.ekranda_resim_bul("ag_onayla_butonu.png", threshold=0.85, force=True)
            if onayla:
                self.eller.insansi_tikla(onayla["x"], onayla["y"], genislik=120, yukseklik=30)
                time.sleep(random.uniform(5.0, 6.0))
                continue
            if self.goz.ekranda_resim_bul("map_butonu_new.png", threshold=0.70, force=True) is not None:
                self.log("Kurtarma Protokolü: Yeniden bağlanıldı, şehir yüklendi.", "BAŞARILI")
                return True
            devam = self.goz.ekranda_resim_bul("danisman_devam_ok.png", threshold=0.9, force=True)
            if devam:
                self.eller.insansi_tikla(merkez_x=devam["x"], merkez_y=devam["y"], genislik=20, yukseklik=20)
            time.sleep(oynat(3))
        self.log("Kurtarma Protokolü: Yeniden bağlandıktan sonra şehir doğrulanamadı.", "HATA")
        return False

    def kurtarma_kontrolu(self):
        self.goz.ekran_goruntusu_al(force=True)
        # Kullanıcı kuralı: map_butonu_new.png varsa şehirdeyiz, yoksa mapteyiz (veya bugdayız).
        sehir_var = self.goz.ekranda_resim_bul("map_butonu_new.png", threshold=0.70) is not None
        
        if sehir_var:
            self.log("Kurtarma Protokolü: map_butonu_new.png görüldü, ŞEHİRDEYİZ.", "BAŞARILI")
            return
            
        import random
        import time

        # Oyun ön planda değilse (çökmüş / reklam mağazayı açmış) körlemesine tıklama, oyunu aç
        if self.eller.oyun_on_planda_mi() is False:
            self.oyunu_yeniden_ac()
            if self.goz.ekranda_resim_bul("map_butonu_new.png", threshold=0.70, force=True) is not None:
                return

        # "Ağ bağlantısı kesildi" penceresi (genelde uzun moladan sonra): ONAYLA'ya bas, yeniden bağlanmasını bekle
        if self._ag_baglantisi_kontrol():
            return

        harita_butonu = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.70)
        
        if harita_butonu:
            self.log("Kurtarma Protokolü: sehir_butonu_new.png görüldü, MAP'TEYİZ. Şehre dönülüyor...", "UYARI")
            self.eller.insansi_tikla(harita_butonu["x"], harita_butonu["y"], genislik=harita_butonu.get("w", 40), yukseklik=harita_butonu.get("h", 40))
            # Animasyonun (bulutların) bitip şehrin tamamen yüklenmesi için yeterince bekle
            time.sleep(random.uniform(4.0, 5.0))
        else:
            self.log("Kurtarma Protokolü: Harita/Şehir butonu bulunamadı. MENÜDE varsayılıyor...", "UYARI")
            self.log("Güvenlik amacıyla önce boşluğa tıklanıyor...", "EYLEM")
            self.eller.insansi_tikla(random.randint(50, 150), random.randint(150, 250))
            time.sleep(oynat(1.0))
            
            self.log("Sol alt varsayılan butona tıklanıyor (X:85, Y:995)...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=85, merkez_y=995, genislik=40, yukseklik=40)
            time.sleep(random.uniform(4.0, 5.0))
            
        self.goz.ekran_goruntusu_al(force=True)
        # force=True eklendi çünkü önceki durumlardan kalan "bulunamadı" cache'ini atlaması gerekiyor
        if self.goz.ekranda_resim_bul("map_butonu_new.png", threshold=0.70, force=True) is not None:
            self.log("Kurtarma Protokolü: Tıklama sonrası şehir doğrulandı.", "BAŞARILI")
            return
        else:
            self.log("Kurtarma Protokolü: Tıklama işe yaramadı, açık menü aranıyor...", "HATA")
            # Açık menü kalmış olma ihtimaline karşı eski çarpı kapatma mantığı
            for i in range(3):
                # Çarpısı olmayan onay penceresi (ör. yarıda kalmış "Karakter Girişi"): arkadaki pencerelerin X'i
                # bu pencere açıkken işe yaramaz, önce HAYIR ile iptal et
                hayir = self.goz.ekranda_resim_bul("karakter_hayir_butonu.png", threshold=0.8, force=True)
                if hayir:
                    self.log(f"Onay penceresi açık kalmış, HAYIR'a basılıyor (Adım {i+1})...", "EYLEM")
                    self.eller.insansi_tikla(hayir["x"], hayir["y"])
                    time.sleep(oynat(1.5))
                    continue
                # force=True: Önceki adımlarda bulunamayan butonlar 25sn soğumaya girer, kurtarma sırasında bunu atla
                # Çarpı, kapat ve templates/kapatma/ klasöründeki tüm X'ler (teklif pencereleri vb.)
                carpi = kapatma_butonu_bul(self.goz, threshold=0.7)

                if carpi:
                    self.log(f"Çarpı/Kapat bulundu, basılıyor (Adım {i+1})...", "EYLEM")
                    self.eller.insansi_tikla(carpi["x"], carpi["y"])
                    time.sleep(oynat(1.5))
                else:
                    geri = self.goz.ekranda_resim_bul("geri_butonu.png", threshold=0.7, force=True)
                    if geri:
                        self.log(f"Geri butonu bulundu, basılıyor (Adım {i+1})...", "EYLEM")
                        self.eller.insansi_tikla(geri["x"], geri["y"])
                        time.sleep(oynat(1.5))
                    else:
                        self.log("Açık menü de bulunamadı. Boşluğa tıklanıyor...", "EYLEM")
                        import random
                        self.eller.insansi_tikla(random.randint(300, 800), random.randint(300, 600), genislik=100, yukseklik=100)
                        time.sleep(oynat(1.2))
                
                # Her tıklama sonrası şehir ekranına (veya haritaya) dönüp dönmediğimizi kontrol et
                if self.goz.ekranda_resim_bul("map_butonu_new.png", threshold=0.70, force=True) is not None:
                    self.log("Kurtarma Protokolü: Menü kapatıldıktan sonra şehir doğrulandı.", "BAŞARILI")
                    return
                harita_btn = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.70, force=True)
                if harita_btn is not None:
                    self.log("Kurtarma Protokolü: Menüden çıkınca haritaya düşüldü, şehre dönülüyor...", "UYARI")
                    self.eller.insansi_tikla(harita_btn["x"], harita_btn["y"])
                    time.sleep(oynat(2.5))
                    if self.goz.ekranda_resim_bul("map_butonu_new.png", threshold=0.70, force=True) is not None:
                        self.log("Kurtarma Protokolü: Harita üzerinden şehre dönüldü.", "BAŞARILI")
                        return

            # 3 denemede de şehir doğrulanamadı: sessizce bitirme, son bir garantili dönüş dene
            self.log("Kurtarma Protokolü: 3 denemede şehre dönülemedi, son çare garantili dönüş deneniyor...", "UYARI")
            if not sehre_don_garanti(self.eller, self.goz, self.log):
                self.log("Kurtarma Protokolü: Şehir doğrulanamadı! Bot bir sonraki görevde tekrar deneyecek.", "HATA")

    def get_aktif_karakter_adi(self):
        state_dosyasi = f"character_state_{self.port}.json"
        if os.path.exists(state_dosyasi):
            try:
                with open(state_dosyasi, 'r', encoding='utf-8') as f:
                    return json.load(f).get("aktif_karakter")
            except:
                pass
        return None

    def pp_ile_karakteri_dogrula(self):
        """Sol üstteki profil resminden aktif karakteri bulur; kayıttakinden farklıysa kaydı düzeltir
        (yoksa bot yanlış karakterin profiliyle - barbar seviyesi, modüller - çalışıyor)."""
        try:
            kg = KarakterGorevi(port=self.port, goz=self.goz, eller=self.eller)
            isim, skor = kg.pp_ile_karakter_bul(ekran=self.goz.ekran_goruntusu_al())
            if not isim:
                return
            kayitli = self.get_aktif_karakter_adi()
            if isim != kayitli:
                self.log(f"Sol üstteki profil resmi '{isim}' karakterini gösteriyor (kayıtta '{kayitli}' yazıyordu), profil düzeltildi.", "UYARI")
                liste = [os.path.splitext(k)[0] for k in kg.karakter_listesi_al()]
                kg.state_kaydet(liste.index(isim) if isim in liste else 0, isim)
        except Exception as e:
            self.log(f"Profil resminden karakter tespiti yapılamadı: {e}", "UYARI")

    def karakter_ayarlarini_yukle(self, karakter_adi):
        if not karakter_adi: return {}
        dosya = f"char_state_{self.port}_{karakter_adi}.json"
        if os.path.exists(dosya):
            try:
                with open(dosya, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {}

    def calistir(self, stop_event=None):
        self.stop_event = stop_event  # uzun görevler (Sefer) durdurma isteğini görsün
        if not self.ayarlar:
            return

        moduller = self.ayarlar.get("moduller", {})
        rss_ayar = self._rss_ayarlari()
        hedef = rss_ayar.get("hedef_kaynak", "gıda")
        hedef_2 = rss_ayar.get("hedef_kaynak_2", "")
        # Eski ayarlar için uyumluluk
        if "toplama_ayarlari" in self.ayarlar:
            hedef = self.ayarlar["toplama_ayarlari"].get("hedef_kaynak", hedef)
            hedef_2 = self.ayarlar["toplama_ayarlari"].get("hedef_kaynak_2", hedef_2)

        self.log(f"Motor ateşlendi! (Rastgele Cooldown Modu) Ana hedef: {hedef.upper()}")
        
        # Kullanıcının "Başlat" butonuna basması, botun 'hemen çalışması' istendiği anlamına gelir.
        # Bu yüzden diskteki eski cooldown verilerini sıfırlıyoruz.
        self.tracker.veriler.clear()
        self.tracker._kaydet()
        self.log("Başlangıç tetiklemesi yapıldı, görevler sıfırlandı, hemen başlanıyor...", "SİSTEM")
        self.zamanlayici.elle_baslatildi()
        # Karakter başına günlük aktif/oturum süresi (panelde gösterilir)
        self.sayac = Sayac(self.port)
        self.sayac.ilerlet(self.get_aktif_karakter_adi(), True)

        # Karakter döngüsü: Geçilen karakterde yapılan görevler. Toplama ve eğitim yapılmadan karakter değiştirilmez.
        karakterde_yapilanlar = set()
        mola_oncesi_tur = False

        try:
            while not (stop_event and stop_event.is_set()):

                # Mola vakti geldiğinde hazır eğitim/toplama varsa önce onlar yapılır (oyuncu yatmadan askerini basar)
                if not mola_oncesi_tur and self.zamanlayici.mola_zamani_geldi_mi() and self._mola_oncesi_hazir_is_var():
                    mola_oncesi_tur = True
                    self.log("Mola vakti geldi ama hazır eğitim/toplama var, önce onlar yapılıyor...", "SİSTEM")
                elif self.zamanlayici.mola_kontrol():
                    mola_oncesi_tur = False
                    self.log("💤 Mola zamanı, oyuncu gibi ara veriliyor...", "SİSTEM")
                    
                    # Anti-Cheat: Mola sırasında Persistent ADB shell'i kapat (uzun ömürlü process izini yok et)
                    if hasattr(self.eller, 'persistent_shell') and self.eller.persistent_shell:
                        self.eller.persistent_shell.close()
                        self.log("Mola modu: Persistent Shell kapatıldı.", "GİZLİ")
                        
                    self.sayac.ilerlet(self.get_aktif_karakter_adi(), False)
                    pencere = self.zamanlayici.aktif_pencere()
                    self._uzun_bekleme_oncesi(self.zamanlayici.mola_bitis_zamani - time.time(),
                                              uyku=bool(pencere and pencere[2] == "uyku"))
                    self.zamanlayici.bekle_gerekiyorsa(stop_event)
                    self.sayac.ilerlet(self.get_aktif_karakter_adi(), True)
                    if stop_event and stop_event.is_set(): break
                    self.log("☀️ Mola bitti, oyuna geri dönülüyor!", "SİSTEM")
                    self._oyuna_don()
                    continue

                # --- Karakter tespiti ve Modüller ---
                self.pp_ile_karakteri_dogrula()
                aktif_karakter = self.get_aktif_karakter_adi()
                char_state = self.karakter_ayarlarini_yukle(aktif_karakter)
                char_mod = char_state.get("moduller", {})
                # Kullanıcı bu karakterin oynanmasını kapattıysa: hiçbir iş yapılmaz, oynanan başka karaktere geçilir
                kapali_karakter = bool(aktif_karakter) and not self._oynanir(aktif_karakter) and bool(self._oynanan_digerleri(aktif_karakter))
                if kapali_karakter and getattr(self, "_kapali_bildirilen", None) != aktif_karakter:
                    self.log(f"⛔ {aktif_karakter} oynanmıyor (kapatıldı), başka karaktere geçilecek.", "UYARI")
                    self._kapali_bildirilen = aktif_karakter
                elif aktif_karakter and not kapali_karakter and not self._oynanir(aktif_karakter) and getattr(self, "_kapali_bildirilen", None) != aktif_karakter:
                    self.log(f"⚠️ {aktif_karakter} kapalı ama oynanması açık başka karakter yok; bu karakterle devam ediliyor.", "UYARI")
                    self._kapali_bildirilen = aktif_karakter

                def mod_aktif(anahtar, varsayilan=True):
                    if kapali_karakter:
                        return anahtar == "karakter_dongusu"
                    # Anti-Cheat: yorgunluk_aktif varsayılan True (eski: GUI'den geliyordu)
                    if anahtar == "yorgunluk_aktif":
                        varsayilan = True
                    if anahtar == "akademi_aktif":
                        # Karakter başına seçilir: genel ayar (arayüzde o an seçili karakterin kutusu) devralınmaz
                        return bool(char_mod.get(anahtar, False))
                    return char_mod.get(anahtar, moduller.get(anahtar, varsayilan))

                def diger_hazir():
                    """Başka bir karakterde işi (eğitim/kıta) hazır olan karakter varsa (ad, kalan_sn)."""
                    if not mod_aktif("karakter_dongusu", False):
                        return None
                    d = self._diger_karakter_isi(aktif_karakter)
                    return d if d and d[1] <= 0 else None

                def karakter_gecisi_hazir():
                    """Döngü açık, bekleme dolmuş ve bu karakterde toplama + eğitim yapılmışsa True.
                    Başka karakterin işi hazırsa, bu karakterde hazır iş kalmadığı anda (bekleme beklenmeden) True."""
                    if kapali_karakter:
                        # Geçiş başarısız olursa her döngüde yeniden denenmesin: en az 2 dk ara
                        return self.tracker.hazir_mi("karakter", 120)
                    if diger_hazir() and not self._mola_oncesi_hazir_is_var():
                        return True
                    if not (mod_aktif("karakter_dongusu", False) and self.tracker.hazir_mi("karakter", self._cooldown_sn("karakter_dk"))):
                        return False
                    # Diğer bütün karakterlerin eğitim/kıta zamanı biliniyorsa boşuna geçilmez: zamanı gelince hedefli geçilir
                    if not self._bilinmeyen_karakterler(aktif_karakter):
                        return False
                    gerekli = {g for g, m in (("rss", "rss_aktif"), ("egitim", "egitim_aktif")) if mod_aktif(m)}
                    if self._egitim_suresi_bekleniyor():
                        gerekli.discard("egitim")
                    if self._rss_suresi_bekleniyor():
                        gerekli.discard("rss")
                    return gerekli <= karakterde_yapilanlar

                # --- Hazırda Yapılacak Görev Var mı Kontrolü (Ekran görüntüsü almadan önce) ---
                gorev_hazir = False
                
                if mod_aktif("barbar_aktif", False) and self.tracker.hazir_mi("barbar", self._cooldown_sn("barbar_dk")):
                    gorev_hazir = True
                elif mod_aktif("rss_aktif") and self._rss_kalan_sn() <= 0:
                    gorev_hazir = True
                elif mod_aktif("egitim_aktif") and self._egitim_kalan_sn() <= 0:
                    gorev_hazir = True
                elif mod_aktif("bina_aktif", False) and self._bina_kalan_sn() <= 0:
                    gorev_hazir = True
                elif karakter_gecisi_hazir():
                    gorev_hazir = True
                elif mod_aktif("hastane_aktif") and self.tracker.hazir_mi(f"hastane_{aktif_karakter}", self._cooldown_sn("hastane_dk")):
                    gorev_hazir = True
                elif mod_aktif("akademi_aktif", False) and self._akademi_kalan_sn() <= 0:
                    gorev_hazir = True
                elif mod_aktif("gorev_aktif") and self.tracker.hazir_mi(f"gorev_{aktif_karakter}", self._cooldown_sn("gorev_dk")):
                    gorev_hazir = True
                elif mod_aktif("sehir_kaynak_aktif") and self._sehir_kaynak_kalan_sn() <= 0:
                    gorev_hazir = True
                elif mod_aktif("kesif_aktif") and self.tracker.hazir_mi("kesif", self._cooldown_sn("kesif_dk")):
                    gorev_hazir = True

                if not gorev_hazir:
                    min_bekleme = float('inf')
                    if mod_aktif("barbar_aktif", False): min_bekleme = min(min_bekleme, self.tracker.kalan_sure_sn("barbar", self._cooldown_sn("barbar_dk")))
                    if mod_aktif("rss_aktif"): min_bekleme = min(min_bekleme, self._rss_kalan_sn())
                    if mod_aktif("egitim_aktif"): min_bekleme = min(min_bekleme, self._egitim_kalan_sn())
                    if mod_aktif("bina_aktif", False): min_bekleme = min(min_bekleme, self._bina_kalan_sn())
                    # Toplama/eğitim bu karakterde yapılmadıysa karakter beklemesi uyandırmasın (onlar zaten kendi sürelerinde uyandırır)
                    if mod_aktif("karakter_dongusu", False) and self._bilinmeyen_karakterler(aktif_karakter) and ({g for g, m in (("rss", "rss_aktif"), ("egitim", "egitim_aktif")) if mod_aktif(m)} - ({"egitim"} if self._egitim_suresi_bekleniyor() else set()) - ({"rss"} if self._rss_suresi_bekleniyor() else set())) <= karakterde_yapilanlar:
                        min_bekleme = min(min_bekleme, self.tracker.kalan_sure_sn("karakter", self._cooldown_sn("karakter_dk")))
                    # Diğer karakterlerin bilinen eğitim/kıta zamanları: en erkenine uyan, o karaktere geç
                    if mod_aktif("karakter_dongusu", False):
                        diger = self._diger_karakter_isi(aktif_karakter)
                        if diger:
                            min_bekleme = min(min_bekleme, max(1, diger[1]))
                    if mod_aktif("hastane_aktif"): min_bekleme = min(min_bekleme, self.tracker.kalan_sure_sn(f"hastane_{aktif_karakter}", self._cooldown_sn("hastane_dk")))
                    if mod_aktif("akademi_aktif", False): min_bekleme = min(min_bekleme, self._akademi_kalan_sn())
                    if mod_aktif("sehir_kaynak_aktif"): min_bekleme = min(min_bekleme, self._sehir_kaynak_kalan_sn())
                    if mod_aktif("gorev_aktif"): min_bekleme = min(min_bekleme, self.tracker.kalan_sure_sn(f"gorev_{aktif_karakter}", self._cooldown_sn("gorev_dk")))
                    if mod_aktif("kesif_aktif"): min_bekleme = min(min_bekleme, self.tracker.kalan_sure_sn("kesif", self._cooldown_sn("kesif_dk")))
                    
                    if min_bekleme == float('inf') or min_bekleme <= 0:
                        min_bekleme = 60
                        
                    # Boşa bekleme yok: sıradaki iş hazır olur olmaz uyan (yalnızca birkaç saniyelik doğal rastgelelik)
                    # Çoğu zaman iş hazır olur olmaz, arada biraz geç dönülür (telefona hemen bakmayan oyuncu)
                    bekleme = self.zamanlayici.uyanma_ayarla(min_bekleme + tepki_gecikmesi())

                    bekleme_dk = int(bekleme // 60)
                    bekleme_sn = int(bekleme % 60)
                    
                    self.log(f"Hazırda görev yok. Sıradaki görev gelene kadar ({bekleme_dk}dk {bekleme_sn}sn) derin uykuya geçiliyor...", "BİLGİ")
                    
                    # Anti-Cheat: Derin uyku sırasında Persistent ADB shell'i kapat
                    if hasattr(self.eller, 'persistent_shell') and self.eller.persistent_shell:
                        self.eller.persistent_shell.close()
                        self.log("Uyku modu: Persistent Shell kapatıldı.", "GİZLİ")
                        
                    self.sayac.ilerlet(aktif_karakter, False)
                    self._uzun_bekleme_oncesi(bekleme)
                    if stop_event:
                        if stop_event.wait(bekleme): break
                    else:
                        time.sleep(bekleme)
                    self.sayac.ilerlet(self.get_aktif_karakter_adi(), True)
                    self._oyuna_don()
                    continue

                self.sayac.ilerlet(aktif_karakter, True)
                if aktif_karakter:
                    self.log(f"👤 Aktif Karakter: {aktif_karakter.upper()}", "BİLGİ")

                # --- İlk Arayüz Temizliği (Hata önleme) ---
                self.goz.set_gorev_modu(True)
                try:
                    self.kurtarma_kontrolu()
                except Exception as e:
                    self.log(f"İlk arayüz temizliğinde hata oluştu: {e} — görevlere devam ediliyor.", "HATA")
                finally:
                    self.goz.set_gorev_modu(False)
                if stop_event and stop_event.is_set(): break

                # 1. KISA ARA (Mikro Mola / Dikkati Dağılma Simülasyonu)
                if mod_aktif("yorgunluk_aktif") and self.tracker.hazir_mi("mola", self._cooldown_sn("mola_dk")):
                    self.log(">>> GÖREV: Kısa Ara / Dikkati Dağıldı...", "SİSTEM")
                    self.dikkati_dagil(stop_event)
                    self.tracker.guncelle("mola")
                    self.goz.set_gorev_modu(True)
                    try:
                        self.kurtarma_kontrolu()
                    finally:
                        self.goz.set_gorev_modu(False)
                    if stop_event and stop_event.is_set(): break

                # 2. DİĞER GÖREVLERİN SIRASINI KARIŞTIR (Heuristic tespiti engellemek için)
                # Karakter değişimi karıştırılmaz, her zaman en sonda: önce bu karakterin görevleri yapılsın
                gorev_listesi = ["barbar_ve_rss", "egitim", "bina", "hastane", "gorev", "kesif", "akademi", "sehir_kaynak"]
                random.shuffle(gorev_listesi)
                
                # Anti-Cheat: Bazen tüm görevleri değil, sadece bir kısmını kontrol et
                # Gerçek oyuncular her girişte tüm görevleri kontrol etmez
                if random.random() < 0.25:
                    # %25 ihtimalle sadece 2-4 görev kontrol et
                    kontrol_sayisi = random.randint(2, 4)
                    gorev_listesi = gorev_listesi[:kontrol_sayisi]
                    # Süresi dolmuş eğitim/toplama kısmi kontrolde çoğu zaman yine yapılır, ara sıra (%30) bir sonraki
                    # tura kalır (oyuncu bu girişte onlara bakmadı; tur sonu beklemesinden sonra yapılır)
                    if mod_aktif("egitim_aktif") and self._egitim_kalan_sn() <= 0 and "egitim" not in gorev_listesi \
                            and random.random() < 0.7:
                        gorev_listesi.append("egitim")
                    if mod_aktif("rss_aktif") and self._rss_kalan_sn() <= 0 and "barbar_ve_rss" not in gorev_listesi \
                            and random.random() < 0.7:
                        gorev_listesi.append("barbar_ve_rss")
                    self.log(f"🔀 Bu döngüde kısmi kontrol: {', '.join(gorev_listesi)}", "BİLGİ")
                else:
                    self.log(f"🔀 Bu döngüdeki görev kontrol sırası: {', '.join(gorev_listesi)}", "BİLGİ")
                gorev_listesi.append("karakter")

                yeni_karaktere_gecildi = False
                for gorev_adi in gorev_listesi:
                    # Anti-Cheat: Görevler arası rastgele mikro-bekleme (burst pattern'i kır)
                    ara_bekleme = log_normal_suresi(2.0, 8.0)
                    # Görevler arasında ara sıra dalgınlık (görev adımlarının içinde yok: açık pencere beklemesin)
                    if mod_aktif("yorgunluk_aktif") and random.random() < 0.06:
                        ek = log_normal_suresi(15, 150)
                        self.log(f"Dalgınlık: oyuncu başka bir şeye baktı, +{int(ek)} sn.", "GİZLİ")
                        ara_bekleme += ek
                    if stop_event:
                        if stop_event.wait(ara_bekleme): break
                    else:
                        time.sleep(ara_bekleme)

                    self.goz.set_gorev_modu(True)
                    try:
                        if gorev_adi == "barbar_ve_rss":
                            barbar_calisti = False
                            if mod_aktif("barbar_aktif", False) and self.tracker.hazir_mi("barbar", self._cooldown_sn("barbar_dk")):
                                if self.ap_dolu_mu_kontrol():
                                    self.log(">>> GÖREV: Barbar Avlanma kontrol ediliyor (AP Dolu)...", "SİSTEM")
                                    
                                    def rss_tetikle():
                                        if mod_aktif("rss_aktif"):
                                            self.log(">>> Barbar ilk saldırı sonrası boşta kıtalar toplamaya gönderiliyor...", "SİSTEM")
                                            self._rss_gorevi_calistir(hedef, hedef_2, rss_ayar, stop_event)
                                            self.tracker.guncelle("rss")
                                            karakterde_yapilanlar.add("rss")
                                            
                                            # Barbar'ın caocao'yu görebilmesi için haritaya geçişi garantiye al
                                            if self.goz.sehirde_miyim():
                                                self.log("Şehirdeyiz, haritaya geçiş yapılıyor...", "EYLEM")
                                                map_btn = self.goz.ekranda_resim_bul("map_butonu.png", threshold=0.75)
                                                if map_btn:
                                                    self.eller.insansi_tikla(map_btn["x"], map_btn["y"], genislik=map_btn["w"], yukseklik=map_btn["h"])
                                                else:
                                                    self.eller.insansi_tikla(merkez_x=85, merkez_y=995, genislik=40, yukseklik=40)
                                                import time
                                                time.sleep(oynat(2.5))
                                            else:
                                                self.log("Zaten haritadayız, geçişe gerek yok.", "BİLGİ")

                                    # Karakterin kendi barbar seviyesi varsa o kullanılır, yoksa hesap ayarı
                                    barbar_level = char_state.get("barbar_level", self.ayarlar.get("barbar_level", 6))
                                    barbar = BarbarAvcisi(port=self.port, stop_event=stop_event, goz=self.goz, eller=self.eller, hedef_level=barbar_level, rss_callback=rss_tetikle)
                                    barbar_calisti = barbar.baslat()
                                    self.tracker.guncelle("barbar")
                                    self.kurtarma_kontrolu()
                                else:
                                    self.log("AP henüz dolu değil, barbar avı erteleniyor.", "BİLGİ")
                                    self.tracker.guncelle("barbar")

                            # Eğer Barbar çalışmadıysa (aktif değilse veya AP dolu değilse), RSS'i normal cooldown'ına göre çalıştır
                            if not barbar_calisti and mod_aktif("rss_aktif") and self._rss_kalan_sn() <= 0:
                                self.log(">>> GÖREV: Kaynak Toplama başlıyor...", "SİSTEM")
                                self._rss_gorevi_calistir(hedef, hedef_2, rss_ayar, stop_event)
                                self.tracker.guncelle("rss")
                                karakterde_yapilanlar.add("rss")
                                self.log(f"Kaynak Toplama tamamlandı. Sonraki: {int(self._rss_kalan_sn())//60} dk sonra.", "UYARI")
                                self.kurtarma_kontrolu()

                        elif gorev_adi == "egitim":
                            if mod_aktif("egitim_aktif") and self._egitim_kalan_sn() <= 0:
                                self.log(">>> GÖREV: Asker Eğitimi başlıyor...", "SİSTEM")
                                egitim = EgitimGorevi(
                                    port=self.port, stop_event=stop_event,
                                    goz=self.goz, eller=self.eller,
                                    bina_koordinatlari=self._bina_koord()
                                )
                                egitim.baslat()
                                self.tracker.guncelle("egitim")
                                self._karakter_ayari_yaz("egitim_sonraki_kontrol", self._unutkanlik(egitim.sonraki_kontrol, "eğitimin bittiği"))
                                karakterde_yapilanlar.add("egitim")
                                if self.karakter_ayarlarini_yukle(aktif_karakter).get("rss_asker_yok"):
                                    # Kıta sırası asker olmadığı için boştu: eğitimden çıkan askerler hemen toplamaya gitsin
                                    self._karakter_ayari_yaz("rss_asker_yok", False)
                                    self._karakter_ayari_yaz("rss_sonraki_kontrol", time.time())
                                    self.tracker.sifirla("rss")
                                    self.log("Boş kıta sırası askersizlikten bekliyordu, eğitimden çıkan askerler gönderilecek.", "BİLGİ")
                                self.log(f"Asker Eğitimi tamamlandı. Sonraki: {int(self._egitim_kalan_sn())//60} dk sonra.", "UYARI")
                                self.kurtarma_kontrolu()

                        elif gorev_adi == "bina":
                            if mod_aktif("bina_aktif", False) and self._bina_kalan_sn() <= 0:
                                self.log(">>> GÖREV: Bina Yükseltme başlıyor...", "SİSTEM")
                                bina = BinaGorevi(
                                    port=self.port, stop_event=stop_event,
                                    karakter_adi=aktif_karakter, goz=self.goz, eller=self.eller,
                                    bina_koordinatlari=self._bina_koord()
                                )
                                bina.baslat()
                                self.tracker.guncelle("bina")
                                self.log(f"Bina Yükseltme tamamlandı. Sonraki: {int(self._bina_kalan_sn())//60} dk sonra.", "UYARI")
                                self.kurtarma_kontrolu()

                        elif gorev_adi == "karakter":
                            if karakter_gecisi_hazir():
                                # Karakterden ayrılmadan önce toplama raporlarını oku (posta karakter başına)
                                if mod_aktif("rapor_aktif"):
                                    self._toplama_raporlarini_oku(aktif_karakter)
                                self.log(">>> GÖREV: Karakter Değişimi başlıyor...", "SİSTEM")
                                onceki_karakter = self.get_aktif_karakter_adi()
                                self.sayac.ilerlet(onceki_karakter, True)
                                kg = KarakterGorevi(port=self.port, stop_event=stop_event, goz=self.goz, eller=self.eller)
                                hedef_karakter = diger_hazir()  # (toplama hedefi "hedef" değişkeniyle karışmasın)
                                if hedef_karakter:
                                    hedef_ad = hedef_karakter[0]
                                    self.log(f"{hedef_ad} karakterinde hazır iş var (eğitim/kıta), ona geçiliyor.", "BİLGİ")
                                else:
                                    # İşlerinin zamanı bilinmeyenlerden rastgele biri (sabit sırayla dönülmesin)
                                    bilinmeyen = self._bilinmeyen_karakterler(onceki_karakter)
                                    hedef_ad = random.choice(bilinmeyen) if bilinmeyen else None
                                # Şehir 45 sn'de tanınmasa bile EVET'e basıldıysa karakter değişmiştir (state güncellenir)
                                gecildi = kg.baslat(hedef=hedef_ad) or self.get_aktif_karakter_adi() != onceki_karakter
                                self.sayac.ilerlet(self.get_aktif_karakter_adi(), True)
                                self.tracker.guncelle("karakter")
                                if gecildi:
                                    yeni_karaktere_gecildi = True
                                    # Yeni karakterde toplama ve eğitim hemen yapılsın (bekleme süreleri port bazlı tutuluyor)
                                    karakterde_yapilanlar.clear()
                                    self.tracker.sifirla("rss")
                                    self.tracker.sifirla("egitim")
                                    self.log(f"Yeni karakter: {self.get_aktif_karakter_adi()} — toplama ve eğitim sıfırlandı.", "BİLGİ")
                                self.log(f"Karakter Değişimi tamamlandı. Sonraki: {self._cooldown_sn('karakter_dk')//60} dk sonra.", "UYARI")
                                self.kurtarma_kontrolu()

                        elif gorev_adi == "hastane":
                            if mod_aktif("hastane_aktif") and self.tracker.hazir_mi(f"hastane_{aktif_karakter}", self._cooldown_sn("hastane_dk")):
                                self.log(">>> GÖREV: Hastane Kontrolü başlıyor...", "SİSTEM")
                                hastane = HastaneGorevi(port=self.port, stop_event=stop_event, goz=self.goz, eller=self.eller)
                                hastane.baslat()
                                self.tracker.guncelle(f"hastane_{aktif_karakter}")
                                self.log(f"Hastane Kontrolü tamamlandı. Sonraki: {self._cooldown_sn('hastane_dk')//60} dk sonra.", "UYARI")
                                self.kurtarma_kontrolu()

                        elif gorev_adi == "akademi":
                            if mod_aktif("akademi_aktif", False) and self._akademi_kalan_sn() <= 0:
                                self.log(">>> GÖREV: Akademi Araştırması başlıyor...", "SİSTEM")
                                from tasks.academy import AkademiGorevi
                                akademi = AkademiGorevi(port=self.port, stop_event=stop_event, goz=self.goz, eller=self.eller,
                                                        durum=char_state.get("akademi"))
                                akademi.baslat()
                                akademi.durum["tamam"] = akademi.tamam
                                self._karakter_ayari_yaz("akademi", akademi.durum)
                                self._karakter_ayari_yaz("akademi_sonraki_kontrol", akademi.sonraki_kontrol)
                                self.kurtarma_kontrolu()

                        elif gorev_adi == "sehir_kaynak":
                            if mod_aktif("sehir_kaynak_aktif") and self._sehir_kaynak_kalan_sn() <= 0:
                                self.log(">>> GÖREV: Şehir Kaynakları başlıyor...", "SİSTEM")
                                from tasks.city_resources import SehirKaynakGorevi, sonraki_zaman
                                kaynak = SehirKaynakGorevi(port=self.port, stop_event=stop_event, goz=self.goz, eller=self.eller)
                                kaynak.baslat()
                                sonraki = sonraki_zaman()
                                self._karakter_ayari_yaz("sehir_kaynak_sonraki", sonraki)
                                self.log(f"Şehir kaynakları bitti. Sonraki: {time.strftime('%H:%M', time.localtime(sonraki))}.", "UYARI")
                                self.kurtarma_kontrolu()

                        elif gorev_adi == "gorev":
                            if mod_aktif("gorev_aktif") and self.tracker.hazir_mi(f"gorev_{aktif_karakter}", self._cooldown_sn("gorev_dk")):
                                self.log(">>> GÖREV: Görevleri Al başlıyor...", "SİSTEM")
                                from tasks.quest import GorevGorevi
                                gorev = GorevGorevi(port=self.port, stop_event=stop_event, goz=self.goz, eller=self.eller)
                                gorev.baslat()
                                self.tracker.guncelle(f"gorev_{aktif_karakter}")
                                self.log(f"Görevleri Alma tamamlandı. Sonraki: {self._cooldown_sn('gorev_dk')//60} dk sonra.", "UYARI")
                                self.kurtarma_kontrolu()

                        elif gorev_adi == "kesif":
                            if mod_aktif("kesif_aktif") and self.tracker.hazir_mi("kesif", self._cooldown_sn("kesif_dk")):
                                self.log(">>> GÖREV: Keşifçi Görevi başlıyor...", "SİSTEM")
                                kesif = KesifciGorevi(port=self.port, stop_event=stop_event, goz=self.goz, eller=self.eller)
                                kesif.baslat()
                                self.tracker.guncelle("kesif")
                                self.log(f"Keşifçi Görevi tamamlandı. Sonraki: {self._cooldown_sn('kesif_dk')//60} dk sonra.", "UYARI")
                                self.kurtarma_kontrolu()
                    except Exception as e:
                        # Tek bir görevdeki hata tüm botu durdurmasın: logla, ekranı kurtar, sıradaki göreve geç
                        self.log(f"'{gorev_adi}' görevinde hata oluştu: {e} — sıradaki göreve geçiliyor.", "HATA")
                        try:
                            self.kurtarma_kontrolu()
                        except Exception as e2:
                            self.log(f"Hata sonrası kurtarma da başarısız: {e2}", "HATA")
                    finally:
                        self.goz.set_gorev_modu(False)

                # 8b. HESAP GELİŞİMİ: VIP/Han ücretsiz sandıkları, toplama komutanlarını geliştirme
                if mod_aktif("gelisim_aktif") and not yeni_karaktere_gecildi:
                    self.goz.set_gorev_modu(True)
                    try:
                        self._gelisim_isleri()
                        self.kurtarma_kontrolu()
                    except Exception as e:
                        self.log(f"Hesap gelişimi sırasında hata oluştu: {e} — devam ediliyor.", "HATA")
                        try:
                            self.kurtarma_kontrolu()
                        except Exception:
                            pass
                    finally:
                        self.goz.set_gorev_modu(False)

                # 9. RASTGELE İNSANSI DAVRANIŞLAR (yeni karaktere geçildiyse önce onun hazır işleri yapılır)
                if mod_aktif("yorgunluk_aktif") and not yeni_karaktere_gecildi:
                    self.goz.set_gorev_modu(True)
                    try:
                        if random.random() < 0.5:
                            self.rastgele_ittifak_yardimi()
                        if random.random() < 0.15:
                            self.rastgele_davranis()
                        if random.random() < 0.05:
                            self.rastgele_menu_etkilesimi()
                        if random.random() < 0.04:
                            self.rastgele_profil_bak()
                        if random.random() < 0.06:
                            self.rastgele_sohbet_bak()
                        if random.random() < 0.03:
                            self.rastgele_mail_bak()
                        # Oyunun çiftlik dışı ekranları ve insan hatası (tasks/gezinme.py)
                        gez = Gezinme(self.goz, self.eller, self.log)
                        if random.random() < 0.04:
                            gez.komutan_bak()
                        if random.random() < 0.03:
                            gez.ogeler_bak()
                        if random.random() < 0.04:
                            gez.etkinlik_bak()
                        if random.random() < 0.04:
                            gez.yanlis_dugme()
                        self._posta_odulu_gerekirse(gez)
                        self.kurtarma_kontrolu()
                    except Exception as e:
                        self.log(f"İnsansı davranış sırasında hata oluştu: {e} — devam ediliyor.", "HATA")
                    finally:
                        self.goz.set_gorev_modu(False)

                # Anti-Cheat: Sabit 30sn yerine rastgele 45-180sn log-normal dağılım
                if yeni_karaktere_gecildi:
                    # Geçilen karakterde hazır eğitim/kıta var: boşa beklenmez, şehre bakınıp hemen başlanır
                    bekleme = log_normal_suresi(2, 8)
                    self.log(f"Yeni karaktere geçildi, {int(bekleme)} sn sonra işlerine bakılıyor...", "BİLGİ")
                else:
                    bekleme = log_normal_suresi(45, 180)
                    self.log(f"Tüm görevler kontrol edildi. {int(bekleme)} saniye bekleniyor...", "BİLGİ")
                if stop_event:
                    if stop_event.wait(bekleme): break
                else:
                    time.sleep(bekleme)

        except Exception as e:
            self.log(f"Kritik bir hata oluştu: {e}", "HATA")
        finally:
            if getattr(self, "sayac", None):
                self.sayac.ilerlet(None, False)

    def _rss_gorevi_calistir(self, hedef, hedef_2, rss_ayar, stop_event):
        hedef, hedef_2 = self._kaynak_hedefleri(hedef, hedef_2, rss_ayar)
        max_level = rss_ayar.get("max_level", 5)
        min_level = rss_ayar.get("min_level", 2)
        aktif_hedef = hedef
        aktif_hedef_2 = hedef_2
        # Dönüşümlü seçimde ana tür zaten rastgele: yer değiştirmek logla ve son_kaynak kaydıyla çelişirdi
        if rss_ayar.get("tur_secimi", False) and hedef_2 and random.random() < 0.5:
            aktif_hedef, aktif_hedef_2 = hedef_2, hedef

        rss = KaynakToplayici(
            port=self.port, hedef_kaynak=aktif_hedef, hedef_kaynak_2=aktif_hedef_2,
            stop_event=stop_event, goz=self.goz, eller=self.eller,
            max_level=max_level, min_level=min_level,
            ittifak_etiketi=rss_ayar.get("ittifak_etiketi", "")
        )
        # baslat() artık tüm kıtaları kendi içinde gönderiyor ve ilk kaynak biterse hedefler arasında geçiş yapıyor.
        sonuc = rss.baslat()
        # Kıtaların dönüş zamanı (biliniyorsa) bu karakterin toplama beklemesi olur
        self._karakter_ayari_yaz("rss_sonraki_kontrol", self._unutkanlik(rss.sonraki_kontrol, "kıtanın döndüğü"))
        self._karakter_ayari_yaz("rss_asker_yok", bool(getattr(rss, "asker_kalmadi", False)))

        self.log("Kaynak arama işlemi sona erdi.", "BİLGİ")

    def dikkati_dagil(self, stop_event=None):
        """Oyun açıkken başka bir şeyle ilgilenme: hiçbir yere dokunmadan bir süre beklenir.
        (Şehirde kaydırma yapılmaz: şehir kamerası kayarsa bina koordinatları bozulur.)
        Her uygun turda değil, yarı yarıya olur; süre çoğunlukla kısa, ara sıra uzun."""
        if random.random() < 0.45:
            return
        sure = log_normal_suresi(25, 240)
        self.log(f"--- DİKKAT DAĞILDI: {int(sure)} sn duraksama ---", "GİZLİ")
        if stop_event:
            stop_event.wait(sure)
        else:
            time.sleep(sure)

    # ============================================================
    # BOŞ ZAMAN DAVRANIŞLARI (oyuncu gibi amaçsız gezinme)
    # Her biri: yalnızca şablonla bulunan düğmelere basar, sonunda şehre döndüğünü garanti eder.
    # ============================================================
    def _sehre_don_gerekirse(self):
        if kapatma_butonu_bul(self.goz) or not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)

    def _rastgele_kaydir(self, merkez_x=960, merkez_y=560, uzunluk=(180, 450), sure=(350, 800), firlat=False):
        """Merkez etrafında rastgele bir noktadan rastgele yöne kaydırır (ekran kenarlarına taşmadan)."""
        import math
        x1 = int(min(1700, max(220, random.gauss(merkez_x, 130))))
        y1 = int(min(880, max(200, random.gauss(merkez_y, 90))))
        aci = random.uniform(0, 2 * math.pi)
        uz = random.randint(*uzunluk)
        x2 = int(min(1760, max(160, x1 + uz * math.cos(aci))))
        y2 = int(min(930, max(150, y1 + uz * math.sin(aci))))
        self.eller.insansi_kaydir(x1, y1, x2, y2, duration_ms=random.randint(*sure), firlat=firlat)

    def rastgele_davranis(self):
        """Şehirde biraz etrafa bakar, haritaya çıkıp gezinir, şehre döner.
        Harita->şehir dönüşü şehir kamerasını da varsayılan konuma getirir (bina koordinatları kaymaz)."""
        try:
            if not self.goz.sehirde_miyim():
                return
            # Harita düğmesi görünmüyorsa hiç başlanmaz: şehir kaydırılıp kamera kaymış halde bırakılmasın
            map_btn = self.goz.ekranda_resim_bul("map_butonu_new.png", threshold=0.75, force=True)
            if not map_btn:
                return
            self.log("İnsansı davranış: şehirde ve haritada etrafa bakılıyor...", "GİZLİ")
            for _ in range(random.randint(1, 3)):
                self._rastgele_kaydir()
                rastgele_bekle(0.8, 2.0)
            # Şehirde de ara sıra yakınlaştırıp geri uzaklaştırır (haritaya geçiş şehir kamerasını sıfırlar)
            if random.random() < 0.35:
                self._yakinlastir_bak()
            self.eller.insansi_tikla(map_btn["x"], map_btn["y"], genislik=35, yukseklik=35, iskalama=True)
            rastgele_bekle(2.5, 3.5)
            for _ in range(random.randint(1, 4)):
                # Haritada gezinirken çoğu zaman fırlatılır (şehir kamerası etkilenmez: dönüşte sıfırlanır)
                self._rastgele_kaydir(uzunluk=(200, 600), sure=(300, 700), firlat=random.random() < 0.6)
                rastgele_bekle(1.0, 3.0)
            if random.random() < 0.4:
                self._yakinlastir_bak(sehirde=False)
            sehir_btn = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.75, force=True)
            if sehir_btn:
                self.eller.insansi_tikla(sehir_btn["x"], sehir_btn["y"], genislik=35, yukseklik=35, iskalama=True)
                rastgele_bekle(2.5, 3.5)
        except Exception as e:
            self.log(f"Rastgele davranış hatası: {e}", "GİZLİ")
        finally:
            self._sehre_don_gerekirse()

    def _yakinlastir_bak(self, sehirde=True):
        """İki parmakla yakınlaştırıp/uzaklaştırıp biraz bakar, sonra yolun bir kısmı kadar geri döner.
        Şehirde: önce yakınlaştır (varsayılan görünüm en uzak hal; fazla uzaklaştırmak haritaya atlatır).
        Haritada: önce uzaklaştır (kendi şehrinin üstünde fazla yakınlaştırmak şehre sokar).
        Kamera tam eski haline dönmez: ardından gelen harita/şehir geçişi şehir kamerasını sıfırlar."""
        self.log("İnsansı davranış: yakınlaştırıp bakılıyor...", "GİZLİ")
        merkez = (random.gauss(960, 120), random.gauss(560, 80))
        araliklar = self.eller.insansi_yakinlastir(sehirde, merkez)
        if not araliklar:
            return
        if random.random() < 0.5:
            self._rastgele_kaydir(uzunluk=(120, 300), sure=(300, 600))
        rastgele_bekle(1.0, 3.0)
        self.eller.insansi_yakinlastir(not sehirde, merkez, araliklar, oran=random.uniform(0.6, 0.85))

    def rastgele_menu_etkilesimi(self):
        """Sağ alttaki menüyü açıp bir süre sonra kapatır."""
        self.log("İnsansı davranış: Menü etkileşimi...", "GİZLİ")
        try:
            menu_btn = self.goz.ekranda_resim_bul("sag_menu_butonu.png", threshold=0.7, force=True)
            if not menu_btn:
                return
            self.eller.insansi_tikla(menu_btn["x"], menu_btn["y"], genislik=30, yukseklik=40)
            rastgele_bekle(2.0, 4.0)
            menu_btn = self.goz.ekranda_resim_bul("sag_menu_butonu.png", threshold=0.7, force=True) or menu_btn
            self.eller.insansi_tikla(menu_btn["x"], menu_btn["y"], genislik=30, yukseklik=40)
            rastgele_bekle(1.5, 2.5)
        finally:
            self._sehre_don_gerekirse()

    def rastgele_profil_bak(self):
        """Profil penceresini açıp bakar, çarpıdan kapatır."""
        self.log("İnsansı davranış: Profil kontrolü...", "GİZLİ")
        try:
            if not self.goz.sehirde_miyim():
                return
            self.eller.insansi_tikla(75, 60, genislik=40, yukseklik=40)
            rastgele_bekle(3.0, 6.0)
            carpi = kapatma_butonu_bul(self.goz)
            if carpi:
                self.eller.insansi_tikla(carpi["x"], carpi["y"])
                rastgele_bekle(1.0, 2.0)
        finally:
            self._sehre_don_gerekirse()

    def rastgele_sohbet_bak(self):
        """İttifak sohbetini açıp okur gibi yapar, kapatır."""
        self.log("İnsansı davranış: Sohbet kontrolü...", "GİZLİ")
        try:
            chat_btn = self.goz.ekranda_resim_bul("ittifak_sohbeti.png", threshold=0.7, force=True)
            if not chat_btn:
                self.log("Sohbet butonu bulunamadı, atlanıyor.", "GİZLİ")
                return
            self.eller.insansi_tikla(chat_btn["x"], chat_btn["y"], genislik=50, yukseklik=20)
            rastgele_bekle(4.0, 8.0)
            if random.random() < 0.6:
                self._rastgele_kaydir(merkez_x=700, merkez_y=560, uzunluk=(200, 350))
                rastgele_bekle(2.0, 4.0)
            kapat_btn = self.goz.ekranda_resim_bul("sohbet_kapat_butonu.png", threshold=0.7, force=True) \
                or kapatma_butonu_bul(self.goz)
            if kapat_btn:
                self.eller.insansi_tikla(kapat_btn["x"], kapat_btn["y"])
                rastgele_bekle(1.0, 2.0)
        finally:
            self._sehre_don_gerekirse()

    def rastgele_mail_bak(self):
        """Postayı açıp göz gezdirir, kapatır."""
        self.log("İnsansı davranış: Mail kontrolü...", "GİZLİ")
        try:
            posta = self.goz.ekranda_resim_bul("posta_butonu.png", threshold=0.8, force=True)
            if not posta:
                menu_btn = self.goz.ekranda_resim_bul("sag_menu_butonu.png", threshold=0.7, force=True)
                if not menu_btn:
                    return
                self.eller.insansi_tikla(menu_btn["x"], menu_btn["y"], genislik=30, yukseklik=40)
                rastgele_bekle(1.5, 2.5)
                posta = self.goz.ekranda_resim_bul("posta_butonu.png", threshold=0.8, force=True)
                if not posta:
                    return
            self.eller.insansi_tikla(posta["x"], posta["y"], genislik=40, yukseklik=40)
            rastgele_bekle(3.0, 5.0)
            if random.random() < 0.5:
                self._rastgele_kaydir(merkez_x=1270, merkez_y=560, uzunluk=(200, 400))
                rastgele_bekle(2.0, 4.0)
            carpi = kapatma_butonu_bul(self.goz)
            if carpi:
                self.eller.insansi_tikla(carpi["x"], carpi["y"])
                rastgele_bekle(1.5, 2.5)
        finally:
            self._sehre_don_gerekirse()

    def _posta_odulu_gerekirse(self, gez):
        """Posta ödüllerini karakter başına arada bir toplar: son toplamadan beri karakterin kendi
        (4-14 saat arası, her seferinde yeniden çekilen) süresi geçtiyse, o turda %35 olasılıkla."""
        ad = self.get_aktif_karakter_adi()
        durum = self.karakter_ayarlarini_yukle(ad)
        sonraki = durum.get("posta_odul_sonraki")
        if sonraki is None:  # ilk kez: rastgele bir zamanda
            self._karakter_ayari_yaz("posta_odul_sonraki", time.time() + random.uniform(0.3, 6) * 3600)
            return
        if time.time() < sonraki or random.random() >= 0.35:
            return
        gez.posta_odulleri_al()
        self._one_al("komutan_gelistir_sonraki", 0.5, 5)  # postadan Bilgi Kitabı/heykel gelmiş olabilir
        self._karakter_ayari_yaz("posta_odul_sonraki", time.time() + random.uniform(4, 14) * 3600)

    def _zamani_geldi(self, anahtar, ilk_saat, olasilik):
        """Karakter başına zamanlanmış iş: ilk kez görülürse rastgele bir zamana kurulur (False);
        zamanı geçtiyse o turda 'olasilik' ile True (insan her fırsatta hemen bakmaz)."""
        sonraki = self.karakter_ayarlarini_yukle(self.get_aktif_karakter_adi()).get(anahtar)
        if sonraki is None:
            self._karakter_ayari_yaz(anahtar, time.time() + random.uniform(*ilk_saat) * 3600)
            return False
        return time.time() >= sonraki and random.random() < olasilik

    def _one_al(self, anahtar, saat_a, saat_b):
        """Zamanlanmış bir işi öne çeker (yeni kaynak geldi: komutan geliştirmeye daha erken bakılır)."""
        durum = self.karakter_ayarlarini_yukle(self.get_aktif_karakter_adi())
        yeni = time.time() + random.uniform(saat_a, saat_b) * 3600
        if durum.get(anahtar) is None or durum[anahtar] > yeni:
            self._karakter_ayari_yaz(anahtar, yeni)

    def _gelisim_isleri(self):
        """VIP günlük sandığı (günde bir), Han'ın ücretsiz sandıkları (günde birkaç kez), toplama
        komutanlarını geliştirme (günde ~bir; sandıktan Bilgi Kitabı/heykel gelince öne çekilir), birlik teknolojisi
        bağışı (günde 2-3 kez), yeni binaların kurulması ve Sefer bölümleri."""
        gel = Gelisim(self.goz, self.eller, self.log)
        if self._zamani_geldi("vip_sandik_sonraki", (0.2, 5), 0.4):
            if gel.vip_sandigi_al():
                self._one_al("komutan_gelistir_sonraki", 0.3, 3)
            self._karakter_ayari_yaz("vip_sandik_sonraki", time.time() + random.uniform(16, 30) * 3600)
        if self._zamani_geldi("han_sandik_sonraki", (0.2, 4), 0.4):
            if gel.han_sandiklari_al():
                self._one_al("komutan_gelistir_sonraki", 0.3, 4)
            self._karakter_ayari_yaz("han_sandik_sonraki", time.time() + random.uniform(1.5, 7) * 3600)
        if self._zamani_geldi("komutan_gelistir_sonraki", (0.5, 8), 0.35):
            # Hesapta toplama komutanı (sahip olunan, "Toplama" etiketli) görülene kadar bütün komutanlar geliştirilir
            gel.toplama_komutanlarini_gelistir(hepsi=not self.karakter_ayarlarini_yukle(self.get_aktif_karakter_adi()).get("toplama_komutani_var"))
            if gel.toplama_komutani_goruldu:
                self._karakter_ayari_yaz("toplama_komutani_var", True)
            self._karakter_ayari_yaz("komutan_gelistir_sonraki", time.time() + random.uniform(14, 40) * 3600)
        # Birlik teknolojisi: subayın önerdiği teknolojiye kaynakla bağış (günde 2-3 kez, uzun aralıklarla)
        if self._zamani_geldi("birlik_bagis_sonraki", (0.3, 5), 0.4):
            gel.birlik_bagisi_yap(20)
            self._karakter_ayari_yaz("birlik_bagis_sonraki", time.time() + random.uniform(6, 11) * 3600)
        # Yeni binalar: çekiçte yeni bir kırmızı sayı belirince (Belediye Binası yükselince) hemen kurulur.
        # Her turda yalnızca rozete bakılır; kurulacak bina yokken görülen rozet saklanır, menü boşuna açılmaz.
        from tasks.yeni_bina import YeniBina
        yb = YeniBina(self.goz, self.eller, self.log, self.stop_event)
        onceki = self.karakter_ayarlarini_yukle(self.get_aktif_karakter_adi()).get("yeni_bina_bos_rozet")
        yb.kur(bos_imza=onceki)
        if yb.bos_imza != onceki:
            self._karakter_ayari_yaz("yeni_bina_bos_rozet", yb.bos_imza)
        # Sefer (PvE bölümleri): günde 1-3 kez birkaç bölüm; riskli bölüme gelinince ya da kaybedilince ertesi güne
        if self._zamani_geldi("sefer_sonraki", (0.3, 6), 0.4):
            from tasks.sefer import Sefer
            kazanilan, devam = Sefer(self.goz, self.eller, self.log, self.stop_event).oyna()
            saat = random.uniform(5, 12) if devam else random.uniform(18, 30)
            self._karakter_ayari_yaz("sefer_sonraki", time.time() + saat * 3600)
            if kazanilan:
                self._one_al("komutan_gelistir_sonraki", 0.5, 4)  # bölüm ödüllerinden Bilgi Kitabı gelir

    def rastgele_ittifak_yardimi(self):
        """Şehirde ittifak yardım eli görünüyorsa basar (gerçek oyuncular hep basar)."""
        el = self.goz.ekranda_resim_bul("help_hand.png", threshold=0.75, force=True)
        if el:
            self.log("🤝 İttifak yardımı veriliyor...", "GİZLİ")
            self.eller.insansi_tikla(el["x"], el["y"], genislik=30, yukseklik=30)
            rastgele_bekle(1.0, 2.0)
            self._sehre_don_gerekirse()
