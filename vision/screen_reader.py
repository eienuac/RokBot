import os
import re
import cv2
import numpy as np
import pytesseract
import subprocess
import time
import random
import ctypes
import ctypes.wintypes
from utils.logger import log_yaz
from core.adb_client import EmulatorBaglantisi

# Kıta paneli simgesinin ekrandaki sabit yeri (1920x1080)
KITA_PANELI_IKON = (1771, 221)


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.wintypes.DWORD),
        ("biWidth", ctypes.wintypes.LONG),
        ("biHeight", ctypes.wintypes.LONG),
        ("biPlanes", ctypes.wintypes.WORD),
        ("biBitCount", ctypes.wintypes.WORD),
        ("biCompression", ctypes.wintypes.DWORD),
        ("biSizeImage", ctypes.wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.wintypes.LONG),
        ("biYPelsPerMeter", ctypes.wintypes.LONG),
        ("biClrUsed", ctypes.wintypes.DWORD),
        ("biClrImportant", ctypes.wintypes.DWORD)
    ]

class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", ctypes.wintypes.DWORD * 3)
    ]

def render_penceresi_bul(port):
    """LDPlayer'ın oyun penceresini (RenderWindow) Windows API üzerinden bulur."""
    user32 = ctypes.windll.user32
    
    # Çoklu Oynatıcı (Multi-Instance) Desteği: Port üzerinden index hesapla
    try:
        port_num = int(port)
        index = (port_num - 5555) // 2
    except:
        index = 0
        
    beklenen_baslik = "LDPlayer" if index <= 0 else f"LDPlayer-{index}"
    
    hwnds = []
    def callback(hwnd, param):
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if 'LDPlayerMainFrame' in cls.value:
            # EĞER çoklu cihaz varsa, başlığa göre filtrele (isim değiştirilmediği varsayımıyla)
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            # Tam eşleşme: "LDPlayer" başlığı "LDPlayer-1" ile, "LDPlayer-1" de "LDPlayer-10" ile karışmasın
            baslik = title.value
            eslesiyor = baslik == beklenen_baslik or (
                baslik.startswith(beklenen_baslik)
                and baslik[len(beklenen_baslik)] not in "-0123456789"
            )
            if eslesiyor or not baslik:
                # LDPlayer genelde tam bu isimleri verir
                hwnds.append(hwnd)
        return True
    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))(callback), 0)
    
    if not hwnds:
        return None
    
    main_hwnd = hwnds[0]
    render_hwnds = []
    def child_callback(hwnd, param):
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if 'RenderWindow' in cls.value:
            render_hwnds.append(hwnd)
        return True
    user32.EnumChildWindows(main_hwnd, ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))(child_callback), 0)
    
    if render_hwnds:
        return render_hwnds[0]
    return None


