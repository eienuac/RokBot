"""
Bot bekçisi: bot.log'u izler, SADECE sorun görünce tek satır yazıp kapanır.
Claude bunu arka planda çalıştırır; bekçi kapanınca Claude uyanır ve sorunu inceler.
Sorun yokken hiçbir şey yazmaz (token harcatmaz).

Kullanım:  venv\\Scripts\\python.exe gozetim\\bekci.py [--bastan]

Algılanan sorunlar:
- Bot süreci kapandı / çöktü (Traceback)
- Kısa sürede çok HATA
- Aynı uyarının sürekli tekrarı (döngüye girme)
- Kurtarma protokolünün sık çalışması (bir ekranda takılma)
- Beklenenden uzun süre hiç log gelmemesi (donma)
- Ekran kontrolü: bot çalışırken uzun süre şehir/harita butonu görünmemesi (bir pencerede takılma)
Sorun anında son loglar gozetim/sorun.txt'ye yazılır ve kullanıcıya Telegram'dan haber verilir.
"""
import os
import re
import sys
import json
import time
import ctypes
import subprocess
import urllib.request
import urllib.parse
from collections import deque

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOZETIM = os.environ.get("BEKCI_DIZIN") or os.path.join(KOK, "gozetim")
LOG = os.path.join(GOZETIM, "bot.log")
# Arayüz kendi pid dosyasını verir (bot.pid'i uzaktan kontrol arayüzsüz bot sanar)
PID_DOSYASI = os.environ.get("BEKCI_PID_DOSYASI") or os.path.join(GOZETIM, "bot.pid")
SORUN_DOSYASI = os.path.join(GOZETIM, "sorun.txt")
SORUN_EKRAN_YOLU = os.path.join(GOZETIM, "sorun_ekran.png")
UZAKTAN_DURDURULDU = os.path.join(GOZETIM, "UZAKTAN_DURDURULDU")  # panelden durduruldu: alarm yok
# bot_calistir.py'nin başlattığı bekçi: bot bilerek durdurulunca beklemeden kapanır
# (elle başlatılan bekçi ise botun yeniden başlatılmasını bekler)
BOTLA = bool(os.environ.get("BEKCI_BOTLA"))
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

# --- Eşikler ---
HATA_ESIGI, HATA_PENCERE = 4, 10 * 60            # 10 dk içinde 4 HATA
TEKRAR_ESIGI, TEKRAR_PENCERE = 8, 30 * 60        # aynı UYARI/HATA 30 dk içinde 8 kez
KURTARMA_ESIGI, KURTARMA_PENCERE = 4, 20 * 60    # 20 dk içinde 4 kurtarma
SESSIZLIK_SN = 20 * 60                           # normalde 20 dk log gelmezse donmuş say
BEKLEME_PAYI_SN = 15 * 60                        # bilinen uykulara/molalara eklenen pay
EKRAN_ARALIK_SN = 2 * 60                         # bot çalışırken 2 dk'da bir ekrana bak
EKRAN_TAKILMA_SN = 12 * 60                       # 12 dk boyunca şehir/harita butonu yoksa takılı say
EKRAN_ESIK = 0.70                                # botun sehirde_miyim eşiğiyle aynı
PORT = "5555"
SORUN_EKRAN = SORUN_EKRAN_YOLU

# Sık görülen ama sorun olmayan uyarılar (tekrar kuralına girmez)
ZARARSIZ = [
    "atlanıyor", "Mavi buton yok", "Yükseltme oku yok", "Tüm inşaatçılar meşgul",
    "boşta ordu yok", "Kuyruklardaki hiçbir bina",
    "tamamlandı. Sonraki:",  # her görevin bitişinde yazılan normal satır ("Kaynak Toplama tamamlandı. Sonraki: 4 dk sonra.")
]

# Botun kendisinin "takıldım" dediği uyarılar: tekrar beklemeden hemen haber ver
ANINDA = ["turu aştı", "takılmış olabilir"]

# Kurtarmanın "şehirdeyiz" gibi normal sonuçları değil, takılma belirtileri
KURTARMA_SORUNLU = [
    "butonu bulunamadı", "Tıklama işe yaramadı", "3 denemede", "doğrulanamadı",
    "ön planda değil", "yüklenemedi",
]

