"""
Akademi: toplamayı hızlandıran ekonomi araştırmalarını Tekerlek'e kadar sırayla yapar.

Akış (oyunda doğrulandı, docs/akademi_toplama_arastirmalari.md):
  Q menüsü -> "Teknoloji Araştırması" satırı. Akademi boşsa oyun önerdiği bir araştırmanın ayrıntısını açar.
  Bu ayrıntı kapatılınca arkada Ekonomik Teknoloji ağacı kalır. Ağaçta ONCELIK sırasıyla araştırmalar denenir:
  kilitli simgeler (gri) atlanır, açık olanın ayrıntısında başlık okunup doğrulanır, ARAŞTIR varsa basılır.
  Akademi meşgulse Q satırındaki kalan süre okunur.

Araştırma başlayınca (ya da sürerken bakıldığında):
  - Akademinin üstünde yeni çıkan ittifak yardım eli basılır.
  - Q satırına dokunulur: kamera akademiye gider, bina menüsünden HIZLANDIR penceresi açılır. Orada yalnızca
    başlığında "Araştırma" yazan hızlandırıcıların mavi KULLAN düğmesine, süreyi aşmayacak kadar basılır.
    Listenin altındaki sarı SATIN AL (elmas) satırlarına ve genel hızlandırıcılara dokunulmaz, liste kaydırılmaz.

Güvenlik: Yalnızca ARAŞTIR şablonuna basılır. Yanındaki ANINDA düğmesi elmas harcar, ona asla basılmaz
(ARAŞTIR'ın ekranın sağ yarısında bulunması da ayrıca kontrol edilir).
"""
import os
import re
import time
import random
import difflib

import cv2
import numpy as np
import pytesseract

from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from utils.navigation import kapatma_butonu_bul
from utils import dokunma
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi

SABLON = "akademi"   # vision/templates/akademi/

# Oyundaki adlar (pencere başlığı bunlarla karşılaştırılır)
ADLAR = {
    "tas_ocagi": "Taş Ocağı", "sulama": "Sulama", "testere": "Testere", "tas_isciligi": "Taş İşçiliği",
    "metalurji": "Metalürji", "yazi": "Yazı", "cok_katmanli_yapi": "Çok Katmanlı Yapı", "tekerlek": "Tekerlek",
    "orak": "Orak", "el_baltasi": "El Baltası", "yontma": "Yontma", "el_arabasi": "El Arabası",
    "metal_isciligi": "Metal İşçiliği", "agir_tortu": "Ağır Tortu Madenciliği",
}

# Kullanıcı kararı: önce kıta yükü (Tekerlek), sonra toplama hızları. Tekerlek'in ön koşulları ondan sonra
# sıralı: Tekerlek'in sıradaki seviyesi açılamıyorsa bir önceki teknoloji denenir (açgözlü, geriye doğru).
ONCELIK = [
    "tekerlek", "cok_katmanli_yapi", "yazi", "metalurji", "tas_isciligi", "sulama", "testere", "tas_ocagi",
    "orak", "el_baltasi", "el_arabasi", "yontma", "agir_tortu", "metal_isciligi",
]

AGAC = (205, 150, 1710, 1030)       # Ekonomik Teknoloji penceresinin içi (x1, y1, x2, y2)
SIMGE_ESIGI = 0.85                   # doğru simgeler 0.94-1.00, yanlışlar <= 0.68
KILITLI_DOYGUNLUK = 15               # kilitli (gri) simgelerde doygunluk ~0, açık olanlarda 49+
Q_MENU_GENISLIK = 460
HIZLANDIRICI_UST_SINIR = 60          # tek ziyarette en fazla bu kadar hızlandırıcı kullanılır
BOS_BEKLEME_SN = 6 * 3600            # yapılacak araştırma yoksa (akademi seviyesi yetmiyor vb.) bu kadar sonra bak


def _katla(metin):
    """Türkçe harfleri sadeleştirip küçük harfe çevirir (OCR karşılaştırması için)."""
    tablo = str.maketrans("çğıİöşüÇĞÖŞÜâ", "cgiiosucgosua")
    return re.sub(r"[^a-z]", "", (metin or "").translate(tablo).lower())


