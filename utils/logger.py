import datetime
import time
import threading
from collections import deque

CALLBACKS = []
# Son log satırları (zaman, metin): uzak panel ajanı arayüz modunda logları buradan okur
SON_LOGLAR = deque(maxlen=3000)

# Arayüz modunda loglar ayrıca bu dosyaya eklenir (bekçi buradan okur). Arayüzsüz çalıştırmada
# stdout zaten gozetim/bot.log'a yönlendirildiği için açılmaz.
_LOG_DOSYASI = None
_LOG_KILIDI = threading.Lock()


def log_dosyasina_da_yaz(yol):
    global _LOG_DOSYASI
    _LOG_DOSYASI = yol


def gui_icin_dinleyici_ekle(callback_fonksiyonu):
    """GUI'nin logları canlı izleyebilmesi için fonksiyon bağlar."""
    CALLBACKS.append(callback_fonksiyonu)

def log_yaz(mesaj, tur="BİLGİ", etiket=None):
    """
    Terminale saatli ve kategorili log yazdırır.
    etiket: Logun hangi hesaptan geldiğini belirtir (Örn: 5555).
    """
    su_an = datetime.datetime.now().strftime("%H:%M:%S")

    prefix = f"[{etiket}] " if etiket else ""
    tam_metin = f"[{su_an}] {prefix}[{tur}] -> {mesaj}"
    
    SON_LOGLAR.append((time.time(), tam_metin))
    try:
        print(tam_metin)
    except Exception:
        pass
    if _LOG_DOSYASI:
        try:
            with _LOG_KILIDI, open(_LOG_DOSYASI, "a", encoding="utf-8") as f:
                f.write(tam_metin + "\n")
        except Exception:
            pass

    for callback in CALLBACKS:
        try:
            callback(tam_metin)
        except:
            pass
            
    # Web Dashboard için state güncelle
    try:
        from core.app_state import add_log
        if etiket:
            add_log(str(etiket), tam_metin)
        else:
            add_log("system", tam_metin)
    except Exception:
        pass