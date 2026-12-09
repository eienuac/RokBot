"""
Kaynak yetersiz olduğunda ("Yeterli kaynağın yok" penceresi) eksik kaynakları tamamlar.
Eğitim, bina yükseltme, hastane vb. hepsi kaynak_eksikse_tamamla() fonksiyonunu kullanır.

1. Önce HIZLI YENİLE denenir (oyun çantadaki paketleri kendisi kullanır).
   Güvenlik: basmadan önce ve sonra elmas sayısı okunur. Elmas azalırsa Hızlı Yenile
   kalıcı olarak kapatılır (hizli_yenile_durum.json) ve HATA loglanır.
2. Hızlı Yenile işe yaramazsa / kapalıysa KAYNAKLARI SEÇ listesinden paketler tek tek kullanılır:
   eksikten büyük olmayan en büyük paket; sadece mavi KULLAN satırları (SATIN AL = elmas, ASLA basılmaz).
"""
import json
import os
import re

import cv2
import numpy as np
import pytesseract

from utils.humanizer import rastgele_bekle

KULLAN_ESIGI = 0.9
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DURUM_DOSYASI = os.path.join(KOK, "hizli_yenile_durum.json")


# ---------------------------------------------------------------- OCR yardımcıları
def _ocr_hazirla(gri):
    gri = cv2.resize(gri, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    _, gri = cv2.threshold(gri, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if np.concatenate([gri[0], gri[-1], gri[:, 0], gri[:, -1]]).mean() < 128:
        gri = cv2.bitwise_not(gri)
    return cv2.copyMakeBorder(gri, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)


def _tesseract(resim, config, lang="eng"):
    try:
        return pytesseract.image_to_string(resim, lang=lang, config=config).strip()
    except Exception:
        return ""


def _sayi(metin):
    rakam = re.sub(r"[^0-9]", "", metin or "")
    return int(rakam) if rakam else None


def elmas_oku(ekran):
    """Sağ üstteki elmas sayısı (pencere açıkken kararmış olsa da okunur)."""
    if ekran is None:
        return None
    gri = cv2.cvtColor(ekran[15:58, 1775:1875], cv2.COLOR_BGR2GRAY)
    return _sayi(_tesseract(_ocr_hazirla(gri), "--psm 7 -c tessedit_char_whitelist=0123456789."))


def _cubuk_oku(ekran):
    """Paket listesindeki 'mevcut/gerekli' çubuğu (beyaz yazı, sarı/yeşil dolgu) -> (mevcut, gerekli)."""
    if ekran is None:
        return None
    hsv = cv2.cvtColor(ekran[222:258, 800:1180], cv2.COLOR_BGR2HSV)
    maske = cv2.inRange(hsv, (0, 0, 200), (180, 70, 255))
    maske = cv2.resize(maske, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
    maske = cv2.copyMakeBorder(cv2.bitwise_not(maske), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    metin = _tesseract(maske, "--psm 7 -c tessedit_char_whitelist=0123456789./")
    if "/" not in metin:
        return None
    sol, sag = metin.split("/", 1)
    mevcut, gerekli = _sayi(sol), _sayi(sag)
    if mevcut is None or not gerekli:
        return None
    return mevcut, gerekli


def _paket_satirlari(goz, ekran):
    """Mavi KULLAN butonlu satırlar: [(paket_degeri, buton)]. SATIN AL satırları şablona uymaz."""
    satirlar = []
    for btn in goz.ekranda_coklu_bul("kullan_butonu.png", threshold=KULLAN_ESIGI, min_mesafe=60):
        x, y = int(btn["x"]), int(btn["y"])
        if x < 1250:
            continue
        gri = cv2.cvtColor(ekran[max(0, y - 70):y - 22, 490:1000], cv2.COLOR_BGR2GRAY)
        isim = _tesseract(_ocr_hazirla(gri), "--psm 7", lang="tur")
        eslesme = re.match(r"\s*([\d.,]+)\s*(K|M)?", isim)
        deger = _sayi(eslesme.group(1)) if eslesme else None
        if not deger:
            continue
        if eslesme.group(2) == "K":
            deger *= 1000
        elif eslesme.group(2) == "M":
            deger *= 1000000
        satirlar.append((deger, {"x": x, "y": y}))
    return satirlar


# ---------------------------------------------------------------- Hızlı Yenile durumu
def _durum_oku():
    try:
        with open(DURUM_DOSYASI, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"kapali": False, "basarili_kullanim": 0}


def _durum_yaz(durum):
    try:
        with open(DURUM_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(durum, f, ensure_ascii=False)
    except Exception:
        pass


def _dialog_acik(goz):
    goz.ekran_goruntusu_al(force=True)
    return goz.ekranda_resim_bul("kaynaklari_sec_butonu.png", threshold=0.8, force=True)


def _ambar_uyarisini_onayla(goz, eller, log):
    """ONAYLA'dan sonra çıkabilen 'Ambar'ın koruma kapasitesini aşacak... Devam etmek istiyor musun?' bildirimine
    EVET der. Yalnızca metin gerçekten bu uyarıysa basılır (başka bir EVET'e basılmaz). Dönüş: basıldı mı."""
    ekran = goz.ekran_goruntusu_al(force=True)
    evet = goz.ekranda_resim_bul("ambar_uyarisi_evet.png", threshold=0.85, force=True)
    if not evet or ekran is None:
        return False
    gri = cv2.cvtColor(ekran[400:540, 420:1500], cv2.COLOR_BGR2GRAY)
    metin = _tesseract(cv2.resize(gri, None, fx=2, fy=2), "--psm 6", lang="tur").lower()
    if "ambar" not in metin or "koruma" not in metin:
        log(f"EVET düğmeli bilinmeyen bir bildirim çıktı, basılmıyor: {metin[:80]!r}", "UYARI")
        return False
    log("Ambar koruma kapasitesi uyarısı: devam ediliyor (EVET)...", "EYLEM")
    eller.insansi_tikla(merkez_x=evet["x"], merkez_y=evet["y"], genislik=220, yukseklik=50)
    rastgele_bekle(2.0, 2.8)
    return True


def _hizli_yenile(goz, eller, log):
    """True: kaynak tamamlandı. False: elmas harcandı/tehlike, dur. None: olmadı, listeyle dene."""
    durum = _durum_oku()
    if durum.get("kapali"):
        return None
    ekran = goz.ekran_goruntusu_al(force=True)
    btn = goz.ekranda_resim_bul("hizli_yenile_butonu.png", threshold=0.85, force=True)
    if not btn:
        return None
    elmas_once = elmas_oku(ekran)
    if elmas_once is None:
        log("Elmas sayısı okunamadı, Hızlı Yenile güvenlik için atlanıyor.", "UYARI")
        return None
    log(f"HIZLI YENİLE deneniyor (elmas: {elmas_once})...", "EYLEM")
    eller.insansi_tikla(merkez_x=btn["x"], merkez_y=btn["y"], genislik=150, yukseklik=30)
    rastgele_bekle(2.5, 3.0)
    ekran2 = goz.ekran_goruntusu_al(force=True)
    if durum.get("basarili_kullanim", 0) < 3 and ekran2 is not None:
        # İlk kullanımları kontrol için kaydet
        cv2.imwrite(os.path.join(KOK, "gozetim", f"hizli_yenile_{durum.get('basarili_kullanim', 0)}.png"), ekran2)
    # Hızlı Yenile önce kullanılacak paketleri gösteren bir onay penceresi açar: ONAYLA'ya basılır.
    # Sadece düz ONAYLA butonu (elmas ikonsuz) yüksek eşikle aranır; sonrasında elmas yine kontrol edilir.
    if goz.ekranda_resim_bul("hizli_yenile_baslik.png", threshold=0.85, force=True):
        onay = goz.ekranda_resim_bul("hizli_yenile_onayla.png", threshold=0.9, force=True)
        if not onay:
            log("Hızlı Yenile onay penceresinde düz ONAYLA yok (elmas isteyebilir), kapatılıyor.", "UYARI")
            _ust_pencereyi_kapat(goz, eller)
            rastgele_bekle(1.0, 1.5)
            return None
        log("Hızlı Yenile onay penceresi: paketler kullanılıyor (ONAYLA)...", "EYLEM")
        eller.insansi_tikla(merkez_x=onay["x"], merkez_y=onay["y"], genislik=150, yukseklik=40)
        rastgele_bekle(2.5, 3.0)
        _ambar_uyarisini_onayla(goz, eller, log)
        ekran2 = goz.ekran_goruntusu_al(force=True)
        if goz.ekranda_resim_bul("hizli_yenile_baslik.png", threshold=0.85, force=True):
            log("Hızlı Yenile onay penceresi kapanmadı, kapatılıp liste deneniyor.", "UYARI")
            _ust_pencereyi_kapat(goz, eller)
            rastgele_bekle(1.0, 1.5)
            return None
    elmas_sonra = elmas_oku(ekran2)
    if elmas_sonra is not None and elmas_sonra < elmas_once:
        log(f"⛔ HIZLI YENİLE ELMAS HARCADI ({elmas_once} → {elmas_sonra})! Hızlı Yenile kalıcı olarak kapatıldı.", "HATA")
        durum["kapali"] = True
        _durum_yaz(durum)
        return False
    if goz.ekranda_resim_bul("kaynaklari_sec_butonu.png", threshold=0.8, force=True):
        log("Hızlı Yenile kaynağı tamamlamadı (paket yetmiyor olabilir), liste deneniyor.", "UYARI")
        return None
    if _cubuk_oku(ekran2) is not None:
        # Hızlı Yenile paket listesini açtıysa liste yöntemi devam eder
        return None
    durum["basarili_kullanim"] = durum.get("basarili_kullanim", 0) + 1
    _durum_yaz(durum)
    log(f"✅ Hızlı Yenile ile kaynak tamamlandı (elmas değişmedi: {elmas_sonra}).", "BAŞARILI")
    return True


# ---------------------------------------------------------------- Paket listesi
def _listeden_kullan(goz, eller, log, max_kullanim=25):
    """KAYNAKLARI SEÇ listesinden paket kullanır. Liste açık kalır (çağıran kapatır)."""
    goz.ekran_goruntusu_al(force=True)
    sec = goz.ekranda_resim_bul("kaynaklari_sec_butonu.png", threshold=0.8, force=True)
    if sec:
        # 'Kaynakları yenile' penceresi açık: paket listesine geç
        # (bu penceredeki eksik miktar yazısı kaynak çubuğu sanılıp "tamamlandı" deniyordu)
        eller.insansi_tikla(merkez_x=sec["x"], merkez_y=sec["y"], genislik=150, yukseklik=30)
        rastgele_bekle(2.0, 2.5)
    elif _cubuk_oku(goz.ekran_goruntusu_al(force=True)) is None:
        log("KAYNAKLARI SEÇ butonu bulunamadı.", "UYARI")
        return False

    kullanilan = okunamayan = 0
    while kullanilan < max_kullanim:
        ekran = goz.ekran_goruntusu_al(force=True)
        if ekran is None:
            return False
        cubuk = _cubuk_oku(ekran)
        satirlar = _paket_satirlari(goz, ekran)
        if cubuk is None:
            if not satirlar:
                return kullanilan > 0  # liste kapandı
            okunamayan += 1
            if okunamayan >= 3:
                log("Kaynak çubuğu okunamadı, paket kullanımı durduruldu.", "UYARI")
                return False
            rastgele_bekle(1.0, 1.5)
            continue
        okunamayan = 0
        mevcut, gerekli = cubuk
        eksik = gerekli - mevcut
        if eksik <= 0:
            log(f"✅ Kaynak tamamlandı: {mevcut}/{gerekli} ({kullanilan} paket kullanıldı).", "BAŞARILI")
            return True
        if not satirlar:
            log("Kullanılabilir kaynak paketi kalmadı.", "UYARI")
            return False
        uygun = [s for s in satirlar if s[0] <= eksik]
        deger, btn = max(uygun, key=lambda s: s[0]) if uygun else min(satirlar, key=lambda s: s[0])
        log(f"Eksik {eksik:,} → {deger:,}'lik paket kullanılıyor ({mevcut:,}/{gerekli:,}).".replace(",", "."), "EYLEM")
        eller.insansi_tikla(merkez_x=btn["x"], merkez_y=btn["y"], genislik=120, yukseklik=30)
        kullanilan += 1
        rastgele_bekle(1.4, 1.9)
    log(f"{max_kullanim} paket sınırına ulaşıldı, durduruluyor.", "UYARI")
    return False


def _ust_pencereyi_kapat(goz, eller):
    from utils.navigation import kapatma_butonu_bul
    goz.ekran_goruntusu_al(force=True)
    x = kapatma_butonu_bul(goz, threshold=0.7)
    if x:
        eller.insansi_tikla(merkez_x=x["x"], merkez_y=x["y"])
        rastgele_bekle(1.5, 2.0)


# ---------------------------------------------------------------- Ana fonksiyon
def kaynak_eksikse_tamamla(goz, eller, log, tekrar_bas, max_tur=4):
    """Eylem butonuna (EĞİT / Yükselt / İyileştir) basıldıktan sonra çağrılır.
    'Yeterli kaynağın yok' çıktıysa kaynağı tamamlar ve tekrar_bas() ile butona yeniden basar.
    Dönüş: True = kaynak eksiği yok / tamamlandı; False = tamamlanamadı (pencere açık kalabilir, çağıran kapatır)."""
    for _ in range(max_tur):
        if not _dialog_acik(goz):
            return True
        log("Kaynak yetersiz, eksik kaynak tamamlanıyor...", "EYLEM")
        sonuc = _hizli_yenile(goz, eller, log)
        if sonuc is False:
            _ust_pencereyi_kapat(goz, eller)
            return False
        if sonuc is None:
            tamam = _listeden_kullan(goz, eller, log)
            _ust_pencereyi_kapat(goz, eller)  # paket listesini kapat, eylem penceresine dönülür
            if not tamam:
                return False
        if tekrar_bas() is False:
            return False
        rastgele_bekle(1.5, 2.0)
    return not _dialog_acik(goz)
