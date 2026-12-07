import subprocess
import time
import threading
import random
from utils.logger import log_yaz


class PersistentADB:
    """
    Anti-Cheat: Lazy Shell — İhtiyaç Anında Açılan, Boşta Kapanan ADB Boru Hattı.
    
    ESKİ YAKLAŞIM (Sorunlu):
    - Shell bot başladığında açılıyor, 15-40 dk boyunca açık kalıyordu
    - Android'de 'ps' yapılınca sürekli bir /system/bin/sh process'i görünüyordu
    - Bu, anti-cheat tarafından "otomasyon aracı" olarak flaglenebilir
    
    YENİ YAKLAŞIM (Lazy Shell):
    - Shell sadece komut gönderilmek istendiğinde açılır (on-demand)
    - Son komuttan sonra 5 saniye boşta kalırsa otomatik kapanır (idle timeout)
    - Aktif görev sırasında bile shell sadece birkaç saniye açık kalır
    - Mola/uyku zamanlarında shell kesinlikle kapalıdır
    - Android'den bakıldığında "bazen kısa süreli sh açılıp kapanıyor" görünür
      ki bu, gerçek bir emülatör kullanıcısının davranışından ayırt edilemez
    """
    def __init__(self, adb_yolu, port):
        self.adb_yolu = adb_yolu
        self.port = str(port)
        self.device_id = f"127.0.0.1:{self.port}"
        self.process = None
        self._lock = threading.Lock()
        self._son_komut_zamani = 0
        # Anti-Cheat: Idle timeout — boşta kalınca shell otomatik kapanır
        self._idle_timeout = random.uniform(3.0, 7.0)  # 3-7 saniye (her seferinde farklı)
        self._idle_timer = None
        # Anti-Cheat: Shell kullanım sayacı (çok fazla açılıp kapanma da şüpheli)
        self._kullanim_sayaci = 0
        self._saat_baslangici = time.time()

    def _baslat(self):
        """Shell'i sadece ihtiyaç anında başlatır (Lazy initialization)."""
        # Zaten açıksa tekrar açma
        if self.process and self.process.poll() is None:
            return

        komut = [self.adb_yolu, "-s", self.device_id, "shell"]
        try:
            self.process = subprocess.Popen(
                komut,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1
            )
            self._kullanim_sayaci += 1
            # Shell'in kendine gelmesi için çok kısa bekle
            time.sleep(0.3)
        except Exception as e:
            log_yaz(f"Lazy Shell başlatılamadı: {e}", "HATA", etiket=self.port)

    def _idle_kapat(self):
        """Idle timeout dolduğunda shell'i sessizce kapatır."""
        with self._lock:
            # Son komuttan bu yana idle_timeout geçtiyse kapat
            if self.process and self.process.poll() is None:
                gecen = time.time() - self._son_komut_zamani
                if gecen >= self._idle_timeout - 0.5:  # 0.5sn tolerans
                    self._sessiz_kapat()
                    # Yeni idle timeout hesapla (her kapanışta farklı)
                    self._idle_timeout = random.uniform(3.0, 7.0)

    def _idle_timer_baslat(self):
        """Idle timer'ı (yeniden) başlatır. Her komut sonrası çağrılır."""
        # Eski timer varsa iptal et
        if self._idle_timer:
            self._idle_timer.cancel()
        
        # Yeni timer başlat
        self._idle_timer = threading.Timer(self._idle_timeout, self._idle_kapat)
        self._idle_timer.daemon = True  # Ana thread kapanınca timer da kapansın
        self._idle_timer.start()

    def _sessiz_kapat(self):
        """Shell'i sessizce kapatır (log basmadan)."""
        if self.process:
            try:
                self.process.stdin.write("exit\n")
                self.process.stdin.flush()
            except:
                pass
            finally:
                try:
                    self.process.terminate()
                    self.process.wait(timeout=2)
                except:
                    pass
                self.process = None

    def _saatlik_limit_kontrol(self):
        """Anti-Cheat: Saatte çok fazla shell açılıp kapanmasını engeller."""
        simdi = time.time()
        if simdi - self._saat_baslangici >= 3600:
            self._kullanim_sayaci = 0
            self._saat_baslangici = simdi
        
        # Saatte max ~200 shell açılışı (her touch event için 1 = makul)
        if self._kullanim_sayaci > 200:
            # Biraz bekle, hızı yavaşlat
            time.sleep(0.5)
            return False
        return True

    def send_command(self, cmd):
        """Lazy Shell: Komut gelince shell aç, gönder, idle timer başlat.
        
        Anti-Cheat Avantajları:
        - Shell sadece komut anında açık (genelde <1 saniye)
        - 5sn boşta kalınca otomatik kapanır
        - Android'de sürekli görünen bir sh process'i YOK
        """
        with self._lock:
            self._saatlik_limit_kontrol()

            # Lazy: Shell kapalıysa şimdi aç
            if not self.process or self.process.poll() is not None:
                self._baslat()

            if not self.process:
                log_yaz("Shell açılamadı, komut gönderilemedi.", "HATA", etiket=self.port)
                return

            # Anti-Cheat: Burst komut gönderimini engelle (min 15ms aralık)
            simdi = time.time()
            fark = simdi - self._son_komut_zamani
            if fark < 0.015:
                time.sleep(0.015 - fark)

            try:
                self.process.stdin.write(f"{cmd}\n")
                self.process.stdin.flush()
                self._son_komut_zamani = time.time()
            except Exception as e:
                log_yaz(f"Lazy Shell komut gönderim hatası: {e}", "HATA", etiket=self.port)
                self._sessiz_kapat()
                # Tekrar aç ve dene
                self._baslat()
                if self.process:
                    try:
                        self.process.stdin.write(f"{cmd}\n")
                        self.process.stdin.flush()
                        self._son_komut_zamani = time.time()
                    except:
                        pass

        # Lock dışında idle timer başlat (kapanma zamanlamasını ayarla)
        self._idle_timer_baslat()

    def close(self):
        """Manuel kapatma (mola/uyku için)."""
        if self._idle_timer:
            self._idle_timer.cancel()
            self._idle_timer = None
        
        with self._lock:
            if self.process:
                self._sessiz_kapat()
                log_yaz("Lazy Shell kapatıldı.", "BİLGİ", etiket=self.port)

    def __del__(self):
        if self._idle_timer:
            self._idle_timer.cancel()
        self._sessiz_kapat()
