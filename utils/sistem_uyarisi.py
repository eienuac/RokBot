"""
Posta > SİSTEM sekmesinde oyunun gönderdiği uyarıları (üçüncü taraf yazılım / hile / ceza) arar.

Posta zaten açıkken çağrılır: SİSTEM sekmesine geçer, listedeki postaların başlık ve alt satırlarını
Türkçe OCR ile okur, birkaç sayfa aşağı kaydırır. Hiçbir postayı açmaz, silmez, ödül almaz.
Eski bir uyarı listede durmaya devam ettiğinden postanın yaşı ("7 Saat Önce", "2 Gün Önce") okunur;
aynı başlıklı ve yaklaşık aynı zamanlı uyarı ikinci kez bildirilmez (kayıt: karakter durum dosyası).
"""
import re
import time

import cv2

from utils.humanizer import rastgele_bekle
from utils.toplama_raporu import _ocr, _sade

# Sol listedeki satırların başlık yazısının dikey merkezleri ve yatay aralığı
SATIR_Y = [192, 333, 474, 615, 756]
YAZI_X1, YAZI_X2 = 205, 590
# Sade (Türkçe harfsiz, küçük) metinde aranan ifadeler
ANAHTARLAR = ["ucuncu taraf", "yazilim", "hile", "ihlal", "ceza", "yasak", "askiya", "uyari", "kural disi", "son ver"]


def _satir_oku(ekran, y):
    kirpim = cv2.cvtColor(ekran[y - 22:y + 22, YAZI_X1:YAZI_X2], cv2.COLOR_BGR2GRAY)
    _, bw = cv2.threshold(kirpim, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if kirpim.mean() < 128:  # koyu zemin (seçili olmayan satır): yazı açık renkli
        bw = 255 - bw
    try:
        return _ocr(bw, "--psm 7", lang="tur", olcek=2)
    except Exception:
        return ""


def _yas_saat(metin):
    """'7 Saat Önce' / '2 Gün Önce' / '15 Dakika Önce' → saat (bilinmiyorsa None)."""
    s = _sade(metin)
    m = re.search(r"(\d+)\s*(dakika|saat|gun|hafta|ay)", s)
    if not m:
        return 0.0 if "simdi" in s else None
    n = int(m.group(1))
    return {"dakika": n / 60, "saat": n, "gun": n * 24, "hafta": n * 168, "ay": n * 720}[m.group(2)]


def sistem_postalarini_tara(goz, eller, log, sayfa=6):
    """Dönüş: [{'baslik', 'alt', 'yas_saat'}] — anahtar kelime içeren sistem postaları."""
    sekme = goz.ekranda_resim_bul("gezinme/posta_sistem_sekme.png", threshold=0.85, force=True)
    if sekme:  # seçili değilse görünür; seçiliyse zaten SİSTEM'deyiz
        eller.insansi_tikla(merkez_x=sekme["x"], merkez_y=sekme["y"], genislik=110, yukseklik=40)
        rastgele_bekle(1.5, 2.2)
    bulunan, gorulen = [], set()
    onceki = None
    for _ in range(sayfa):
        ekran = goz.ekran_goruntusu_al(force=True)
        if ekran is None:
            break
        liste = cv2.cvtColor(ekran[150:950, 80:650], cv2.COLOR_BGR2GRAY)
        if onceki is not None and abs(liste.astype(int) - onceki.astype(int)).mean() < 3:
            break  # liste kaymadı: sona gelindi
        onceki = liste
        for y in SATIR_Y:
            baslik = _satir_oku(ekran, y)
            alt = _satir_oku(ekran, y + 39)
            yas_metni = _satir_oku(ekran, y + 72)
            yas = _yas_saat(yas_metni)
            anahtar = (baslik, alt, yas_metni)
            if not baslik or anahtar in gorulen:
                continue
            gorulen.add(anahtar)
            metin = _sade(baslik + " " + alt)
            if any(k in metin for k in ANAHTARLAR):
                bulunan.append({"baslik": baslik, "alt": alt, "yas_saat": yas})
        eller.insansi_kaydir(360, 880, 360, 300, duration_ms=650)
        rastgele_bekle(1.2, 1.8)
    log(f"📭 Sistem postaları kontrol edildi ({len(gorulen)} posta)"
        + (f", {len(bulunan)} uyarı benzeri posta var." if bulunan else ", uyarı yok."), "GİZLİ")
    return bulunan


def yeni_uyarilar(bulunan, bildirilen):
    """bildirilen: [{'baslik', 'zaman'}] (daha önce bildirilenler). Dönüş: (yeniler, güncel bildirilen listesi).
    Yaşı bilinmeyen postaya şimdiki zaman verilir; aynı başlık ±36 saat içindeyse aynı posta sayılır."""
    simdi = time.time()
    yeniler, liste = [], list(bildirilen or [])
    for u in bulunan:
        zaman = simdi - (u["yas_saat"] or 0) * 3600
        if u["yas_saat"] is not None and u["yas_saat"] > 24 * 14:
            continue  # iki haftadan eski
        ayni = any(_sade(b["baslik"]) == _sade(u["baslik"]) and abs(b["zaman"] - zaman) < 36 * 3600 for b in liste)
        if not ayni:
            yeniler.append(u)
            liste.append({"baslik": u["baslik"], "zaman": zaman})
    return yeniler, liste[-30:]
