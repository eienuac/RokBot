"""
Bekçiyi (gozetim/bekci.py) botla birlikte ayrı bir süreç olarak çalıştırır.
Hem arayüzsüz çalıştırma (bot_calistir.py) hem arayüz (gui.py) bunu kullanır; böylece bekçinin
çalışması kimsenin hatırlamasına bağlı kalmaz.

- Bekçi sorun bildirip kapanırsa (çıkış kodu 1) YENIDEN_SN sonra yeniden başlatılır
  (aynı sorun Telegram'a üst üste gitmesin diye).
- Bot bilerek durdurulunca bekçi kendisi 0 koduyla kapanır, nöbet de biter.
"""
import os
import sys
import subprocess

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOZETIM = os.path.join(KOK, "gozetim")
BEKCI = os.path.join(GOZETIM, "bekci.py")
BEKCI_CIKTI = os.path.join(GOZETIM, "bekci_cikti.log")
YENIDEN_SN = 15 * 60

_surec = None


def _python():
    """Arayüz pythonw.exe ile çalışır; bekçi konsollu python.exe ile çalışsın (çıktısı dosyaya gider)."""
    exe = sys.executable
    if os.path.basename(exe).lower() == "pythonw.exe":
        aday = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(aday):
            return aday
    return exe


def nobet(stop_event, pid_dosyasi=None, log=None):
    """stop_event kurulana ya da bekçi bot bilerek durdurulduğu için kapanana kadar bekçiyi açık tutar."""
    global _surec
    ortam = {**os.environ, "BEKCI_BOTLA": "1"}
    if pid_dosyasi:
        ortam["BEKCI_PID_DOSYASI"] = pid_dosyasi
    while not stop_event.is_set():
        try:
            with open(BEKCI_CIKTI, "a", encoding="utf-8") as cikti:
                _surec = subprocess.Popen(
                    [_python(), BEKCI], cwd=KOK, env=ortam, stdout=cikti, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                while _surec.poll() is None:
                    if stop_event.wait(5):
                        return  # bot duruyor: bekçi BOT_BITTI satırını görüp kendisi kapanır
                kod = _surec.returncode
        except Exception as e:
            if log:
                log(f"Bekçi başlatılamadı: {e}", "UYARI")
            kod = 1
        if kod == 0:
            return  # bot bilerek durduruldu
        if log:
            log(f"Bekçi bir sorun bildirdi (ayrıntı: gozetim/sorun.txt), "
                f"{YENIDEN_SN // 60} dk sonra yeniden başlatılacak.", "SİSTEM")
        stop_event.wait(YENIDEN_SN)


def kapat():
    """Arayüz kapatılırken bekçiyi de kapatır (kullanıcı bilerek kapattı, alarm gitmesin)."""
    if _surec and _surec.poll() is None:
        try:
            # venv'deki python.exe asıl Python'u alt süreç olarak açar: ağacın tamamını kapat
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(_surec.pid)], capture_output=True,
                           timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            _surec.terminate()
