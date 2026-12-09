"""
Uzak panel ajanı: botun durumunu web paneline gönderir, panelden gelen komutları uygular.
Bottan ayrı çalışır; bot kapalıyken de çalıştığı için panelden yeniden başlatılabilir.

Kullanım:  venv\\Scripts\\python.exe -X utf8 gozetim\\uzak.py [port]
Ayar: web_ayar.json (url, anahtar) — toplama raporlarıyla aynı dosya.

Gönderilenler: bot çalışıyor mu, aktif karakter, son eylem, mola/uyku, karakterlerin modülleri ve
zamanlayıcıları, son log satırları, bekçinin yakaladığı sorunlar.
Komutlar: durdur, baslat, modul (karakter, modul, deger).
Panel açıkken 10 sn'de bir tam durum gönderir. Kimse bakmıyorken 30 dk'da bir gönderir ve arada 20 sn'de bir
yalnızca önbellekteki "sinyal"e bakar (veritabanına dokunmaz); panel açılınca ya da komut gelince hemen canlıya geçer.
Sorun yokken hiçbir şey yazdırmaz.
"""
import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.chdir(KOK)

from utils.web_gonder import _ayar  # noqa: E402

GOZETIM = os.path.join(KOK, "gozetim")
LOG = os.path.join(GOZETIM, "bot.log")
PID_DOSYASI = os.path.join(GOZETIM, "bot.pid")
DUR_DOSYASI = os.path.join(GOZETIM, "DUR")
SORUN_DOSYASI = os.path.join(GOZETIM, "sorun.txt")
UZAKTAN_DURDURULDU = os.path.join(GOZETIM, "UZAKTAN_DURDURULDU")  # bekçi bunu görünce alarm vermez
SORUN_GECMISI = os.path.join(GOZETIM, "sorun_gecmisi.json")
PYTHON = os.path.join(KOK, "venv", "Scripts", "python.exe")

HIZLI_SN, YAVAS_SN, SINYAL_SN = 10, 1800, 20
LOG_SATIRI = 250
MODULLER = ["rss_aktif", "egitim_aktif", "bina_aktif", "barbar_aktif", "hastane_aktif", "gorev_aktif",
            "kesif_aktif", "rapor_aktif", "karakter_dongusu", "yorgunluk_aktif"]
SATIR = re.compile(r"^\[(\d\d:\d\d:\d\d)\] (?:\[[^\]]*\] )?\[([^\]]+)\] -> (.*)$")


def surec_yasiyor_mu(pid):
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return False
        kod = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(kod))
        k32.CloseHandle(h)
        return kod.value == 259
    except Exception:
        return False


def bot_pid():
    try:
        pid = open(PID_DOSYASI).read().strip()
        return int(pid) if pid and surec_yasiyor_mu(pid) else None
    except Exception:
        return None