class AkademiGorevi:
    def __init__(self, port, stop_event=None, goz=None, eller=None, durum=None, kuru=False):
        """durum: karakterin kayıtlı akademi bilgisi ({"bitenler": [...]}); görev bunu günceller.
        kuru: True ise ARAŞTIR'a basılmaz (deneme: hangi araştırmanın başlatılacağı yalnızca loglanır)."""
        self.kuru = kuru
        self.port = str(port)
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)
        self.durum = dict(durum or {})
        self.durum.setdefault("bitenler", [])
        self.sonraki_kontrol = None     # bir sonraki bakış zamanı (time.time())
        self.tamam = False              # kapsamdaki her şey en yüksek seviyede
        self.baslatilan = None          # bu turda başlatılan araştırma adı
        self._sablonlar = {}

    # ------------------------------------------------------------ yardımcılar
    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket=f"Akademi-{self.port}")

    def dur(self):
        return bool(self.stop_event and self.stop_event.is_set())

    def _ekran(self):
        return self.goz.ekran_goruntusu_al(force=True)

    def _bul(self, ad, esik=0.85):
        if hasattr(self.goz, "bulunamayan_resimler"):
            self.goz.bulunamayan_resimler.pop(ad, None)
        self.goz.ekran_goruntusu_al(force=True)
        return self.goz.ekranda_resim_bul(ad, threshold=esik)

    def _tikla(self, k, gen=0, yuk=0):
        self.eller.insansi_tikla(merkez_x=k["x"], merkez_y=k["y"], genislik=k.get("w", gen), yukseklik=k.get("h", yuk))

    def _sablon(self, anahtar):
        if anahtar not in self._sablonlar:
            yol = os.path.join(self.goz.template_klasoru, SABLON, f"{anahtar}.png")
            t = cv2.imread(yol)
            self._sablonlar[anahtar] = cv2.cvtColor(t, cv2.COLOR_BGR2GRAY) if t is not None else None
        return self._sablonlar[anahtar]

    def _kapat(self):
        carpi = kapatma_butonu_bul(self.goz, threshold=0.7)
        if carpi:
            self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
            rastgele_bekle(1.0, 1.5)
            return True
        return False

    def _sonrakini_ayarla(self, sure_sn, neden):
        pay = random.randint(40, 120)
        self.sonraki_kontrol = time.time() + sure_sn + pay
        self.log(f"🕒 {neden}: ~{sure_sn // 60} dk sonra akademiye tekrar bakılacak "
                 f"({time.strftime('%H:%M', time.localtime(self.sonraki_kontrol))}).", "BİLGİ")

    def _beyaz_sure_oku(self, x1, y1, x2, y2, img=None):
        """Mavi/koyu çubuk üstündeki beyaz 'SS:DD:ss' yazısını saniyeye çevirir (okunamazsa None)."""
        img = self._ekran() if img is None else img
        if img is None:
            return None
        try:
            hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
            m = cv2.inRange(hsv, (0, 0, 200), (180, 70, 255))
            m = cv2.resize(m, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
            m = cv2.copyMakeBorder(cv2.bitwise_not(m), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
            metin = pytesseract.image_to_string(m, config="--psm 7 -c tessedit_char_whitelist=0123456789:")
        except Exception:
            return None
        e = re.search(r"(\d{1,2}):(\d{2}):(\d{2})", metin or "")
        if not e:
            return None
        sa, dk, sn = map(int, e.groups())
        return sa * 3600 + dk * 60 + sn if dk < 60 and sn < 60 else None

    @staticmethod
    def _sure(metin):
        from tasks.build import BinaGorevi
        return BinaGorevi.sure_metnini_coz(metin or "") if re.search(r"\d", metin or "") else None

    # ------------------------------------------------------------ Q menüsü
    def _q_ac(self):
        q = self._bul("q_butonu.png", 0.75)
        if not q:
            return False
        self._tikla(q)
        rastgele_bekle(1.5, 2.0)
        return True

    def _baslik_bul(self):
        """Q menüsünde 'Teknoloji Araştırması' başlığını bulur; görünmüyorsa menüyü aşağı/yukarı kaydırır."""
        for yon, adim in (("asagi", 6), ("yukari", 8)):
            for _ in range(adim):
                if self.dur():
                    return None
                b = self._bul(f"{SABLON}/teknoloji_arastirmasi_baslik.png", 0.85)
                if b and b["x"] < Q_MENU_GENISLIK:
                    return b
                if yon == "asagi":
                    self.eller.insansi_kaydir(240, random.randint(820, 900), 240, random.randint(330, 400))
                else:
                    self.eller.insansi_kaydir(240, random.randint(330, 400), 240, random.randint(820, 900))
                rastgele_bekle(1.0, 1.4)
        return None

    def _satir_durumu(self, baslik):
        """('bosta', None) | ('tamamlandi', 0) | ('mesgul', kalan_sn ya da None) | (None, None): satır görünmüyor."""
        img = self._ekran()
        if img is not None:
            cubuk = cv2.cvtColor(img[baslik["y"] + 84:baslik["y"] + 114, 150:440], cv2.COLOR_BGR2HSV)
            yesil = ((cubuk[..., 0] > 40) & (cubuk[..., 0] < 80) & (cubuk[..., 1] > 150) & (cubuk[..., 2] > 120)).mean()
            if yesil > 0.3:   # yeşil "Tamamlandı" çubuğu: sonuç akademiden toplanmayı bekliyor
                return "tamamlandi", 0
        for b in self.goz.ekranda_coklu_bul("egitim_bosta.png", threshold=0.85):
            if abs(b["y"] - (baslik["y"] + 100)) < 30 and b["x"] < Q_MENU_GENISLIK:
                return "bosta", None
        metin = self.goz.bolgesel_yazi_oku(110, baslik["y"] + 40, 450, baslik["y"] + 135, lang="tur", img=img) or ""
        if not metin.strip():
            return None, None
        # "1. Sv. Yazı / Kalan Süre: 01:53:59": süre, satırın altındaki çubukta beyaz yazıyla
        kalan = self._beyaz_sure_oku(150, baslik["y"] + 82, 445, baslik["y"] + 118, img=img)
        if kalan is None:
            kalan = self._sure(metin.split(":", 1)[-1]) if "Kalan" in metin else None
        return "mesgul", kalan

    # ------------------------------------------------------------ ağaç
    @staticmethod
    def _cubuk_dolu(img, cx, cy):
        """Döşemedeki ilerleme çubuğu baştan sona dolu mu (en yüksek seviye). True / False / None (çubuk görünmüyor).
        Dolu kısım açık mavi (parlaklık ~145-155), boş kısım koyu (~128-132). Ortadaki "x/5" yazısı ölçülmez;
        yazıyı OCR ile okumak güvenilir değil ("5/5" bazen "3/5" okunuyor)."""
        x1, x2 = cx + 82, cx + 255
        if x2 > AGAC[2] - 5:
            return None
        cubuk = img[cy + 40:cy + 52, x1:x2]
        if cubuk.size == 0:
            return None
        v = cv2.cvtColor(cubuk, cv2.COLOR_BGR2HSV)[..., 2].mean(axis=0)
        sol, sag = v[5:65], v[118:168]
        return bool(sol.min() >= 140 and sag.min() >= 140)

    def _agacta_simgeler(self, img=None):
        """Görünen ağaçtaki simgeler: {anahtar: (x, y, kilitli, dolu)}."""
        img = self._ekran() if img is None else img
        if img is None:
            return {}
        x1, y1, x2, y2 = AGAC
        gri = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        bulunan = {}
        for anahtar in ADLAR:
            t = self._sablon(anahtar)
            if t is None:
                continue
            r = cv2.matchTemplate(gri, t, cv2.TM_CCOEFF_NORMED)
            _, v, _, (lx, ly) = cv2.minMaxLoc(r)
            if v < SIMGE_ESIGI:
                continue
            cx, cy = x1 + lx + t.shape[1] // 2, y1 + ly + t.shape[0] // 2
            if not (x1 + 45 <= cx <= x2 - 45):   # kenarda yarım görünen simgeye dokunulmaz
                continue
            doygunluk = hsv[cy - 35:cy + 35, cx - 35:cx + 35, 1].mean()
            bulunan[anahtar] = (cx, cy, doygunluk < KILITLI_DOYGUNLUK, self._cubuk_dolu(img, cx, cy))
        return bulunan

    def _kaydir(self, sola_git):
        """sola_git=True: ağacın başına doğru (parmak sağa sürüklenir)."""
        y = random.randint(560, 760)
        if sola_git:
            self.eller.insansi_kaydir(random.randint(450, 550), y, random.randint(1350, 1450), y + random.randint(-20, 20))
        else:
            self.eller.insansi_kaydir(random.randint(1350, 1450), y, random.randint(600, 700), y + random.randint(-20, 20))
        rastgele_bekle(1.0, 1.5)

    def _simgeyi_bul(self, anahtar):
        """Simgeyi önce mevcut görünümde, yoksa ağacın başından sona tarayarak bulur."""
        s = self._agacta_simgeler()
        if anahtar in s:
            return s[anahtar]
        for _ in range(3):
            self._kaydir(sola_git=True)
        for _ in range(6):
            if self.dur():
                return None
            s = self._agacta_simgeler()
            if anahtar in s:
                return s[anahtar]
            self._kaydir(sola_git=False)
        return None

    # ------------------------------------------------------------ ayrıntı penceresi
    def _arastir_butonu(self):
        k = self._bul(f"{SABLON}/arastir_buton.png", 0.85)
        # ANINDA (elmas) solda, ARAŞTIR sağda: sağ yarıda değilse basılmaz
        return k if k and k["x"] > 1250 else None

    def _dene(self, anahtar):
        """Araştırmanın ayrıntısını açar. Dönüş: 'basladi' | 'en_yuksek' | 'acilamaz' | 'bulunamadi'."""
        yer = self._simgeyi_bul(anahtar)
        if not yer:
            return "bulunamadi"
        x, y, kilitli, dolu = yer
        if kilitli:
            return "acilamaz"
        if dolu:
            return "en_yuksek"   # çubuk baştan sona dolu: pencereyi açmaya gerek yok
        self.eller.insansi_tikla(merkez_x=x, merkez_y=y, genislik=70, yukseklik=70)
        rastgele_bekle(1.6, 2.2)
        img = self._ekran()
        baslik = self.goz.bolgesel_yazi_oku(640, 100, 1280, 155, lang="tur", img=img) or ""
        if difflib.SequenceMatcher(None, _katla(baslik), _katla(ADLAR[anahtar])).ratio() < 0.7:
            self.log(f"Açılan pencere beklenen araştırma değil ('{baslik.strip()}' ≠ {ADLAR[anahtar]}), atlanıyor.", "UYARI")
            self._kapat()
            return "acilamaz"

        buton = self._arastir_butonu()
        if not buton:
            mesaj = _katla(self.goz.bolgesel_yazi_oku(965, 670, 1600, 740, lang="tur", img=img))
            self._kapat()
            if "yuksek" in mesaj or "seviyede" in mesaj:
                return "en_yuksek"
            # Gereksinim olarak bina seviyesi isteniyorsa (örn. "Akademi 11. Sv.") GİT düğmesinin altında yazar
            bina = " ".join((self.goz.bolgesel_yazi_oku(960, 872, 1170, 962, lang="tur", img=img) or "").split())
            if "sv" in _katla(bina):
                self.log(f"{ADLAR[anahtar]} için {bina} gerekiyor, atlanıyor.", "BİLGİ")
            return "acilamaz"

        sure = self._sure(self.goz.bolgesel_yazi_oku(1430, 802, 1595, 840, lang="tur", img=img))
        seviye = (self.goz.bolgesel_yazi_oku(970, 270, 1300, 318, lang="tur", img=img) or "").strip()
        if self.kuru:
            self.log(f"(Deneme) {ADLAR[anahtar]} başlatılabilir ({seviye}, süre ~{(sure or 0) // 60} dk); ARAŞTIR'a basılmadı.", "BİLGİ")
            self._kapat()
            self.baslatilan, self._sure_bas = f"(Deneme) {ADLAR[anahtar]}", sure
            return "basladi"
        self.log(f"🎓 {ADLAR[anahtar]} araştırılıyor ({seviye}, süre ~{(sure or 0) // 60} dk)...", "EYLEM")
        self._tikla(buton)
        rastgele_bekle(1.8, 2.4)

        from utils.kaynak_paketi import kaynak_eksikse_tamamla

        def tekrar_bas():
            b = self._arastir_butonu()
            if not b:
                return False
            self.log("Kaynak tamamlandı, ARAŞTIR'a tekrar basılıyor...", "EYLEM")
            self._tikla(b)
            return True

        kaynak_eksikse_tamamla(self.goz, self.eller, self.log, tekrar_bas)
        rastgele_bekle(1.0, 1.5)
        if self._arastir_butonu():
            self.log(f"{ADLAR[anahtar]} başlatılamadı (kaynak yetersiz olabilir), pencere kapatılıyor.", "UYARI")
            self._kapat()
            return "acilamaz"
        self.baslatilan = ADLAR[anahtar]
        self._sure_bas = sure
        return "basladi"

    # ------------------------------------------------------------ yardım ve hızlandırma
    def _q_basligi_acik(self):
        b = self._bul(f"{SABLON}/teknoloji_arastirmasi_baslik.png", 0.85)
        return b if b and b["x"] < Q_MENU_GENISLIK else None

    def _cikis_sorusunu_kapat(self):
        """'Oyundan çıkılsın mı?' açıksa İPTAL'e basar (ONAYLA'ya asla)."""
        if self._bul(f"{SABLON}/cikis_soru.png", 0.85):
            iptal = self._bul(f"{SABLON}/cikis_iptal.png", 0.85)
            if iptal:
                self.log("'Oyundan çıkılsın mı?' penceresi kapatılıyor (İPTAL).", "UYARI")
                self._tikla(iptal)
                rastgele_bekle(1.0, 1.4)
                return True
        return False

    def _q_menusunu_kapat(self):
        """Q menüsü açıksa sağ kenarındaki '<' okuna dokunarak kapatır."""
        if not self._q_basligi_acik():
            return False
        ok = self._bul(f"{SABLON}/q_kapat_ok.png", 0.85)
        if not ok:
            return False
        self._tikla(ok)
        rastgele_bekle(0.9, 1.3)
        return True

    def _bina_menusunu_kapat(self):
        """Akademinin bina menüsü (i / hızlandır / araştır) açıksa menünün dışında düz zemine dokunarak kapatır."""
        for _ in range(3):
            ikon = self._bul(f"{SABLON}/hizlandir_ikon.png", 0.85)
            if not ikon:
                return True
            img = self.goz.son_ekran_goruntusu
            nokta = dokunma.duz_nokta(img, haric=(ikon["x"] - 320, ikon["y"] - 480, ikon["x"] + 320, ikon["y"] + 110),
                                      uzak_dur=(ikon["x"], ikon["y"] - 300), aday=300)
            if not nokta:
                self.log("Bina menüsünü kapatmak için boş zemin bulunamadı.", "BİLGİ")
                return False
            self.eller.insansi_tikla(merkez_x=nokta[0], merkez_y=nokta[1], genislik=20, yukseklik=20)
            rastgele_bekle(0.9, 1.3)
        return not self._bul(f"{SABLON}/hizlandir_ikon.png", 0.85)

    def _temizle(self):
        """Açık kalan her şeyi kapatır: çarpılı pencereler, Q menüsü, akademi bina menüsü, çıkış sorusu."""
        for _ in range(6):
            if self._cikis_sorusunu_kapat() or self._kapat() or self._q_menusunu_kapat():
                continue
            if self._bul(f"{SABLON}/hizlandir_ikon.png", 0.85):
                if self._bina_menusunu_kapat():
                    continue
            break

    def _akademi_menusu(self, baslik):
        """Q menüsündeki (meşgul) araştırma satırına dokunur: kamera akademiye gider, bina menüsü açılır.
        Dönüş: hızlandırma simgesinin yeri ya da None."""
        self.eller.insansi_tikla(merkez_x=240, merkez_y=baslik["y"] + 78, genislik=200, yukseklik=50)
        rastgele_bekle(2.0, 2.6)
        return self._bul(f"{SABLON}/hizlandir_ikon.png", 0.85)

    def _yardim_iste(self, ikon):
        """Akademinin üstündeki ittifak yardım elini basar. Q ve bina menüsü elin üstünü örttüğü için önce kapatılır."""
        self._q_menusunu_kapat()
        self._bina_menusunu_kapat()
        rastgele_bekle(0.6, 1.0)
        self._ekran()
        for el in self.goz.ekranda_coklu_bul("help_hand.png", threshold=0.75):
            # el, akademinin tam üstünde: hızlandırma simgesiyle aynı sütunda, ~320 px yukarıda
            if abs(el["x"] - ikon["x"]) < 220 and ikon["y"] - 480 < el["y"] < ikon["y"] - 150:
                self.log("🤝 Akademi için ittifak yardımı isteniyor...", "EYLEM")
                self.eller.insansi_tikla(merkez_x=el["x"], merkez_y=el["y"], genislik=34, yukseklik=38)
                rastgele_bekle(1.2, 1.8)
                return True
        self.log("🤝 Akademide yardım eli yok (yardım zaten istenmiş olabilir).", "BİLGİ")
        return False

    @staticmethod
    def _hizlandirici_suresi(baslik):
        """'60 Dakikalık Araştırma Hızlandırması' -> 3600. Araştırmaya özel değilse ya da okunamazsa None."""
        if "arastirma" not in _katla(baslik):
            return None
        e = re.match(r"\s*(\d+)\s*(\S+)", baslik or "")
        if not e:
            return None
        n, birim = int(e.group(1)), _katla(e.group(2))
        for on, carpan in (("dakika", 60), ("saat", 3600), ("gun", 86400)):
            if birim.startswith(on):
                return n * carpan
        return None

    def _toplu_kullan_adedi(self, kullan):
        """KULLAN düğmesinin solundaki açık renkli 'xN' baloncuğunu okur (yoksa None)."""
        img = self._ekran()
        if img is None:
            return None
        x, y = kullan["x"] - 267, kullan["y"]
        parca = img[y - 30:y + 30, x - 75:x + 75]
        if parca.size == 0:
            return None
        try:
            # Baloncuğun beyaz çerçevesi (düğmenin solunda): yoksa baloncuk açık değil
            kenar = cv2.cvtColor(img[y - 30:y + 30, x - 93:x - 80], cv2.COLOR_BGR2HSV)
            if ((kenar[..., 1] < 70) & (kenar[..., 2] > 180)).mean() < 0.6:
                return None
            gri = cv2.cvtColor(parca, cv2.COLOR_BGR2GRAY)
            gri = cv2.resize(gri, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
            _, gri = cv2.threshold(gri, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            metin = pytesseract.image_to_string(gri, config="--psm 7 -c tessedit_char_whitelist=x0123456789")
        except Exception:
            return None
        e = re.search(r"x\s*(\d+)", metin or "")
        return int(e.group(1)) if e else None

    def _hizlandiricilari_kullan(self):
        """HIZLANDIR penceresinde, kalan süreyi aşmayan en büyük araştırma hızlandırıcısını tek tek kullanır.
        Yalnızca mavi KULLAN şablonuna basılır (SATIN AL sarı ve elmaslı). Dönüş: kalan sn (bittiyse 0) ya da None."""
        kullanilan, toplam, kalan = 0, 0, None
        while kullanilan < HIZLANDIRICI_UST_SINIR and not self.dur():
            img = self._ekran()
            kalan = self._beyaz_sure_oku(880, 200, 1090, 245, img=img)
            if kalan is None:
                # Araştırma bittiyse pencere kendiliğinden kapanır
                if kullanilan and not self.goz.ekranda_coklu_bul(f"{SABLON}/kullan_buton.png", threshold=0.8):
                    kalan = 0
                break
            secenekler = []
            for b in self.goz.ekranda_coklu_bul(f"{SABLON}/kullan_buton.png", threshold=0.8):
                if b["x"] < 1300 or b["y"] < 300:
                    continue
                baslik = self.goz.bolgesel_yazi_oku(495, b["y"] - 68, 1290, b["y"] - 22, lang="tur", img=img) or ""
                sn = self._hizlandirici_suresi(baslik)
                if sn and sn <= kalan:
                    secenekler.append((sn, b))
            if not secenekler:
                break
            sn, b = max(secenekler, key=lambda s: s[0])
            self.eller.insansi_tikla(merkez_x=b["x"], merkez_y=b["y"], genislik=200, yukseklik=50)
            kullanilan += 1
            toplam += sn
            rastgele_bekle(1.2, 1.8)
            # KULLAN'ın solunda çıkan 'xN' düğmesi, süreyi bitirecek adedi tek seferde kullanır
            adet = self._toplu_kullan_adedi(b)
            if adet and adet > 1:
                self.log(f"⏩ 'x{adet}' ile {adet} hızlandırıcı birden kullanılıyor...", "EYLEM")
                self.eller.insansi_tikla(merkez_x=b["x"] - 267, merkez_y=b["y"], genislik=120, yukseklik=50)
                kullanilan += adet
                toplam += adet * sn
                rastgele_bekle(1.5, 2.0)
        if kullanilan:
            self.log(f"⏩ {kullanilan} araştırma hızlandırıcısı kullanıldı (toplam {toplam // 60} dk).", "BAŞARILI")
        else:
            self.log("Kullanılabilecek araştırma hızlandırıcısı yok (ya da kalan süreden büyük).", "BİLGİ")
        return kalan

    def _yardim_ve_hizlandir(self):
        """Araştırma sürerken: yardım iste, araştırma hızlandırıcılarını kullan. Dönüş: kalan sn ya da None."""
        if self.kuru:
            return None
        self._temizle()
        if not self._q_ac():
            return None
        baslik = self._q_basligi_acik() or self._baslik_bul()
        if not baslik:
            return None
        ikon = self._akademi_menusu(baslik)
        if not ikon:
            self.log("Akademi bina menüsü açılmadı, yardım/hızlandırma atlandı.", "UYARI")
            return None
        self._yardim_iste(ikon)
        # Yardımdan sonra menüyü yeniden aç ve HIZLANDIR'a gir
        if not self._q_ac():
            return None
        baslik = self._q_basligi_acik() or self._baslik_bul()
        if not baslik:
            return None
        ikon = self._akademi_menusu(baslik)
        if not ikon:
            return None
        self._tikla(ikon)
        rastgele_bekle(1.6, 2.2)
        if not self._bul(f"{SABLON}/kullan_buton.png", 0.8) and self._beyaz_sure_oku(880, 200, 1090, 245) is None:
            self.log("HIZLANDIR penceresi açılmadı.", "UYARI")
            return None
        return self._hizlandiricilari_kullan()

    def _bitisi_ayarla(self, kalan, neden):
        if kalan is None:
            self._sonrakini_ayarla(30 * 60, f"{neden} (süre okunamadı)")
        elif kalan == 0:
            self._sonrakini_ayarla(0, f"{neden}, bitti")
        else:
            self._sonrakini_ayarla(kalan, neden)

    def _sonucu_topla(self, baslik):
        """Biten araştırmanın sonucunu toplar: Q satırına dokununca kamera akademiye gider, akademinin üstündeki
        araştırma balonuna dokunulur. Dönüş: True = toplandı (satır Boşta oldu)."""
        self.eller.insansi_tikla(merkez_x=240, merkez_y=baslik["y"] + 78, genislik=200, yukseklik=50)
        rastgele_bekle(2.0, 2.6)
        self._ekran()
        balonlar = [b for b in self.goz.ekranda_coklu_bul(f"{SABLON}/balon_alt.png", threshold=0.65)
                    if abs(b["x"] - 955) < 260 and 330 < b["y"] < 620]
        if not balonlar:
            self.log("Biten araştırmanın balonu bulunamadı.", "UYARI")
            return False
        b = min(balonlar, key=lambda k: abs(k["x"] - 955) + abs(k["y"] - 460))
        self.log("📜 Biten araştırma toplanıyor...", "EYLEM")
        self.eller.insansi_tikla(merkez_x=b["x"], merkez_y=b["y"] - 40, genislik=60, yukseklik=50)
        rastgele_bekle(2.0, 2.6)
        baslik = self._q_basligi_acik()
        return bool(baslik) and self._satir_durumu(baslik)[0] == "bosta"

    # ------------------------------------------------------------ ana akış
    def baslat(self):
        self.log("--- AKADEMİ ARAŞTIRMA PROTOKOLÜ BAŞLADI ---", "GÖREV")
        try:
            self._calis()
        finally:
            self._temizle()   # açık pencere kalmasın (ağaç / ayrıntı / hızlandır / Q / bina menüsü)
        if self.sonraki_kontrol is None and not self.tamam:
            self._sonrakini_ayarla(30 * 60, "Akademi durumu okunamadı")
        self.log("--- AKADEMİ ARAŞTIRMA PROTOKOLÜ TAMAMLANDI ---", "GÖREV")

    def _calis(self):
        # Önceden açık kalmış pencere (ağaç/ayrıntı/menü) Q düğmesini örter
        if not self._bul("q_butonu.png", 0.75):
            self._temizle()
        if not self._q_ac():
            self.log("Q butonu bulunamadı, akademiye bakılamadı.", "UYARI")
            return
        baslik = self._baslik_bul()
        if not baslik:
            self.log("Q menüsünde 'Teknoloji Araştırması' bulunamadı.", "UYARI")
            return
        durum, kalan = self._satir_durumu(baslik)
        if durum is None:
            # Bölüm kapalı olabilir: başlığa dokunup aç
            self._tikla(baslik)
            rastgele_bekle(1.0, 1.4)
            durum, kalan = self._satir_durumu(baslik)
        if durum == "tamamlandi":
            if not self._sonucu_topla(baslik):
                self._sonrakini_ayarla(10 * 60, "Biten araştırma toplanamadı")
                return
            baslik = self._q_basligi_acik() or self._baslik_bul()
            if not baslik:
                return
            durum, kalan = "bosta", None
        if durum == "mesgul" and kalan is not None and kalan < 120:
            self._bitisi_ayarla(kalan, "Araştırma bitmek üzere")
            return
        if durum == "mesgul":
            self.log(f"Akademide araştırma sürüyor (kalan ~{(kalan or 0) // 60} dk).", "BİLGİ")
            yeni = self._yardim_ve_hizlandir()
            self._bitisi_ayarla(yeni if yeni is not None else kalan, "Akademide araştırma sürüyor")
            return
        if durum != "bosta":
            self.log("Akademi satırının durumu okunamadı.", "UYARI")
            return

        self.log("Akademi boşta, araştırma ağacı açılıyor...", "EYLEM")
        self.eller.insansi_tikla(merkez_x=240, merkez_y=baslik["y"] + 78, genislik=200, yukseklik=50)
        rastgele_bekle(2.0, 2.6)
        # Oyun önerdiği araştırmanın ayrıntısını açar; kapatınca ağaç kalır
        if not self._kapat():
            self.log("Araştırma penceresi açılmadı.", "UYARI")
            return

        for anahtar in ONCELIK:
            if self.dur():
                return
            if anahtar in self.durum["bitenler"]:
                continue
            sonuc = self._dene(anahtar)
            if sonuc == "basladi":
                yeni = self._yardim_ve_hizlandir()
                self._bitisi_ayarla(yeni if yeni is not None else self._sure_bas, f"{self.baslatilan} başladı")
                return
            if sonuc == "en_yuksek":
                self.durum["bitenler"].append(anahtar)
                self.log(f"{ADLAR[anahtar]} zaten en yüksek seviyede.", "BİLGİ")
            elif sonuc == "bulunamadi":
                self.log(f"{ADLAR[anahtar]} ağaçta bulunamadı.", "UYARI")

        if all(a in self.durum["bitenler"] for a in ONCELIK):
            self.tamam = True
            self.log("✅ Tekerlek'e kadarki bütün toplama araştırmaları tamamlanmış.", "BAŞARILI")
            return
        self._sonrakini_ayarla(BOS_BEKLEME_SN, "Şu an başlatılabilecek araştırma yok (ön koşul/akademi seviyesi/kaynak)")
