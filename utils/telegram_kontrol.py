"""
Telegram'dan bot kontrolü.

Ayarlar telegram_ayar.json dosyasında durur ({"token": "...", "chat_id": "..."}).
Bu dosya .gitignore'da: token bir şifredir, GitHub'a gitmemeli.

Sadece chat_id'si ayarlı sohbetten gelen komutlara cevap verilir. Başka biri yazarsa
"yetkisiz" cevabı alır ve kendi sohbet ID'si söylenir (ilk kurulumda ID'yi öğrenmek için).

Ek kütüphane gerekmez: Telegram Bot API'ye Python'un kendi urllib modülüyle bağlanılır.
"""
import os
import re
import json
import time
import uuid
import threading
import subprocess
import urllib.request
import urllib.parse
import urllib.error

import cv2

from utils.logger import log_yaz

AYAR_DOSYASI = "telegram_ayar.json"
API = "https://api.telegram.org/bot{token}/{metod}"

KOMUTLAR = [
    ("yardim", "Komut listesi"),
    ("durum", "Hesapların durumu ve dışarıdaki kıta sayısı"),
    ("ekran", "Şu anki ekranın görüntüsü — /ekran 2 (hesap no)"),
    ("harita", "Haritaya geçip görüntü al (bot dururken)"),
    ("sehir", "Şehre dönüp görüntü al (bot dururken)"),
    ("kaynak", "Kaynakları ekrandan okur"),
    ("baslat", "Botu başlat — /baslat 2"),
    ("durdur", "Botu durdur — /durdur 2"),
    ("geri_cagir", "Toplayan kıtaları geri çağır (bot dururken)"),
    ("pc_kapat", "Botları durdurup bilgisayarı kapatır (onay ister)"),
    ("kapatma_iptal", "Bilgisayar kapatmayı iptal eder"),
]

PC_KAPATMA_ONAY_SN = 60     # /pc_kapat'tan sonra "evet" için süre
PC_KAPATMA_GECIKME_SN = 60  # Onaydan sonra bilgisayarın kapanmasına kalan süre (bu arada /kapatma_iptal)

# Üst bardaki kaynak bölgeleri (1920x1080, test_ocr/bolgeler.json ile aynı)
KAYNAK_BOLGELERI = [
    ("🌽 Gıda", (1040, 14, 1135, 56)),
    ("🪵 Odun", (1225, 14, 1320, 56)),
    ("🪨 Taş", (1410, 14, 1505, 56)),
    ("🪙 Altın", (1595, 14, 1690, 56)),
    ("💎 Elmas", (1772, 14, 1870, 58)),
]


