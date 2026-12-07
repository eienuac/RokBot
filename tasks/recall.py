import time
import random
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti


class KitaGeriCagirici:
    """Kaynak toplayan tüm kıtaları geri çağırır.

    Sağ paneldeki kahraman simgelerinden yeşil kazma (toplama) işareti olanlara sırayla tıklar,
    açılan kaynak penceresindeki GERİ ÇAĞIR butonuna basar. Dönen kıtalara dokunmaz.
    Kaynağa hâlâ yürüyen kıtalar, dönüş beklenirken kaynağa varıp toplamaya başlayınca çağrılır.
    """

    # Kazma işaretinin merkezinden kahraman simgesinin merkezine uzaklık (canlı ölçüm)
    SIMGE_KAYMASI = (-37, -37)

    def __init__(self, port, stop_event=None, goz=None, eller=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)

    def log(self, mesaj, tur="BİLGİ"):
        log_yaz(mesaj, tur, etiket=f"GeriCagir-{self.port}")

    def durdu_mu(self):
        return self.stop_event is not None and self.stop_event.is_set()

    def _toplayan_kitalar(self):
        """Sağ paneldeki kazma işaretli kahramanları yukarıdan aşağıya döner."""
        self.goz.ekran_goruntusu_al(force=True)
        noktalar = self.goz.ekranda_coklu_bul("kahraman_toplama_ikon.png", threshold=0.85)
        noktalar = [n for n in noktalar if n["x"] > 1780 and 230 < n["y"] < 830]
        return sorted(noktalar, key=lambda n: n["y"])

    def baslat(self, donmelerini_bekle=False, max_bekleme_sn=600):
        self.log("↩️ Toplayan kıtalar geri çağrılıyor...", "GÖREV")
        geri_cagrilan = self._geri_cagir_turu()
        self.log(f"{geri_cagrilan} kıta geri çağrıldı.", "BİLGİ")

        if donmelerini_bekle:
            geri_cagrilan += self._donmelerini_bekle(max_bekleme_sn)

        sehre_don_garanti(self.eller, self.goz, self.log)
        return geri_cagrilan

    def _geri_cagir_turu(self):
        """Şu an toplamada görünen tüm kıtaları geri çağırır, çağrılan sayıyı döner."""
        geri_cagrilan = 0

        for _ in range(8):  # En fazla 6 kıta + yeniden deneme payı
            if self.durdu_mu():
                break
            kitalar = self._toplayan_kitalar()
            if not kitalar:
                break

            ikon = kitalar[0]
            self.eller.insansi_tikla(merkez_x=ikon["x"] + self.SIMGE_KAYMASI[0],
                                     merkez_y=ikon["y"] + self.SIMGE_KAYMASI[1],
                                     genislik=30, yukseklik=30)
            rastgele_bekle(1.5, 2.2, bilgi_ver=False)  # Kamera kaynağa gitsin, pencere açılsın

            buton = self.goz.ekranda_resim_bul("geri_cagir_butonu.png", threshold=0.8, force=True)
            if not buton:
                self.log("GERİ ÇAĞIR butonu bulunamadı, sonraki denemede tekrar bakılacak.", "UYARI")
                continue

            self.eller.insansi_tikla(merkez_x=buton["x"], merkez_y=buton["y"],
                                     genislik=buton.get("w", 0), yukseklik=buton.get("h", 0))
            geri_cagrilan += 1
            self.log("Kıta geri çağrıldı.", "BAŞARILI")
            rastgele_bekle(1.0, 1.6, bilgi_ver=False)
        return geri_cagrilan

    def _donmelerini_bekle(self, max_bekleme_sn):
        """Kıta paneli kaybolana (hiç kıta dışarıda kalmayana) kadar bekler.
        Bu sırada kaynağa varıp toplamaya başlayan kıtaları da geri çağırır. Ek çağrılan sayıyı döner."""
        self.log("Kıtaların şehre dönmesi bekleniyor...", "BİLGİ")
        baslangic = time.time()
        ek = 0
        while time.time() - baslangic < max_bekleme_sn:
            if self.durdu_mu():
                return ek
            durum = self.goz.kita_sayisi_oku()
            if not durum or durum[0] == 0:
                # Panel bir anlık okunamamış olabilir (canlı testte 2/5 iken "döndü" sanıldı): birkaç saniye sonra tekrar bak
                time.sleep(random.uniform(3, 4))
                durum = self.goz.kita_sayisi_oku()
                if not durum or durum[0] == 0:
                    self.log(f"Tüm kıtalar döndü ({int(time.time() - baslangic)} sn).", "BAŞARILI")
                    return ek
            yeni = self._geri_cagir_turu()  # Yoldayken çağrılamayan kıta kaynağa vardıysa şimdi çağır
            if yeni:
                self.log(f"Kaynağa yeni varan {yeni} kıta da geri çağrıldı.", "BAŞARILI")
                ek += yeni
            if self.stop_event is not None:
                self.stop_event.wait(random.uniform(8, 12))
            else:
                time.sleep(random.uniform(8, 12))
        self.log("Bekleme süresi doldu, kıtalar hâlâ dönmedi.", "UYARI")
        return ek
