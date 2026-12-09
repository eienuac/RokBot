"""
Botu GUI olmadan çalıştırır (gözetimli test için).

Kullanım:  venv\\Scripts\\python.exe -u gozetim\\bot_calistir.py [port]
- Loglar stdout'a yazılır (gozetim\\bot.log'a yönlendirilir, bekçi oradan okur).
- gozetim\\DUR dosyası oluşturulursa bot güvenli şekilde durur.
- GUI'deki bot aynı hesapta çalışırken bunu başlatmayın (tıklamalar karışır).
- Bekçi (gozetim\bekci.py) bot ile birlikte otomatik başlar; sorun görürse Telegram'dan haber verir,
  BEKCI_YENIDEN_SN sonra yeniden başlatılır. Ayrı süreçtir: bot süreci ölse bile bunu bildirir.
"""
import os
import sys
import json
import time
import threading
import traceback
import subprocess

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.chdir(KOK)
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)

from core.bot_engine import BotMotoru  # noqa: E402
from utils.logger import log_yaz  # noqa: E402

GOZETIM = os.path.join(KOK, "gozetim")
DUR_DOSYASI = os.path.join(GOZETIM, "DUR")
PID_DOSYASI = os.path.join(GOZETIM, "bot.pid")
BEKCI = os.path.join(GOZETIM, "bekci.py")
BEKCI_CIKTI = os.path.join(GOZETIM, "bekci_cikti.log")
BEKCI_YENIDEN_SN = 15 * 60  # bekçi sorun bildirdikten sonra aynı sorunu tekrar tekrar göndermesin


def hesap_bul(port):
    with open("settings.json", encoding="utf-8") as f:
        for hesap in json.load(f).get("accounts", []):
            if str(hesap.get("port")) == str(port):
                return hesap
    return None


def dur_izle(stop_event):
    while not stop_event.is_set():
        if os.path.exists(DUR_DOSYASI):
            log_yaz("DUR dosyası görüldü, bot durduruluyor...", "SİSTEM", etiket="Gözetim")
            stop_event.set()
            return
        time.sleep(3)


def bekci_nobeti(stop_event):
    """Bekçiyi ayrı bir süreç olarak çalıştırır; sorun bildirip kapanırsa bir süre sonra yeniden başlatır.
    Böylece bekçinin çalışması kimsenin hatırlamasına bağlı kalmaz."""
    while not stop_event.is_set():
        try:
            with open(BEKCI_CIKTI, "a", encoding="utf-8") as cikti:
                surec = subprocess.Popen(
                    [sys.executable, BEKCI], cwd=KOK, stdout=cikti, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                while surec.poll() is None:
                    if stop_event.wait(5):
                        return  # bot duruyor: bekçi BOT_BITTI satırını görüp kendisi kapanır
        except Exception as e:
            log_yaz(f"Bekçi başlatılamadı: {e}", "UYARI", etiket="Gözetim")
        log_yaz(f"Bekçi bir sorun bildirdi (ayrıntı: gozetim/sorun.txt), "
                f"{BEKCI_YENIDEN_SN // 60} dk sonra yeniden başlatılacak.", "SİSTEM", etiket="Gözetim")
        stop_event.wait(BEKCI_YENIDEN_SN)


def ekrani_acik_tut():
    """Bot çalıştığı sürece ekranın kapanmasını, uyku modunu ve boşta kalma kilidini engeller.
    Bilgisayar kilitlenirse Windows LDPlayer penceresini çizmez, bot donmuş kareye göre hareket eder."""
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
    except Exception:
        pass


def main():
    ekrani_acik_tut()
    port = sys.argv[1] if len(sys.argv) > 1 else "5555"
    hesap = hesap_bul(port)
    if not hesap:
        print(f"[Gözetim] settings.json içinde port {port} hesabı yok.")
        sys.exit(2)
    if os.path.exists(DUR_DOSYASI):
        os.remove(DUR_DOSYASI)
    with open(PID_DOSYASI, "w") as f:
        f.write(str(os.getpid()))

    stop_event = threading.Event()
    threading.Thread(target=dur_izle, args=(stop_event,), daemon=True).start()
    threading.Thread(target=bekci_nobeti, args=(stop_event,), daemon=True).start()
    log_yaz(f"Gözetimli çalıştırma başladı (port {port}, pid {os.getpid()}).", "SİSTEM", etiket="Gözetim")
    try:
        BotMotoru(hesap).calistir(stop_event=stop_event)
    except Exception:
        log_yaz("Bot beklenmeyen bir hatayla çöktü:", "HATA", etiket="Gözetim")
        traceback.print_exc()
        sys.exit(1)
    finally:
        if os.path.exists(PID_DOSYASI):
            os.remove(PID_DOSYASI)
    log_yaz("BOT_BITTI", "SİSTEM", etiket="Gözetim")


if __name__ == "__main__":
    main()
