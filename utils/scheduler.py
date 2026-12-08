import time
import random
from utils.logger import log_yaz


class OyunZamanlayici:
    def __init__(self, port):
        self.port = str(port)
        self.profil_ayarla()
        self.seans_baslangici = time.time()
        self.mola_bitis_zamani = 0
        self.mola_veriliyor_mu = False
        # Anti-Cheat: Gün içi toplam aktif süreyi takip et
        self._gunluk_aktif_sure = 0
        self._son_aktif_check = time.time()

    def profil_ayarla(self):
        """
        Günün tarihine göre botun o günkü 'ruh halini' belirler.
        Anti-Cheat: Her gün farklı oyun profili — tutarlı ama öngörülemez.
        """
        # Günün gün sayısına göre seed oluştur (Her gün değişir ama o gün boyu sabit kalır)
        gun_no = time.localtime().tm_yday
        random.seed(gun_no + int(self.port))  # Portu da ekleyelim ki farklı hesaplar farklı profillerde olsun

        profiller = [
            {"ad": "HIRSLI", "seans": (60, 120), "mola": (15, 25)},
            {"ad": "NORMAL", "seans": (45, 90), "mola": (15, 25)},
            {"ad": "TEMBEL", "seans": (10, 17), "mola": (15, 25)},
            {"ad": "UYKULU", "seans": (15, 35), "mola": (15, 25)}
        ]

        self.aktif_profil = random.choice(profiller)
        self.hedef_seans_suresi = random.randint(
            self.aktif_profil["seans"][0] * 60,
            self.aktif_profil["seans"][1] * 60
        )

        # Seed'i temizle (Diğer random işlemler etkilenmesin)
        random.seed()

        log_yaz(
            f"Günün Bot Profili Belirlendi: {self.aktif_profil['ad']} "
            f"(Seans: {int(self.hedef_seans_suresi / 60)} dk)",
            "SİSTEM", etiket=self.port
        )

    def log(self, mesaj, tur="GİZLİ"):
        log_yaz(mesaj, tur, etiket=self.port)

    def _gece_mi(self):
        """Anti-Cheat: Gece saatlerini (00:00-07:00) tespit eder.
        Gerçek oyuncular gece az oynar veya hiç oynamaz."""
        saat = time.localtime().tm_hour
        return 0 <= saat < 7

    def _gunduz_yogun_mu(self):
        """Anti-Cheat: Yoğun oyun saatleri (18:00-23:00) — daha uzun seans kabul edilir."""
        saat = time.localtime().tm_hour
        return 18 <= saat <= 23

    def mola_zamani_geldi_mi(self):
        """Mola başlatmadan, seans süresinin dolup dolmadığını söyler (moladaysa False)."""
        return not self.mola_veriliyor_mu and (time.time() - self.seans_baslangici) >= self.hedef_seans_suresi

    def mola_kontrol(self):
        """
        Anti-Cheat: Gerçekçi oturum yönetimi.
        - Seans süresi dolduğunda mola verir
        - Gece saatlerinde uzun mola (uyku simülasyonu)
        - Her mola sonrası yeni seans süresi hesaplar
        """
        simdi = time.time()

        # Zaten moladaysak ve mola bitmişse → molayı sonlandır
        if self.mola_veriliyor_mu:
            if simdi >= self.mola_bitis_zamani:
                self.mola_veriliyor_mu = False
                self.seans_baslangici = simdi
                # Yeni seans için süre hesapla
                self.hedef_seans_suresi = random.randint(
                    self.aktif_profil["seans"][0] * 60,
                    self.aktif_profil["seans"][1] * 60
                )
                # Gündüz yoğun saatlerde seans biraz uzar
                if self._gunduz_yogun_mu():
                    self.hedef_seans_suresi = int(self.hedef_seans_suresi * random.uniform(1.1, 1.4))
                self.log(f"Mola bitti! Yeni seans: {int(self.hedef_seans_suresi / 60)} dk", "SİSTEM")
                return False
            return True  # Mola devam ediyor

        # Seans süresi doldu mu?
        gecen_sure = simdi - self.seans_baslangici
        if gecen_sure >= self.hedef_seans_suresi:
            # Mola süresini hesapla
            if self._gece_mi():
                # Gece molası: 1-4 saat arası (uyku simülasyonu)
                mola_dk = random.randint(60, 240)
                self.log(f"🌙 Gece molası başlıyor: {mola_dk} dk", "SİSTEM")
            else:
                # Normal mola: Profildeki değerler
                mola_dk = random.randint(
                    self.aktif_profil["mola"][0],
                    self.aktif_profil["mola"][1]
                )
                self.log(f"☕ Mola başlıyor: {mola_dk} dk", "SİSTEM")

            self.mola_bitis_zamani = simdi + (mola_dk * 60)
            self.mola_veriliyor_mu = True
            return True

        return False

    def bekle_gerekiyorsa(self, stop_event=None):
        """
        Döngü içinde çağrılır. Eğer moladaysak mola bitene kadar bloklar.
        """
        while self.mola_kontrol():
            if stop_event and stop_event.is_set():
                break
            if stop_event:
                stop_event.wait(5)
            else:
                time.sleep(5)
