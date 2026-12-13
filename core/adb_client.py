import math
import random
import subprocess
import os
import time
from utils.logger import log_yaz
from utils.humanizer import log_normal_suresi
from utils import dokunma

# Iskalama: yalnızca çağıranın güvenli dediği düğmelerde (iskalama=True) ve kaçırılan nokta düz zeminse.
# Elmas harcayan düğmelerin yanına asla gitmesin diye varsayılan kapalı.
ISKALAMA_OLASILIGI = 0.03

ADB_YOLU = r"C:\LDPlayer\LDPlayer9\adb.exe"
_SERILER = {}


def adb_seri(port, adb_yolu=ADB_YOLU):
    """Emülatörün adb adı. LDPlayer açılırken kendi adb sunucusunu başlatır ve emülatöre "emulator-<port-1>"
    adıyla zaten bağlıdır (her LDPlayer kullanıcısında olan bağlantı). Bot "adb connect 127.0.0.1:<port>" ile
    ikinci bir bağlantı açarsa emülatörün içinde (/proc/net/tcp6) fazladan bir adb bağlantısı görünür:
    o yüzden var olan bağlantı kullanılır, botun eskiden açtığı bağlantı kapatılır."""
    port = str(port)
    if port in _SERILER:
        return _SERILER[port]
    bayrak = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    emu = f"emulator-{int(port) - 1}"
    tcp = f"127.0.0.1:{port}"
    try:
        liste = subprocess.run([adb_yolu, "devices"], capture_output=True, text=True, timeout=15,
                               creationflags=bayrak).stdout
    except Exception:
        liste = ""
    satirlar = [l.split() for l in liste.splitlines()]
    if [emu, "device"] in [s[:2] for s in satirlar]:
        seri = emu
        if [tcp, "device"] in [s[:2] for s in satirlar]:
            subprocess.run([adb_yolu, "disconnect", tcp], capture_output=True, timeout=10, creationflags=bayrak)
    else:
        subprocess.run([adb_yolu, "connect", tcp], capture_output=True, timeout=15, creationflags=bayrak)
        seri = tcp
    _SERILER[port] = seri
    return seri


