import random
import time
import subprocess
import math
from utils.logger import log_yaz


class InputManager:
    """
    Simulates human-like touch events by directly pushing sendevent commands.
    
    Anti-Cheat İyileştirmeleri:
    - Hold time dağılımı düzeltildi: Bimodal dağılım (hızlı + normal)
    - Event sırası varyasyonu (%20 ihtimalle sıra değişir)
    - Touch area/width randomization
    - ST protokolünde de sendevent kullanılıyor (input swipe kaldırıldı)
    - BlueStacks desteği kaldırıldı (sadece LDPlayer MT)
    - Açık 1: usleep jitter — donanım interrupt gürültüsü simülasyonu
    - Açık 2: Tracking ID senkronizasyonu — gerçek driver'dan ID okuma
    - Açık 3: Sigmoid basınç eğrisi + touch_minor eliptik parmak alanı
    """
    # Anti-Cheat: Monoton artan tracking ID (gerçek touch driver davranışı)
    _global_tracking_id = 0

    def __init__(self, adb_yolu, port, device_node=None, persistent_shell=None):
        self.adb_yolu = adb_yolu
        self.port = port
        self.persistent_shell = persistent_shell
        self.device_node = device_node
        self.max_x = 65535
        self.max_y = 65535
        self.protocol = "ST"
        self.btn_code = 330  # Default to BTN_TOUCH
        self.has_mt_tracking = False
        self.last_x = None
        self.last_y = None

        if not self.device_node:
            self.device_node = self._detect_touch_device()

        # Açık 2: Başlangıçta gerçek driver'dan tracking ID senkronize et
        self._sync_tracking_id()

    def _sync_tracking_id(self):
        """Açık 2: Gerçek driver'dan son tracking ID'yi oku ve senkronize et.
        
        Bot kendi ID sekansını 0'dan başlatırsa, gerçek driver zaten 400'lerde olabilir.
        Bu desenkronizasyon bir enjeksiyon kanıtıdır. Bu metod cihazdan son kullanılan
        tracking ID'yi okuyarak botumuzu gerçek sekansa yaklaştırır.
        """
        if self.protocol != "MT":
            if InputManager._global_tracking_id == 0:
                InputManager._global_tracking_id = random.randint(50, 300)
            return

        try:
            # getevent -c 10 ile son birkaç event'i yakala, 0039 (MT_TRACKING_ID) ara
            if self.persistent_shell:
                # Persistent shell üzerinden kısa bir getevent dinle
                komut = f"timeout 1 getevent -l {self.device_node} 2>/dev/null | grep ABS_MT_TRACKING_ID | tail -1"
                out = self.persistent_shell.send_command(komut)
                out = out if out else ""
            else:
                komut = (
                    f'"{self.adb_yolu}" -s 127.0.0.1:{self.port} '
                    f'shell "timeout 1 getevent -l {self.device_node} 2>/dev/null | grep ABS_MT_TRACKING_ID | tail -1"'
                )
                result = subprocess.run(komut, shell=True, capture_output=True, text=True, timeout=3)
                out = result.stdout

            if out and "ABS_MT_TRACKING_ID" in out:
                # Format: /dev/input/eventX: EV_ABS ABS_MT_TRACKING_ID 0000002a
                hex_val = out.strip().split()[-1]
                real_id = int(hex_val, 16)
                if 0 < real_id < 65535:
                    InputManager._global_tracking_id = real_id
                    log_yaz(f"Tracking ID senkronize edildi: {real_id}", "BİLGİ", etiket=self.port)
                    return
            
            # Event yakalanamadıysa, rastgele bir offset ile başla (0'dan başlamaktan iyidir)
            if InputManager._global_tracking_id == 0:
                InputManager._global_tracking_id = random.randint(50, 300)
                log_yaz(f"Tracking ID rastgele offset: {InputManager._global_tracking_id}", "BİLGİ", etiket=self.port)
        except Exception:
            # Timeout veya parse hatası — sessizce devam et, mevcut ID'yi koru
            if InputManager._global_tracking_id == 0:
                InputManager._global_tracking_id = random.randint(50, 300)

    def _next_tracking_id(self):
        """Anti-Cheat: Monoton artan tracking ID üretir.
        Gerçek touch driver'lar tracking ID'yi 0,1,2,3... şeklinde artırır.
        random.randint() kullanmak bot imzasıdır.
        
        Açık 2 İyileştirmesi: Başlangıç değeri _sync_tracking_id() ile
        gerçek driver sekansından okunur, 0'dan başlamaz."""
        InputManager._global_tracking_id += 1
        # Taşmayı önle (gerçek driver'lar da wraparound yapar)
        if InputManager._global_tracking_id > 65535:
            InputManager._global_tracking_id = 0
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

        # Cache yoksa veya boşsa, getevent çalıştır ve cache'le
        if not sonuc:
            try:
                komut = f'"{self.adb_yolu}" -s 127.0.0.1:{self.port} shell "getevent -p"'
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
        abs_x = int((x / 1920) * self.max_x)
        abs_y = int((y / 1080) * self.max_y)
        return abs_x, abs_y

    def _execute_shell(self, commands):
        cmd_str = " ; ".join(commands)
        if self.persistent_shell:
            self.persistent_shell.send_command(cmd_str)
        else:
            # Çift tırnak yerine tek tırnak kullan dış sarmalayıcıda injection riskine karşı
            komut = f'"{self.adb_yolu}" -s 127.0.0.1:{self.port} shell \'{cmd_str}\''
            subprocess.run(komut, shell=True, capture_output=True)

    def _get_bezier_points(self, p0, p1, p2, num_points=8):
        points = []
        for i in range(num_points + 1):
            t = i / num_points
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
            points.append((int(x), int(y)))
        return points

    def _micro_delay(self):
        """Anti-Cheat: sendevent'ler arası mikro gecikme.
        
        Gerçek donanımda her event arası 50-500μs interrupt gecikmesi vardır.
        Shell üzerinden art arda sendevent göndermek 0μs gap oluşturur ki
        bu bir enjeksiyon kanıtıdır. Bu metod gerçek donanım interrupt
        zamanlamasını simüle eder.
        """
        return f"usleep {random.randint(60, 350)}"

    def _jittered_sleep(self, base_us):
        """Açık 1: Gerçek donanım interrupt jitter simülasyonu.
        
        Gerçek dokunmatik ekran donanımı tam yuvarlak değerlerde interrupt üretmez.
        usleep 100000 yerine usleep 97438 veya 103211 gibi değerler göndererek
        shell overhead kaynaklı yapay timestamp düzenliliğini kırarız.
        
        Gaussian jitter: ~%3-8 standart sapma (gerçek donanım ölçümlerine yakın)
        """
        jitter = random.gauss(0, base_us * 0.05)  # %5 std sapma
        actual = max(1000, int(base_us + jitter))
        return f"usleep {actual}"

    def _sigmoid_pressure(self, hiz_carpani, base_pressure):
        """Açık 3: Sigmoid eğrisi ile non-lineer gerçek parmak fiziği.
        
        Lineer (0.6 + 0.4 * x) yerine sigmoid fonksiyonu kullanır.
        Gerçek parmak basıncı hıza göre non-lineer tepki verir:
        - Yavaş bölgelerde basınç yüksek ve stabil
        - Hızlı bölgelerde basınç düşük ve dalgalı
        - Geçiş bölgesinde keskin değişim (sigmoid'in doğası)
        """
        # Sigmoid: yavaş değişim sınırlarda, hızlı değişim ortada
        k = 6.0  # eğim sertliği
        x = hiz_carpani - 0.5  # merkezi kaydır
        sigmoid = 1.0 / (1.0 + math.exp(-k * x))
        # Basınç aralığı: %50 ile %110 arası
        carpan = 0.5 + 0.6 * sigmoid
        p = int(base_pressure * carpan)
        # Gerçekçi noise: parmak nemi simülasyonu
        noise = random.gauss(0, 3)
        return max(15, min(90, p + int(noise)))

    def _bimodal_hold_time(self, hold_time_ms=None):
        """Anti-Cheat: Bimodal hold time dağılımı.
        
        Rise of Kingdoms gibi ağır oyunlarda çok hızlı tıklamalar (<80ms) oyun motoru
        (Unity/Cocos) tarafından frame atlaması nedeniyle yok sayılabilir (tıklar ama işlemez).
        Bu yüzden minimum süreleri artırdık.
        """
        if hold_time_ms is not None:
            # Dışarıdan verilmişse, etrafına jitter ekle
            return hold_time_ms + random.uniform(-15, 20)

        if random.random() < 0.30:
            # Hızlı refleks tıklaması (Artırıldı: ~100ms)
            return max(85, random.gauss(110, 15))
        else:
            # Normal düşünülmüş tıklama (Artırıldı: ~180ms)
            return max(130, min(400, random.gauss(180, 40)))

    def human_tap(self, x, y, variance=4, hold_time_ms=None):
        """Anti-Cheat Hardened Touch Event.
        
        İyileştirmeler:
        - Bimodal hold time (30-80ms → 55-250ms)
        - Event sırası varyasyonu (%20)
        - ST protokolünde de sendevent (input swipe kaldırıldı → FLAG_INJECTED yok)
        - Touch area/pressure gerçekçi gaussian profil
        """
        # Anti-Cheat: Gaussian Distribution (Normal Dağılım) for coordinate variance
        # Gerçek insanlar hedefin tam ortasına daha çok, kenarlara daha nadir basarlar.
        # random.randint ise eşit (uniform) dağılım oluşturur, bu şüphelidir.
        sx = int(x + random.gauss(0, variance/2))
        sy = int(y + random.gauss(0, variance/2))

        dev = self.device_node
        btn = self.btn_code if self.btn_code else 330

        # Anti-Cheat: Bimodal hold time
        hold_ms = self._bimodal_hold_time(hold_time_ms)
        hold_us = int(hold_ms * 1000)

        if self.protocol == "MT" and self.has_mt_tracking:
            # MT protokolü — sendevent ile doğrudan touch event (en gizli yöntem)
            abs_x, abs_y = self._coord_to_abs(sx, sy)

            # Dokunma bırakma kayması (Touch drift on release) simülasyonu
            drift_x = random.randint(-3, 3)
            drift_y = random.randint(-3, 3)
            if drift_x == 0: drift_x = random.choice([-1, 1])
            if drift_y == 0: drift_y = random.choice([-1, 1])

            drift_abs_x, drift_abs_y = self._coord_to_abs(sx + drift_x, sy + drift_y)

            # Hold süresini iki parçaya bölüyoruz: ilk basış ve kayma sonrası bekleme
            sleep1_us = int(hold_us * 0.7)
            sleep2_us = int(hold_us * 0.3)
            tid = self._next_tracking_id()
            # Anti-Cheat: Gaussian basınç profili (gerçek parmak simülasyonu)
            # Tasarım tutarlılığı için sigmoid fonksiyonunu kullanıyoruz (hiz_carpani=1.0)
            pressure = self._sigmoid_pressure(1.0, 52)
            touch_major = int(max(4, min(14, random.gauss(8, 2.5))))
            
            # Açık 3: touch_minor ekle (eliptik parmak alanı simülasyonu)
            touch_minor = int(max(3, min(10, touch_major * random.uniform(0.65, 0.85))))
            # Bırakma anında basınç kademeli düşer
            release_pressure = int(max(1, min(15, random.gauss(5, 3))))

            # Anti-Cheat: Event sırası varyasyonu
            # Gerçek driver'larda PRESSURE ve TOUCH_MAJOR sırası bazen değişir
            md = self._micro_delay
            if random.random() < 0.20:
                # Sıra: TRACKING_ID → PRESSURE → TOUCH_MAJOR → X → Y
                touch_events = (
                    f"sendevent {dev} 3 57 {tid} ; {md()} ; "
                    f"sendevent {dev} 3 58 {pressure} ; {md()} ; "
                    f"sendevent {dev} 3 48 {touch_major} ; {md()} ; "
                    f"sendevent {dev} 3 49 {touch_minor} ; {md()} ; "
                    f"sendevent {dev} 3 53 {abs_x} ; {md()} ; "
                    f"sendevent {dev} 3 54 {abs_y} ; "
                )
            else:
                # Normal sıra: TRACKING_ID → TOUCH_MAJOR → PRESSURE → X → Y
                touch_events = (
                    f"sendevent {dev} 3 57 {tid} ; {md()} ; "
                    f"sendevent {dev} 3 48 {touch_major} ; {md()} ; "
                    f"sendevent {dev} 3 49 {touch_minor} ; {md()} ; "
                    f"sendevent {dev} 3 58 {pressure} ; {md()} ; "
                    f"sendevent {dev} 3 53 {abs_x} ; {md()} ; "
                    f"sendevent {dev} 3 54 {abs_y} ; "
                )

            full_cmd = (
                touch_events +
                f"{md()} ; sendevent {dev} 1 {btn} 1 ; "
                f"{md()} ; sendevent {dev} 0 0 0 ; "
                f"{self._jittered_sleep(sleep1_us)} ; "
                # Kayma/Drift olayları
                f"sendevent {dev} 3 53 {drift_abs_x} ; {md()} ; "
                f"sendevent {dev} 3 54 {drift_abs_y} ; {md()} ; "
                f"sendevent {dev} 0 0 0 ; "
                f"{self._jittered_sleep(sleep2_us)} ; "
                f"sendevent {dev} 3 48 0 ; {md()} ; "
                f"sendevent {dev} 3 49 0 ; {md()} ; "
                f"sendevent {dev} 3 58 {release_pressure} ; {md()} ; "
                f"sendevent {dev} 3 57 -1 ; {md()} ; "
                f"sendevent {dev} 1 {btn} 0 ; {md()} ; "
                f"sendevent {dev} 0 0 0"
            )
            if self.persistent_shell:
                self.persistent_shell.send_command(full_cmd)
            else:
                komut = f'"{self.adb_yolu}" -s 127.0.0.1:{self.port} shell "{full_cmd}"'
                subprocess.run(komut, shell=True, capture_output=True)
        else:
            # ST protokolü — sendevent ile (input swipe KALDIRILDI, FLAG_INJECTED riski yok)
            abs_x, abs_y = self._coord_to_abs(sx, sy)

            # Drift
            drift_x = random.randint(-3, 3)
            drift_y = random.randint(-3, 3)
            if drift_x == 0: drift_x = random.choice([-1, 1])
            if drift_y == 0: drift_y = random.choice([-1, 1])
            drift_abs_x, drift_abs_y = self._coord_to_abs(sx + drift_x, sy + drift_y)

            sleep1_us = int(hold_us * 0.7)
            sleep2_us = int(hold_us * 0.3)

            md = self._micro_delay
            full_cmd = (
                f"sendevent {dev} 3 0 {abs_x} ; {md()} ; "
                f"sendevent {dev} 3 1 {abs_y} ; {md()} ; "
                f"sendevent {dev} 1 {btn} 1 ; {md()} ; "
                f"sendevent {dev} 0 0 0 ; "
                f"{self._jittered_sleep(sleep1_us)} ; "
                # Drift
                f"sendevent {dev} 3 0 {drift_abs_x} ; {md()} ; "
                f"sendevent {dev} 3 1 {drift_abs_y} ; {md()} ; "
                f"sendevent {dev} 0 0 0 ; "
                f"{self._jittered_sleep(sleep2_us)} ; "
                f"sendevent {dev} 1 {btn} 0 ; {md()} ; "
                f"sendevent {dev} 0 0 0"
            )
            if self.persistent_shell:
                self.persistent_shell.send_command(full_cmd)
            else:
                komut = f'"{self.adb_yolu}" -s 127.0.0.1:{self.port} shell "{full_cmd}"'
                subprocess.run(komut, shell=True, capture_output=True)

        self.last_x = sx
        self.last_y = sy

    def human_swipe(self, x1, y1, x2, y2, duration_ms=None):
        """Bezier kaydırma simülasyonu. Tüm olay dizisini tek bir shell komutunda birleştirir."""
        if not duration_ms: duration_ms = random.randint(450, 950)
        mid_x = (x1 + x2) / 2
        mid_y = (y1 + y2) / 2
        offset = random.randint(40, 120) * random.choice([-1, 1])
        p1 = (mid_x + offset, mid_y + offset)
        points = self._get_bezier_points((x1, y1), p1, (x2, y2), num_points=random.randint(12, 20))

        ax, ay = self._coord_to_abs(points[0][0], points[0][1])
        cmd_list = []

        # Swipe için gerçekçi basınç profili
        swipe_pressure = random.randint(42, 55)
        swipe_touch_major = random.randint(6, 14)

        if self.protocol == "MT":
            tid = self._next_tracking_id()
            swipe_touch_minor = int(max(3, min(10, swipe_touch_major * random.uniform(0.65, 0.85))))
            cmd_list.extend([
                f"sendevent {self.device_node} 3 57 {tid}",
                self._micro_delay(),
                f"sendevent {self.device_node} 3 48 {swipe_touch_major}",
                self._micro_delay(),
                f"sendevent {self.device_node} 3 49 {swipe_touch_minor}",
                self._micro_delay(),
                f"sendevent {self.device_node} 3 58 {swipe_pressure}",
                self._micro_delay(),
                f"sendevent {self.device_node} 3 53 {ax}",
                self._micro_delay(),
                f"sendevent {self.device_node} 3 54 {ay}",
                self._micro_delay(),
                f"sendevent {self.device_node} 1 {self.btn_code} 1",
                self._micro_delay(),
                f"sendevent {self.device_node} 0 0 0"
            ])
        else:
            cmd_list.extend([
                f"sendevent {self.device_node} 3 0 {ax}",
                self._micro_delay(),
                f"sendevent {self.device_node} 3 1 {ay}",
                self._micro_delay(),
                f"sendevent {self.device_node} 1 {self.btn_code} 1",
                self._micro_delay(),
                f"sendevent {self.device_node} 0 0 0"
            ])

        # İlk dokunma beklemesi (100ms) — Açık 1: jitter ile
        cmd_list.append(self._jittered_sleep(100000))

        # Ease-in-ease-out timing distribution
        weights = []
        total_weight = 0
        for i in range(1, len(points)):
            t = i / (len(points) - 1)
            # Orta noktalarda hızlı (düşük bekleme), uçlarda yavaş (yüksek bekleme)
            weight = 1.0 - math.sin(t * math.pi) + 0.3
            weights.append(weight)
            total_weight += weight

        base_interval_us = (duration_ms * 1000) / total_weight

        for i in range(1, len(points)):
            p_x, p_y = points[i]
            ax, ay = self._coord_to_abs(p_x, p_y)
            
            # Kaydırma hızı ile basınç ters orantılıdır (Hızlı gidilen yerde parmak hafifler)
            # weight düşükse = hızlı gidiyoruz, weight yüksekse = yavaş gidiyoruz
            guncel_hiz_agirligi = weights[i - 1]
            
            if self.protocol == "MT":
                # ANTI-CHEAT: Açık 3 — Sigmoid Fizik Motoru
                # Lineer basınç formülü yerine sigmoid eğrisi kullanır.
                # Hız arttıkça basınç non-lineer düşer, gerçek parmak fiziğine yakın.
                
                # Temel basınca göre oranla (1.0 = en yavaş, 0.0 = en hızlı)
                hiz_carpani = min(1.0, guncel_hiz_agirligi / 1.3)
                
                # Açık 3: Sigmoid basınç (lineer yerine)
                dinamik_pressure = self._sigmoid_pressure(hiz_carpani, swipe_pressure)
                
                # Dokunma alanı (touch_major) — sigmoid ile uyumlu
                k_touch = 5.0
                x_touch = hiz_carpani - 0.5
                sigmoid_touch = 1.0 / (1.0 + math.exp(-k_touch * x_touch))
                dinamik_touch_major = int(swipe_touch_major * (0.5 + 0.5 * sigmoid_touch))
                dinamik_touch_major = max(4, min(20, dinamik_touch_major))
                
                # Açık 3: touch_minor — eliptik parmak alanı (daire değil elips)
                # Swipe sırasında parmak eğiminden dolayı dokunma alanı ovalleşir
                dinamik_touch_minor = int(max(3, min(15, dinamik_touch_major * random.uniform(0.65, 0.85))))
                
                cmd_list.extend([
                    f"sendevent {self.device_node} 3 48 {dinamik_touch_major}",
                    self._micro_delay(),
                    f"sendevent {self.device_node} 3 49 {dinamik_touch_minor}",
                    self._micro_delay(),
                    f"sendevent {self.device_node} 3 58 {dinamik_pressure}",
                    self._micro_delay(),
                    f"sendevent {self.device_node} 3 53 {ax}",
                    self._micro_delay(),
                    f"sendevent {self.device_node} 3 54 {ay}",
                    self._micro_delay(),
                    f"sendevent {self.device_node} 0 0 0"
                ])
            else:
                cmd_list.extend([
                    f"sendevent {self.device_node} 3 0 {ax}",
                    self._micro_delay(),
                    f"sendevent {self.device_node} 3 1 {ay}",
                    self._micro_delay(),
                    f"sendevent {self.device_node} 0 0 0"
                ])

            sleep_us = int(base_interval_us * weights[i - 1])
            cmd_list.append(self._jittered_sleep(sleep_us))

        if self.protocol == "MT":
            cmd_list.extend([
                f"sendevent {self.device_node} 3 48 0",
                self._micro_delay(),
                f"sendevent {self.device_node} 3 49 0",
                self._micro_delay(),
                f"sendevent {self.device_node} 3 58 {random.randint(2, 8)}",
                self._micro_delay(),
                f"sendevent {self.device_node} 3 57 -1",
                self._micro_delay(),
                f"sendevent {self.device_node} 1 {self.btn_code} 0",
                self._micro_delay(),
                f"sendevent {self.device_node} 0 0 0"
            ])
        else:
            cmd_list.extend([
                f"sendevent {self.device_node} 1 {self.btn_code} 0",
                self._micro_delay(),
                f"sendevent {self.device_node} 0 0 0"
            ])

        # Tüm komutları tek bir adb shell çağrısında çalıştır
        self._execute_shell(cmd_list)
        self.last_x = x2
        self.last_y = y2
