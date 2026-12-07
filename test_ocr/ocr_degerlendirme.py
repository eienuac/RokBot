"""
OCR değerlendirme testi.

test_ocr/ornekler/ altındaki ekran görüntülerinde bolgeler.json'daki her bölgeyi
okur ve elle yazılmış doğru metinle karşılaştırır. Üç yöntem denenir:

  Eski  Botun ilk OCR yöntemi (adaptif eşik, psm 11), karşılaştırma için
  A  Botun şu anki fonksiyonu (EkranOkuyucu.bolgesel_yazi_oku, aynen çağrılır)
  B  Otsu eşikleme + koyu zeminde ters çevirme + tek satır (psm 7)
  C  B ile aynı, ama sadece rakam ve . / : K M g karakterlerine izin verir (sayılar için)

Çalıştırma (proje kökünden):
    venv\\Scripts\\python.exe test_ocr\\ocr_degerlendirme.py

Çıktı: test_ocr/rapor.md ve test_ocr/kirpimlar/ (her bölgenin kırpılmış hali).
"""
import os
import re
import sys
import json
import difflib

import cv2
import numpy as np
import pytesseract

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

from vision.screen_reader import EkranOkuyucu  # noqa: E402

TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.path.exists(TESSERACT):
    pytesseract.pytesseract.tesseract_cmd = TESSERACT

KLASOR = os.path.dirname(os.path.abspath(__file__))
ORNEKLER = os.path.join(KLASOR, "ornekler")
KIRPIMLAR = os.path.join(KLASOR, "kirpimlar")
RAPOR = os.path.join(KLASOR, "rapor.md")


# ---------------------------------------------------------------- yöntemler

def yontem_a(goz, ekran, kutu):
    """Botun kendi fonksiyonu: ekran görüntüsü yerine örnek resim verilir."""
    goz.ekran_goruntusu_al = lambda: ekran
    return goz.bolgesel_yazi_oku(*kutu, lang='tur')


