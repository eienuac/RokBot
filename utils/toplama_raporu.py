"""
Toplama raporlarını (Posta > RAPOR > Toplama Raporu) okuyup karakter başına kaydeder.

Her kayıt bir kıtanın dönüşüdür: kaynak noktası seviyesi/türü, koordinatı, zamanı,
toplanan miktar ve bonus. Kayıtlar toplama_raporu_<port>.csv dosyasına eklenir;
aynı kayıt (karakter + zaman + koordinat) iki kez yazılmaz.
"""
import csv
import os
import re
import time
from datetime import datetime

import cv2
import numpy as np

from utils.humanizer import rastgele_bekle

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALANLAR = ["karakter", "zaman", "seviye", "kaynak", "x", "y", "miktar", "bonus", "toplam", "okunma"]

# Kaynak noktası adı -> kaynak türü
KAYNAK_ADLARI = [("tarla", "gida"), ("ciftlik", "gida"), ("tomruk", "odun"), ("kereste", "odun"),
                 ("tas", "tas"), ("altin", "altin"), ("maden", "altin")]

# Sağ paneldeki kayıt başlığı şeridinin (açık mavi) rengi, HSV
BASLIK_HSV = ((89, 60, 205), (101, 100, 245))
PANEL_X1, PANEL_X2 = 724, 1815      # kayıt kutusunun yatay sınırları
TARAMA_X = 1500                     # başlık/gövde renginin yazısız okunduğu sütun
PANEL_Y1, PANEL_Y2 = 150, 945       # sağ panelin görünen dikey aralığı


def _tesseract():
    import pytesseract
    yol = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.exists(yol):
        pytesseract.pytesseract.tesseract_cmd = yol
    return pytesseract


def _sade(metin):
    tablo = str.maketrans("ıİişŞçÇğĞöÖüÜ", "iiissccggoouu")
    return metin.translate(tablo).lower()