class EkranOkuyucu:
    """
    Her port için ayrı ekran görüntüsü tutan ve binary pipes ile 
    Windows PNG bozulmasını engelleyen ekran okuma sınıfı.
    
    Anti-Cheat İyileştirmeleri:
    - Ghost screencap kaldırıldı (isim değiştirme daha şüpheli)
    - screencap PersistentADB üzerinden çalıştırılıp dosyaya yazılıyor (process fork yok)
    - Saatlik screencap limiti (max 120/saat)
    - Görev modu cache süreleri yükseltildi (0.5→2.0 min)
    - Frekans jittering (düzenli aralıklar yok)
    """
    def __init__(self, port):
        self.port = str(port)

        # Tesseract varsayılan yolu
        tesseract_yolu = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        if os.path.exists(tesseract_yolu):
            pytesseract.pytesseract.tesseract_cmd = tesseract_yolu

        self.adb_yolu = r"C:\LDPlayer\LDPlayer9\adb.exe"
        self.klasor = os.path.dirname(os.path.abspath(__file__))
        self.resim_yolu = os.path.join(self.klasor, f"anlik_ekran_{self.port}.png")
        self.template_klasoru = os.path.join(self.klasor, "templates")

        # Ekran görüntüsü önbelleği (Anti-Cheat / Performans / KÖR UÇUŞ)
        self.son_ekran_goruntusu = None
        self.son_ekran_zamani = 0
        self.cache_suresi_min = 4.0  # Anti-Cheat: saniye (Kör uçuş - min 4sn)
        self.cache_suresi_max = 9.0  # Anti-Cheat: saniye (Kör uçuş - max 9sn)
        self.cache_suresi = 5.0  # başlangıç değeri

        # Görsel Arama Soğuma (Hile Koruması: Aynı şeyi deli gibi aramayı engeller)
        self.bulunamayan_resimler = {}  # {resim_adi: son_arama_zamani}
        self.soguma_suresi = 25.0  # Anti-Cheat: saniye (artırıldı: 15 -> 25)

        # Anti-Cheat: Saatlik screencap sayacı (max 120/saat)
        self._screencap_sayaci = 0
        self._screencap_saat_baslangici = time.time()
        self._SAATLIK_LIMIT = 120

        # Anti-Cheat: screencap dosya yolu (Android'e özgü, şüpheli olmayan isim)
        # /sdcard/ altında cache ismiyle — /data/local/tmp/ KULLANILMIYOR
        self._screencap_dosya = f"/sdcard/Android/.cache_{self.port}.png"
        # İlk başlangıçta eski ghost dosyalarını temizle
        self._eski_izleri_temizle()

    def _eski_izleri_temizle(self):
        """Anti-Cheat: Eski ghost dosyalarını ve /data/local/tmp/ kalıntılarını temizler."""
        try:
            temizle_cmd = [
                self.adb_yolu, "-s", __import__("core.adb_client", fromlist=["adb_seri"]).adb_seri(self.port, self.adb_yolu), "shell",
                "rm -f /data/local/tmp/sys_update 2>/dev/null"
            ]
            subprocess.run(temizle_cmd, capture_output=True, timeout=3)
        except:
            pass

    def _screencap_limit_kontrol(self):
        """Anti-Cheat: Saatlik screencap limitini kontrol eder."""
        simdi = time.time()
        # Her saat başı sayacı sıfırla
        if simdi - self._screencap_saat_baslangici >= 3600:
            self._screencap_sayaci = 0
            self._screencap_saat_baslangici = simdi
        
        if self._screencap_sayaci >= self._SAATLIK_LIMIT:
            # Limit aşıldı, bir sonraki saate kadar bekle
            kalan = 3600 - (simdi - self._screencap_saat_baslangici)
            if kalan > 0:
                log_yaz(f"Screencap saatlik limiti ({self._SAATLIK_LIMIT}) aşıldı, "
                        f"{int(kalan)}sn bekleniyor...", "GİZLİ", etiket=self.port)
                return False
        return True

    def set_gorev_modu(self, aktif):
        """
        Eğer aktifse, ekran önbellekleme süresini kısaltır (botun körleşmesini önler).
        Eğer pasifse (boşta beklerken), önbelleği uzatır (anti-cheat koruması).
        
        Anti-Cheat: Görev modu minimum 2.0sn (eskisi 0.5sn — çok agresifti)
        """
        if aktif:
            self.cache_suresi_min = 2.0   # Anti-Cheat: 0.5 → 2.0 (4x yavaşlatıldı)
            self.cache_suresi_max = 3.5   # Anti-Cheat: 1.2 → 3.5
            self.son_ekran_goruntusu = None  # İlk ekran aramasını taze yapmak için cache'i temizle
        else:
            self.cache_suresi_min = 4.0
            self.cache_suresi_max = 9.0

    def cache_suresi_ayarla(self, yeni_sure):
        """Botun o anki acelesine göre ekran okuma hızını değiştirir."""
        self.cache_suresi = yeni_sure

    def _get_render_hwnd(self):
        """LDPlayer'ın oyun penceresini (RenderWindow) Windows API üzerinden bulur."""
        return render_penceresi_bul(self.port)

    # Donmuş görüntü koruması: bilgisayar kilitliyken / ekran kapalıyken Windows LDPlayer penceresini
    # çizmez ve PrintWindow hep son çizilen kareyi döndürür. Bot o eski kareye göre dokunursa yanlış yerlere
    # basar (bir kez yükseltme ve eşya kullanma pencereleri açıldı). Canlı oyunda sayaçlar/animasyonlar
    # yüzünden kare 60 sn birebir aynı kalamaz: kalırsa görüntü canlanana kadar beklenir, hiçbir şeye basılmaz.
    DONMA_ESIGI_SN = 60

    def _kare_imzasi(self, img):
        return cv2.resize(img, (48, 27), interpolation=cv2.INTER_AREA).tobytes()

    def ekran_goruntusu_al(self, force=False):
        onceki = self.son_ekran_goruntusu
        img = self._ekran_goruntusu_al_ham(force=force)
        if img is None or img is onceki:
            return img  # önbellekten döndü ya da alınamadı
        simdi = time.time()
        imza = self._kare_imzasi(img)
        if imza != getattr(self, "_kare_imza", None):
            self._kare_imza, self._kare_imza_zamani = imza, simdi
            return img
        if simdi - self._kare_imza_zamani < self.DONMA_ESIGI_SN:
            return img

        log_yaz("Ekran görüntüsü donmuş (bilgisayar kilitli ya da ekran kapalı olabilir). "
                "Görüntü canlanana kadar hiçbir şeye basılmadan bekleniyor...", "HATA", etiket=self.port)
        son_log = simdi
        while True:
            time.sleep(15)
            if os.path.exists(os.path.join("gozetim", "DUR")):
                return img
            yeni = self._ekran_goruntusu_al_ham(force=True)
            if yeni is not None and self._kare_imzasi(yeni) != imza:
                log_yaz("Ekran görüntüsü yeniden canlı, devam ediliyor.", "BAŞARILI", etiket=self.port)
                self._kare_imza, self._kare_imza_zamani = self._kare_imzasi(yeni), time.time()
                return yeni
            if time.time() - son_log >= 300:
                log_yaz("Ekran görüntüsü hâlâ donmuş, bekleniyor...", "HATA", etiket=self.port)
                son_log = time.time()

    def _ekran_goruntusu_al_ham(self, force=False):
        """
        ANTI-CHEAT PHASE 3: Host-Side Capture (Windows PrintWindow API)
        - Android içindeki screencap tamamen iptal edildi.
        - LDPlayer penceresi doğrudan Windows üzerinden çekilir.
        - Anti-cheat bu işlemi asla göremez.
        """
        simdi = time.time()

        aktif_cache = random.uniform(self.cache_suresi_min, self.cache_suresi_max)
        if not force and self.son_ekran_goruntusu is not None:
            if simdi - self.son_ekran_zamani < aktif_cache:
                return self.son_ekran_goruntusu

        try:
            hwnd = self._get_render_hwnd()
            if not hwnd:
                log_yaz("LDPlayer Render penceresi bulunamadı!", "HATA", etiket=self.port)
                return None

            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32

            rect = ctypes.wintypes.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(rect))
            width = rect.right - rect.left
            height = rect.bottom - rect.top

            if width <= 0 or height <= 0:
                return None

            hdc_screen = user32.GetDC(hwnd)
            hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
            hbitmap = gdi32.CreateCompatibleBitmap(hdc_screen, width, height)
            old_bitmap = gdi32.SelectObject(hdc_mem, hbitmap)
            
            # PW_RENDERFULLCONTENT = 2 (Arkada kalan HW hızlandırmalı pencereleri çeker)
            result = user32.PrintWindow(hwnd, hdc_mem, 2)
            
            bmp_header = BITMAPINFO()
            bmp_header.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmp_header.bmiHeader.biWidth = width
            bmp_header.bmiHeader.biHeight = -height # Top-down
            bmp_header.bmiHeader.biPlanes = 1
            bmp_header.bmiHeader.biBitCount = 32
            bmp_header.bmiHeader.biCompression = 0 # BI_RGB

            buf = ctypes.create_string_buffer(width * height * 4)
            gdi32.GetDIBits(hdc_mem, hbitmap, 0, height, buf, ctypes.cast(ctypes.pointer(bmp_header), ctypes.POINTER(BITMAPINFO)), 0)
            
            # Temizlik (Memory leak önleme)
            gdi32.SelectObject(hdc_mem, old_bitmap)
            gdi32.DeleteObject(hbitmap)
            gdi32.DeleteDC(hdc_mem)
            user32.ReleaseDC(hwnd, hdc_screen)
            
            if result:
                nparr = np.frombuffer(buf, dtype=np.uint8).reshape((height, width, 4))
                img = cv2.cvtColor(nparr, cv2.COLOR_BGRA2BGR)
                
                self.son_ekran_goruntusu = img
                self.son_ekran_zamani = simdi
                return img
                
            return None
        except Exception as e:
            log_yaz(f"Windows ekran alma hatası: {e}", "HATA", etiket=self.port)
            return None

    def ekranda_resim_bul(self, template_adi, threshold=0.65, force=False):
        """Gelişmiş görsel arama: Soğuma süresi kontrolü ile hile korumasını uyutur."""
        simdi = time.time()

        # Eğer force True ise, daha önceki bulunamama geçmişini yoksay ve yeni SS al
        if not force and template_adi in self.bulunamayan_resimler:
            if simdi - self.bulunamayan_resimler[template_adi] < self.soguma_suresi:
                return None

        template_yolu = os.path.join(self.template_klasoru, template_adi)
        if not os.path.exists(template_yolu):
            return None

        anlik_ekran = self.ekran_goruntusu_al(force=force)
        if anlik_ekran is None:
            return None

        template = cv2.imread(template_yolu)
        if template is None:
            return None

        sonuc = cv2.matchTemplate(anlik_ekran, template, cv2.TM_CCOEFF_NORMED)
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(sonuc)

        if max_val >= threshold:
            # Resim bulundu! Soğuma listesinden çıkar.
            if template_adi in self.bulunamayan_resimler:
                del self.bulunamayan_resimler[template_adi]

            h, w = template.shape[:2]
            return {
                "x": max_loc[0] + w // 2,
                "y": max_loc[1] + h // 2,
                "w": w, "h": h,
                "guven": max_val
            }

        # Resim bulunamadı! Soğuma listesine ekle.
        self.bulunamayan_resimler[template_adi] = simdi
        return None

    def ekranda_coklu_bul(self, template_adi, threshold=0.65, min_mesafe=30):
        """
        Ekranda aynı görselden birden fazla varsa hepsini bulur.
        Özellikle liste halindeki 'Git' butonları için kullanılır.
        """
        template_yolu = os.path.join(self.template_klasoru, template_adi)
        if not os.path.exists(template_yolu):
            return []

        anlik_ekran = self.ekran_goruntusu_al()
        if anlik_ekran is None:
            return []

        template = cv2.imread(template_yolu)
        if template is None:
            return []

        sonuc = cv2.matchTemplate(anlik_ekran, template, cv2.TM_CCOEFF_NORMED)
        loc = np.where(sonuc >= threshold)

        h, w = template.shape[:2]
        noktalar = []

        # Bulunan tüm noktaları (x, y, guven) formatında topla
        for pt in zip(*loc[::-1]):
            guven = sonuc[pt[1], pt[0]]
            noktalar.append({"x": pt[0] + w // 2, "y": pt[1] + h // 2, "guven": guven})

        if not noktalar:
            return []

        # Benzer noktaları (aynı butona ait olanlar) temizle (NMS Mantığı)
        temiz_noktalar = []
        # Güvene göre sırala ki en iyi eşleşmeyi temel alalım
        noktalar.sort(key=lambda k: k['guven'], reverse=True)

        for n in noktalar:
            cakisma = False
            for t in temiz_noktalar:
                # Eğer yeni nokta, mevcut noktalardan birine çok yakınsa (min_mesafe piksel)
                mesafe = np.sqrt((n['x'] - t['x']) ** 2 + (n['y'] - t['y']) ** 2)
                if mesafe < min_mesafe:
                    cakisma = True
                    break
            if not cakisma:
                temiz_noktalar.append(n)

        # Sonuçları Y eksenine (yukarıdan aşağıya) göre sıralayarak döndür
        temiz_noktalar.sort(key=lambda k: k['y'])
        return temiz_noktalar

    def sehirde_miyim(self):
        """
        Kullanıcı isteği: map_butonu_new.png varsa şehirdeyiz, yoksa mapteyiz.
        """
        if self.ekranda_resim_bul("map_butonu_new.png", threshold=0.70, force=True):
            # Çoğu pencere sol alttaki harita butonunu örtmüyor: pencere açıkken "şehirdeyiz" deme.
            # (Aynı ekran görüntüsü üzerinde bakılır, force gerekmez.)
            if self.ekranda_resim_bul("carpi_butonu.png", threshold=0.85):
                return False
            return True
        return False

    def haritada_miyim(self):
        """
        Haritada olduğumuzu doğrular. Şehir simgelerinin yokluğu 
        veya haritaya özel koordinat barı tespiti ile çalışır.
        """
        return not self.sehirde_miyim()

    def piksel_rengi_al(self, x, y):
        """Belirli bir pikselin RGB rengini döner."""
        img = self.ekran_goruntusu_al()
        if img is None:
            return (0, 0, 0)
        try:
            # OpenCV BGR formatında, RGB'ye çevir
            b, g, r = img[y, x]
            return (int(r), int(g), int(b))
        except:
            return (0, 0, 0)

    def renk_yakin_mi(self, renk1, renk2, tolerans=30):
        """İki rengin birbirine yakın olup olmadığını kontrol eder."""
        return all(abs(renk1[i] - renk2[i]) <= tolerans for i in range(3))

    def ekranda_yazi_oku(self, lang='eng'):
        anlik_ekran = self.ekran_goruntusu_al()
        if anlik_ekran is None: return ""
        gray = cv2.cvtColor(anlik_ekran, cv2.COLOR_BGR2GRAY)
        try:
            return pytesseract.image_to_string(gray, lang=lang)
        except:
            return ""

    def bolgesel_yazi_oku(self, x1, y1, x2, y2, lang='tur', img=None):
        """
        Ekranın belirli bir bölgesini kırparak OCR yapar.
        Belediye Binası gereksinimlerini okumak için kullanılır.
        img: verilirse yeni ekran görüntüsü alınmaz, bu görüntü okunur (aynı karedeki birkaç satır için).
        """
        anlik_ekran = img if img is not None else self.ekran_goruntusu_al()
        if anlik_ekran is None: return ""

        # Bölgeyi kırp [y1:y2, x1:x2]
        crop = anlik_ekran[y1:y2, x1:x2]

        # OCR öncesi ön işleme:
        # 1. Gri tonlama
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)

        # 2. Görüntüyü 3 katına çıkar (Küçük yazıları okumak için kritik)
        gray = cv2.resize(gray, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)

        # 3. Threshold (Eşikleme) - Otsu eşiği her bölge için kendisi seçer.
        # (Adaptif eşik sayılardaki noktaları düşürüyordu: test_ocr/rapor.md)
        _, gray = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # 3.b Tesseract koyu yazı / açık zemin ister. Kenarlar koyuysa (koyu zemin, açık yazı) ters çevir.
        kenar = np.concatenate([gray[0], gray[-1], gray[:, 0], gray[:, -1]])
        if kenar.mean() < 128:
            gray = cv2.bitwise_not(gray)

        # 3.c Kenara beyaz boşluk ekle (yazı kenara yapışıkken ilk/son harf kayboluyor)
        gray = cv2.copyMakeBorder(gray, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)

        try:
            # --psm 7: Tek satır. Alçak bölgelerde (seviye, sayı) en doğru sonuç.
            # --psm 11: Sparse text. Çok satırlı büyük bölgeler için.
            psm = 7 if (y2 - y1) <= 80 else 11
            custom_config = rf'--oem 3 --psm {psm}'
            return pytesseract.image_to_string(gray, lang=lang, config=custom_config)
        except Exception as e:
            log_yaz(f"Bölgesel OCR hatası: {e}", "HATA", etiket=self.port)
            return ""

    def _kita_sayisi_beyaz_oku(self, x, y):
        """Kıta panelindeki "3/5" yazısını, arka plandaki şehirden etkilenmeden okur:
        beyaz pikselleri maskeler, alttaki komutan portresinin kenarını atar, yalnızca rakam ve '/' okur."""
        try:
            img = self.son_ekran_goruntusu
            if img is None:
                return ""
            crop = img[max(0, y - 22):y + 22, x + 36:x + 110]
            if crop.size == 0:
                return ""
            hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            maske = cv2.inRange(hsv, (0, 0, 200), (180, 60, 255))
            n, etiket, st, _ = cv2.connectedComponentsWithStats(maske)
            for i in range(1, n):
                _, y0, _, h0, _ = st[i]
                if y0 + h0 >= maske.shape[0] - 1 or h0 < 10:  # portre kenarı / kırıntı
                    maske[etiket == i] = 0
            maske = cv2.resize(maske, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
            maske = cv2.copyMakeBorder(cv2.bitwise_not(maske), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
            return pytesseract.image_to_string(maske, config="--psm 7 -c tessedit_char_whitelist=0123456789/").strip()
        except Exception:
            return ""

    def kita_sayisi_oku(self):
        """
        Sağ üstteki kıta panelinden dışarıdaki kıta sayısını okur (örn. "3/5").
        Sayı, panelin mavi genişletme simgesinin hemen sağında yazar.
        Dönüş: (disarida, toplam) ya da okunamazsa None.
        """
        # Panel, bir pencere kapandıktan / haritadan dönüldükten sonra birkaç saniye geç çıkabiliyor
        ikon = None
        for bekleme in range(3):
            ikon = self.ekranda_resim_bul("kita_paneli_ikon.png", threshold=0.85, force=True)
            if ikon or bekleme == 2:
                break
            time.sleep(1.2)
        if not ikon:
            # Simge, şehirdeki bir kaynak balonunun altında kalabiliyor (kamera kaymışken; eşleşme 0.849 oldu):
            # sayı panelin sabit yerinden okunur, geçerli bir "n/m" çıkarsa kabul edilir
            self.ekran_goruntusu_al(force=True)
            metin = self._kita_sayisi_beyaz_oku(*KITA_PANELI_IKON)
            m = re.search(r'(\d)\s*/\s*(\d)', metin)
            if m:
                disarida, toplam = int(m.group(1)), int(m.group(2))
                if 1 <= toplam <= 6 and 0 <= disarida <= toplam:
                    return disarida, toplam
            # Teşhis: panel neden görünmüyor? (gözetimli çalıştırmada son durumu sakla)
            try:
                if os.path.isdir("gozetim") and self.son_ekran_goruntusu is not None:
                    cv2.imwrite(os.path.join("gozetim", "kita_paneli_yok.png"), self.son_ekran_goruntusu)
            except Exception:
                pass
            return None

        for deneme in range(2):
            # Önce yalnızca beyaz yazıyı ayıklayan okuma (panel şeffaf, arkadaki şehir OCR'ı şaşırtıyor), sonra eski OCR
            metin = self._kita_sayisi_beyaz_oku(ikon["x"], ikon["y"])
            if not re.search(r'\d\s*/\s*\d', metin):
                metin = self.bolgesel_yazi_oku(ikon["x"] + 38, ikon["y"] - 20, ikon["x"] + 105, ikon["y"] + 20, lang='eng') or ""
            m = re.search(r'(\d)\s*/\s*(\d)', metin)
            if m:
                disarida, toplam = int(m.group(1)), int(m.group(2))
                if 1 <= toplam <= 6 and 0 <= disarida <= toplam:
                    return disarida, toplam
            if deneme == 0:
                self.ekran_goruntusu_al(force=True)  # Yeni görüntü al, bir kez daha dene
        return None
