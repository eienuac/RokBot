"""İnsan kusurları için ekran yardımcıları: düz (boş) zemin bulma, ekran değişti mi, yorgunluk çarpanı.

Eşikler gerçek ekranlardan ölçüldü:
  - düz çimen/kum: 25 px yarıçapta renk sapması 0.3-1.4; düğme, bina, menü, sohbet şeridi 40-75
  - pencere açılıp kapanınca ekranın %17-33'ü değişiyor, durağan ekranda ~%0
"""
import math
import os
import random
import time

import cv2
import numpy as np

DUZ_ESIK_YAKIN = 6.0    # 25 px yarıçap
DUZ_ESIK_GENIS = 10.0   # 50 px yarıçap: yakınında küçük bir simge de olmasın
DEGISIM_ESIGI = 0.05    # ekranın bu oranından fazlası değiştiyse bir şey açıldı/kapandı
# Hiçbir zaman dokunulmayacak kenar şeritleri: üst kaynak çubuğu/simgeler, alt sohbet, sağ kıta paneli
YASAK_SERITLER = ((0, 0, 1920, 200), (0, 950, 1920, 1080), (1740, 0, 1920, 1080), (0, 0, 60, 1080))


def _sapma(img, x, y, r):
    parca = img[max(0, y - r):y + r, max(0, x - r):x + r]
    if parca.size == 0:
        return 999.0
    return float(parca.reshape(-1, 3).astype(np.float32).std(axis=0).mean())


def duz_mu(img, x, y):
    """(x, y) çevresi düz zemin mi (dokunulduğunda bir şey açılmayacak boş alan)."""
    if any(x1 <= x <= x2 and y1 <= y <= y2 for x1, y1, x2, y2 in YASAK_SERITLER):
        return False
    return _sapma(img, x, y, 25) < DUZ_ESIK_YAKIN and _sapma(img, x, y, 50) < DUZ_ESIK_GENIS


def hedef_yaninda_duz_nokta(img, mx, my, gen, yuk, gelis=None):
    """Düğmenin hemen dışında (35-60 px) düz zeminde bir nokta: elin kaçırdığı yer.
    Çoğu zaman imlecin geldiği yönde biraz ileri gidilir (hedefi aşma), bazen yanına kayılır. Yoksa None."""
    if img is None:
        return None
    yonler = []
    if gelis and math.hypot(mx - gelis[0], my - gelis[1]) > 30:
        d = math.hypot(mx - gelis[0], my - gelis[1])
        yonler.append(((mx - gelis[0]) / d, (my - gelis[1]) / d))
    yonler += [(math.cos(a), math.sin(a)) for a in (random.uniform(0, 2 * math.pi) for _ in range(7))]
    for ux, uy in yonler:
        # Düğme kutusunun kenarına bu yönde uzaklık + 35-60 px (tıklanabilir alan çoğu zaman şablondan büyük)
        kenar = min(gen / 2 / max(abs(ux), 1e-6), yuk / 2 / max(abs(uy), 1e-6))
        uzak = kenar + random.uniform(35, 60)
        x, y = int(mx + ux * uzak), int(my + uy * uzak)
        if not (0 < x < img.shape[1] and 0 < y < img.shape[0]):
            continue
        if any(x1 <= x <= x2 and y1 <= y <= y2 for x1, y1, x2, y2 in YASAK_SERITLER):
            continue
        # Düzlük: noktanın kendi küçük çevresi (düğmeye değmeden) ve düğmenin ters yönündeki geniş alan
        dx, dy = int(x + ux * 20), int(y + uy * 20)
        if _sapma(img, x, y, 15) < 5.0 and _sapma(img, dx, dy, 25) < 8.0:
            return x, y
    return None