SATIR = re.compile(r"^\[(\d\d:\d\d:\d\d)\] (?:\[[^\]]*\] )?\[([^\]]+)\] -> (.*)$")


def surec_yasiyor_mu(pid):
    """Windows'ta süreç hâlâ çalışıyor mu (os.kill Windows'ta süreci öldürür, kullanılmaz)."""
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        kod = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(kod))
        k32.CloseHandle(h)
        return kod.value == 259  # STILL_ACTIVE
    except Exception:
        return True


def bot_yasiyor_mu():
    try:
        pid = open(PID_DOSYASI).read().strip()
    except Exception:
        return False
    return bool(pid) and surec_yasiyor_mu(pid)


def telegram_bildir(metin):
    """Kullanıcıya Telegram'dan kısa mesaj (token loglanmaz). Ayar yoksa sessizce geçer."""
    if os.environ.get("BEKCI_TELEGRAM_YOK"):  # testlerde kullanıcıya mesaj gitmesin
        return
    try:
        with open(os.path.join(KOK, "telegram_ayar.json"), encoding="utf-8") as f:
            ayar = json.load(f)
        token, chat = ayar.get("token", "").strip(), str(ayar.get("chat_id", "")).strip()
        if not token or not chat:
            return
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        veri = urllib.parse.urlencode({"chat_id": chat, "text": metin}).encode("utf-8")
        for deneme in range(2):
            try:
                urllib.request.urlopen(urllib.request.Request(url, data=veri), timeout=20).read()
                return
            except Exception as e:
                if deneme == 0 and "CERTIFICATE" in str(e).upper():
                    subprocess.run(["curl.exe", "-s", "-o", "NUL", "--max-time", "15", "https://api.telegram.org/"],
                                   timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                else:
                    return
    except Exception:
        pass


def sorun(tur, ozet, son_satirlar):
    if os.path.exists(UZAKTAN_DURDURULDU):
        return
    with open(SORUN_DOSYASI, "w", encoding="utf-8") as f:
        f.write(f"SORUN: {tur}\n{ozet}\n\n--- Son loglar ---\n")
        f.writelines(son_satirlar)
    telegram_bildir(f"⚠️ Bot sorunu: {tur}\n{ozet[:300]}\nClaude inceliyor.")
    print(f"SORUN: {tur} | {ozet[:200]} | ayrıntı: {SORUN_DOSYASI}")
    sys.exit(1)


class EkranKontrol:
    """Oyun ekranında şehir ya da harita butonu var mı? (yerel, token harcamaz)
    Ekran görüntüsü botla aynı yöntemle (pencereden) alınır, oyuna dokunulmaz."""

    def __init__(self, port):
        self.goz = None
        self.sablonlar = []
        try:
            sys.path.insert(0, KOK)
            import cv2
            from vision.screen_reader import EkranOkuyucu
            self.cv2 = cv2
            self.goz = EkranOkuyucu(port=port)
            for ad in ("map_butonu_new.png", "sehir_butonu_new.png"):
                t = cv2.imread(os.path.join(KOK, "vision", "templates", ad))
                if t is not None:
                    self.sablonlar.append(t)
        except Exception:
            self.goz = None

    def kontrol(self):
        """True: şehir/harita butonu görünüyor, False: görünmüyor, None: ekran alınamadı."""
        if not self.goz or not self.sablonlar:
            return None
        try:
            ekran = self.goz.ekran_goruntusu_al(force=True)
        except Exception:
            return None
        if ekran is None:
            return None
        self.son_ekran = ekran
        for t in self.sablonlar:
            sonuc = self.cv2.matchTemplate(ekran, t, self.cv2.TM_CCOEFF_NORMED)
            if self.cv2.minMaxLoc(sonuc)[1] >= EKRAN_ESIK:
                return True
        return False

    def kaydet(self, yol):
        try:
            self.cv2.imwrite(yol, self.son_ekran)
        except Exception:
            pass


def uyku_mesaji_mi(mesaj):
    return "derin uykuya" in mesaj or bool(re.search(r"[Mm]ola(?:sı)? başlıyor", mesaj))


# Mola/uyku sırasında yazılan ama molayı bitirmeyen satırlar (gece yarısı profil satırı, bekçi nöbetinin kendi satırları)
MOLAYI_BOZMAZ = re.compile(r"Mola zamanı|ara veriliyor|Günün Bot Profili Belirlendi|Bekçi bir sorun bildirdi|Bekçi başlatılamadı")


def beklenen_sessizlik(mesaj):
    """Uyku/mola mesajından o süre boyunca log gelmeyeceğini çıkarır (saniye)."""
    m = re.search(r"\((\d+)dk (\d+)sn\) derin uykuya", mesaj)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2)) + BEKLEME_PAYI_SN
    m = re.search(r"[Mm]ola(?:sı)? başlıyor: (\d+) dk", mesaj)
    if m:
        return int(m.group(1)) * 60 + BEKLEME_PAYI_SN
    return SESSIZLIK_SN


