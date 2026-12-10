import os
import sys
import ctypes

# KONSOL GİZLEME (Windows): Eğer bir konsol penceresiyle açıldıysa onu anında gizler.
def konsolu_gizle():
    try:
        # GetConsoleWindow 0 değilse bir konsol penceresi var demektir
        pencere = ctypes.windll.kernel32.GetConsoleWindow()
        if pencere != 0:
            # 0 parametresi SW_HIDE anlamına gelir
            ctypes.windll.user32.ShowWindow(pencere, 0)
    except:
        pass

# Daha kodun en başında gizle
konsolu_gizle()

# YENİ EK: Python 3.13 Sanal ortamlarında Tkinter/TCL kütüphanesinin bulunamaması hatasını çözen fix.
# Python aslında tcl klasörünü 'lib/tcl8.6' içinde değil, 'tcl/tcl8.6' içinde tutuyor. Yolu zorla gösteriyoruz:
base_dir = getattr(sys, 'base_exec_prefix', sys.prefix)
tcl_yolu = os.path.join(base_dir, "tcl", "tcl8.6")
tk_yolu = os.path.join(base_dir, "tcl", "tk8.6")

if os.path.exists(tcl_yolu):
    os.environ["TCL_LIBRARY"] = tcl_yolu
if os.path.exists(tk_yolu):
    os.environ["TK_LIBRARY"] = tk_yolu

from utils.logger import log_yaz
import sys

if __name__ == "__main__":
    log_yaz("--- ROK BOT ARAYÜZÜ BAŞLATILIYOR ---", "SİSTEM")
    
    try:
        from gui import BotApp
        uygulama = BotApp()
        try:
            uygulama.mainloop()
        finally:
            # Arayüz bilerek kapatıldı: bekçi "bot kapandı" alarmı vermesin
            try:
                from gozetim import bekci_nobeti
                bekci_nobeti.kapat()
                pid = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gozetim", "arayuz.pid")
                if os.path.exists(pid):
                    os.remove(pid)
            except Exception:
                pass
    except Exception as e:
        log_yaz(f"Arayüz başlatılamadı: {e}", "HATA")
        # Eğer customtkinter modülü yoksa, kullanıcı için ek bilgi
        if "customtkinter" in str(e):
            print("\nLÜTFEN ŞU KOMUTU ÇALIŞTIRIN: pip install customtkinter\n")
        
        # Ekran direkt kapanmasın diye bekleme
        input("Kapatmak için Enter'a basın...")
