"""
Toplama raporu kayıtlarını web paneline (Vercel) gönderir.

Ayar: proje kökündeki web_ayar.json (git'e girmez):
    {"url": "https://<site>.vercel.app", "anahtar": "<BOT_ANAHTARI>"}
Gönderilemeyen kayıtlar web_bekleyen_<port>.json kuyruğunda tutulur, sonraki gönderimde tekrar denenir.
"""
import json
import os
import urllib.request

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AYAR = os.path.join(KOK, "web_ayar.json")


def _ayar():
    try:
        with open(AYAR, encoding="utf-8") as f:
            a = json.load(f)
        if a.get("url") and a.get("anahtar"):
            return a
    except Exception:
        pass
    return None


def _kuyruk_dosyasi(port):
    return os.path.join(KOK, f"web_bekleyen_{port}.json")


def _kuyruk_oku(port):
    try:
        with open(_kuyruk_dosyasi(port), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _kuyruk_yaz(port, kayitlar):
    if kayitlar:
        with open(_kuyruk_dosyasi(port), "w", encoding="utf-8") as f:
            json.dump(kayitlar, f, ensure_ascii=False)
    elif os.path.exists(_kuyruk_dosyasi(port)):
        os.remove(_kuyruk_dosyasi(port))


def _gonder(ayar, port, kayitlar):
    govde = json.dumps({"port": str(port), "kayitlar": kayitlar}, ensure_ascii=False).encode("utf-8")
    istek = urllib.request.Request(
        ayar["url"].rstrip("/") + "/api/rapor", data=govde, method="POST",
        headers={"Content-Type": "application/json", "x-bot-anahtari": ayar["anahtar"],
                 "User-Agent": "rokbot"})
    with urllib.request.urlopen(istek, timeout=30) as yanit:
        return json.loads(yanit.read().decode("utf-8"))


def kayitlari_gonder(port, karakter, kayitlar, log=None):
    """Yeni kayıtları (ve kuyrukta bekleyenleri) siteye gönderir. Ayar yoksa sessizce geçer."""
    ayar = _ayar()
    if not ayar:
        return None
    hepsi = _kuyruk_oku(port) + [{"karakter": karakter, **k} for k in kayitlar]
    if not hepsi:
        return None
    try:
        sonuc = None
        for i in range(0, len(hepsi), 500):
            sonuc = _gonder(ayar, port, hepsi[i:i + 500])
        _kuyruk_yaz(port, [])
        if log:
            log(f"🌐 {len(hepsi)} kayıt web paneline gönderildi.", "BİLGİ")
        return sonuc
    except Exception as e:
        _kuyruk_yaz(port, hepsi)
        if log:
            log(f"Web paneline gönderilemedi ({e}); {len(hepsi)} kayıt sırada bekliyor.", "UYARI")
        return None
