import subprocess
import time
import threading
import random
from utils.logger import log_yaz


class PersistentADB:
    """
    Lazy Shell: ihtiyaç anında açılan, boşta kalınca kapanan ADB kabuğu.

    - Kabuk yalnızca komut gönderilirken açılır, son komuttan 3-7 sn sonra kendiliğinden kapanır.
    - Mola/uyku sırasında kapalıdır.

    Ham olay yazma (ham_yaz):
    Dokunma olayları her olay için ayrı bir 'sendevent' işlemi başlatmak yerine, kabuğun kendi
    yerleşik 'print' komutuyla dokunma cihazına (açık tutulan fd 3) kare kare doğrudan yazılır:
    cihazda hiç yeni işlem açılmaz, bir kare ~1 ms'de yazılır ve LDPlayer'ın kendi fare dokunuşlarıyla
    aynı biçimde (aynı anda yazılmış olaylar + SYN) görünür.
    Not: ADB'nin stdin yolu ters bölü kaçışlarını işleyip NUL baytları düşürüyor; bu yüzden kanaldan
    yalnızca onaltılık rakamlar gider, ikiliye çeviren 'h' fonksiyonu kabuk açılırken komut satırıyla
    (argv, kaçış işlenmez) tanımlanır.
    """

    # B='\x' ; h 41.00.42 -> print '\x41\x00\x42' (fd 3'e, yerleşik komut: işlem açılmaz).
    # Kabuk hazır olunca "HAZIR" yazar, sonra çıktısını kapatır (okunmayan çıktı boruyu doldurmasın).
    # w 0.0166 -> hiç olay üretmeyen bir giriş cihazından (fd 4) zaman aşımıyla okur: işlem açmadan,
    # ~0.1 ms hassasiyetle bekler (zamanlama cihazda tutulur, ADB yolundaki gecikmeler kareleri kaydırmaz)
    _KABUK = (r"""B='\x'; h(){ typeset s=${1//./$B}; print -nu3 -- "$B$s"; }; w(){ read -t $1 -u4 _; }; {ac}"""
              r"""echo HAZIR; exec 1>/dev/null; while IFS= read -r l; do eval "$l"; done""")

    def __init__(self, adb_yolu, port):
        self.adb_yolu = adb_yolu
        self.port = str(port)
        self._device_id = None  # adb adı ilk kabuk açılışında öğrenilir
        self.process = None
        self._lock = threading.RLock()
        self._son_komut_zamani = 0
        # Boşta kalınca kabuk kendiliğinden kapanır (her seferinde farklı süre)
        self._idle_timeout = random.uniform(3.0, 7.0)
        self._idle_timer = None
        self._kullanim_sayaci = 0
        self._saat_baslangici = time.time()
        self.ham_cihaz = None  # ham olay yazılacak dokunma cihazı (/dev/input/eventX)
        self.bekleme_cihazi = None  # w() beklemesi için hiç olay üretmeyen giriş cihazı (uyku düğmesi)

    @property
    def device_id(self):
        if self._device_id is None:
            from core.adb_client import adb_seri
            self._device_id = adb_seri(self.port, self.adb_yolu)
        return self._device_id

    def _baslat(self):
        """Kabuğu ihtiyaç anında başlatır."""
        if self.process and self.process.poll() is None:
            return
        ac = f"exec 3>{self.ham_cihaz}; " if self.ham_cihaz else ""
        if self.bekleme_cihazi:
            ac += f"exec 4<{self.bekleme_cihazi}; "
        komut = [self.adb_yolu, "-s", self.device_id, "shell", self._KABUK.replace("{ac}", ac)]
        try:
            self.process = subprocess.Popen(
                komut,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self._kullanim_sayaci += 1
            # Cihaz tarafı hazır olana kadar bekle: yoksa basış ve bırakma kuyrukta birikip
            # aynı anda yazılır (1 ms'lik dokunuş) ya da ilk karelerin zamanlaması kayar
            satir = []
            okuyucu = threading.Thread(target=lambda: satir.append(self.process.stdout.readline()), daemon=True)
            okuyucu.start()
            okuyucu.join(timeout=8)
            if not satir or b"HAZIR" not in satir[0]:
                log_yaz("Lazy Shell hazır sinyali gelmedi, yine de devam ediliyor.", "UYARI", etiket=self.port)
        except Exception as e:
            log_yaz(f"Lazy Shell başlatılamadı: {e}", "HATA", etiket=self.port)

    def _yaz_ham_satir(self, satir):
        self.process.stdin.write(satir.encode("utf-8") + b"\n")
        self.process.stdin.flush()

    def _idle_kapat(self):
        with self._lock:
            if self.process and self.process.poll() is None:
                gecen = time.time() - self._son_komut_zamani
                if gecen >= self._idle_timeout - 0.5:
                    self._sessiz_kapat()
                    self._idle_timeout = random.uniform(3.0, 7.0)

    def _idle_timer_baslat(self):
        if self._idle_timer:
            self._idle_timer.cancel()
        self._idle_timer = threading.Timer(self._idle_timeout, self._idle_kapat)
        self._idle_timer.daemon = True
        self._idle_timer.start()

    def _sessiz_kapat(self):
        if self.process:
            try:
                self._yaz_ham_satir("exit")
            except Exception:
                pass
            finally:
                try:
                    self.process.stdin.close()
                except Exception:
                    pass
                try:
                    self.process.wait(timeout=1)
                except Exception:
                    try:
                        self.process.terminate()
                        self.process.wait(timeout=2)
                    except Exception:
                        pass
                self.process = None

    def _saatlik_limit_kontrol(self):
        """Saatte çok fazla kabuk açılıp kapanmasını engeller."""
        simdi = time.time()
        if simdi - self._saat_baslangici >= 3600:
            self._kullanim_sayaci = 0
            self._saat_baslangici = simdi
        if self._kullanim_sayaci > 200:
            time.sleep(0.5)
            return False
        return True

    def _gonder(self, satir, bosluk_kurali=True):
        with self._lock:
            self._saatlik_limit_kontrol()
            if not self.process or self.process.poll() is not None:
                self._baslat()
            if not self.process:
                log_yaz("Shell açılamadı, komut gönderilemedi.", "HATA", etiket=self.port)
                return False
            if bosluk_kurali:
                # Art arda komut yığılmasın (min 15 ms aralık)
                fark = time.time() - self._son_komut_zamani
                if fark < 0.015:
                    time.sleep(0.015 - fark)
            try:
                self._yaz_ham_satir(satir)
            except Exception as e:
                log_yaz(f"Lazy Shell komut gönderim hatası: {e}", "HATA", etiket=self.port)
                self._sessiz_kapat()
                self._baslat()
                if not self.process:
                    return False
                try:
                    self._yaz_ham_satir(satir)
                except Exception:
                    return False
            self._son_komut_zamani = time.time()
        self._idle_timer_baslat()
        return True

    def send_command(self, cmd):
        """Kabukta bir komut çalıştırır (çıktısı okunmaz)."""
        self._gonder(cmd)

    def ham_cihaz_ayarla(self, cihaz, bekleme_cihazi=None):
        """Ham olay yazılacak cihazı (ve cihazda bekleme için kullanılacak cihazı) ayarlar.
        Kabuk açıksa kapatılır; bir sonraki açılışta fd'ler açılır."""
        with self._lock:
            self.ham_cihaz = cihaz
            self.bekleme_cihazi = bekleme_cihazi
            if self.process and self.process.poll() is None:
                self._sessiz_kapat()

    @staticmethod
    def hex_metin(veri):
        return ".".join(f"{b:02x}" for b in veri)

    def ham_yaz(self, veri):
        """Baytları dokunma cihazına tek yazımda yazar (bir kare). Kare zamanlaması çağırana aittir."""
        return self._gonder("h " + self.hex_metin(veri), bosluk_kurali=False)

    def ham_satir(self, satir):
        """Hazır bir 'h ...; w ...; h ...' dizisini tek satırda gönderir (zamanlama cihazda)."""
        return self._gonder(satir, bosluk_kurali=False)

    def close(self):
        """Elle kapatma (mola/uyku için)."""
        if self._idle_timer:
            self._idle_timer.cancel()
            self._idle_timer = None
        with self._lock:
            if self.process:
                self._sessiz_kapat()
                log_yaz("Lazy Shell kapatıldı.", "BİLGİ", etiket=self.port)

    def __del__(self):
        try:
            if self._idle_timer:
                self._idle_timer.cancel()
            self._sessiz_kapat()
        except Exception:
            pass
