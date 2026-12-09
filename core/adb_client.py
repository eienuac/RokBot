import math
import random
import subprocess
import os
import time
from utils.logger import log_yaz
from utils.humanizer import log_normal_suresi


class EmulatorBaglantisi:
    def __init__(self, port):
        """
        Her bot instance'ı kendi portuna bağlanır.
        """
        self.port = str(port)
        # LDPlayer'ın kendi ADB'sinin tam yolu
        self.adb_yolu = r"C:\LDPlayer\LDPlayer9\adb.exe"

        # Bağlantıyı zorla tazele
        subprocess.run(f'"{self.adb_yolu}" connect 127.0.0.1:{self.port}', shell=True, capture_output=True)
        log_yaz(f"ADB: 127.0.0.1:{self.port} adresine bağlantı aktif.", "BAĞLANTI", etiket=self.port)

        # Anti-Cheat: Lazy Shell — sadece komut anında açılır, 5sn boşta kalınca otomatik kapanır
        from core.persistent_adb import PersistentADB
        self.persistent_shell = PersistentADB(self.adb_yolu, self.port)

        # YENİ: Düşük seviye giriş yöneticisi
        from core.input_manager import InputManager
        self.input_manager = InputManager(self.adb_yolu, self.port, persistent_shell=self.persistent_shell)

        # Anti-Cheat: Son tıklama konumunu ve sayacını takip et (öğrenme etkisi simülasyonu)
        self._son_buton_id = None
        self._ayni_buton_sayaci = 0

    OYUN_PAKETI = "com.lilithgame.roc.gp"

    def adb_kabuk(self, komut, zaman_asimi=15):
        """Emülatörde tek seferlik shell komutu çalıştırır, çıktısını döner."""
        sonuc = subprocess.run([self.adb_yolu, "-s", f"127.0.0.1:{self.port}", "shell", komut],
                               capture_output=True, text=True, timeout=zaman_asimi,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return sonuc.stdout or ""

    def oyun_on_planda_mi(self):
        """Ön plandaki uygulama oyun mu? True/False, okunamazsa None.
        (Oyun kapanınca ya da reklam mağazayı açınca bot başka uygulamaya körlemesine tıklıyordu.)"""
        try:
            cikti = self.adb_kabuk("dumpsys activity activities | grep mResumedActivity")
        except Exception:
            return None
        if not cikti.strip():
            return None
        return self.OYUN_PAKETI in cikti

    OYUN_AKTIVITESI = "com.harry.engine.MainActivity"

    def oyunu_ac(self):
        """Oyunu başlatır (açıksa öne getirir): ana ekrandaki simgeye basılmış gibi başlatma niyeti.
        (monkey kullanılmıyor: çalıştığı sürece Android uygulamalara "test aracı çalışıyor" der.)"""
        try:
            self.adb_kabuk(
                f"am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER "
                f"-f 0x10200000 -n {self.OYUN_PAKETI}/{self.OYUN_AKTIVITESI}", zaman_asimi=20)
            return True
        except Exception:
            return False

    def insansi_tikla(self, merkez_x, merkez_y, genislik=0, yukseklik=0, standart_sapma=5,
                      hizli_mod=False, basili_tut_ms=None):
        """
        Tıklama: hedef noktası bir kişinin fare alışkanlığı gibi seçilir (_hedef_noktasi),
        önce imleci götürme süresi beklenir (Fitts), sonra dokunulur, sonra doğal bekleme.
        """
        sapma_x, sapma_y = self._hedef_noktasi(merkez_x, merkez_y, genislik, yukseklik)

        # İmleci hedefe götürme süresi (Fitts yasası): uzak ve küçük hedef daha uzun sürer
        time.sleep(self._hedefe_gitme_suresi(sapma_x, sapma_y, genislik, yukseklik, hizli_mod))

        # sendevent altyapısı (InputManager üzerinden)
        self.input_manager.human_tap(sapma_x, sapma_y, variance=0, hold_time_ms=basili_tut_ms)

        # Global insansı bekleme (Eğer hızlı mod açıksa sadece çok kısa bekle)
        if hizli_mod:
            time.sleep(log_normal_suresi(0.05, 0.15))
        else:
            time.sleep(log_normal_suresi(0.3, 2.0))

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

    def _hedef_noktasi(self, merkez_x, merkez_y, genislik, yukseklik):
        """Dokunulacak nokta. Ders kitabı gibi merkez etrafında simetrik bir dağılım yerine:
        - kişisel sapma: bu hesapta düğmelere hep biraz aynı tarafa basılır,
        - yön etkisi: imleç nereden geliyorsa saçılma o yönde uzar (hareket yönünde ~1.35 kat, dikinde ~0.8),
          uzak hedefte biraz kısa kalınır (gerçek fare hareketlerinde ölçülen davranış),
        - öğrenme: aynı düğmeye art arda basarken saçılma daralır."""
        olcu = genislik > 0 and yukseklik > 0
        sx, sy = (genislik * 0.18, yukseklik * 0.18) if olcu else (10.0, 10.0)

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

    def insansi_kaydir(self, x1, y1, x2, y2, duration_ms=None):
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
        self.input_manager.human_swipe(x1, y1, x2, y2, duration_ms=duration_ms)
        # Kaydırma sonrası insani bekleme
        time.sleep(log_normal_suresi(0.8, 1.5))
