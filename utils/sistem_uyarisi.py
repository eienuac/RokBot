"""
Posta > SİSTEM sekmesinde oyunun gönderdiği uyarıları (üçüncü taraf yazılım / hile / ceza) arar.

Posta zaten açıkken çağrılır: SİSTEM sekmesine geçer, listedeki postaların yazısını (başlık, alt satır,
yaş) Türkçe OCR ile okur, birkaç sayfa aşağı kaydırır. Hiçbir postayı açmaz, silmez, ödül almaz.
Eski bir uyarı listede durmaya devam ettiğinden postanın yaşı ("7 Saat Önce", "2 Gün Önce") okunur;
aynı başlıklı ve yaklaşık aynı zamanlı uyarı ikinci kez bildirilmez (kayıt: karakter durum dosyası).
"""
import re
import time
from datetime import datetime

import cv2
import numpy as np

from utils.humanizer import rastgele_bekle
from utils.toplama_raporu import _ocr, _sade

# Sol listenin yazı sütunu (avatarların sağı) ve görünen dikey aralığı
YAZI_X1, YAZI_X2 = 205, 640
LISTE_Y1, LISTE_Y2 = 150, 950
# Sade (Türkçe harfsiz, küçük) metinde aranan ifadeler
ANAHTARLAR = ["ucuncu taraf", "yazilim", "hile", "ihlal", "ceza", "yasak", "askiya", "uyari", "kural disi", "son ver"]


def _liste_satirlari(ekran):
    """Listedeki bütün yazıyı satır satır okur. Liste kaydırılınca postalar sabit konuma gelmediğinden
    satır satır kırpmak yerine sütunun tamamı okunur. Seçili postanın açık zemini tersine çevrilir."""
    gri = cv2.cvtColor(ekran[LISTE_Y1:LISTE_Y2, YAZI_X1:YAZI_X2], cv2.COLOR_BGR2GRAY)
    zemin = cv2.medianBlur(gri, 31).astype(int)
    fark = gri.astype(int) - zemin
    # Koyu zeminde açık (gri yaş yazısı dahil), açık zeminde koyu yazı
    yazi = np.where(zemin > 150, fark < -45, fark > 45).astype(np.uint8) * 255
    bw = 255 - yazi
    try:
        metin = _ocr(bw, "--psm 6", lang="tur", olcek=2)
    except Exception:
        return []
    return [m.strip() for m in metin.splitlines() if len(m.strip()) >= 3]


def _yas_saat(metin):
    """'7 Saat Önce' / '2 Gün Önce' / '12/09' (ay/gün) → saat (bilinmiyorsa None)."""
    s = _sade(metin)
    m = re.search(r"(\d+)\s*(dakika|saat|gun|hafta|ay)\b", s)
    if m:
        n = int(m.group(1))
        return {"dakika": n / 60, "saat": n, "gun": n * 24, "hafta": n * 168, "ay": n * 720}[m.group(2)]
    m = re.search(r"\b(\d{1,2})/(\d{1,2})\b", s)
    if m:
        bugun = datetime.now()
        try:
            t = datetime(bugun.year, int(m.group(1)), int(m.group(2)))
        except ValueError:
            return None
        if t > bugun:
            t = t.replace(year=bugun.year - 1)
        return max(0.0, (bugun - t).total_seconds() / 3600)
    return None


def sistem_postalarini_tara(goz, eller, log, sayfa=30, sinir_saat=36):
    """Dönüş: [{'baslik', 'alt', 'yas_saat'}] — anahtar kelime içeren sistem postaları.
    Kontrol günde 1-2 kez yapıldığından sinir_saat'ten eski postalara gelince durulur."""
    sekme = goz.ekranda_resim_bul("gezinme/posta_sistem_sekme.png", threshold=0.85, force=True)
    if sekme:  # seçili değilse görünür; seçiliyse zaten SİSTEM'deyiz
        eller.insansi_tikla(merkez_x=sekme["x"], merkez_y=sekme["y"], genislik=110, yukseklik=40)
        rastgele_bekle(1.5, 2.2)
    bulunan, gorulen = [], set()
    onceki = None
    okunan = 0
    for _ in range(sayfa):
        ekran = goz.ekran_goruntusu_al(force=True)
        if ekran is None:
            break
        liste = cv2.cvtColor(ekran[LISTE_Y1:LISTE_Y2, 80:650], cv2.COLOR_BGR2GRAY)
        if onceki is not None and np.abs(liste.astype(int) - onceki.astype(int)).mean() < 3:
            break  # liste kaymadı: sona gelindi
        onceki = liste
        satirlar = _liste_satirlari(ekran)
        okunan += len(satirlar)
        atla = -1
        for i, satir in enumerate(satirlar):
            if i <= atla or not any(k in _sade(satir) for k in ANAHTARLAR):
                continue
            atla = i + 1  # aynı postanın alt satırı (ör. "Hile Önleme...") ikinci kez sayılmasın
            # Postanın yaşı: eşleşen satırdan sonraki ilk 'Saat/Gün Önce' ya da 'ay/gün' satırı
            yas = next((y for y in (_yas_saat(t) for t in satirlar[i + 1:i + 4]) if y is not None), None)
            anahtar = (_sade(satir), None if yas is None else round(yas / 12))
            if anahtar in gorulen:
                continue
            gorulen.add(anahtar)
            bulunan.append({"baslik": satir, "alt": "", "yas_saat": yas})
        yaslar = [y for y in (_yas_saat(t) for t in satirlar) if y is not None]
        if yaslar and min(yaslar) > sinir_saat:
            break  # sayfadaki en yeni posta bile sınırdan eski
        eller.insansi_kaydir(360, 880, 360, 300, duration_ms=650)
        rastgele_bekle(1.2, 1.8)
    # Sayfa sınırında yaşı okunamayan kopya: aynı başlığın yaşı bilinen kaydı varsa düşürülür
    bulunan = [u for u in bulunan if u["yas_saat"] is not None
               or not any(_sade(v["baslik"]) == _sade(u["baslik"]) and v["yas_saat"] is not None for v in bulunan)]
    log(f"📭 Sistem postaları kontrol edildi ({okunan} satır)"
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
