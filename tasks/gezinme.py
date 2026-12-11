"""
Oyunun çiftlik dışındaki ekranlarında amaçsız gezinme ve posta ödüllerini toplama (insansı davranış).

Güvenlik kuralları (elmas / gerçek para harcatmamak için):
  - Her ekran açıldıktan sonra şablonla doğrulanır; doğrulanamazsa başka hiçbir yere dokunulmadan
    geri/çarpıyla çıkılır.
  - Dokunulan yerler yalnızca: menü etiketleri, komutan listesi (sol sütun), öğeler sekmeleri ve sol
    ızgara (x < 1180, KULLAN paneli sağda), etkinlik merkezinin sol sekme listesi (x < 640),
    postada sekmeler + "Okuyup Hepsini Al" + ödül ONAYLA, inşa menüsünün karartılmış üst alanı.
  - Asla: üst sıradaki mağaza simgesi (gerçek para), etkinliklerin sağ paneli (ÇEK, +), KULLAN,
    Sil, inşa kartları, komutan yükseltme/yetenek düğmeleri.
Şablonlar: vision/templates/gezinme/
"""
import random
import time

from utils.humanizer import rastgele_bekle, log_normal_suresi
from utils.navigation import kapatma_butonu_bul, sehre_don_garanti

K = "gezinme/"


