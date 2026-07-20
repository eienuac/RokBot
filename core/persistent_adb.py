import subprocess
import time
import threading
from utils.logger import log_yaz


class PersistentADB:
    """
    Anti-Cheat ve Performans için Kalıcı ADB Boru Hattı (Persistent Shell).
    Her dokunuşta yeni bir subprocess oluşturmak yerine, tek bir 
    ADB shell oturumu açar ve komutları doğrudan stdin'e (boru) akıtır.
    
    Anti-Cheat İyileştirmeleri:
    - Periyodik yeniden başlatma (uzun ömürlü process izini kırar)
    - Komut arası minimum gecikme (burst engelleme)
    """
    def __init__(self, adb_yolu, port):
        self.adb_yolu = adb_yolu
        self.port = str(port)
        self.device_id = f"127.0.0.1:{self.port}"
        self.process = None
        self._lock = threading.Lock()
        self._baslangic_zamani = 0
        # Anti-Cheat: 15-40 dk arasında periyodik restart (uzun ömürlü process izini tamamen siler)
        self._restart_suresi = 0
        self._son_komut_zamani = 0
        self._baslat()

    def _yeni_restart_suresi(self):
        """Anti-Cheat: Her restart'ta farklı bir süre hesapla."""
        import random
        return random.randint(15 * 60, 40 * 60)  # 15-40 dk

    def _baslat(self):
        """Kalıcı shell sürecini başlatır."""
        import random
        komut = [self.adb_yolu, "-s", self.device_id, "shell"]
        try:
            self.process = subprocess.Popen(
                komut,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,  # Çıktıları yoksayıyoruz (sadece komut göndereceğiz)
                stderr=subprocess.DEVNULL,
                text=True,  # Komutları string olarak göndermek için
                bufsize=1  # Satır tabanlı tamponlama (flush hızlandırır)
            )
            self._baslangic_zamani = time.time()
            self._restart_suresi = self._yeni_restart_suresi()
            log_yaz(f"Persistent Shell başlatıldı: {self.device_id}", "BİLGİ", etiket=self.port)
            # Shell'in kendine gelmesi için çok kısa bir süre bekle
            time.sleep(0.5)
        except Exception as e:
            log_yaz(f"Persistent Shell başlatılamadı: {e}", "HATA", etiket=self.port)

    def _periyodik_restart_gerekli_mi(self):
        """Anti-Cheat: Shell çok uzun süredir açıksa yeniden başlat."""
        if self._baslangic_zamani == 0:
            return False
        return (time.time() - self._baslangic_zamani) >= self._restart_suresi

    def send_command(self, cmd):
        """Shell içine doğrudan komut yollar (Yeni process forklamadan).
        
        Anti-Cheat: 
        - Komut arası minimum 15ms gecikme (burst engelleme)
        - Periyodik restart kontrolü
        """
        with self._lock:
            # Anti-Cheat: Periyodik restart
            if self._periyodik_restart_gerekli_mi():
                log_yaz("Persistent Shell periyodik yeniden başlatma...", "GİZLİ", etiket=self.port)
                self.close()
                time.sleep(0.3)
                self._baslat()

            if not self.process or self.process.poll() is not None:
                # Süreç çökmüşse veya kapanmışsa yeniden başlat
                log_yaz("Persistent Shell kapalı/çökmüş, yeniden başlatılıyor...", "UYARI", etiket=self.port)
                self._baslat()

            # Anti-Cheat: Burst komut gönderimini engelle (min 15ms aralık)
            simdi = time.time()
            fark = simdi - self._son_komut_zamani
            if fark < 0.015:
                time.sleep(0.015 - fark)

            try:
                # Komutu yolla ve çalışması için newline ekle
                self.process.stdin.write(f"{cmd}\n")
                self.process.stdin.flush()
                self._son_komut_zamani = time.time()
            except Exception as e:
                log_yaz(f"Persistent Shell komut gönderim hatası: {e}", "HATA", etiket=self.port)
                self._baslat()  # Hata durumunda yeniden başlatmayı dene

    def close(self):
        """Açık olan boru hattını güvenlice kapatır."""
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
                log_yaz("Persistent Shell kapatıldı.", "BİLGİ", etiket=self.port)

    def __del__(self):
        self.close()
