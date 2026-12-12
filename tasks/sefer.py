"""
Sefer (PvE bölümleri): Menü > Sefer > Sefer kartı. Her bölümde kıtalar konuşlandırılır, oyunun tahmini
yeşilse ("Kesin Zafer" gibi) BAŞLA'ya basılır, savaşta kırmızı düşman kümesine dokunulup saldırı ve
"İntikal et" ile saldırılır. Zaferde SONRAKİ ile sıradaki bölüme geçilir.

Güvenlik: Sefer'in kendi askerleri kullanılır (şehrin askerleri gitmez), elmas harcayan hiçbir düğmeye
basılmaz (dükkân arabası, sıralama, ödül sandığının hızlandırması yok). Tahmin yeşil değilse ya da savaş
kaybedilirse o gün bırakılır. Her ekran şablonla doğrulanır; doğrulanamazsa geri tuşlarıyla şehre dönülür.
Şablonlar: vision/templates/sefer/
"""
import random
import time

import numpy as np

from utils.humanizer import rastgele_bekle, log_normal_suresi, oynat
from utils.navigation import kapatma_butonu_bul, sehre_don_garanti

S = "sefer/"


class Sefer:
    SAVAS_SURESI_SN = 200  # bölüm süresi 2-3 dk; takılırsa bırakılır

    def __init__(self, goz, eller, log, stop_event=None):
        self.goz = goz
        self.eller = eller
        self.log = log
        self.stop_event = stop_event

    # ── yardımcılar ──────────────────────────────────────────────────────
    def _dur(self):
        return bool(self.stop_event and self.stop_event.is_set())

    def _bul(self, ad, esik=0.85):
        return self.goz.ekranda_resim_bul(ad, threshold=esik, force=True)

    def _bas(self, x, y, gen=40, yuk=40):
        self.eller.insansi_tikla(int(x), int(y), genislik=gen, yukseklik=yuk)

    def _bas_sablon(self, sonuc, gen=None, yuk=None):
        self._bas(sonuc["x"], sonuc["y"], gen or max(20, int(sonuc["w"] * 0.6)), yuk or max(20, int(sonuc["h"] * 0.6)))

    def _ekran(self):
        return self.goz.ekran_goruntusu_al(force=True)

    def _bekle_sablon(self, ad, sure=15, esik=0.85):
        bitis = time.time() + sure
        while time.time() < bitis and not self._dur():
            s = self._bul(ad, esik)
            if s:
                return s
            time.sleep(1.0)
        return None

    @staticmethod
    def _dusman_kumeleri(img):
        """Savaş alanındaki parlak kırmızı kümeler (düşman işaretleri, sancakları, birlikleri): [(alan, (x, y))]."""
        import cv2
        b, g, r = (img[:, :, i].astype(int) for i in range(3))
        maske = ((r > 170) & (g < 80) & (b < 80)).astype(np.uint8)
        maske[:120, :] = 0       # üst bilgi çubuğu
        maske[:, :320] = 0       # sol düşman listesi
        maske[:, 1740:] = 0      # sağ kıta paneli
        maske = cv2.dilate(maske, np.ones((15, 15), np.uint8))
        n, _, st, mer = cv2.connectedComponentsWithStats(maske)
        return sorted(((int(st[i, 4]), (int(mer[i][0]), int(mer[i][1]))) for i in range(1, n) if st[i, 4] > 400),
                      reverse=True)

    @staticmethod
    def _tahmin_yesil(img):
        """Görev Hedefi ekranındaki savaş tahmini yeşil mi ("Kesin Zafer" vb.). Kırmızı/beyaz: riskli."""
        parca = img[760:800, 640:1220].reshape(-1, 3).astype(int)
        b, g, r = parca[:, 0], parca[:, 1], parca[:, 2]
        yesil = ((g > 150) & (r < 120) & (b < 120)).sum()
        return yesil > 60

    # ── gezinme ──────────────────────────────────────────────────────────
    def _ac(self):
        """Şehirden Sefer haritasını açar. Dönüş: açıldı mı."""
        from tasks.gezinme import Gezinme
        gez = Gezinme(self.goz, self.eller, self.log)
        if not gez._menu_dugmesi("menu_sefer.png"):
            self.log("Sefer menü düğmesi bulunamadı.", "GİZLİ")
            return False
        if not self._bekle_sablon(S + "sefer_baslik.png", 10):
            self.log("Sefer ekranı açılamadı.", "UYARI")
            return False
        time.sleep(log_normal_suresi(0.8, 3))
        kart = self._bul(S + "sefer_karti.png")
        if not kart:
            return False
        self._bas(kart["x"], kart["y"] - random.uniform(60, 160), 120, 60)
        return bool(self._bekle_sablon(S + "harita_baslik.png", 12))

    def _cik(self):
        """Sefer ekranlarından şehre döner."""
        for _ in range(6):
            if self.goz.sehirde_miyim() and not kapatma_butonu_bul(self.goz):
                return
            # Bölüm ekranından geri: "Geçerli görevden çıkmayı onaylıyor musun?" -> EVET (savaş başlamadan çıkmak bedelsiz)
            if self._bul(S + "cikis_sorusu.png", 0.8):
                evet = self._bul(S + "cikis_evet.png", 0.8)
                if evet:
                    self._bas_sablon(evet)
                    rastgele_bekle(2.0, 3.0)
                    continue
            dugme = (self._bul(S + "ayril.png") or self._bul(S + "geri.png", 0.8) or self._bul("geri_butonu.png", 0.8)
                     or kapatma_butonu_bul(self.goz))
            if not dugme:
                # Sefer'den çıkınca oyun haritaya (şehrin üstüne) döner: aşağıda sol alttaki kaleyle şehre geçilir
                break
            self._bas(dugme["x"], dugme["y"], 30, 30)
            rastgele_bekle(1.5, 2.5)
        if not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)

    # ── bölüm ────────────────────────────────────────────────────────────
    def _hazirla(self):
        """Görev Hedefi ekranında boş kıta yuvalarını doldurur. Dönüş: BAŞLA'ya basılabilir mi."""
        for _ in range(5):
            yuva = self._bul(S + "kita_ekle.png", 0.85)
            if not yuva:
                break
            self._bas_sablon(yuva)
            onay = self._bekle_sablon(S + "kita_onayla.png", 8)
            if not onay:
                return False
            time.sleep(log_normal_suresi(0.8, 3))
            self._bas_sablon(onay)
            if not self._bekle_sablon(S + "gorev_hedefi.png", 8):
                return False
            rastgele_bekle(0.6, 1.2)
        return bool(self._bul(S + "basla.png", 0.85))

    def _savas(self):
        """BAŞLA'dan sonra savaşı yönetir. Dönüş: "zafer", "yenilgi" ya da None (takıldı)."""
        bitis = time.time() + self.SAVAS_SURESI_SN
        son_saldiri = 0
        while time.time() < bitis and not self._dur():
            time.sleep(oynat(1.6))
            if self._bul(S + "zafer.png", 0.8):
                return "zafer"
            if self._bul(S + "ayril.png"):
                time.sleep(1.5)  # ZAFER yazısı canlanarak gelir: biraz bekleyip yeniden bak
                return "zafer" if self._bul(S + "zafer.png", 0.8) else "yenilgi"
            intikal = self._bul(S + "intikal_et.png")
            if intikal:
                self._bas_sablon(intikal)
                son_saldiri = time.time()
                continue
            saldir = self._bul(S + "saldir_dugmesi.png")
            if saldir:
                self._bas_sablon(saldir, 50, 50)
                continue
            # Kıta yürürken/çarpışırken her saniye yeni emir verilmez
            if time.time() - son_saldiri < random.uniform(6, 10):
                continue
            kumeler = self._dusman_kumeleri(self._ekran())
            if kumeler:
                _, (x, y) = kumeler[0]
                self._bas(x, y + random.uniform(5, 20), 30, 30)
                son_saldiri = time.time() - 4  # saldırı düğmesi çıkmazsa birkaç sn sonra tekrar denensin
        return None

    def oyna(self, en_cok=None):
        """Sefer bölümlerini oynar. Dönüş: (kazanılan bölüm sayısı, devam edilebilir mi).
        Devam edilemez: tahmin yeşil değil ya da yenilgi (bugünlük bırakılır)."""
        en_cok = en_cok or random.randint(2, 6)
        if not self._ac():
            self._cik()
            return 0, True
        self.log("🗺️ Sefer bölümleri oynanıyor...", "BİLGİ")
        kazanilan, devam = 0, True
        try:
            for _ in range(en_cok):
                if self._dur():
                    break
                if not self._bul(S + "gorev_hedefi.png"):
                    meydan = self._bekle_sablon(S + "meydan_oku.png", 8)
                    if not meydan:
                        break
                    time.sleep(log_normal_suresi(1, 4))
                    self._bas_sablon(meydan)
                    if not self._bekle_sablon(S + "gorev_hedefi.png", 20):
                        break
                time.sleep(log_normal_suresi(1, 5))  # hedeflere/düşmana bakar
                if not self._hazirla():
                    self.log("Sefer: kıta konuşlandırılamadı.", "UYARI")
                    break
                if not self._tahmin_yesil(self._ekran()):
                    self.log("🗺️ Sefer: bu bölüm riskli görünüyor (tahmin yeşil değil), bugünlük bırakılıyor.", "BİLGİ")
                    devam = False
                    break
                basla = self._bul(S + "basla.png")
                self._bas_sablon(basla)
                sonuc = self._savas()
                if sonuc == "zafer":
                    kazanilan += 1
                    time.sleep(log_normal_suresi(1.5, 5))  # ödüllere bakar
                    if kazanilan < en_cok:
                        sonraki = self._bul(S + "sonraki.png")
                        if sonraki:
                            self._bas_sablon(sonraki)
                            if self._bekle_sablon(S + "gorev_hedefi.png", 20):
                                continue
                    break
                if sonuc == "yenilgi":
                    self.log("🗺️ Sefer: bölüm kaybedildi, bugünlük bırakılıyor.", "BİLGİ")
                    devam = False
                else:
                    self.log("Sefer: savaş sonucu görülemedi, çıkılıyor.", "UYARI")
                break
        finally:
            self.log(f"🗺️ Sefer: {kazanilan} bölüm kazanıldı.", "BİLGİ")
            self._cik()
        return kazanilan, devam
