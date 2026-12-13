"""
LDPlayer penceresine fare olayı göndererek dokunma.

Gerçek bir LDPlayer oyuncusu oyunu fareyle oynar: LDPlayer fare tıklamasını kendi dokunma aygıtından (event2)
dokunuşa çevirir. Pencereye gönderilen WM_LBUTTONDOWN / WM_MOUSEMOVE / WM_LBUTTONUP da aynı yoldan geçer
(getevent ile ölçüldü, 2026-12-12): Android'e ulaşan olaylar gerçek fare dokunuşuyla birebir aynıdır
(takip numarası LDPlayer'ın kendi sayacından; ham yazımda bot kendi sayacını kullanıyordu). Oyun sırasında adb bağlantısı ve kabuk
kullanılmaz. Olaylar pencereye kuyruktan gönderilir: gerçek imleç oynamaz, pencere öne gelmez.

Dokunma planı InputManager'ın kare planıdır: [(önceki kareden sonra beklenecek sn, [(tür, kod, değer), ...])].
Tek parmak kareleri çevrilir: TRACKING_ID >= 0 basış, -1 bırakma, X/Y değişimi sürükleme.
"""
import ctypes
import time
from ctypes import wintypes

from utils.logger import log_yaz

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
MK_LBUTTON = 0x0001

_user32 = ctypes.windll.user32
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

LDPLAYER_KLASORU = r"C:\LDPlayer\LDPlayer9"
# LDPlayer'ın varsayılan kısayolları (F1 ana ekran, F2 son uygulamalar); kullanıcı değiştirdiyse ayardan okunur.
# Esc gönderilmez: LDPlayer'da Esc tam ekrandan çıkarır.
VARSAYILAN_KISAYOLLAR = {"homeKey": 0x70, "appSwitchKey": 0x71}


def ld_kisayolu(port, ad):
    """LDPlayer'ın bu emülatör için ayarlı kısayol tuşu (sanal tuş kodu). Değiştirici tuşlu (Ctrl+...) ise None."""
    import json
    import os
    try:
        index = max(0, (int(port) - 5555) // 2)
    except ValueError:
        index = 0
    try:
        with open(os.path.join(LDPLAYER_KLASORU, "vms", "config", f"leidian{index}.config"), encoding="utf-8") as f:
            ayar = json.load(f).get(f"hotkeySettings.{ad}")
        if ayar:
            return ayar.get("key") if not ayar.get("modifiers") and ayar.get("key") else None
    except Exception:
        pass
    return VARSAYILAN_KISAYOLLAR.get(ad)


def _bekle_kesin(saniye):
    bitis = time.perf_counter() + max(0.0, saniye)
    kalan = bitis - time.perf_counter()
    if kalan > 0.003:
        time.sleep(kalan - 0.002)
    while time.perf_counter() < bitis:
        pass


class FareGirdisi:
    def __init__(self, port):
        self.port = str(port)
        self.hwnd = None
        self._bul()
        if self.hwnd:
            log_yaz("Dokunma: LDPlayer penceresine fare olayı (adb kullanılmıyor)", "BİLGİ", etiket=self.port)

    def _bul(self):
        from vision.screen_reader import render_penceresi_bul
        h = render_penceresi_bul(self.port)
        self.hwnd = ctypes.cast(h, ctypes.c_void_p).value if h else None
        return self.hwnd

    def hazir(self):
        """Pencere var ve simge durumunda değil (küçültülmüş pencere fare olayını dokunuşa çevirmez)."""
        if not self.hwnd or not _user32.IsWindow(self.hwnd):
            if not self._bul():
                return False
        return not _user32.IsIconic(self.hwnd)

    def _boyut(self):
        r = wintypes.RECT()
        _user32.GetClientRect(self.hwnd, ctypes.byref(r))
        return r.right or 1920, r.bottom or 1080

    def _gonder(self, mesaj, wparam, x, y):
        _user32.PostMessageW(self.hwnd, mesaj, wparam, (int(y) << 16) | (int(x) & 0xFFFF))

    def tus(self, vk):
        """Pencereye bir tuşa basılıp bırakılmış gibi klavye olayı gönderir (LDPlayer kısayolları için).
        Gerçek imleç ve odak değişmez."""
        import random
        tara = _user32.MapVirtualKeyW(vk, 0)
        _user32.PostMessageW(self.hwnd, WM_KEYDOWN, vk, 1 | (tara << 16))
        time.sleep(random.uniform(0.06, 0.14))
        _user32.PostMessageW(self.hwnd, WM_KEYUP, vk, 1 | (tara << 16) | (0xC0 << 24))

    def oynat(self, plan, max_x=1919, max_y=1079):
        """Dokunma planını fare olaylarıyla oynatır; hareket bitene kadar döner."""
        w, h = self._boyut()
        sx, sy = w / (max_x + 1), h / (max_y + 1)
        x = y = None
        basili = False
        for bekle, olaylar in plan:
            _bekle_kesin(bekle)
            bas = birak = False
            for tur, kod, deger in olaylar:
                if tur == 3 and kod == 57:
                    if deger >= 0:
                        bas = True
                    else:
                        birak = True
                elif tur == 1 and kod in (330, 272):
                    if deger:
                        bas = True
                    else:
                        birak = True
                elif tur == 3 and kod in (53, 0):
                    x = int(round(deger * sx))
                elif tur == 3 and kod in (54, 1):
                    y = int(round(deger * sy))
            if x is None or y is None:
                continue
            x, y = min(w - 1, max(0, x)), min(h - 1, max(0, y))
            if bas and not basili:
                self._gonder(WM_LBUTTONDOWN, MK_LBUTTON, x, y)
                basili = True
            elif birak and basili:
                self._gonder(WM_LBUTTONUP, 0, x, y)
                basili = False
            elif basili:
                self._gonder(WM_MOUSEMOVE, MK_LBUTTON, x, y)
        if basili:  # plan bırakmadan bittiyse parmak havada kalmasın
            self._gonder(WM_LBUTTONUP, 0, x, y)
        # LDPlayer son olayı işlesin (ardından alınan ekran görüntüsü dokunuştan önceye ait olmasın)
        _bekle_kesin(0.015)
