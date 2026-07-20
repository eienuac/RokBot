import datetime

CALLBACKS = []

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
    
    print(tam_metin)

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