class Gezinme:
    def __init__(self, goz, eller, log):
        self.goz = goz
        self.eller = eller
        self.log = log

    # ── yardımcılar ──────────────────────────────────────────────────────
    def _bul(self, ad, esik=0.8):
        return self.goz.ekranda_resim_bul(ad, threshold=esik, force=True)

    def _bas(self, x, y, gen=40, yuk=40):
        self.eller.insansi_tikla(int(x), int(y), genislik=gen, yukseklik=yuk)

    def _bak(self, a, b):
        """Ekrana bakma süresi (okuma): çoğu kısa, ara sıra uzun."""
        time.sleep(log_normal_suresi(a, b))

    def _kapat(self):
        """Açık pencereyi çarpı ya da geri tuşuyla kapatır, şehre döndüğünü garanti eder."""
        for _ in range(3):
            if self.goz.sehirde_miyim() and not kapatma_butonu_bul(self.goz):
                return
            dugme = kapatma_butonu_bul(self.goz) or self._bul("geri_butonu.png", 0.8)
            if not dugme:
                break
            self._bas(dugme["x"], dugme["y"], 40, 40)
            rastgele_bekle(1.0, 1.8)
        if not self.goz.sehirde_miyim():
            sehre_don_garanti(self.eller, self.goz, self.log)

    def _menuyu_ac(self):
        """Sağ alttaki menüyü açar (açık değilse). Dönüş: (açıldı mı, bizim mi açtık)."""
        if self._bul(K + "menu_komutan.png"):
            return True, False
        menu = self._bul("sag_menu_butonu.png", 0.7)
        if not menu:
            return False, False
        self._bas(menu["x"], menu["y"], 30, 40)
        rastgele_bekle(0.8, 1.5)
        return bool(self._bul(K + "menu_komutan.png")), True

    def _menuyu_kapat(self):
        if self._bul(K + "menu_komutan.png") and random.random() < 0.7:  # bazen açık bırakılır
            menu = self._bul("sag_menu_butonu.png", 0.7)
            if menu:
                self._bas(menu["x"], menu["y"], 30, 40)
                rastgele_bekle(0.6, 1.2)

    def _menu_dugmesi(self, etiket):
        """Menüde etikete (Komutan, Öğeler) basar: simge etiketin ~50 px üstünde. Dönüş: basıldı mı."""
        acik, _ = self._menuyu_ac()
        if not acik:
            return False
        e = self._bul(K + etiket)
        if not e:
            return False
        self._bas(e["x"], e["y"] - random.uniform(30, 60), 60, 50)
        rastgele_bekle(1.8, 3.0)
        return True

    # ── Komutan ekranı ───────────────────────────────────────────────────
    KOMUTAN_KUTULARI = [(x, y) for y in (300, 510, 715) for x in (110, 293)]

    def komutan_bak(self):
        """Komutan ekranını açar, birkaç komutana tıklayıp bakar, listeyi kaydırır, geri çıkar."""
        self.log("İnsansı davranış: Komutanlara bakılıyor...", "GİZLİ")
        try:
            if not self._menu_dugmesi("menu_komutan.png"):
                return
            if not self._bul(K + "komutan_baslik.png", 0.75):
                self.log("Komutan ekranı doğrulanamadı, çıkılıyor.", "GİZLİ")
                return
            self._bak(2, 6)
            for _ in range(random.choice((1, 1, 2, 3))):
                if random.random() < 0.35:
                    y1 = random.uniform(650, 800)
                    self.eller.insansi_kaydir(200, int(y1), 200, int(y1 - random.uniform(200, 380)))
                x, y = random.choice(self.KOMUTAN_KUTULARI)
                self._bas(x, y, 90, 90)  # yalnızca seçer (yükseltme/yetenek düğmeleri sağda)
                self._bak(2.5, 9)
        except Exception as e:
            self.log(f"Komutan gezintisi hatası: {e}", "GİZLİ")
        finally:
            self._kapat()
            self._menuyu_kapat()

    # ── Öğeler (çanta) ───────────────────────────────────────────────────
    SEKMELER = [360, 590, 822, 1515]          # Kaynak, Hızlandırmalar, Güçlendirme, Diğer (y=122)
    IZGARA = [(x, y) for y in (320, 548) for x in (347, 585, 822, 1060)]  # KULLAN paneli x>1210

    def ogeler_bak(self):
        """Çantayı açar, bir iki sekmeye geçer, eşyalara bakar, kaydırır, kapatır. KULLAN'a asla basmaz."""
        self.log("İnsansı davranış: Çantaya bakılıyor...", "GİZLİ")
        try:
            if not self._menu_dugmesi("menu_ogeler.png"):
                return
            if not self._bul(K + "ogeler_ekipman_sekme.png", 0.75):
                self.log("Öğeler ekranı doğrulanamadı, çıkılıyor.", "GİZLİ")
                return
            self._bak(1.5, 4)
            for _ in range(random.choice((1, 2, 2, 3))):
                r = random.random()
                if r < 0.45:
                    self._bas(random.choice(self.SEKMELER), 122, 150, 50)
                elif r < 0.8:
                    x, y = random.choice(self.IZGARA)
                    self._bas(x, y, 140, 140)
                else:
                    y1 = random.uniform(780, 880)
                    self.eller.insansi_kaydir(int(random.uniform(400, 1000)), int(y1),
                                              int(random.uniform(400, 1000)), int(y1 - random.uniform(250, 420)))
                self._bak(1.5, 6)
        except Exception as e:
            self.log(f"Çanta gezintisi hatası: {e}", "GİZLİ")
        finally:
            self._kapat()
            self._menuyu_kapat()

    # ── Etkinlik merkezi ─────────────────────────────────────────────────
    def etkinlik_bak(self):
        """Etkinlik merkezini açar, soldaki listeden birkaç etkinliğe bakar, kapatır.
        Sağ panele (ÇEK, satın al, +) asla dokunmaz: dokunuşlar x < 640."""
        self.log("İnsansı davranış: Etkinliklere bakılıyor...", "GİZLİ")
        try:
            if not self.goz.sehirde_miyim():
                return
            ikon = self._bul(K + "etkinlik_merkezi_ikon.png", 0.85)
            if not ikon:
                return
            self._bas(ikon["x"], ikon["y"], 50, 50)
            rastgele_bekle(2.0, 3.5)
            if not self._bul(K + "etkinlik_takvimi_sekme.png", 0.75):
                self.log("Etkinlik merkezi doğrulanamadı, çıkılıyor.", "GİZLİ")
                return
            self._bak(2, 5)
            for _ in range(random.choice((1, 2, 2, 3))):
                if random.random() < 0.35:
                    y1 = random.uniform(780, 900)
                    self.eller.insansi_kaydir(430, int(y1), 430, int(y1 - random.uniform(250, 400)))
                    rastgele_bekle(0.8, 1.5)
                self._bas(random.uniform(330, 560), random.choice((420, 600, 780)), 120, 80)
                self._bak(3, 10)
        except Exception as e:
            self.log(f"Etkinlik gezintisi hatası: {e}", "GİZLİ")
        finally:
            self._kapat()

    # ── Posta ödülleri ───────────────────────────────────────────────────
    def posta_odulleri_al(self):
        """Postayı açar, SİSTEM (ara sıra KİŞİSEL) sekmesinde "Okuyup Hepsini Al"a basar, ödülü onaylar.
        Dönüş: ödül penceresi çıktı mı."""
        self.log("📬 Posta ödülleri toplanıyor...", "EYLEM")
        alindi = False
        try:
            posta = self._bul("posta_butonu.png", 0.8)
            if not posta:
                acik, _ = self._menuyu_ac()
                posta = self._bul("posta_butonu.png", 0.8) if acik else None
            if not posta:
                return False
            self._bas(posta["x"], posta["y"], 40, 40)
            rastgele_bekle(1.8, 3.0)
            if not self._bul(K + "posta_hepsini_al.png", 0.85):
                self.log("Posta ekranı doğrulanamadı, çıkılıyor.", "GİZLİ")
                return False
            sekmeler = ["posta_sistem_sekme.png"] + (["posta_kisisel_sekme.png"] if random.random() < 0.4 else [])
            for sekme in sekmeler:
                s = self._bul(K + sekme, 0.85)  # seçili değilse görünür; seçiliyse zaten o sekmedeyiz
                if s:
                    self._bas(s["x"], s["y"], 110, 40)
                    rastgele_bekle(1.2, 2.2)
                self._bak(0.8, 3)
                al = self._bul(K + "posta_hepsini_al.png", 0.85)
                if not al:
                    continue
                self._bas(al["x"], al["y"], 260, 45)
                rastgele_bekle(1.8, 3.0)
                onay = self._bul(K + "posta_odul_onayla.png", 0.8)
                if onay:
                    alindi = True
                    self._bak(1, 3.5)  # ödüllere bakar
                    self._bas(onay["x"], onay["y"], 300, 70)
                    rastgele_bekle(1.0, 1.8)
            self.log("📬 Posta ödülleri alındı." if alindi else "Postada alınacak ödül yoktu.", "BİLGİ")
        except Exception as e:
            self.log(f"Posta ödülü hatası: {e}", "HATA")
        finally:
            self._kapat()
            self._menuyu_kapat()
        return alindi

    # ── Yanlış düğme (insan hatası) ──────────────────────────────────────
    def yanlis_dugme(self):
        """Harita düğmesinin hemen üstündeki inşa (çekiç) düğmesine yanlışlıkla basar, fark edip kapatır:
        inşa menüsünün karartılmış üst kısmına dokunulur (kartlara dokunmak inşaatı başlatır, dokunulmaz)."""
        try:
            if not self.goz.sehirde_miyim():
                return
            cekic = self._bul(K + "insa_cekic.png", 0.85)
            if not cekic:
                return
            once = self.goz.ekran_goruntusu_al(force=True)
            self.log("İnsan hatası: yanlış düğmeye basıldı (inşa menüsü).", "GİZLİ")
            self._bas(cekic["x"], cekic["y"], 70, 70)
            time.sleep(log_normal_suresi(0.6, 2.2))  # yanlış yeri açtığını fark etme
            if self._bul(K + "insa_ekonomik_sekme.png", 0.8):
                self._bas(random.uniform(300, 1250), random.uniform(170, 380), 60, 60)
                rastgele_bekle(0.8, 1.5)
            if not self.goz.sehirde_miyim():
                self.eller.ekrani_geri_getir(once, goz=self.goz)
        except Exception as e:
            self.log(f"Yanlış düğme hatası: {e}", "GİZLİ")
        finally:
            if not self.goz.sehirde_miyim():
                self._kapat()
