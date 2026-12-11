import time
import random
from datetime import datetime, timedelta
from utils.logger import log_yaz


# Uyku/meşgul penceresi başladıktan sonra bu süre içinde uyanılırsa "yatmadan önce" hazır işler yapılır;
# daha geç uyanılırsa (gece 03:00'te) hiçbir şeye dokunulmadan uykuya dönülür.
YATMADAN_ONCE_SN = 15 * 60


class OyunZamanlayici:
    """
    Oyuncunun günlük düzeni.

    - Her gün (tarih + port ile tohumlanmış, o gün boyu sabit) bir plan: 6-8.5 saatlik tek parça gece uykusu,
      hafta içi 1-2, hafta sonu 0-1 "meşgul" blok (iş, okul, dışarı: 45-180 dk). Bu pencerelerde oyuna hiç girilmez.
    - Pencere dışında seanslar ve aralarında molalar; seans/mola süreleri günün profiline göre.
    - Profil gün değişince yenilenir (bot günlerce kapanmasa da).
    """

    PROFILLER = [
        {"ad": "HIRSLI", "seans": (50, 120), "mola": (8, 25)},
        {"ad": "NORMAL", "seans": (35, 90), "mola": (12, 40)},
        {"ad": "TEMBEL", "seans": (10, 25), "mola": (30, 100)},
        {"ad": "UYKULU", "seans": (15, 40), "mola": (20, 70)},
    ]

    def __init__(self, port):
        self.port = str(port)
        self._plan_gunu = None
        self._plan_cache = {}
        self.profil_ayarla()
        self.seans_baslangici = time.time()
        self.mola_bitis_zamani = 0
        self.mola_veriliyor_mu = False
        self._atlanan = None  # elle başlatıldığında içinde bulunulan pencere (o pencere boyunca oynanır)

    # ── Günlük plan ──────────────────────────────────────────────────────
    def _gun_plani(self, gun):
        """gun (date) için [(bas_epoch, bit_epoch, tur)] pencereleri. Aynı gün için hep aynı sonucu verir."""
        anahtar = gun.isoformat()
        if anahtar in self._plan_cache:
            return self._plan_cache[anahtar]
        r = random.Random(f"plan-{self.port}-{anahtar}")
        gece_yarisi = datetime(gun.year, gun.month, gun.day)
        hafta_sonu = gun.weekday() >= 5
        # Ertesi gün hafta sonuysa (cuma, cumartesi gecesi) daha geç yatılır
        ertesi_tatil = (gun + timedelta(days=1)).weekday() >= 5
        pencereler = []

        # Gece uykusu: yatış ~00:15 (22:30-02:30), cuma/cumartesi 30-90 dk daha geç; 6-8.5 saat
        yatis_dk = 24 * 60 + 15 + r.gauss(0, 40) + (r.uniform(30, 90) if ertesi_tatil else 0)
        yatis_dk = min(26.5 * 60, max(22.5 * 60, yatis_dk))
        uyku_sa = min(9.0, max(5.5, r.gauss(7.2, 0.7) + (0.6 if hafta_sonu else 0)))
        bas = gece_yarisi + timedelta(minutes=yatis_dk)
        pencereler.append((bas.timestamp(), (bas + timedelta(hours=uyku_sa)).timestamp(), "uyku"))

        # Meşgul bloklar: 09:00-19:00 arasında, birbirine binmeden
        adet = r.choice((0, 1, 1)) if hafta_sonu else r.choice((1, 1, 2, 2, 2))
        dolu = []
        for _ in range(adet):
            for _deneme in range(10):
                b = r.uniform(9 * 60, 19 * 60)
                s = r.uniform(45, 180)
                if all(b + s + 30 < d0 or b > d1 + 30 for d0, d1 in dolu):
                    dolu.append((b, b + s))
                    pencereler.append(((gece_yarisi + timedelta(minutes=b)).timestamp(),
                                       (gece_yarisi + timedelta(minutes=b + s)).timestamp(), "meşgul"))
                    break
        self._plan_cache[anahtar] = pencereler
        if len(self._plan_cache) > 6:
            for eski in sorted(self._plan_cache)[:-4]:
                del self._plan_cache[eski]
        return pencereler

    def aktif_pencere(self, an=None):
        """an (epoch) bir uyku/meşgul penceresinin içindeyse (bas, bit, tur), değilse None.
        Önceki günün uykusu bu sabaha taşar: dünün ve bugünün planına bakılır."""
        an = an or time.time()
        bugun = datetime.fromtimestamp(an).date()
        for gun in (bugun - timedelta(days=1), bugun):
            for bas, bit, tur in self._gun_plani(gun):
                if bas <= an < bit and (bas, bit) != self._atlanan:
                    return bas, bit, tur
        return None

    def elle_baslatildi(self):
        """Kullanıcı botu kendisi başlattı: şu an uyku/meşgul vaktiyse o vakit bu sefer atlanır, bot hemen oynar.
        Sonraki pencereler (ertesi gece, yarının meşgul saatleri) normal uygulanır."""
        p = self.aktif_pencere()
        if p:
            self._atlanan = (p[0], p[1])
            self.log(f"Elle başlatıldı: şu an {p[2]} vakti ({datetime.fromtimestamp(p[1]):%H:%M}'e kadar) "
                     f"ama bu sefer atlanıyor, hemen başlanıyor.", "SİSTEM")

    def uyanma_ayarla(self, bekleme_sn):
        """Derin uykudan uyanış bir uyku/meşgul penceresine denk geliyorsa pencerenin sonrasına kaydırır."""
        uyanis = time.time() + bekleme_sn
        p = self.aktif_pencere(uyanis)
        if p:
            yeni = p[1] + random.uniform(2, 25) * 60  # kalkınca hemen bakmaz
            self.log(f"Uyanış {p[2]} vaktine denk geliyor, {datetime.fromtimestamp(yeni):%H:%M} sonrasına kaydırıldı.",
                     "BİLGİ")
            return yeni - time.time()
        return bekleme_sn

    # ── Profil ───────────────────────────────────────────────────────────
    def profil_ayarla(self):
        """Günün profili: tarih + port ile tohumlanır (o gün boyu sabit, yıldan yıla da farklı)."""
        bugun = time.strftime("%Y-%m-%d")
        r = random.Random(f"profil-{self.port}-{bugun}")
        self.aktif_profil = r.choice(self.PROFILLER)
        self._plan_gunu = bugun
        self.hedef_seans_suresi = self._seans_suresi()
        plan = ", ".join(f"{tur} {datetime.fromtimestamp(b):%H:%M}-{datetime.fromtimestamp(e):%H:%M}"
                         for b, e, tur in self._gun_plani(datetime.now().date()))
        log_yaz(f"Günün Bot Profili Belirlendi: {self.aktif_profil['ad']} "
                f"(Seans: {int(self.hedef_seans_suresi / 60)} dk) | Plan: {plan}", "SİSTEM", etiket=self.port)

    def _gun_degistiyse_yenile(self):
        if self._plan_gunu != time.strftime("%Y-%m-%d"):
            self.profil_ayarla()

    def _seans_suresi(self):
        a, b = self.aktif_profil["seans"]
        sure = random.uniform(a, b) * random.lognormvariate(0, 0.2)
        if 18 <= time.localtime().tm_hour <= 23:  # akşam seansları biraz uzun
            sure *= random.uniform(1.05, 1.35)
        return int(max(5, sure) * 60)

    def _mola_suresi_dk(self):
        a, b = self.aktif_profil["mola"]
        sure = random.uniform(a, b) * random.lognormvariate(0, 0.3)
        if random.random() < 0.08:  # ara sıra uzun ara (yemek, dışarı çıkma)
            sure += random.uniform(40, 120)
        return max(3, int(round(sure)))

    def log(self, mesaj, tur="GİZLİ"):
        log_yaz(mesaj, tur, etiket=self.port)

    # ── Mola ─────────────────────────────────────────────────────────────
    def mola_zamani_geldi_mi(self):
        """Mola başlatmadan, mola vaktinin gelip gelmediğini söyler (moladaysa False).
        Uyku/meşgul penceresi yeni başladıysa da True (yatmadan önce hazır işler yapılır);
        pencerenin ortasında uyanıldıysa False: hiçbir işe dokunulmadan doğrudan molaya geçilir."""
        if self.mola_veriliyor_mu:
            return False
        p = self.aktif_pencere()
        if p:
            return time.time() - p[0] < YATMADAN_ONCE_SN
        return (time.time() - self.seans_baslangici) >= self.hedef_seans_suresi

    def mola_kontrol(self):
        """Mola gerekiyorsa başlatır / sürdürür (True), oynanabiliyorsa False."""
        simdi = time.time()
        self._gun_degistiyse_yenile()

        if self.mola_veriliyor_mu:
            if simdi < self.mola_bitis_zamani:
                return True
            p = self.aktif_pencere(simdi)
            if p:  # mola bitti ama bu arada uyku/meşgul vakti geldi: devam
                self.mola_bitis_zamani = p[1] + random.uniform(2, 25) * 60
                tur = "Uyku" if p[2] == "uyku" else "Meşgul"
                self.log(f"{tur} molası başlıyor: {int((self.mola_bitis_zamani - simdi) // 60)} dk", "SİSTEM")
                return True
            self.mola_veriliyor_mu = False
            self.seans_baslangici = simdi
            self.hedef_seans_suresi = self._seans_suresi()
            self.log(f"Mola bitti! Yeni seans: {int(self.hedef_seans_suresi / 60)} dk", "SİSTEM")
            return False

        p = self.aktif_pencere(simdi)
        if p:
            # Kalkınca/dönünce hemen bakılmaz
            self.mola_bitis_zamani = p[1] + random.uniform(2, 25) * 60
            dk = int((self.mola_bitis_zamani - simdi) // 60)
            if p[2] == "uyku":
                self.log(f"🌙 Uyku molası başlıyor: {dk} dk", "SİSTEM")
            else:
                self.log(f"🏃 Meşgul molası başlıyor: {dk} dk", "SİSTEM")
            self.mola_veriliyor_mu = True
            return True

        if simdi - self.seans_baslangici >= self.hedef_seans_suresi:
            mola_dk = self._mola_suresi_dk()
            # Mola bir pencereye taşıyorsa pencere sonuna kadar uzar
            bitis = simdi + mola_dk * 60
            p = self.aktif_pencere(bitis)
            if p:
                bitis = p[1] + random.uniform(2, 25) * 60
                mola_dk = int((bitis - simdi) // 60)
            self.log(f"☕ Mola başlıyor: {mola_dk} dk", "SİSTEM")
            self.mola_bitis_zamani = bitis
            self.mola_veriliyor_mu = True
            return True

        return False

    def bekle_gerekiyorsa(self, stop_event=None):
        """Döngü içinde çağrılır. Eğer moladaysak mola bitene kadar bloklar."""
        while self.mola_kontrol():
            if stop_event and stop_event.is_set():
                break
            if stop_event:
                stop_event.wait(5)
            else:
                time.sleep(5)