def _ayni_kalmis(once, simdi, x, y, r=60):
    """(x, y) çevresi iki görüntüde aynı mı (yeni açılan pencerenin parçası değil)."""
    a = once[max(0, y - r):y + r, max(0, x - r):x + r]
    b = simdi[max(0, y - r):y + r, max(0, x - r):x + r]
    if a.size == 0 or a.shape != b.shape:
        return False
    return float((cv2.absdiff(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)) > 30).mean()) < 0.02


def duz_nokta(img, haric=None, uzak_dur=None, aday=60, once=None):
    """Ekranda düz zeminden rastgele bir nokta (haric kutusu ve uzak_dur noktasının 150 px çevresi dışında).
    once verilirse nokta, o görüntüden bu yana değişmemiş bir yerde seçilir: yeni açılan bir pencerenin düz
    zeminine (ve oradaki Işınla gibi düğmelerin yakınına) asla basılmaz, yalnızca pencerenin dışına basılır."""
    if img is None:
        return None
    adaylar = []
    for _ in range(aday):
        x, y = random.randint(200, 1700), random.randint(230, 920)
        if haric and haric[0] - 40 <= x <= haric[2] + 40 and haric[1] - 40 <= y <= haric[3] + 40:
            continue
        if uzak_dur and math.hypot(x - uzak_dur[0], y - uzak_dur[1]) < 150:
            continue
        if duz_mu(img, x, y) and (once is None or _ayni_kalmis(once, img, x, y)):
            adaylar.append((x, y))
    return random.choice(adaylar) if adaylar else None


def degisim_orani(a, b):
    """İki ekran görüntüsü arasında belirgin değişen alan oranı (0-1)."""
    if a is None or b is None:
        return 1.0
    def kucult(img):
        return cv2.GaussianBlur(cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (240, 135)), (3, 3), 0)
    return float((cv2.absdiff(kucult(a), kucult(b)) > 30).mean())


def sablon_var_mi(img, sablon_yolu, esik=0.7):
    """Verilen görüntüde şablon var mı (yeni ekran görüntüsü almadan)."""
    if img is None or not os.path.exists(sablon_yolu):
        return None
    sablon = cv2.imread(sablon_yolu)
    if sablon is None or sablon.shape[0] > img.shape[0] or sablon.shape[1] > img.shape[1]:
        return None
    sonuc = cv2.matchTemplate(img, sablon, cv2.TM_CCOEFF_NORMED)
    _, guven, _, (x, y) = cv2.minMaxLoc(sonuc)
    if guven < esik:
        return None
    return {"x": x + sablon.shape[1] // 2, "y": y + sablon.shape[0] // 2, "guven": guven}


# ── Yorgunluk ────────────────────────────────────────────────────────────
_oturum = {"bas": None, "son": 0.0}
OTURUM_ARASI_SN = 20 * 60   # bu kadar dokunulmazsa yeni oturum (oyuncu dinlendi)
GECE_CARPANI = {0: 1.10, 1: 1.18, 2: 1.24, 3: 1.28, 4: 1.28, 5: 1.22, 6: 1.12, 7: 1.05, 23: 1.04}


def etkinlik():
    """Her dokunuşta çağrılır: kesintisiz oyun süresini (oturum) takip eder."""
    simdi = time.time()
    if _oturum["bas"] is None or simdi - _oturum["son"] > OTURUM_ARASI_SN:
        _oturum["bas"] = simdi
    _oturum["son"] = simdi


def oturum_dakikasi():
    return 0.0 if _oturum["bas"] is None else (time.time() - _oturum["bas"]) / 60.0


def yorgunluk_carpani():
    """1.0 = dinç. Gece saatlerinde (en çok 03-04) ve uzun kesintisiz oyunda yükselir (en çok ~1.6).
    Bekleme ve hareket süreleri bununla çarpılır, dokunma saçılması ve ıskalama da artar."""
    gece = GECE_CARPANI.get(time.localtime().tm_hour, 1.0)
    yorgun = 1.0 + min(0.25, oturum_dakikasi() / 180.0 * 0.25)  # 3 saatte +%25
    return gece * yorgun * random.uniform(0.97, 1.03)