def main():
    yeni_dosya = not os.path.exists(LOG)
    while not os.path.exists(LOG):
        time.sleep(2)
    f = open(LOG, encoding="utf-8", errors="replace")
    # Dosya bekçi açıldıktan sonra oluştuysa içindeki her satır yenidir, baştan oku
    if "--bastan" not in sys.argv and not yeni_dosya:
        f.seek(0, os.SEEK_END)

    son = deque(maxlen=80)
    hatalar, kurtarmalar = deque(), deque()
    tekrarlar = {}
    son_log_zamani = time.time()
    izin_verilen_sessizlik = SESSIZLIK_SN
    pid_bekleme_basi = time.time()
    ekran = EkranKontrol(PORT)
    uykuda = False
    son_ekran_kontrol = 0
    takilma_basi = None

    # Bekçi, bot uyurken/moladayken yeniden başlatılırsa: son anlamlı satırdan uyku durumunu devral
    # (yoksa uzun moladaki sessizliği "donma" sanıp alarm verir)
    if "--bastan" not in sys.argv:
        try:
            with open(LOG, encoding="utf-8", errors="replace") as g:
                g.seek(max(0, os.path.getsize(LOG) - 20000))
                for eski in reversed(g.read().splitlines()):
                    em = SATIR.match(eski)
                    if not em or em.group(2) == "GİZLİ" or MOLAYI_BOZMAZ.search(em.group(3)):
                        continue
                    if uyku_mesaji_mi(em.group(3)):
                        uykuda = True
                        izin_verilen_sessizlik = beklenen_sessizlik(em.group(3))
                        son_log_zamani = os.path.getmtime(LOG)
                    break
        except Exception:
            pass

    while True:
        satir = f.readline()
        if not satir:
            simdi = time.time()
            if os.path.exists(UZAKTAN_DURDURULDU):
                if BOTLA and not bot_yasiyor_mu():
                    print("Bot bilerek durduruldu, bekçi kapanıyor.")
                    sys.exit(0)
                # Bot panelden bilerek durduruldu: yeniden başlatılana kadar bekle, sayaçları taze tut
                son_log_zamani = pid_bekleme_basi = simdi
                takilma_basi = None
                time.sleep(5)
                continue
            # Süreç kontrolü
            if os.path.exists(PID_DOSYASI):
                try:
                    pid = open(PID_DOSYASI).read().strip()
                except Exception:
                    pid = ""
                if pid and not surec_yasiyor_mu(pid):
                    sorun("Bot süreci kapandı", f"pid {pid} artık çalışmıyor.", list(son))
            elif simdi - pid_bekleme_basi > 120:
                sorun("Bot çalışmıyor", "bot.pid yok (bot durdu ya da hiç başlamadı).", list(son))
            # Donma kontrolü
            if simdi - son_log_zamani > izin_verilen_sessizlik:
                dk = int((simdi - son_log_zamani) // 60)
                sorun("Bot dondu", f"{dk} dakikadır hiç log yok.", list(son))
            # Ekran kontrolü (bot uyurken/molada yapılmaz: o sırada açılan pencereyi bot uyanınca kendisi kapatır)
            if uykuda:
                takilma_basi = None
            elif simdi - son_ekran_kontrol >= EKRAN_ARALIK_SN:
                son_ekran_kontrol = simdi
                durum = ekran.kontrol()
                if durum is False:
                    takilma_basi = takilma_basi or simdi
                    if simdi - takilma_basi >= EKRAN_TAKILMA_SN:
                        ekran.kaydet(SORUN_EKRAN)
                        sorun("Bir ekranda takılı",
                              f"{int((simdi - takilma_basi) // 60)} dakikadır şehir/harita butonu görünmüyor. "
                              f"Ekran: {SORUN_EKRAN}", list(son))
                elif durum is True:
                    takilma_basi = None
            time.sleep(5)
            continue

        son.append(satir)
        simdi = time.time()
        son_log_zamani = simdi
        if os.path.exists(PID_DOSYASI):
            pid_bekleme_basi = simdi
        metin = satir.rstrip("\n")

        if metin.startswith("Traceback") or "Bot beklenmeyen bir hatayla çöktü" in metin:
            # Traceback'in tamamı gelsin diye kısa bekle
            time.sleep(2)
            son.extend(f.readlines())
            sorun("Bot çöktü (Python hatası)", metin, list(son))
        if "BOT_BITTI" in metin:
            if BOTLA and (os.path.exists(UZAKTAN_DURDURULDU) or "bilerek" in metin):
                print("Bot bilerek durduruldu, bekçi kapanıyor.")
                sys.exit(0)
            sorun("Bot durdu", "Bot döngüsü sona erdi (DUR dosyası ya da durdurma).", list(son))

        m = SATIR.match(metin)
        if not m:
            continue
        tur, mesaj = m.group(2), m.group(3)
        if "SİSTEM UYARISI" in mesaj:
            sorun("Oyundan sistem uyarısı (posta)", mesaj, list(son))
        # GİZLİ satırlar (örn. uykuya geçerken "Persistent Shell kapatıldı") uyku bilgisini bozmasın
        # Mola mesajının hemen ardından gelen "💤 Mola zamanı, ... ara veriliyor" ya da gece yarısı profil satırı da mola süresini sıfırlamasın
        if tur != "GİZLİ" and not (uykuda and MOLAYI_BOZMAZ.search(mesaj)):
            izin_verilen_sessizlik = beklenen_sessizlik(mesaj)
            uykuda = uyku_mesaji_mi(mesaj)

        if tur == "HATA":
            hatalar.append(simdi)
            while hatalar and simdi - hatalar[0] > HATA_PENCERE:
                hatalar.popleft()
            if len(hatalar) >= HATA_ESIGI:
                sorun("Çok sayıda HATA", f"{HATA_PENCERE // 60} dk içinde {len(hatalar)} hata. Son: {mesaj}", list(son))

        if "Kurtarma Protokolü" in mesaj and any(k in mesaj for k in KURTARMA_SORUNLU):
            kurtarmalar.append(simdi)
            while kurtarmalar and simdi - kurtarmalar[0] > KURTARMA_PENCERE:
                kurtarmalar.popleft()
            if len(kurtarmalar) >= KURTARMA_ESIGI:
                sorun("Sürekli kurtarma", f"{KURTARMA_PENCERE // 60} dk içinde {len(kurtarmalar)} kurtarma — bir ekranda takılı olabilir.", list(son))

        if tur in ("UYARI", "HATA") and any(k in mesaj for k in ANINDA):
            sorun("Bot takıldı", mesaj, list(son))

        if tur in ("UYARI", "HATA") and not any(z in mesaj for z in ZARARSIZ):
            anahtar = re.sub(r"\d+", "#", mesaj)[:120]
            q = tekrarlar.setdefault(anahtar, deque())
            q.append(simdi)
            while q and simdi - q[0] > TEKRAR_PENCERE:
                q.popleft()
            if len(q) >= TEKRAR_ESIGI:
                sorun("Aynı uyarı tekrar ediyor", f"{len(q)} kez / {TEKRAR_PENCERE // 60} dk: {mesaj}", list(son))


if __name__ == "__main__":
    main()