def yontem_eski(ekran, kutu):
    """bolgesel_yazi_oku'nun Otsu'ya geçmeden önceki hali."""
    x1, y1, x2, y2 = kutu
    gray = cv2.cvtColor(ekran[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    gray = cv2.medianBlur(gray, 3)
    gray = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2)
    return pytesseract.image_to_string(gray, lang='tur', config='--oem 3 --psm 11')


def _otsu_hazirla(crop):
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    _, ikili = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # Tesseract koyu yazı / açık zemin ister. Kenar pikselleri çoğunlukla zemindir:
    # kenarlar koyuysa (koyu zemin, açık yazı) resmi ters çevir.
    kenar = np.concatenate([ikili[0], ikili[-1], ikili[:, 0], ikili[:, -1]])
    if kenar.mean() < 128:
        ikili = cv2.bitwise_not(ikili)
    return cv2.copyMakeBorder(ikili, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)


def yontem_b(ekran, kutu):
    x1, y1, x2, y2 = kutu
    resim = _otsu_hazirla(ekran[y1:y2, x1:x2])
    return pytesseract.image_to_string(resim, lang='tur', config='--oem 3 --psm 7')


def yontem_c(ekran, kutu):
    x1, y1, x2, y2 = kutu
    resim = _otsu_hazirla(ekran[y1:y2, x1:x2])
    ayar = '--oem 3 --psm 7 -c tessedit_char_whitelist=0123456789./:KMg'
    return pytesseract.image_to_string(resim, lang='tur', config=ayar)


# ---------------------------------------------------------------- puanlama

def normallestir(metin):
    return re.sub(r"\s+", " ", metin or "").strip()


def rakamlar(metin):
    return re.sub(r"\D", "", metin or "")


def puanla(dogru, okunan, tur):
    okunan = normallestir(okunan)
    tam = okunan == dogru
    benzerlik = difflib.SequenceMatcher(None, dogru.lower(), okunan.lower()).ratio()
    sayi_dogru = None
    if tur == "sayi":
        sayi_dogru = rakamlar(dogru) == rakamlar(okunan) and rakamlar(dogru) != ""
    return {"okunan": okunan, "tam": tam, "benzerlik": benzerlik, "sayi_dogru": sayi_dogru}


def kullanilabilir_mi(p, tur):
    """Bot için işe yarar mı: sayılarda rakamlar aynı, yazılarda tam ya da çok yakın."""
    if tur == "sayi":
        return p["sayi_dogru"]
    return p["tam"] or p["benzerlik"] >= 0.9


# ---------------------------------------------------------------- ana akış

def main():
    with open(os.path.join(KLASOR, "bolgeler.json"), encoding="utf-8") as f:
        bolgeler = json.load(f)["bolgeler"]

    os.makedirs(KIRPIMLAR, exist_ok=True)
    goz = EkranOkuyucu.__new__(EkranOkuyucu)  # adb'ye bağlanmadan
    goz.port = "test"

    ekranlar = {}
    sonuclar = []
    for i, b in enumerate(bolgeler, 1):
        dosya = b["ekran"]
        if dosya not in ekranlar:
            ekranlar[dosya] = cv2.imread(os.path.join(ORNEKLER, dosya))
        ekran = ekranlar[dosya]
        kutu = b["kutu"]
        x1, y1, x2, y2 = kutu
        cv2.imwrite(os.path.join(KIRPIMLAR, f"{i:02d}.png"), ekran[y1:y2, x1:x2])

        satir = {"no": i, **b}
        satir["Eski"] = puanla(b["dogru"], yontem_eski(ekran, kutu), b["tur"])
        satir["A"] = puanla(b["dogru"], yontem_a(goz, ekran, kutu), b["tur"])
        satir["B"] = puanla(b["dogru"], yontem_b(ekran, kutu), b["tur"])
        if b["tur"] == "sayi":
            satir["C"] = puanla(b["dogru"], yontem_c(ekran, kutu), b["tur"])
        sonuclar.append(satir)

        def isaret(y):
            return "✓" if kullanilabilir_mi(satir[y], b["tur"]) else "✗"
        print(f"{i:02d} {b['ad']:<20} Eski{isaret('Eski')} A{isaret('A')} {satir['A']['okunan'][:30]!r:<34}"
              f" B{isaret('B')} {satir['B']['okunan'][:30]!r}")

    rapor_yaz(sonuclar)
    print(f"\nRapor: {RAPOR}")


def _yuzde(sayac, toplam):
    return f"{sayac}/{toplam} (%{round(100 * sayac / toplam) if toplam else 0})"


def rapor_yaz(sonuclar):
    satirlar = ["# OCR Değerlendirme Raporu", "",
                "Yöntemler:",
                "- **Eski**: `bolgesel_yazi_oku`'nun ilk hali (adaptif eşik, psm 11)",
                "- **A**: botun şu anki `bolgesel_yazi_oku` fonksiyonu (Otsu, alçak bölgede psm 7)",
                "- **B**: Otsu eşik + koyu zeminde ters çevirme + tek satır (psm 7)",
                "- **C**: B + sadece rakam ve `./:KMg` (yalnızca sayı bölgeleri)",
                "",
                "\"Kullanılabilir\": sayılarda rakamlar birebir aynı; yazılarda tam eşleşme ya da %90 üstü benzerlik.",
                "", "## Özet", "",
                "| Yöntem | Tümü kullanılabilir | Sayılar | Yazılar | Tam eşleşme | Ort. benzerlik |",
                "|---|---|---|---|---|---|"]

    for y in ("Eski", "A", "B", "C"):
        ilgili = [s for s in sonuclar if y in s]
        sayilar = [s for s in ilgili if s["tur"] == "sayi"]
        yazilar = [s for s in ilgili if s["tur"] == "yazi"]
        kul = sum(1 for s in ilgili if kullanilabilir_mi(s[y], s["tur"]))
        kul_s = sum(1 for s in sayilar if kullanilabilir_mi(s[y], "sayi"))
        kul_y = sum(1 for s in yazilar if kullanilabilir_mi(s[y], "yazi"))
        tam = sum(1 for s in ilgili if s[y]["tam"])
        ort = sum(s[y]["benzerlik"] for s in ilgili) / len(ilgili)
        satirlar.append(f"| {y} | {_yuzde(kul, len(ilgili))} | {_yuzde(kul_s, len(sayilar))} | "
                        f"{_yuzde(kul_y, len(yazilar)) if yazilar else '-'} | {_yuzde(tam, len(ilgili))} | %{round(ort * 100)} |")

    satirlar += ["", "## Bölge bölge", "",
                 "| # | Ekran | Bölge | Doğrusu | Eski okudu | A okudu | B okudu | C okudu |",
                 "|---|---|---|---|---|---|---|---|"]

    def hucre(s, y):
        if y not in s:
            return ""
        p = s[y]
        isaret = "✅" if kullanilabilir_mi(p, s["tur"]) else "❌"
        metin = p["okunan"].replace("|", "\\|") or "(boş)"
        return f"{isaret} `{metin}`"

    for s in sonuclar:
        satirlar.append(f"| {s['no']} | {s['ekran'].replace('.png', '')} | {s['ad']} | `{s['dogru']}` | "
                        f"{hucre(s, 'Eski')} | {hucre(s, 'A')} | {hucre(s, 'B')} | {hucre(s, 'C')} |")

    with open(RAPOR, "w", encoding="utf-8") as f:
        f.write("\n".join(satirlar) + "\n")


if __name__ == "__main__":
    main()