class EmulatorBaglantisi:
    def __init__(self, port):
        """
        Her bot instance'ı kendi portuna bağlanır.
        """
        self.port = str(port)
        # LDPlayer'ın kendi ADB'sinin tam yolu
        self.adb_yolu = ADB_YOLU
        self._seri = None  # adb adı yalnızca adb gerçekten kullanılacaksa öğrenilir (fare kipinde hiç)

        # Anti-Cheat: Lazy Shell — sadece komut anında açılır, 5sn boşta kalınca otomatik kapanır
        from core.persistent_adb import PersistentADB
        self.persistent_shell = PersistentADB(self.adb_yolu, self.port)

        # YENİ: Düşük seviye giriş yöneticisi
        from core.input_manager import InputManager
        self.input_manager = InputManager(self.adb_yolu, self.port, persistent_shell=self.persistent_shell)

        # Anti-Cheat: Son tıklama konumunu ve sayacını takip et (öğrenme etkisi simülasyonu)
        self._son_buton_id = None
        self._ayni_buton_sayaci = 0
        # Ekran okuyucu (ıskalamanın sonucunu görmek için); motor bağlar, yoksa ıskalama yapılmaz
        self.goz = None

    OYUN_PAKETI = "com.lilithgame.roc.gp"

    @property
    def seri(self):
        if self._seri is None:
            self._seri = adb_seri(self.port, self.adb_yolu)
            log_yaz(f"ADB: {self._seri} bağlantısı kullanılıyor.", "BAĞLANTI", etiket=self.port)
        return self._seri

    def adb_kabuk(self, komut, zaman_asimi=15):
        """Emülatörde tek seferlik shell komutu çalıştırır, çıktısını döner. Fare kipinde hiç kullanılmaz."""
        if self.input_manager.adbsiz:
            raise RuntimeError(f"Fare kipinde adb kullanılmaz: {komut.split()[0]}")
        sonuc = subprocess.run([self.adb_yolu, "-s", self.seri, "shell", komut],
                               capture_output=True, text=True, timeout=zaman_asimi,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return sonuc.stdout or ""

    # LDPlayer ana ekranı ve son uygulamalar ekranı (adb'siz "oyun önde mi" ve aç/kapat için)
    ANA_EKRAN = "gezinme/ana_ekran_arama.png"
    ANA_EKRAN_SIMGE = "gezinme/ana_ekran_rok_simgesi.png"
    SON_UYG_BASLIK = "gezinme/son_uyg_rok_baslik.png"
    SON_UYG_KAPAT = "gezinme/son_uyg_kapat.png"
    SON_UYG_TEMIZLE = "gezinme/son_uyg_tumunu_temizle.png"

    def _ekrandan(self):
        """Fare kipinde ekran okuyucu bağlıysa onu döner: oyun açma/kapama adb'siz, ekrana bakılarak yapılır.
        Pencere küçültülmüşse önce hazır olması beklenir (ekran görüntüsü de, kısayol tuşu da pencereye bağlı)."""
        if self.goz is None or not self.input_manager.adbsiz:
            return None
        self.input_manager.fare_bekle()
        return self.goz

    def _ld_tus(self, ad):
        """LDPlayer kısayolunu (homeKey, appSwitchKey) pencereye tuş olarak gönderir: gerçek kullanıcı gibi."""
        from core.fare import ld_kisayolu
        vk = ld_kisayolu(self.port, ad)
        if not vk:
            return False
        time.sleep(log_normal_suresi(0.2, 0.7))
        self.input_manager.fare.tus(vk)
        return True

    def _ld_ekraninda(self, ad, esik=0.85):
        return self.goz.ekranda_resim_bul(ad, threshold=esik, force=True)

    def oyun_on_planda_mi(self):
        """Ön plandaki uygulama oyun mu? True/False, anlaşılamazsa None.
        (Oyun kapanınca ya da reklam mağazayı açınca bot başka uygulamaya körlemesine tıklıyordu.)
        Fare kipinde adb kullanılmaz: LDPlayer'ın ana ekranı ya da son uygulamalar ekranı görünüyorsa oyun önde
        değildir; şehir/harita düğmesi görünüyorsa öndedir; başka ekranlarda (yükleme, mağaza) bilinmez."""
        if self._ekrandan():
            if self._ld_ekraninda(self.ANA_EKRAN) or self._ld_ekraninda(self.SON_UYG_TEMIZLE):
                return False
            if (self.goz.ekranda_resim_bul("map_butonu_new.png", threshold=0.70, force=True)
                    or self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.70, force=True)):
                return True
            return None
        try:
            cikti = self.adb_kabuk("dumpsys activity activities | grep mResumedActivity")
        except Exception:
            return None
        if not cikti.strip():
            return None
        return self.OYUN_PAKETI in cikti

    OYUN_AKTIVITESI = "com.harry.engine.MainActivity"

    def oyunu_ac(self):
        """Oyunu başlatır (açıksa öne getirir).
        Fare kipinde: ana ekranda değilse LDPlayer'ın ana ekran tuşuna basılır, sonra ana ekrandaki oyun simgesine
        dokunulur (gerçek kullanıcı gibi; adb yok). Simge bulunamazsa False.
        Aksi halde ana ekrandaki simgeye basılmış gibi başlatma niyeti gönderilir
        (monkey kullanılmıyor: çalıştığı sürece Android uygulamalara "test aracı çalışıyor" der)."""
        if self._ekrandan():
            if not self._ld_ekraninda(self.ANA_EKRAN):
                if not self._ld_tus("homeKey"):
                    return False
                time.sleep(random.uniform(1.5, 2.5))
            simge = self._ld_ekraninda(self.ANA_EKRAN_SIMGE, 0.8)
            if not simge:
                log_yaz("Ana ekranda oyun simgesi bulunamadı.", "UYARI", etiket=self.port)
                return False
            self.insansi_tikla(simge["x"], simge["y"] - 20, genislik=60, yukseklik=60)
            return True
        try:
            self.adb_kabuk(
                f"am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER "
                f"-f 0x10200000 -n {self.OYUN_PAKETI}/{self.OYUN_AKTIVITESI}", zaman_asimi=20)
            return True
        except Exception:
            return False

    def oyunu_arka_plana_al(self, kapat=False):
        """Ana ekran tuşuna basılmış gibi ana ekrana döner (oyun arka plana geçer, ekran kilitleyen oyuncu gibi).
        kapat=True: ardından arka plandaki oyun süreci de kapatılır (gece telefonun belleği boşaltması gibi).
        Fare kipinde LDPlayer'ın ana ekran tuşu ve son uygulamalar ekranındaki kartın X'i kullanılır (adb yok)."""
        if self._ekrandan():
            if not self._ld_tus("homeKey"):
                return False
            time.sleep(random.uniform(1.5, 2.5))
            if not self._ld_ekraninda(self.ANA_EKRAN):
                return False
            if kapat:
                time.sleep(random.uniform(2.0, 6.0))
                self._oyun_kartini_kapat()
            return True
        try:
            self.adb_kabuk("am start -a android.intent.action.MAIN -c android.intent.category.HOME", zaman_asimi=15)
            if kapat:
                time.sleep(random.uniform(2.0, 6.0))
                self.adb_kabuk(f"am kill {self.OYUN_PAKETI}", zaman_asimi=15)
            return True
        except Exception:
            return False

    def _oyun_kartini_kapat(self):
        """Son uygulamalar ekranını açıp oyunun kartını X ile kapatır, ana ekrana döner. Kapandıysa True."""
        if not self._ld_tus("appSwitchKey"):
            return False
        time.sleep(random.uniform(1.5, 2.5))
        baslik = self._ld_ekraninda(self.SON_UYG_BASLIK)
        kapandi = False
        carpi = self._ld_ekraninda(self.SON_UYG_KAPAT) if baslik else None
        # X oyunun kartının başlık satırında olmalı (başka uygulamanın kartı kapatılmasın)
        if carpi and abs(carpi["y"] - baslik["y"]) < 40 and carpi["x"] > baslik["x"]:
            self.insansi_tikla(carpi["x"], carpi["y"], genislik=24, yukseklik=24)
            time.sleep(random.uniform(1.2, 2.0))
            kapandi = not self._ld_ekraninda(self.SON_UYG_BASLIK)
        if not self._ld_ekraninda(self.ANA_EKRAN):
            self._ld_tus("homeKey")
            time.sleep(random.uniform(1.0, 1.8))
        return kapandi

    def insansi_tikla(self, merkez_x, merkez_y, genislik=0, yukseklik=0, standart_sapma=5,
                      hizli_mod=False, basili_tut_ms=None, iskalama=False):
        """
        Tıklama: hedef noktası bir kişinin fare alışkanlığı gibi seçilir (_hedef_noktasi),
        önce imleci götürme süresi beklenir (Fitts), sonra dokunulur, sonra doğal bekleme.
        Yorgunluk (gece, uzun oturum) süreleri uzatır, saçılmayı ve ıskalamayı artırır.
        iskalama=True: yalnızca yanında elmas/satın alma düğmesi olmayan düğmeler için (harita, arama...).
        Dönüş: True; ıskalama bir şey açıp geri alınamadıysa False (asıl dokunuş yapılmaz, çağıran kurtarır).
        """
        dokunma.etkinlik()
        yorgunluk = dokunma.yorgunluk_carpani()

        if (iskalama and self.goz is not None and not hizli_mod and genislik > 0 and yukseklik > 0
                and random.random() < ISKALAMA_OLASILIGI * yorgunluk ** 2):
            if not self._iskala(merkez_x, merkez_y, genislik, yukseklik):
                return False

        sapma_x, sapma_y = self._hedef_noktasi(merkez_x, merkez_y, genislik, yukseklik, yorgunluk)

        # İmleci hedefe götürme süresi (Fitts yasası): uzak ve küçük hedef daha uzun sürer.
        # Bu sürenin içinde dokunuştan önceki ekran alınır (ekranın tepkisini görmek için).
        gitme = self._hedefe_gitme_suresi(sapma_x, sapma_y, genislik, yukseklik, hizli_mod) * yorgunluk
        bas = time.perf_counter()
        once = None
        if not hizli_mod and self.goz is not None:
            try:
                once = self.goz.ekran_goruntusu_al(force=True)
            except Exception:
                once = None
        time.sleep(max(0.0, gitme - (time.perf_counter() - bas)))

        # sendevent altyapısı (InputManager üzerinden)
        self.input_manager.human_tap(sapma_x, sapma_y, variance=0, hold_time_ms=basili_tut_ms)

        # Dokunuştan sonra: hızlı modda çok kısa; yoksa ekran oturana kadar bakılır, sonra insan tepki süresi
        if hizli_mod:
            time.sleep(log_normal_suresi(0.05, 0.15))
        elif once is not None:
            self._ekran_oturana_kadar(once)
            time.sleep(self._tepki_suresi() * yorgunluk)
        else:
            time.sleep(log_normal_suresi(0.3, 2.0) * yorgunluk)
        return True

    @staticmethod
    def _tepki_suresi():
        """Ekrandaki değişimi gördükten sonra bir sonraki işe geçme süresi (görsel tepki + karar), sn.
        Ortanca ~0.4 sn, sağa çarpık; ara sıra okuma/bakınma payı."""
        sure = random.lognormvariate(math.log(0.4), 0.45)
        if random.random() < 0.12:
            sure += random.uniform(0.5, 1.8)
        return min(3.0, max(0.18, sure))

    def _ekran_oturana_kadar(self, once, en_cok=4.0):
        """Dokunuşun ekrandaki sonucunu bekler: ekran değişip durulana kadar (pencere açıldı, yükleme bitti)
        ya da 0.7 sn içinde hiç değişmezse (görünür bir şey olmadı). Bekleme gerçek yükleme süresine bağlı olur:
        hızlı açılan pencerede kısa, yavaş yüklenen ekranda uzun. Dönüş: ekran değişti mi."""
        bas = time.perf_counter()
        onceki = once
        degisti = False
        sakin = 0
        while time.perf_counter() - bas < en_cok:
            time.sleep(random.uniform(0.09, 0.16))
            try:
                simdi = self.goz.ekran_goruntusu_al(force=True)
            except Exception:
                return degisti
            if simdi is None:
                return degisti
            if dokunma.degisim_orani(once, simdi) > 0.02:
                degisti = True
            adim = dokunma.degisim_orani(onceki, simdi)
            onceki = simdi
            if degisti:
                sakin = sakin + 1 if adim < 0.006 else 0
                if sakin >= 2:  # iki ardışık durgun kare: animasyon bitti
                    return True
            elif time.perf_counter() - bas > 0.7:
                return False
        return degisti

    def _iskala(self, mx, my, gen, yuk):
        """Düğmeyi kaçırır: hemen yanındaki düz zemine dokunur, fark edip asıl düğmeye basılır.
        Kaçırılan dokunuş ekranı değiştirdiyse (bir pencere/seçim açıldı) geri alınır: yeni çıkan kapatma
        düğmesine ya da uzaktaki düz zemine basılır, ekran eski haline dönene kadar (en çok 3 kez).
        Dönüş: True = devam (asıl dokunuş yapılabilir), False = ekran eski haline dönmedi."""
        from utils.navigation import kapatma_butonlari
        once = self.goz.ekran_goruntusu_al(force=True)
        im = self.input_manager
        nokta = dokunma.hedef_yaninda_duz_nokta(once, mx, my, gen, yuk,
                                                (im.last_x, im.last_y) if im.last_x is not None else None)
        if not nokta:
            return True  # yanında düz yer yok: bu sefer ıskalanmaz
        x, y = nokta
        time.sleep(self._hedefe_gitme_suresi(x, y, gen, yuk, False))
        im.human_tap(x, y, variance=0)
        time.sleep(random.uniform(0.35, 0.8))  # yanlış yere bastığını fark etme
        sonra = self.goz.ekran_goruntusu_al(force=True)
        degisim = dokunma.degisim_orani(once, sonra)
        if degisim < dokunma.DEGISIM_ESIGI:
            log_yaz(f"Iskalama: düğme kaçırıldı ({x},{y}), tekrar basılıyor.", "GİZLİ", etiket=self.port)
            return True

        log_yaz(f"Iskalama ekranı değiştirdi (%{degisim * 100:.0f}), geri alınıyor...", "UYARI", etiket=self.port)
        if self.ekrani_geri_getir(once, kacin=(x, y)):
            log_yaz("Iskalama geri alındı, devam ediliyor.", "BİLGİ", etiket=self.port)
            return True
        log_yaz("Iskalama geri alınamadı: asıl dokunuş yapılmadı, görev kendi kontrolüyle toparlanacak.",
                "UYARI", etiket=self.port)
        return False

    def ekrani_geri_getir(self, once, kacin=None, goz=None, deneme=3):
        """Yanlışlıkla açılan şeyi kapatıp ekranı 'once' görüntüsüne döndürmeye çalışır.
        Önce yeni çıkan kapatma düğmesine basılır; yoksa açılan şeyin DIŞINDA kalan (once'dan beri değişmemiş)
        düz zemine dokunulur: haritada açık pencere varken dışarı dokunmak yalnızca onu kapatır.
        Açılan pencerenin içine (Işınla, İntikal et, satın al...) hiç dokunulmaz. Dönüş: eski hale döndü mü."""
        from utils.navigation import kapatma_butonlari
        goz = goz or self.goz
        if goz is None or once is None:
            return False
        klasor = getattr(goz, "template_klasoru", os.path.join("vision", "templates"))
        for _ in range(deneme):
            simdi = goz.ekran_goruntusu_al(force=True)
            if dokunma.degisim_orani(once, simdi) < dokunma.DEGISIM_ESIGI:
                return True
            carpi = None
            for ad in kapatma_butonlari():
                yol = os.path.join(klasor, ad)
                bulunan = dokunma.sablon_var_mi(simdi, yol)
                if bulunan and not dokunma.sablon_var_mi(once, yol):
                    carpi = bulunan
                    break
            hedef = (carpi["x"], carpi["y"]) if carpi else dokunma.duz_nokta(simdi, uzak_dur=kacin, once=once)
            if not hedef:
                return False
            time.sleep(self._hedefe_gitme_suresi(hedef[0], hedef[1], 30, 30, False))
            self.input_manager.human_tap(hedef[0], hedef[1], variance=2)
            time.sleep(random.uniform(0.9, 1.4))
        return dokunma.degisim_orani(once, goz.ekran_goruntusu_al(force=True)) < dokunma.DEGISIM_ESIGI

    def insansi_yakinlastir(self, yakinlastir=True, merkez=None, araliklar=None, oran=1.0):
        """İki parmakla yakınlaştırır ya da uzaklaştırır.
        araliklar: önceki hareketin (kisa, uzun) parmak aralıkları; oran<1 ile geri dönüş o yolun bir kısmı kadar olur.
        RoK'ta şehrin varsayılan görünümü en uzak hal (fazla uzaklaştırınca haritaya geçer), haritada kendi şehrinin
        üstünde yakınlaştırınca şehre girer: geri dönüşler bu yüzden kısmi yapılır. Dönüş: (kisa, uzun) ya da None."""
        if self.input_manager.adbsiz:
            # Fareyle oynayan LDPlayer kullanıcısı iki parmak dokunuşu üretemez (tekerlek de imlecin altına dokunuyor)
            return None
        cx, cy = merkez or (random.gauss(960, 120), random.gauss(560, 80))
        cx, cy = min(1500, max(420, cx)), min(800, max(330, cy))
        kisa, uzun = araliklar or (random.uniform(190, 260), random.uniform(330, 460))
        uzun_bu = kisa + (uzun - kisa) * oran
        ilk, son = (kisa, uzun_bu) if yakinlastir else (uzun_bu, kisa)
        dokunma.etkinlik()
        time.sleep(log_normal_suresi(0.3, 1.0))
        sonuc = self.input_manager.human_pinch(cx, cy, ilk, son)
        time.sleep(log_normal_suresi(0.6, 1.4) * dokunma.yorgunluk_carpani())
        return (kisa, uzun) if sonuc else None

    def bosa_dokun(self, img=None, adet=None):
        """Yükleme beklerken sabırsızlıkla boş yere dokunma (düz zemine; yoksa hiç dokunmaz)."""
        if img is None and self.goz is not None:
            img = self.goz.ekran_goruntusu_al(force=True)
        for _ in range(adet or random.choice((1, 1, 2))):
            nokta = dokunma.duz_nokta(img)
            if not nokta:
                return
            self.input_manager.human_tap(nokta[0], nokta[1], variance=3)
            time.sleep(random.uniform(0.15, 0.6))

    def _el_aliskanligi(self):
        """Bu hesabı oynayan "kişinin" fare alışkanlığı: düğmelere hep biraz aynı yöne kayarak basar.
        Hesaba (porta) göre sabit, gün gün çok az değişir. (düğme boyunun oranı, piksel)"""
        if getattr(self, "_aliskanlik_gunu", None) != time.strftime("%Y-%m-%d"):
            sabit = random.Random(f"el-{self.port}")
            gunluk = random.Random(f"el-{self.port}-{time.strftime('%Y-%m-%d')}")
            self._aliskanlik = (sabit.gauss(0, 0.06) + gunluk.gauss(0, 0.015),
                                sabit.gauss(0, 0.06) + gunluk.gauss(0, 0.015),
                                sabit.gauss(0, 1.5), sabit.gauss(0, 1.5))
            self._aliskanlik_gunu = time.strftime("%Y-%m-%d")
        return self._aliskanlik

    def _hedef_noktasi(self, merkez_x, merkez_y, genislik, yukseklik, yorgunluk=1.0):
        """Dokunulacak nokta. Ders kitabı gibi merkez etrafında simetrik bir dağılım yerine:
        - kişisel sapma: bu hesapta düğmelere hep biraz aynı tarafa basılır,
        - yön etkisi: imleç nereden geliyorsa saçılma o yönde uzar (hareket yönünde ~1.35 kat, dikinde ~0.8),
          uzak hedefte biraz kısa kalınır (gerçek fare hareketlerinde ölçülen davranış),
        - öğrenme: aynı düğmeye art arda basarken saçılma daralır."""
        olcu = genislik > 0 and yukseklik > 0
        sx, sy = (genislik * 0.18, yukseklik * 0.18) if olcu else (10.0, 10.0)
        # Yorgun el daha dağınık basar
        sx, sy = sx * (1 + (yorgunluk - 1) * 0.6), sy * (1 + (yorgunluk - 1) * 0.6)

        buton_id = f"{merkez_x}_{merkez_y}"
        if buton_id == self._son_buton_id:
            self._ayni_buton_sayaci += 1
            ogrenme = max(0.35, 1.0 - self._ayni_buton_sayaci * 0.15)
            sx *= ogrenme
            sy *= ogrenme
        else:
            self._son_buton_id = buton_id
            self._ayni_buton_sayaci = 0

        ox, oy, px_x, px_y = self._el_aliskanligi()
        dx = ox * (genislik if olcu else 40) + px_x
        dy = oy * (yukseklik if olcu else 40) + px_y

        im = self.input_manager
        uzaklik = math.hypot(merkez_x - im.last_x, merkez_y - im.last_y) if im.last_x is not None else 0
        if uzaklik > 30:
            ux, uy = (merkez_x - im.last_x) / uzaklik, (merkez_y - im.last_y) / uzaklik
            s_par = math.hypot(ux * sx, uy * sy) * 1.35
            s_dik = math.hypot(uy * sx, ux * sy) * 0.8
            par = random.gauss(-min(4.0, 0.012 * uzaklik), s_par)  # hafif kısa kalma
            dik = random.gauss(0, s_dik)
            dx += par * ux - dik * uy
            dy += par * uy + dik * ux
        else:
            dx += random.gauss(0, sx)
            dy += random.gauss(0, sy)

        if olcu:  # düğmenin dışına taşmasın
            dx = max(min(dx, genislik / 2 - 3), -genislik / 2 + 3)
            dy = max(min(dy, yukseklik / 2 - 3), -yukseklik / 2 + 3)
        return int(round(merkez_x + dx)), int(round(merkez_y + dy))

    def _hedefe_gitme_suresi(self, x, y, genislik, yukseklik, hizli_mod):
        """Fitts yasası: MT = a + b*log2(D/W + 1). D: imlecin (son dokunuşun) hedefe uzaklığı,
        W: hedefin genişliği. Fare için a~0.08 sn, b~0.10 sn/bit; üzerine doğal oynama.
        Ara sıra hedefi ekranda arama payı eklenir (hızlı modda yok: aynı düğmeye art arda basılıyor)."""
        im = self.input_manager
        if im.last_x is None:
            uzaklik = random.uniform(300, 900)
        else:
            uzaklik = math.hypot(x - im.last_x, y - im.last_y)
        hedef = max(12, min(genislik or 40, yukseklik or 40))
        sure = 0.08 + 0.10 * math.log2(uzaklik / hedef + 1)
        sure *= random.lognormvariate(0, 0.25)
        if not hizli_mod and random.random() < 0.20:
            sure += log_normal_suresi(0.2, 0.8)
        return min(2.5, max(0.05, sure))

    def insansi_kaydir(self, x1, y1, x2, y2, duration_ms=None, firlat=False):
        """
        Kaydırır. Çağıran hep aynı noktaları verse de her seferinde farklı yerden başlanır:
        iki uç birlikte rastgele kaydırılır (mesafe ve yön korunur), uzunluk ve açı da hafifçe oynar.
        """
        dx, dy = x2 - x1, y2 - y1
        uzunluk = math.hypot(dx, dy)
        ox = max(-25.0, min(25.0, random.gauss(0, 10)))
        oy = max(-25.0, min(25.0, random.gauss(0, 10)))
        ex = max(-20.0, min(20.0, random.gauss(0, 0.015 * uzunluk)))
        ey = max(-20.0, min(20.0, random.gauss(0, 0.015 * uzunluk)))
        def sinir(x, y):
            return int(round(min(1910, max(10, x)))), int(round(min(1070, max(10, y))))
        x1, y1 = sinir(x1 + ox, y1 + oy)
        x2, y2 = sinir(x2 + ox + ex, y2 + oy + ey)
        dokunma.etkinlik()
        self.input_manager.human_swipe(x1, y1, x2, y2, duration_ms=duration_ms, firlat=firlat)
        # Kaydırma sonrası insani bekleme
        time.sleep(log_normal_suresi(0.8, 1.5) * dokunma.yorgunluk_carpani())
