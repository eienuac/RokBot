import random
import time
import struct
import subprocess
import math
from utils.logger import log_yaz


class InputManager:
    """
    Dokunma olaylarını doğrudan dokunma cihazına yazar (input/uiautomator yok: "enjekte" bayrağı yok).

    LDPlayer'ın kendi fare dokunuşu ölçülüp birebir taklit edilir (getevent ile kaydedildi):
      - Basış karesi: TRACKING_ID, BTN_TOUCH=1, PRESSURE=1 (cihaz sınırı 2), X, Y, SYN — tek seferde
      - Hareket kareleri: yalnızca değişen X/Y + SYN, ~60 Hz (16-17 ms aralık)
      - Bırakma: TRACKING_ID=-1, BTN_TOUCH=0, SYN
      - TOUCH_MAJOR/MINOR yok (cihaz desteklemiyor), basınç hareket sırasında değişmez
    Kareler kalıcı kabuğun yerleşik print komutuyla yazılır (cihazda işlem açılmaz); zamanlama bilgisayar
    tarafında hassas tutulur. Ham yazım kullanılamazsa aynı kareler sendevent ile gönderilir.
    """
    # Monoton artan tracking ID (gerçek sürücü davranışı)
    _global_tracking_id = 0

    def __init__(self, adb_yolu, port, device_node=None, persistent_shell=None):
        self.adb_yolu = adb_yolu
        self.port = port
        self._seri = None  # adb adı yalnızca adb gerçekten kullanılacaksa öğrenilir (fare kipinde hiç)
        # Fare kipi: dokunuşlar LDPlayer penceresine fare olayı olarak gönderilir (gerçek kullanıcı gibi):
        # Android'e LDPlayer'ın kendi fare dokunuşu olarak ulaşır (takip numarası LDPlayer'ın kendi sayacından).
        # Fare kurulduysa adb HİÇ kullanılmaz: pencere küçültülmüş ya da bulunamıyorsa dokunuş için beklenir,
        # adb'ye dönülmez (LDPlayer'da ADB hata ayıklama kapalıyken de çalışır).
        self.fare = None
        try:
            from core.fare import FareGirdisi
            self.fare = FareGirdisi(port)
        except Exception as e:
            log_yaz(f"Fare girdisi kurulamadı, adb dokunması kullanılacak: {e}", "UYARI", etiket=port)
        # LDPlayer fare dokunuşunda PRESSURE=1 yazar (çekirdek aynı değeri tekrarlamaz; getevent, 2026-12-12)
        self.basinc_gonder = True
        self.persistent_shell = persistent_shell
        self.device_node = device_node
        self.max_x = 1919
        self.max_y = 1079
        self.max_basinc = 2
        self.protocol = "ST"
        self.btn_code = 330  # BTN_TOUCH
        self.has_mt_tracking = False
        self.last_x = None
        self.last_y = None

        if not self.device_node:
            self.device_node = self._detect_touch_device()

        # Ham olay yazımı (adb yolu) için hazırlık Android içinde kabuk komutu çalıştırır: fare kipinde açılışta
        # yapılmaz, yalnızca fare yolu kullanılamadığında ilk dokunuşta yapılır (oyun sırasında adb izi kalmasın).
        self.ham_yazim = False
        self.bekleme_cihazi = None
        self._olay_bicimi = "<qqHHi"
        self._adb_hazir = False
        self._fare_bekleme_log = 0
        if not self.adbsiz:
            self._adb_yolunu_hazirla()

    @property
    def seri(self):
        if self._seri is None:
            from core.adb_client import adb_seri
            self._seri = adb_seri(self.port, self.adb_yolu)
        return self._seri

    @property
    def adbsiz(self):
        """Fare girdisi kurulu: dokunma, açma/kapama ve ekran işleri adb'siz yapılır, adb'ye asla dönülmez."""
        return self.fare is not None

    def fare_bekle(self, en_cok_sn=300):
        """LDPlayer penceresi küçültülmüş ya da (yeniden açılırken) bulunamıyorsa hazır olana kadar bekler.
        Dönüş: pencere hazır mı. Süre dolarsa False (çağıran dokunuşu atlar; adb kullanılmaz)."""
        if self.fare is None:
            return False
        bitis = time.time() + en_cok_sn
        while not self.fare.hazir():
            if time.time() - self._fare_bekleme_log > 60:
                log_yaz("LDPlayer penceresi küçültülmüş ya da bulunamıyor: dokunuş için bekleniyor (adb kullanılmıyor).",
                        "UYARI", etiket=self.port)
                self._fare_bekleme_log = time.time()
            if time.time() >= bitis:
                return False
            time.sleep(random.uniform(1.5, 3.0))
        return True

    def _adb_yolunu_hazirla(self):
        """adb ile dokunma için takip numarası ve ham yazım hazırlığı (bir kez)."""
        if self.adbsiz:
            raise RuntimeError("Fare kipinde adb dokunması kullanılmaz.")
        if self._adb_hazir:
            return
        self._adb_hazir = True
        if InputManager._global_tracking_id == 0:
            InputManager._global_tracking_id = self._tracking_id_baslangici()
        # Ham yazım: kabuk 64 bit ise input_event 24 bayt (timeval 2x8), 32 bit ise 16 bayt
        if self.persistent_shell and self.protocol == "MT" and self.has_mt_tracking:
            try:
                cikti = subprocess.run(
                    [self.adb_yolu, "-s", self.seri, "shell", "od -An -tx1 -N5 /system/bin/sh"],
                    capture_output=True, text=True, timeout=5,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.split()
                if cikti[:4] == ["7f", "45", "4c", "46"]:
                    self._olay_bicimi = "<qqHHi" if cikti[4] == "02" else "<llHHi"
                    self.bekleme_cihazi = self._bekleme_cihazi_bul()
                    self.persistent_shell.ham_cihaz_ayarla(self.device_node, self.bekleme_cihazi)
                    self.ham_yazim = True
            except Exception as e:
                log_yaz(f"Ham dokunma yazımı açılamadı, sendevent kullanılacak: {e}", "UYARI", etiket=self.port)
        if self.ham_yazim and self.bekleme_cihazi:
            yontem = "ham, zamanlama cihazda"
        elif self.ham_yazim:
            yontem = "ham, zamanlama bilgisayarda"
        else:
            yontem = "sendevent"
        log_yaz(f"Dokunma yazımı: {yontem}", "BİLGİ", etiket=self.port)

    def _bekleme_cihazi_bul(self):
        """Hiç olay üretmeyen bir giriş cihazı (uyku/güç düğmesi): cihazda bekleme (read -t) için okunur."""
        import os
        try:
            with open(f"device_cache_{self.port}.txt", encoding="utf-8") as f:
                bloklar = f.read().split("add device")
        except Exception:
            return None
        adaylar = {}
        for blok in bloklar:
            satirlar = blok.strip().splitlines()
            if not satirlar:
                continue
            dugum = satirlar[0].split(":")[-1].strip()
            ad = next((l.split('"')[1].lower() for l in satirlar if "name:" in l and '"' in l), "")
            if dugum.startswith("/dev/input/") and dugum != self.device_node:
                adaylar[ad] = dugum
        for tercih in ("sleep button", "power button"):
            if tercih in adaylar:
                return adaylar[tercih]
        return None

    def _tid_dosyasi(self):
        return f"tracking_id_{self.port}.json"

    def _acilis_zamani(self):
        """Emülatörün açılış zamanı (/proc/stat btime): yeniden başladı mı anlamak için."""
        try:
            cikti = subprocess.run([self.adb_yolu, "-s", self.seri, "shell", "grep btime /proc/stat"],
                                   capture_output=True, text=True, timeout=5,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.split()
            return int(cikti[1]) if len(cikti) >= 2 else None
        except Exception:
            return None

    def _tracking_id_baslangici(self):
        """Gerçek sürücüde tracking ID emülatör açıldığından beri artar; bot yeniden başlayınca geri dönmemeli.
        Emülatör aynı açılıştaysa kaydedilen değerden devam edilir (arada elle yapılan dokunuşlar için birkaç
        sayı atlanır); emülatör yeniden açıldıysa küçük rastgele bir değerden başlanır."""
        import json
        self._btime = self._acilis_zamani()
        try:
            with open(self._tid_dosyasi(), encoding="utf-8") as f:
                kayit = json.load(f)
            if self._btime and kayit.get("btime") == self._btime:
                return int(kayit["id"]) + random.randint(3, 40)
        except Exception:
            pass
        return random.randint(50, 300)

    def _tracking_id_kaydet(self):
        import json
        try:
            with open(self._tid_dosyasi(), "w", encoding="utf-8") as f:
                json.dump({"id": InputManager._global_tracking_id, "btime": getattr(self, "_btime", None)}, f)
        except Exception:
            pass

    def _next_tracking_id(self):
        """Anti-Cheat: Monoton artan tracking ID üretir.
        Gerçek touch driver'lar tracking ID'yi 0,1,2,3... şeklinde artırır.
        random.randint() kullanmak bot imzasıdır.
        Başlangıç değeri rastgele (0'dan başlamaz)."""
        InputManager._global_tracking_id += 1
        # Taşmayı önle (gerçek driver'lar da wraparound yapar)
        if InputManager._global_tracking_id > 65535:
            InputManager._global_tracking_id = 0
        self._tracking_id_kaydet()
        return InputManager._global_tracking_id

    def _detect_touch_device(self):
        """Detects the best input device node based on capabilities and scoring.

        Anti-Cheat İyileştirmesi: getevent -p sonucu dosyaya cache'lenir.
        Her başlatmada process forklamak yerine cache'den okunur.

        Öncelik sırası:
        1. BTN desteği olan (KEY section) cihazlar — touch release yapabilmeli
        2. MT protokolü > ST protokolü (ancak BTN yoksa MT kullanılamaz)
        3. Daha geniş menzil = daha hassas
        """
        import os
        cache_dosya = f"device_cache_{self.port}.txt"
        sonuc = None

        # Anti-Cheat: Önce cache'den oku (getevent process forklamayı engeller)
        if os.path.exists(cache_dosya):
            try:
                with open(cache_dosya, 'r', encoding='utf-8') as f:
                    sonuc = f.read()
                if sonuc.strip():
                    log_yaz(f"Cihaz bilgisi cache'den okundu.", "BİLGİ", etiket=self.port)
            except:
                sonuc = None

        # Cache yoksa veya boşsa, getevent çalıştır ve cache'le (fare kipinde adb yok: varsayılan eksenler)
        if not sonuc and self.fare is not None:
            return None
        if not sonuc:
            try:
                komut = f'"{self.adb_yolu}" -s {self.seri} shell "getevent -p"'
                sonuc = subprocess.run(komut, shell=True, capture_output=True, text=True).stdout
                # Cache'e kaydet
                if sonuc.strip():
                    with open(cache_dosya, 'w', encoding='utf-8') as f:
                        f.write(sonuc)
            except Exception as e:
                log_yaz(f"getevent çalıştırılamadı: {e}", "HATA")
                sonuc = ""

        try:

            best_device = None
            best_score = -1

            devices = sonuc.split("add device")
            for dev_block in devices:
                if not dev_block.strip(): continue

                lines = dev_block.splitlines()
                dev_node = lines[0].split(":")[-1].strip()
                dev_name = ""

                score = 0
                tmp_max_x = 0
                tmp_max_y = 0
                tmp_protocol = "ST"
                tmp_btn = 0  # 0 = BTN desteği yok
                tmp_has_tracking = False
                has_btn = False

                for line in lines:
                    if "name:" in line:
                        dev_name = line.split('"')[1].lower()
                        if "touch" in dev_name:
                            score += 5
                        elif "mouse" in dev_name:
                            score += 3

                    # Protocol & Range
                    if " 0035" in line:  # MT_X
                        tmp_protocol = "MT"
                        score += 3
                        if "max" in line: tmp_max_x = int(line.split("max")[-1].split(",")[0].strip())
                    elif " 0036" in line:  # MT_Y
                        if "max" in line: tmp_max_y = int(line.split("max")[-1].split(",")[0].strip())
                    elif " 0039" in line:  # MT_TRACKING_ID
                        tmp_has_tracking = True
                        score += 2

                    elif " 0000" in line and tmp_protocol == "ST":  # ABS_X
                        score += 3
                        if "max" in line: tmp_max_x = int(line.split("max")[-1].split(",")[0].strip())
                    elif " 0001" in line and tmp_protocol == "ST":  # ABS_Y
                        if "max" in line: tmp_max_y = int(line.split("max")[-1].split(",")[0].strip())

                    # Click capability — EN KRİTİK KRITER
                    if " 0110" in line:  # BTN_LEFT
                        tmp_btn = 272
                        has_btn = True
                        score += 15  # BTN desteği çok önemli (release yapabilmek için)
                    elif " 0330" in line or " 014a" in line:  # BTN_TOUCH (Hex: 014a)
                        tmp_btn = 330
                        has_btn = True
                        score += 15

                # BTN desteği olmayan cihazları diskalifiye et (touch release yapamaz)
                if not has_btn:
                    log_yaz(f"Cihaz atlandı (BTN desteği yok): {dev_node} ({dev_name})", "BİLGİ",
                            etiket=self.port)
                    continue

                if tmp_max_x > 0 and tmp_max_y > 0:
                    if score > best_score:
                        best_score = score
                        best_device = dev_node
                        self.max_x = tmp_max_x
                        self.max_y = tmp_max_y
                        self.protocol = tmp_protocol
                        self.btn_code = tmp_btn
                        self.has_mt_tracking = tmp_has_tracking

            if best_device:
                log_yaz(
                    f"Cihaz Seçildi: {best_device} ({best_score}p), Protokol: {self.protocol}, "
                    f"Tuş: {self.btn_code}, Menzil: {self.max_x}x{self.max_y}",
                    "BAŞARILI", etiket=self.port)
                return best_device

        except Exception as e:
            log_yaz(f"Cihaz tespiti hatası: {e}", "HATA")

        log_yaz(f"Cihaz bulunamadı, varsayılan kullanılıyor.", "UYARI", etiket=self.port)
        return "/dev/input/event5"


    def _coord_to_abs(self, x, y):
        """Ekran pikselini (1920x1080) cihaz eksenine çevirir; ekran dışına taşmaz."""
        x = min(1919, max(0, x))
        y = min(1079, max(0, y))
        return int(round(x * self.max_x / 1919)), int(round(y * self.max_y / 1079))

    # ------------------------------------------------------------------
    # Kare yazımı ve hassas zamanlama
    # ------------------------------------------------------------------
    def _kare_bayt(self, olaylar):
        olaylar = list(olaylar) + [(0, 0, 0)]  # + SYN_REPORT
        return b"".join(struct.pack(self._olay_bicimi, 0, 0, t, c, v) for t, c, v in olaylar)

    def _kare(self, olaylar):
        """Bir kareyi (olaylar + SYN_REPORT) tek seferde cihaza yazar."""
        self._adb_yolunu_hazirla()
        if self.ham_yazim and self.persistent_shell.ham_yaz(self._kare_bayt(olaylar)):
            return
        komut = " ; ".join(f"sendevent {self.device_node} {t} {c} {v}" for t, c, v in list(olaylar) + [(0, 0, 0)])
        if self.persistent_shell:
            self.persistent_shell.send_command(komut)
        else:
            subprocess.run([self.adb_yolu, "-s", self.seri, "shell", komut], capture_output=True)

    def _oynat(self, plan):
        """plan: [(bu kareden önce beklenecek sn, olaylar), ...]
        Cihazda bekleme varsa bütün hareket tek satırda gider, kare zamanlaması cihazda tutulur
        (ADB yolundaki gecikme kareleri birbirine yaklaştıramaz); yoksa bilgisayar tarafında zamanlanır.
        İki durumda da hareket bitene kadar dönülmez."""
        if self.adbsiz:
            if any(t == 3 and c == 47 for _, olaylar in plan for t, c, _v in olaylar):
                log_yaz("Çok parmaklı hareket fare kipinde yapılamaz, atlandı.", "GİZLİ", etiket=self.port)
                return
            if not self.fare_bekle():
                log_yaz("LDPlayer penceresi hazır olmadı, dokunuş atlandı.", "UYARI", etiket=self.port)
                return
            self.fare.oynat(plan, self.max_x, self.max_y)
            return
        self._adb_yolunu_hazirla()
        toplam = sum(bekle for bekle, _ in plan)
        if self.ham_yazim and self.bekleme_cihazi:
            parcalar = []
            for bekle, olaylar in plan:
                # Her karenin yazımı cihazda ~0.8 ms sürüyor: bekleme o kadar kısaltılır (60 Hz korunur)
                bekle_cihaz = bekle - 0.0008
                if bekle_cihaz > 0.0005:
                    parcalar.append(f"w {bekle_cihaz:.4f}")
                parcalar.append("h " + self.persistent_shell.hex_metin(self._kare_bayt(olaylar)))
            if self.persistent_shell.ham_satir("; ".join(parcalar)):
                self._bekle_kesin(toplam + 0.015)
                return
        for bekle, olaylar in plan:
            self._bekle_kesin(bekle)
            self._kare(olaylar)

    @property
    def fare_kipi(self):
        return bool(self.fare and self.fare.hazir())

    @staticmethod
    def _bekle_kesin(saniye):
        """Milisaniye hassasiyetinde bekler (kare aralıkları için)."""
        bitis = time.perf_counter() + max(0.0, saniye)
        kalan = bitis - time.perf_counter()
        if kalan > 0.003:
            time.sleep(kalan - 0.002)
        while time.perf_counter() < bitis:
            pass

    @staticmethod
    def _kare_araligi():
        """LDPlayer fare örneklemesi: ~16.6 ms (ölçülen 15.1-16.9), ara sıra bir kare atlanır."""
        dt = min(0.0186, max(0.0150, random.gauss(0.01665, 0.0006)))
        if random.random() < 0.03:
            dt *= 2
        return dt

    def _basis_karesi(self, ax, ay, tid):
        if self.protocol == "MT":
            # LDPlayer sırası: TRACKING_ID, BTN_TOUCH, PRESSURE, X, Y
            olaylar = [(3, 57, tid), (1, self.btn_code, 1)]
            if self.basinc_gonder:
                olaylar.append((3, 58, 1))
            return olaylar + [(3, 53, ax), (3, 54, ay)]
        return [(3, 0, ax), (3, 1, ay), (1, self.btn_code, 1)]

    def _birakma_karesi(self):
        if self.protocol == "MT":
            return [(3, 57, -1), (1, self.btn_code, 0)]
        return [(1, self.btn_code, 0)]

    def _hareket_karesi(self, ax, ay, onceki):
        """Yalnızca değişen eksenler (çekirdek de aynı değeri düşürür); hiçbiri değişmediyse None."""
        kx, ky = (53, 54) if self.protocol == "MT" else (0, 1)
        olaylar = []
        if ax != onceki[0]:
            olaylar.append((3, kx, ax))
        if ay != onceki[1]:
            olaylar.append((3, ky, ay))
        return olaylar or None

    def _bimodal_hold_time(self, hold_time_ms=None):
        """Basılı tutma süresi (ms). RoK'ta <40 ms dokunuşlar kare atlamasıyla kaybolabildiği için alt sınır var."""
        if hold_time_ms is not None:
            return hold_time_ms + random.uniform(-15, 20)
        if random.random() < 0.30:
            return max(40, random.gauss(65, 12))  # hızlı refleks tıklaması
        return max(70, min(220, random.gauss(120, 25)))  # normal tıklama

    # ------------------------------------------------------------------
    # Dokunma
    # ------------------------------------------------------------------
    def human_tap(self, x, y, variance=4, hold_time_ms=None):
        """Tek dokunuş: basış karesi, basılıyken ara sıra 1-2 piksellik kıpırdama, bırakma karesi.
        Fareyle tıklarken el çoğu zaman kıpırdamaz, bazen 1-2 piksel kayar (%30)."""
        sx = int(round(x + random.gauss(0, variance / 2))) if variance else int(round(x))
        sy = int(round(y + random.gauss(0, variance / 2))) if variance else int(round(y))
        sx, sy = min(1919, max(0, sx)), min(1079, max(0, sy))
        hold = self._bimodal_hold_time(hold_time_ms) / 1000.0
        ax, ay = self._coord_to_abs(sx, sy)

        plan = [(0.0, self._basis_karesi(ax, ay, self._next_tracking_id()))]
        gecen = 0.0
        if random.random() < 0.30 and hold > 0.05:
            konum = (ax, ay)
            anlar = sorted(random.uniform(0.25, 0.85) * hold for _ in range(random.choice([1, 1, 2])))
            for an in anlar:
                yeni = (konum[0] + random.choice([-1, 0, 1]), konum[1] + random.choice([-1, 0, 1]))
                if random.random() < 0.25:
                    yeni = (yeni[0] + random.choice([-1, 1]), yeni[1])
                yeni = self._coord_to_abs(yeni[0], yeni[1])
                kare = self._hareket_karesi(yeni[0], yeni[1], konum)
                if kare:
                    plan.append((an - gecen, kare))
                    gecen = an
                    konum = yeni
        plan.append((hold - gecen, self._birakma_karesi()))
        self._oynat(plan)
        self.last_x, self.last_y = sx, sy

    # ------------------------------------------------------------------
    # İki parmakla yakınlaştırma
    # ------------------------------------------------------------------
    def human_pinch(self, cx, cy, ilk_aralik, son_aralik, duration_ms=None):
        """İki parmakla yakınlaştırma/uzaklaştırma (son_aralik > ilk_aralik: yakınlaştır).
        Çok dokunuşlu protokol B: parmaklar SLOT 0 ve 1'de. Gerçek el gibi:
        - ikinci parmak birinciden 1-3 kare sonra değer, kalkarken de biri önce kalkar
        - parmak ekseni rastgele açılı, merkez hareket boyunca hafifçe kayar, iki parmak tam simetrik açılmaz
        - aralık minimum-sarsıntı profiliyle değişir (~60 Hz)
        Son karede SLOT 0 seçili bırakılır: tek parmak kareleri SLOT göndermediği için yuva 0'da kalmalı."""
        if self.protocol != "MT":
            return False
        sure = max(0.25, (duration_ms or random.randint(380, 750)) / 1000.0)
        aci = random.uniform(0, math.pi)
        ux, uy = math.cos(aci), math.sin(aci)
        kayma_x, kayma_y = random.gauss(0, 18), random.gauss(0, 18)
        oran0 = random.uniform(0.42, 0.58)  # 0. parmağın aralıktaki payı (tam simetrik değil)

        def parmaklar(u, titreme=True):
            d = ilk_aralik + (son_aralik - ilk_aralik) * u
            mx, my = cx + kayma_x * u, cy + kayma_y * u
            p0 = (mx - ux * d * oran0, my - uy * d * oran0)
            p1 = (mx + ux * d * (1 - oran0), my + uy * d * (1 - oran0))
            if titreme:
                p0 = (p0[0] + random.gauss(0, 0.4), p0[1] + random.gauss(0, 0.4))
                p1 = (p1[0] + random.gauss(0, 0.4), p1[1] + random.gauss(0, 0.4))
            return self._coord_to_abs(*p0), self._coord_to_abs(*p1)

        basinc = [(3, 58, 1)] if self.basinc_gonder else []
        (a0, b0), (a1, b1) = parmaklar(0.0, titreme=False)
        plan = [(0.0, [(3, 47, 0), (3, 57, self._next_tracking_id()), (1, self.btn_code, 1)] + basinc +
                 [(3, 53, a0), (3, 54, b0)])]
        bekleyen = sum(self._kare_araligi() for _ in range(random.randint(1, 3)))
        plan.append((bekleyen, [(3, 47, 1), (3, 57, self._next_tracking_id())] + basinc + [(3, 53, a1), (3, 54, b1)]))
        bekleyen = min(0.12, max(0.02, random.lognormvariate(math.log(0.05), 0.4)))
        konum = [(a0, b0), (a1, b1)]
        t = tau = 0.0
        while tau < 1.0:
            dt = self._kare_araligi()
            t += dt
            bekleyen += dt
            tau = min(1.0, t / sure)
            u = 10 * tau ** 3 - 15 * tau ** 4 + 6 * tau ** 5
            yeni = parmaklar(u, titreme=tau < 1.0)
            olaylar = []
            for slot in (0, 1):
                kare = self._hareket_karesi(yeni[slot][0], yeni[slot][1], konum[slot])
                if kare:
                    olaylar += [(3, 47, slot)] + kare
                    konum[slot] = yeni[slot]
            if olaylar:
                plan.append((bekleyen, olaylar))
                bekleyen = 0.0
        # Önce bir parmak kalkar, 1-2 kare sonra diğeri; son seçili yuva 0
        ilk_kalkan = random.choice((0, 1))
        plan.append((bekleyen + random.uniform(0.05, 0.14), [(3, 47, ilk_kalkan), (3, 57, -1)]))
        son = [(3, 47, 1 - ilk_kalkan), (3, 57, -1), (1, self.btn_code, 0)]
        if 1 - ilk_kalkan != 0:
            son.append((3, 47, 0))
        plan.append((sum(self._kare_araligi() for _ in range(random.randint(1, 2))), son))
        self._oynat(plan)
        return True

    # ------------------------------------------------------------------
    # Kaydırma
    # ------------------------------------------------------------------
    def human_swipe(self, x1, y1, x2, y2, duration_ms=None, firlat=False):
        """Fareyle sürükleme: hafif kavisli yol (kavis kaydırma yönüne dik), minimum-sarsıntı hız profili
        (yavaş başlar, hızlanır, sona doğru yavaşlar), ~60 Hz kareler, sonda kısa duraklama ve bırakma
        (sonda durulduğu için liste/harita fırlatılmaz, kaydırma mesafesi korunur).
        firlat=True: hareket henüz hızlıyken (yolun %55-80'inde) duraksamadan bırakılır: harita kayarak devam eder.
        Yalnızca kaydırma mesafesinin önemli olmadığı yerlerde (haritada gezinme)."""
        if not duration_ms:
            duration_ms = random.randint(450, 950)
        sure = max(0.12, duration_ms / 1000.0)
        dx, dy = x2 - x1, y2 - y1
        uzunluk = math.hypot(dx, dy) or 1.0
        # Kavis: kontrol noktası, orta noktadan kaydırma yönüne DİK sapar (uzunluğun ~%4'ü)
        sapma = max(-0.10, min(0.10, random.gauss(0, 0.04))) * uzunluk
        nx, ny = -dy / uzunluk, dx / uzunluk
        kx = (x1 + x2) / 2 + nx * sapma
        ky = (y1 + y2) / 2 + ny * sapma

        def nokta(u):
            return ((1 - u) ** 2 * x1 + 2 * (1 - u) * u * kx + u ** 2 * x2,
                    (1 - u) ** 2 * y1 + 2 * (1 - u) * u * ky + u ** 2 * y2)

        ax, ay = self._coord_to_abs(x1, y1)
        konum = (ax, ay)
        plan = [(0.0, self._basis_karesi(ax, ay, self._next_tracking_id()))]
        # Basıp harekete başlamadan önceki kısa an
        bekleyen = min(0.12, max(0.02, random.lognormvariate(math.log(0.045), 0.45)))

        t = 0.0
        tau = 0.0
        kesme = random.uniform(0.55, 0.8) if firlat else 1.0
        son_nokta = (x1, y1)
        while tau < kesme:
            # Son kare de tam bir kare aralığı sonra gelir (kırpılmış kısa aralık 60 Hz örneklemede olmaz)
            dt = self._kare_araligi()
            t += dt
            bekleyen += dt
            tau = min(1.0, t / sure)
            u = 10 * tau ** 3 - 15 * tau ** 4 + 6 * tau ** 5  # minimum-sarsıntı profili
            px, py = nokta(u)
            son_nokta = (px, py)
            if tau < 1.0:  # el titremesi (son nokta tam hedefte)
                px += random.gauss(0, 0.35)
                py += random.gauss(0, 0.35)
            yeni = self._coord_to_abs(px, py)
            kare = self._hareket_karesi(yeni[0], yeni[1], konum)
            if kare:  # fare kıpırdamadıysa kare yok (LDPlayer da göndermez), süre sonraki kareye eklenir
                plan.append((bekleyen, kare))
                bekleyen = 0.0
                konum = yeni

        if firlat:
            # Hareket halindeyken bırak: bir kare aralığı sonra
            plan.append((bekleyen + self._kare_araligi(), self._birakma_karesi()))
            self._oynat(plan)
            self.last_x, self.last_y = int(son_nokta[0]), int(son_nokta[1])
            return
        # Hedefte kısa duraklama, sonra bırak
        plan.append((bekleyen + random.uniform(0.07, 0.18), self._birakma_karesi()))
        self._oynat(plan)
        self.last_x, self.last_y = x2, y2