def ayar_oku():
    if not os.path.exists(AYAR_DOSYASI):
        return {}
    try:
        with open(AYAR_DOSYASI, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def ayar_kaydet(token, chat_id):
    with open(AYAR_DOSYASI, "w", encoding="utf-8") as f:
        json.dump({"token": token.strip(), "chat_id": str(chat_id).strip()}, f, indent=2)


class TelegramKontrol:
    """GUI'nin (BotApp) yanında çalışan Telegram dinleyicisi.

    Komutlar ayrı bir thread'de dinlenir. Arayüzü değiştiren işler (başlat/durdur/geri çağır)
    Tkinter thread-güvenli olmadığı için app.after ile ana thread'e verilir.
    """

    def __init__(self, app, token, chat_id):
        self.app = app
        self.token = token.strip()
        self.chat_id = str(chat_id).strip()
        self.dur = threading.Event()
        self.thread = None
        self.offset = None
        self.mesgul = set()  # Telegram'dan tıklama yapan iş süren hesaplar
        self.kapatma_onay_zamani = None  # /pc_kapat yazıldığı an; "evet" bu süre içinde gelirse kapatılır

    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket="Telegram")

    # ------------------------------------------------------------ Bot API

    def _istek(self, metod, alanlar=None, foto=None, timeout=40):
        """Bot API çağrısı. foto=(dosya_adi, bayt) verilirse multipart gönderir. Hata mesajında token yazılmaz."""
        url = API.format(token=self.token, metod=metod)
        alanlar = {k: str(v) for k, v in (alanlar or {}).items()}
        if foto:
            sinir = uuid.uuid4().hex
            govde = b""
            for k, v in alanlar.items():
                govde += (f"--{sinir}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode("utf-8")
            govde += (f"--{sinir}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{foto[0]}\"\r\n"
                      f"Content-Type: image/jpeg\r\n\r\n").encode("utf-8") + foto[1] + f"\r\n--{sinir}--\r\n".encode("utf-8")
            istek = urllib.request.Request(url, data=govde, headers={"Content-Type": f"multipart/form-data; boundary={sinir}"})
        else:
            istek = urllib.request.Request(url, data=urllib.parse.urlencode(alanlar).encode("utf-8"))
        try:
            with urllib.request.urlopen(istek, timeout=timeout) as yanit:
                return json.loads(yanit.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                aciklama = json.loads(e.read().decode("utf-8")).get("description", "")
            except Exception:
                aciklama = ""
            return {"ok": False, "error_code": e.code, "description": aciklama}
        except Exception as e:
            # URLError'un sebebi (örn. sertifika hatası); URL'yi (token'ı) içermez
            return {"ok": False, "description": f"{type(e).__name__}: {getattr(e, 'reason', '') or e}"[:200]}

    def mesaj(self, metin, chat_id=None):
        return self._istek("sendMessage", {"chat_id": chat_id or self.chat_id, "text": metin})

    def foto(self, ekran, aciklama="", chat_id=None):
        tamam, jpg = cv2.imencode(".jpg", ekran, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not tamam:
            return self.mesaj("Görüntü kodlanamadı.", chat_id)
        return self._istek("sendPhoto", {"chat_id": chat_id or self.chat_id, "caption": aciklama},
                           foto=("ekran.jpg", jpg.tobytes()), timeout=60)

    # ------------------------------------------------------------ Dinleme

    def _windows_sertifika_indir(self):
        """Windows eksik kök sertifikaları ilk kullanımda indirir; Python indirmez ve "CERTIFICATE_VERIFY_FAILED"
        verir. Windows'un kendi curl'ü ile Telegram'a bir kez gidince sertifika Windows deposuna eklenir."""
        try:
            subprocess.run(["curl.exe", "-s", "-o", "NUL", "--max-time", "15", "https://api.telegram.org/"],
                           timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            pass

    def baslat(self):
        kontrol = self._istek("getMe", timeout=15)
        if not kontrol.get("ok") and "CERTIFICATE_VERIFY_FAILED" in kontrol.get("description", ""):
            self.log("Telegram sertifikası doğrulanamadı, Windows sertifika deposu güncelleniyor...", "UYARI")
            self._windows_sertifika_indir()
            kontrol = self._istek("getMe", timeout=15)
        if not kontrol.get("ok"):
            if kontrol.get("error_code") == 401:
                self.log("Telegram'a bağlanılamadı: token hatalı (BotFather'dan aldığın token'ı tam kopyaladığından emin ol).", "HATA")
            else:
                self.log(f"Telegram'a bağlanılamadı: {kontrol.get('description') or 'bilinmeyen hata'}", "HATA")
            return False
        ad = kontrol["result"].get("username", "")
        self._istek("setMyCommands", {"commands": json.dumps([{"command": k, "description": a} for k, a in KOMUTLAR], ensure_ascii=False)})
        # Uygulama kapalıyken gelen eski komutları çalıştırma (örn. saatler önce yazılmış /baslat)
        eski = self._istek("getUpdates", {"offset": -1, "timeout": 0}, timeout=15)
        if eski.get("ok") and eski["result"]:
            self.offset = eski["result"][-1]["update_id"] + 1
        self.thread = threading.Thread(target=self._dongu, daemon=True)
        self.thread.start()
        self.log(f"Telegram bağlandı (@{ad}).", "BAŞARILI")
        if self.chat_id:
            self.mesaj("✅ ROK Bot bağlandı. Komutlar için /yardim")
        else:
            self.log("Sohbet ID girilmemiş: Telegram'da bota bir mesaj yazın, ID'niz loga düşecek.", "UYARI")
        return True

    def durdur(self):
        self.dur.set()

    def _dongu(self):
        while not self.dur.is_set():
            alanlar = {"timeout": 25, "allowed_updates": json.dumps(["message"])}
            if self.offset is not None:
                alanlar["offset"] = self.offset
            yanit = self._istek("getUpdates", alanlar, timeout=35)
            if not yanit.get("ok"):
                if yanit.get("error_code") == 401:
                    self.log("Telegram token geçersiz, dinleme durdu.", "HATA")
                    return
                self.dur.wait(5)
                continue
            for guncelleme in yanit["result"]:
                self.offset = guncelleme["update_id"] + 1
                mesaj = guncelleme.get("message") or {}
                metin = (mesaj.get("text") or "").strip()
                gelen_id = str(mesaj.get("chat", {}).get("id", ""))
                if not metin or not gelen_id:
                    continue
                if gelen_id != self.chat_id:
                    self.log(f"Yetkisiz Telegram mesajı. Gönderen sohbet ID: {gelen_id}", "UYARI")
                    self.mesaj(f"⛔ Yetkisiz. Sohbet ID'n: {gelen_id}\nBu ID'yi bot arayüzündeki Telegram alanına girersen komut verebilirsin.", gelen_id)
                    continue
                try:
                    self._komut_isle(metin)
                except Exception as e:
                    self.log(f"Telegram komut hatası: {e}", "HATA")
                    self.mesaj(f"❌ Hata: {e}")

    # ------------------------------------------------------------ Komutlar

    def _hesap_no(self, parcalar):
        if len(parcalar) > 1 and parcalar[1].isdigit() and 1 <= int(parcalar[1]) <= 4:
            return int(parcalar[1])
        return 1

    def _bot_calisiyor_mu(self, idx):
        t = self.app.bot_threads.get(idx)
        return bool(t and t["thread"].is_alive())

    def _port(self, idx):
        return self.app.hesap_tablari[idx]["port"].get().strip()

    def _ekran_al(self, idx):
        from vision.screen_reader import EkranOkuyucu
        port = self._port(idx)
        if not port:
            return None, None
        goz = EkranOkuyucu(port=port)  # Ayrı okuyucu: çalışan botun önbelleğine dokunmaz, tıklama yapmaz
        return goz, goz.ekran_goruntusu_al(force=True)

    def _komut_isle(self, metin):
        parcalar = metin.split()
        komut = parcalar[0].lstrip("/").split("@")[0].lower()
        idx = self._hesap_no(parcalar)

        if komut in ("yardim", "start", "help"):
            satirlar = ["📖 Komutlar (hesap no verilmezse 1):"] + [f"/{k} — {a}" for k, a in KOMUTLAR]
            self.mesaj("\n".join(satirlar))

        elif komut == "durum":
            satirlar = []
            for i in range(1, 5):
                port = self._port(i)
                if not port:
                    continue
                durum = "🟢 çalışıyor" if self._bot_calisiyor_mu(i) else "⚪ durdu"
                if i in self.mesgul:
                    durum += " (Telegram işi sürüyor)"
                goz, ekran = self._ekran_al(i)
                if ekran is None:
                    kita = "ekran alınamadı"
                else:
                    sayi = goz.kita_sayisi_oku()
                    kita = f"kıta {sayi[0]}/{sayi[1]}" if sayi else "dışarıda kıta yok (ya da panel kapalı)"
                satirlar.append(f"Hesap {i} ({port}): {durum}, {kita}")
            self.mesaj("\n".join(satirlar) or "Portu girilmiş hesap yok.")

        elif komut == "ekran":
            goz, ekran = self._ekran_al(idx)
            if ekran is None:
                self.mesaj(f"Hesap {idx}: ekran alınamadı (port girili mi, emülatör açık mı?).")
            else:
                self.foto(ekran, f"Hesap {idx} — {time.strftime('%H:%M:%S')}")

        elif komut == "kaynak":
            goz, ekran = self._ekran_al(idx)
            if ekran is None:
                self.mesaj(f"Hesap {idx}: ekran alınamadı.")
                return
            goz.ekran_goruntusu_al = lambda force=False: ekran
            # Değerin sonuna gelen çöp işaretleri (|, ) vb.) temizle
            satirlar = [f"{ad}: {re.sub(r'[^0-9A-Za-z]+$', '', goz.bolgesel_yazi_oku(*kutu, lang='eng').strip()) or '?'}"
                        for ad, kutu in KAYNAK_BOLGELERI]
            self.mesaj(f"Hesap {idx} kaynaklar:\n" + "\n".join(satirlar))

        elif komut in ("harita", "sehir"):
            self._tiklamali_is(idx, komut)

        elif komut == "geri_cagir":
            if self._bot_calisiyor_mu(idx):
                self.mesaj(f"Hesap {idx}: bot çalışırken kıtalar geri çağrılamaz, önce /durdur {idx}")
                return
            self.app.after(0, lambda: self.app.kitalari_geri_cagir(idx))
            self.mesaj(f"↩️ Hesap {idx}: kıtalar geri çağrılıyor, hepsi dönene kadar beklenecek. Bitince /durum ile bakabilirsin.")

        elif komut == "baslat":
            if self._bot_calisiyor_mu(idx):
                self.mesaj(f"Hesap {idx} zaten çalışıyor.")
            elif idx in self.mesgul or idx in self.app.geri_cagir_suruyor:
                self.mesaj(f"Hesap {idx}: süren iş (geri çağırma / harita) bitmeden başlatılamaz.")
            elif not self._port(idx):
                self.mesaj(f"Hesap {idx}: port girilmemiş.")
            else:
                self.app.after(0, lambda: self.app.botu_baslat(idx))
                self.mesaj(f"▶️ Hesap {idx} başlatılıyor.")

        elif komut == "durdur":
            if not self._bot_calisiyor_mu(idx):
                self.mesaj(f"Hesap {idx} zaten durmuş.")
            else:
                self.app.after(0, lambda: self.app.botu_durdur(idx))
                self.mesaj(f"⏹ Hesap {idx} durduruluyor (elindeki işi bitirince durur).")

        elif komut == "pc_kapat":
            self.kapatma_onay_zamani = time.time()
            self.mesaj(f"⚠️ Botlar durdurulup bilgisayar kapatılacak. Onaylamak için {PC_KAPATMA_ONAY_SN} sn içinde evet yaz.")

        elif komut == "evet":
            if self.kapatma_onay_zamani is None or time.time() - self.kapatma_onay_zamani > PC_KAPATMA_ONAY_SN:
                self.kapatma_onay_zamani = None
                self.mesaj("Onay bekleyen bir işlem yok. Bilgisayarı kapatmak için önce /pc_kapat")
                return
            self.kapatma_onay_zamani = None
            self._bilgisayari_kapat()

        elif komut == "kapatma_iptal":
            self.kapatma_onay_zamani = None
            sonuc = subprocess.run(["shutdown", "/a"], capture_output=True, text=True,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if sonuc.returncode == 0:
                self.log("Bilgisayar kapatma Telegram'dan iptal edildi.", "BİLGİ")
                self.mesaj("✅ Bilgisayar kapatma iptal edildi. Botlar durmuş durumda, istersen /baslat ile başlat.")
            else:
                self.mesaj("İptal edilecek bir kapatma yok.")

        else:
            self.mesaj("Bilinmeyen komut. /yardim")

    def _bilgisayari_kapat(self):
        """Çalışan botları durdurur, bilgisayarı PC_KAPATMA_GECIKME_SN sonra kapatır (bu sürede /kapatma_iptal)."""
        for i in range(1, 5):
            if self._bot_calisiyor_mu(i):
                self.app.after(0, lambda i=i: self.app.botu_durdur(i))
        sonuc = subprocess.run(["shutdown", "/s", "/t", str(PC_KAPATMA_GECIKME_SN), "/c", "ROK Bot: Telegram'dan kapatildi"],
                               capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if sonuc.returncode == 0:
            self.log(f"Bilgisayar Telegram komutuyla {PC_KAPATMA_GECIKME_SN} sn sonra kapanacak.", "UYARI")
            self.mesaj(f"🔌 Botlar durduruluyor, bilgisayar {PC_KAPATMA_GECIKME_SN} sn sonra kapanacak. Vazgeçersen /kapatma_iptal")
        else:
            self.mesaj(f"❌ Kapatma komutu çalışmadı: {(sonuc.stderr or sonuc.stdout).strip()[:200]}")

    def _tiklamali_is(self, idx, komut):
        """Haritaya/şehre geçip görüntü yollar. Bot çalışırken tıklama yapılmaz (bot ile çakışır)."""
        if self._bot_calisiyor_mu(idx):
            self.mesaj(f"Hesap {idx}: bot çalışırken ekrana tıklayamam (botla çakışır). /ekran ile görüntü alabilirsin ya da önce /durdur {idx}")
            return
        if idx in self.mesgul:
            self.mesaj(f"Hesap {idx}: önceki Telegram işi sürüyor.")
            return
        port = self._port(idx)
        if not port:
            self.mesaj(f"Hesap {idx}: port girilmemiş.")
            return
        self.mesgul.add(idx)
        try:
            from core.bot_engine import BotMotoru
            from utils.navigation import sehre_don_garanti
            motor = BotMotoru(self.app._ayarlari_topla(idx))
            if komut == "harita":
                if motor.goz.sehirde_miyim():
                    motor.eller.insansi_tikla(merkez_x=80, merkez_y=980, genislik=50, yukseklik=50)
                    time.sleep(3.5)
            else:
                if not motor.goz.sehirde_miyim():
                    sehre_don_garanti(motor.eller, motor.goz, self.log)
                    time.sleep(2.0)
            ekran = motor.goz.ekran_goruntusu_al(force=True)
            ad = "Harita" if komut == "harita" else "Şehir"
            self.foto(ekran, f"Hesap {idx} — {ad} — {time.strftime('%H:%M:%S')}")
        finally:
            self.mesgul.discard(idx)