def _ocr(goruntu, config, lang="eng", olcek=3):
    """Koyu zemin üstündeki açık yazıyı (maske) OCR'a hazırlayıp okur."""
    g = cv2.resize(goruntu, None, fx=olcek, fy=olcek, interpolation=cv2.INTER_CUBIC)
    g = cv2.copyMakeBorder(g, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    return _tesseract().image_to_string(g, lang=lang, config=config).strip()


def _koyu_yazi(kirpim):
    """Açık mavi başlık şeridindeki koyu yazıyı siyah-beyaz yapar."""
    gri = cv2.cvtColor(kirpim, cv2.COLOR_BGR2GRAY)
    _, bw = cv2.threshold(gri, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return bw


def _sayi(metin):
    rakam = re.sub(r"[^0-9]", "", metin)
    return int(rakam) if rakam else None


def _baslik_bantlari(ekran):
    """Görünen kayıtların başlık şeritlerinin (y1, y2) aralıklarını döndürür."""
    sutun = cv2.cvtColor(ekran[PANEL_Y1:PANEL_Y2, TARAMA_X - 3:TARAMA_X + 3], cv2.COLOR_BGR2HSV)
    maske = cv2.inRange(sutun, *BASLIK_HSV).mean(axis=1) > 200
    bantlar, bas = [], None
    for i, var in enumerate(list(maske) + [False]):
        if var and bas is None:
            bas = i
        elif not var and bas is not None:
            if i - bas >= 35:
                bantlar.append((bas + PANEL_Y1, i + PANEL_Y1))
            bas = None
    return bantlar


def gorunen_kayitlari_oku(ekran, yil=None):
    """Ekranda tamamı görünen toplama kayıtlarını okur."""
    yil = yil or datetime.now().year
    kayitlar = []
    for y1, y2 in _baslik_bantlari(ekran):
        govde_y1, govde_y2 = y2 + 15, y2 + 105
        if govde_y2 > PANEL_Y2:
            continue  # kaydın gövdesi ekranın altında kalmış; kaydırınca okunur
        baslik = ekran[y1:y2, PANEL_X1:PANEL_X2]
        ad = _ocr(_koyu_yazi(baslik[:, 20:460]), "--psm 7", lang="tur")
        koord = _ocr(_koyu_yazi(baslik[:, 465:640]), "--psm 7 -c tessedit_char_whitelist=XY:0123456789")
        zaman = _ocr(_koyu_yazi(baslik[:, 860:1052]), "--psm 7 -c tessedit_char_whitelist=0123456789-:")

        govde = cv2.cvtColor(ekran[govde_y1:govde_y2, PANEL_X1 + 130:PANEL_X1 + 900], cv2.COLOR_BGR2HSV)
        beyaz = cv2.inRange(govde, (0, 0, 200), (180, 60, 255))
        yesil = cv2.inRange(govde, (45, 120, 150), (75, 255, 255))
        miktar = _sayi(_ocr(255 - beyaz, "--psm 7 -c tessedit_char_whitelist=0123456789.", olcek=2))
        bonus = _sayi(_ocr(255 - yesil, "--psm 7 -c tessedit_char_whitelist=0123456789.", olcek=2))

        sv = re.search(r"(\d{1,2})", ad)
        kaynak = next((tur for anahtar, tur in KAYNAK_ADLARI if anahtar in _sade(ad)), None)
        k = re.search(r"X:?(\d{1,4})\D*Y:?(\d{1,4})", koord)
        # Saat oyunda hep 2 hanelidir; OCR gün ile saat arasındaki boşluğu yutabiliyor ("12-902:06:22")
        z = re.search(r"(\d{1,2})-(\d{1,2})\D*(\d{2}):(\d{2}):(\d{2})", zaman)
        if not (z and miktar):
            continue
        ay, gun, sa, dk, sn = map(int, z.groups())
        try:
            tarih = datetime(yil, ay, gun, sa, dk, sn)
        except ValueError:
            continue
        if tarih.timestamp() > time.time() + 86400:  # yıl dönümü: geçen yılın raporu
            tarih = tarih.replace(year=yil - 1)
        kayitlar.append({
            "zaman": tarih.strftime("%Y-%m-%d %H:%M:%S"),
            "seviye": int(sv.group(1)) if sv else "",
            "kaynak": kaynak or _sade(ad),
            "x": int(k.group(1)) if k else "",
            "y": int(k.group(2)) if k else "",
            "miktar": miktar,
            "bonus": bonus or 0,
            "toplam": miktar + (bonus or 0),
        })
    return kayitlar


def _dosya(port):
    return os.path.join(KOK, f"toplama_raporu_{port}.csv")


def kayitli_anahtarlar(port, karakter):
    anahtarlar = set()
    if os.path.exists(_dosya(port)):
        with open(_dosya(port), encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r.get("karakter") == karakter:
                    anahtarlar.add((r["zaman"], str(r["x"]), str(r["y"])))
    return anahtarlar


def kayitlari_yaz(port, karakter, kayitlar):
    yeni_dosya = not os.path.exists(_dosya(port))
    okunma = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(_dosya(port), "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ALANLAR)
        if yeni_dosya:
            w.writeheader()
        for k in kayitlar:
            w.writerow({"karakter": karakter, "okunma": okunma, **k})


def raporlari_oku(goz, eller, log, port, karakter, max_kaydirma=12, sistem_uyarilari=None):
    """
    Posta > RAPOR > Toplama Raporu'nu açar, yeni kayıtları okuyup CSV'ye ekler, postayı kapatır.
    sistem_uyarilari bir liste verilirse önce SİSTEM sekmesindeki uyarı benzeri postalar taranıp ona eklenir.
    Dönüş: eklenen kayıt sayısı (açılamadıysa None).
    """
    from utils.navigation import kapatma_butonu_bul

    karakter = karakter or "bilinmiyor"
    log("📬 Toplama raporları okunuyor...", "EYLEM")

    # Sağ alt menü > Posta (menü zaten açık kalmış olabilir: önce butona bak, yoksa menüyü aç)
    posta = goz.ekranda_resim_bul("posta_butonu.png", threshold=0.8, force=True)
    menu_acildi = False
    if not posta:
        eller.insansi_tikla(merkez_x=1845, merkez_y=1000, genislik=30, yukseklik=30)
        menu_acildi = True
        rastgele_bekle(1.5, 2.0)
        posta = goz.ekranda_resim_bul("posta_butonu.png", threshold=0.8, force=True)
    if not posta:
        log("Posta butonu bulunamadı, rapor okuma atlanıyor.", "UYARI")
        if menu_acildi:
            eller.insansi_tikla(merkez_x=1845, merkez_y=1000, genislik=30, yukseklik=30)
            rastgele_bekle(1.0, 1.5)
        return None
    eller.insansi_tikla(merkez_x=posta["x"], merkez_y=posta["y"], genislik=40, yukseklik=40)
    rastgele_bekle(2.5, 3.0)

    try:
        if sistem_uyarilari is not None:
            try:
                from utils.sistem_uyarisi import sistem_postalarini_tara
                sistem_uyarilari.extend(sistem_postalarini_tara(goz, eller, log))
            except Exception as e:
                log(f"Sistem postaları taranamadı: {e}", "UYARI")
        # RAPOR sekmesi
        eller.insansi_tikla(merkez_x=385, merkez_y=63, genislik=80, yukseklik=25)
        rastgele_bekle(1.5, 2.0)
        sol = goz.ekranda_resim_bul("toplama_raporu_ikonu.png", threshold=0.8, force=True)
        for _ in range(3):
            if sol:
                break
            eller.insansi_kaydir(360, 850, 360, 400, duration_ms=600)
            rastgele_bekle(1.2, 1.6)
            sol = goz.ekranda_resim_bul("toplama_raporu_ikonu.png", threshold=0.8, force=True)
        if not sol:
            log("Toplama Raporu bulunamadı (henüz toplama yapılmamış olabilir).", "UYARI")
            return 0
        eller.insansi_tikla(merkez_x=sol["x"] + 200, merkez_y=sol["y"], genislik=150, yukseklik=30)
        rastgele_bekle(2.0, 2.5)

        bilinen = kayitli_anahtarlar(port, karakter)
        yeni, gorulen = [], set()
        for _ in range(max_kaydirma + 1):
            ekran = goz.ekran_goruntusu_al(force=True)
            if ekran is None:
                break
            kayitlar = gorunen_kayitlari_oku(ekran)
            eski_bulundu = False
            ekrandaki_yeni = 0
            for k in kayitlar:
                anahtar = (k["zaman"], str(k["x"]), str(k["y"]))
                if anahtar in bilinen:
                    eski_bulundu = True  # liste yeniden eskiye sıralı: buradan sonrası zaten kayıtlı
                    continue
                if anahtar in gorulen:
                    continue
                gorulen.add(anahtar)
                yeni.append(k)
                ekrandaki_yeni += 1
            if eski_bulundu or (kayitlar and ekrandaki_yeni == 0):
                break  # kayıtlı kayda ulaşıldı ya da liste sonuna gelindi
            eller.insansi_kaydir(1270, 900, 1270, 250, duration_ms=500)
            rastgele_bekle(1.2, 1.6)

        if yeni:
            kayitlari_yaz(port, karakter, yeni)
            from utils.web_gonder import kayitlari_gonder
            okunma = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            kayitlari_gonder(port, karakter, [{**k, "okunma": okunma} for k in yeni], log)
            toplam = sum(k["toplam"] for k in yeni)
            log(f"📬 {len(yeni)} yeni toplama kaydı kaydedildi ({toplam:,} kaynak).".replace(",", "."), "BAŞARILI")
        else:
            log("📬 Yeni toplama kaydı yok.", "BİLGİ")
        return len(yeni)
    finally:
        kapat = kapatma_butonu_bul(goz, threshold=0.7)
        if kapat:
            eller.insansi_tikla(merkez_x=kapat["x"], merkez_y=kapat["y"])
        else:
            eller.insansi_tikla(merkez_x=1848, merkez_y=68, genislik=20, yukseklik=20)
        rastgele_bekle(1.5, 2.0)