def json_oku(yol, varsayilan=None):
    try:
        with open(yol, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return varsayilan


def json_yaz(yol, veri):
    gecici = yol + ".tmp"
    with open(gecici, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)
    os.replace(gecici, yol)


def log_kuyrugu():
    try:
        boyut = os.path.getsize(LOG)
        with open(LOG, encoding="utf-8", errors="replace") as f:
            f.seek(max(0, boyut - 120_000))
            satirlar = f.read().splitlines()
        return satirlar[-LOG_SATIRI:], os.path.getmtime(LOG)
    except Exception:
        return [], None


def satir_zamani(saat, referans):
    """Log satırındaki SS:DD:ss saatini, log dosyasının değişme anına göre tarihe çevirir."""
    t = datetime.combine(referans.date(), datetime.strptime(saat, "%H:%M:%S").time())
    if t > referans + timedelta(minutes=5):
        t -= timedelta(days=1)
    return t


def mola_bilgisi(satirlar, log_zamani):
    """Son anlamlı log satırı bir mola/uyku başlangıcıysa {tur, baslangic, bitis} döner."""
    if not log_zamani:
        return None
    ref = datetime.fromtimestamp(log_zamani)
    for satir in reversed(satirlar):
        m = SATIR.match(satir)
        if not m or m.group(2) == "GİZLİ" or re.search(r"Mola zamanı|ara veriliyor", m.group(3)):
            continue
        mesaj = m.group(3)
        bas = satir_zamani(m.group(1), ref)
        u = re.search(r"\((\d+)dk (\d+)sn\) derin uykuya", mesaj)
        if u:
            return {"tur": "Görev bekleniyor (uyku)", "baslangic": bas.timestamp(),
                    "bitis": bas.timestamp() + int(u.group(1)) * 60 + int(u.group(2))}
        u = re.search(r"(Gece molası|[Mm]ola(?:sı)?) başlıyor: (\d+) dk", mesaj)
        if u:
            return {"tur": "Gece molası" if "Gece" in u.group(1) else "Mola", "baslangic": bas.timestamp(),
                    "bitis": bas.timestamp() + int(u.group(2)) * 60}
        return None
    return None


def son_eylem(satirlar, log_zamani):
    ref = datetime.fromtimestamp(log_zamani) if log_zamani else datetime.now()
    for satir in reversed(satirlar):
        m = SATIR.match(satir)
        if m and m.group(2) != "GİZLİ":
            return {"metin": m.group(3)[:200], "tur": m.group(2), "zaman": satir_zamani(m.group(1), ref).timestamp()}
    return None


def karakterler(port):
    hesap = next((h for h in (json_oku("settings.json", {}) or {}).get("accounts", [])
                  if str(h.get("port")) == str(port)), {})
    genel = hesap.get("moduller", {})
    aktif = (json_oku(f"character_state_{port}.json", {}) or {}).get("aktif_karakter")
    liste = []
    for yol in sorted(glob.glob(f"char_state_{port}_*.json")):
        ad = os.path.basename(yol)[len(f"char_state_{port}_"):-5]
        v = json_oku(yol, {}) or {}
        ozel = v.get("moduller", {})
        moduller = {}
        for k in MODULLER:
            varsayilan = True if k in ("yorgunluk_aktif", "rapor_aktif") else genel.get(k, True)
            moduller[k] = bool(ozel.get(k, varsayilan))
        liste.append({
            "ad": ad, "aktif": ad == aktif, "moduller": moduller,
            "egitim_sonraki": v.get("egitim_sonraki_kontrol"),
            "rss_sonraki": v.get("rss_sonraki_kontrol"),
            "insaat_sonraki": v.get("insaat_sonraki_kontrol"),
            "rapor_son_okuma": v.get("rapor_son_okuma"),
            "barbar_level": v.get("barbar_level"),
        })
    return liste, aktif


def sorun_durumu():
    """Bekçinin yazdığı sorun.txt'yi okur ve geçmişe ekler (en fazla 30 kayıt)."""
    gecmis = json_oku(SORUN_GECMISI, []) or []
    simdiki = None
    if os.path.exists(SORUN_DOSYASI):
        try:
            zaman = os.path.getmtime(SORUN_DOSYASI)
            with open(SORUN_DOSYASI, encoding="utf-8", errors="replace") as f:
                metin = f.read()
            ilk = metin.splitlines()[:2]
            simdiki = {"baslik": (ilk[0] if ilk else "").replace("SORUN: ", ""),
                       "ozet": ilk[1] if len(ilk) > 1 else "", "zaman": zaman, "ayrinti": metin[-6000:]}
            if not gecmis or abs(gecmis[-1]["zaman"] - zaman) > 1:
                gecmis.append({k: simdiki[k] for k in ("baslik", "ozet", "zaman")})
                json_yaz(SORUN_GECMISI, gecmis[-30:])
        except Exception:
            pass
    return simdiki, gecmis[-30:]


def durum_topla(port, aralik):
    satirlar, log_zamani = log_kuyrugu()
    pid = bot_pid()
    liste, aktif = karakterler(port)
    simdiki, gecmis = sorun_durumu()
    return {
        "calisiyor": pid is not None,
        "durduruluyor": pid is not None and os.path.exists(DUR_DOSYASI),
        "uzaktan_durduruldu": os.path.exists(UZAKTAN_DURDURULDU),
        "aktif_karakter": aktif,
        "son_eylem": son_eylem(satirlar, log_zamani),
        "son_log": log_zamani,
        "mola": mola_bilgisi(satirlar, log_zamani) if pid else None,
        "karakterler": liste,
        "loglar": satirlar,
        "sorun": simdiki,
        "sorun_gecmisi": gecmis,
        "aralik_sn": aralik,
        "ajan_zamani": time.time(),
    }


def komut_uygula(port, k):
    komut, arg = k.get("komut"), k.get("arg") or {}
    if komut == "durdur":
        if not bot_pid():
            return "Bot zaten çalışmıyor."
        open(UZAKTAN_DURDURULDU, "w").close()
        open(DUR_DOSYASI, "w").close()
        return "Durdurma isteği bota iletildi (elindeki işi bitirince durur)."
    if komut == "baslat":
        if bot_pid():
            return "Bot zaten çalışıyor."
        for yol in (DUR_DOSYASI, UZAKTAN_DURDURULDU):
            if os.path.exists(yol):
                os.remove(yol)
        bayrak = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_PROCESS_GROUP | NO_WINDOW
        with open(LOG, "a", encoding="utf-8") as log:
            subprocess.Popen([PYTHON, "-u", os.path.join(GOZETIM, "bot_calistir.py"), str(port)],
                             cwd=KOK, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             creationflags=bayrak, close_fds=True)
        for _ in range(20):
            time.sleep(1)
            if bot_pid():
                return "Bot başlatıldı."
        return "Başlatma komutu verildi ama bot.pid oluşmadı; logları kontrol et."
    if komut == "modul":
        karakter, modul, deger = arg.get("karakter"), arg.get("modul"), arg.get("deger")
        if modul not in MODULLER or not isinstance(deger, bool) or not re.fullmatch(r"[\w.-]{1,40}", str(karakter)):
            return "Geçersiz modül komutu."
        yol = f"char_state_{port}_{karakter}.json"
        if not os.path.exists(yol):
            return f"{karakter} karakter dosyası yok."
        veri = json_oku(yol, {}) or {}
        veri.setdefault("moduller", {})[modul] = deger
        json_yaz(yol, veri)
        return f"{karakter}: {modul} {'açıldı' if deger else 'kapatıldı'}."
    return f"Bilinmeyen komut: {komut}"


def gonder(ayar, port, veri, tamamlanan):
    import urllib.request
    govde = json.dumps({"port": str(port), "veri": veri, "tamamlanan": tamamlanan}, ensure_ascii=False).encode("utf-8")
    istek = urllib.request.Request(
        ayar["url"].rstrip("/") + "/api/bot/durum", data=govde, method="POST",
        headers={"Content-Type": "application/json", "x-bot-anahtari": ayar["anahtar"], "User-Agent": "rokbot"})
    with urllib.request.urlopen(istek, timeout=30) as yanit:
        return json.loads(yanit.read().decode("utf-8"))


def sinyal_oku(ayar):
    import urllib.request
    istek = urllib.request.Request(ayar["url"].rstrip("/") + "/api/bot/sinyal",
                                   headers={"x-bot-anahtari": ayar["anahtar"], "User-Agent": "rokbot"})
    with urllib.request.urlopen(istek, timeout=20) as yanit:
        return json.loads(yanit.read().decode("utf-8")).get("sinyal")


def yavas_bekle(ayar, sure, son_sinyal):
    """Yavaş modda bekler; sinyal değişirse erken döner. Dönüş: (yeni sinyal, erken_mi)"""
    bitis = time.time() + sure
    while time.time() < bitis:
        time.sleep(min(SINYAL_SN, max(0, bitis - time.time())))
        try:
            s = sinyal_oku(ayar)
            if son_sinyal is None:
                son_sinyal = s
            elif s != son_sinyal:
                return s, True
        except Exception:
            pass
    return son_sinyal, False


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "5555"
    tamamlanan = []
    aralik = HIZLI_SN
    hata_sayisi = 0
    son_sinyal = None
    while True:
        ayar = _ayar()
        if ayar and os.environ.get("PANEL_URL"):  # test: yerel sunucuya yönlendir
            ayar = {**ayar, "url": os.environ["PANEL_URL"]}
        if not ayar:
            time.sleep(60)
            continue
        try:
            yanit = gonder(ayar, port, durum_topla(port, aralik), tamamlanan)
            tamamlanan = []
            hata_sayisi = 0
            komutlar = yanit.get("komutlar") or []
            for k in komutlar:
                try:
                    sonuc = komut_uygula(port, k)
                except Exception as e:
                    sonuc = f"Hata: {e}"
                tamamlanan.append({"id": k.get("id"), "sonuc": sonuc})
            aralik = HIZLI_SN if (yanit.get("izleniyor") or komutlar or tamamlanan) else YAVAS_SN
        except Exception:
            hata_sayisi += 1
            aralik = min(YAVAS_SN, 30 * hata_sayisi)
        if tamamlanan:
            time.sleep(2)  # komut sonucu hemen bildirilsin
        elif aralik >= YAVAS_SN and hata_sayisi == 0:
            son_sinyal, _ = yavas_bekle(ayar, aralik, son_sinyal)
        else:
            time.sleep(aralik)


if __name__ == "__main__":
    main()
