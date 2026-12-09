"""
Karakter başına günlük süre sayacı.

- aktif:  bot o karakterde iş yapıyor (uyanık, görevler/aralar dahil; derin uyku ve mola hariç)
- oturum: karakter oyunda açık (bot çalışırken aktif karakter; uyku ve mola dahil, oyun kapanmıyor)

Dosya: aktiflik_<port>.json
    {"gunler": {"YYYY-MM-DD": {"karakter": {"aktif": sn, "oturum": sn}}},
     "canli": {"karakter": ..., "son": zaman, "aktif": bool} | null}
"canli", son yazımdan bu yana süren parçadır; panel ajanı bunu ekleyerek anlık değeri gösterir.
"""
import json
import os
import threading
import time
from datetime import datetime, timedelta

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_kilit = threading.Lock()
SAKLANAN_GUN = 60


def dosya(port):
    return os.path.join(KOK, f"aktiflik_{port}.json")


def oku(port):
    try:
        with open(dosya(port), encoding="utf-8") as f:
            veri = json.load(f)
        veri.setdefault("gunler", {})
        veri.setdefault("canli", None)
        return veri
    except Exception:
        return {"gunler": {}, "canli": None}


def gunlere_bol(bas, bit):
    """[bas, bit) aralığını gece yarılarından böler: [("YYYY-MM-DD", saniye), ...]"""
    parcalar = []
    t = bas
    while t < bit:
        an = datetime.fromtimestamp(t)
        ertesi = (datetime(an.year, an.month, an.day) + timedelta(days=1)).timestamp()
        son = min(bit, ertesi)
        parcalar.append((an.strftime("%Y-%m-%d"), son - t))
        t = son
    return parcalar


def ekle(gunler, karakter, bas, bit, aktif):
    for gun, sn in gunlere_bol(bas, bit):
        k = gunler.setdefault(gun, {}).setdefault(karakter, {"aktif": 0, "oturum": 0})
        k["oturum"] = round(k["oturum"] + sn, 1)
        if aktif:
            k["aktif"] = round(k["aktif"] + sn, 1)


class Sayac:
    def __init__(self, port):
        self.port = str(port)
        self.son = None
        self.karakter = None
        self.aktif = False

    def ilerlet(self, karakter, aktif_devam):
        """Son çağrıdan bu yana geçen süreyi önceki karaktere yazar, bundan sonrası için
        karakteri ve aktif/pasif durumunu ayarlar. karakter=None: sayaç durur (bot kapandı)."""
        try:
            simdi = time.time()
            with _kilit:
                veri = oku(self.port)
                if self.son and self.karakter and simdi > self.son:
                    ekle(veri["gunler"], self.karakter, self.son, simdi, self.aktif)
                if karakter:
                    self.son, self.karakter, self.aktif = simdi, karakter, bool(aktif_devam)
                    veri["canli"] = {"karakter": karakter, "son": simdi, "aktif": bool(aktif_devam)}
                else:
                    self.son, self.karakter, self.aktif = None, None, False
                    veri["canli"] = None
                for eski in sorted(veri["gunler"])[:-SAKLANAN_GUN]:
                    del veri["gunler"][eski]
                gecici = dosya(self.port) + ".tmp"
                with open(gecici, "w", encoding="utf-8") as f:
                    json.dump(veri, f, ensure_ascii=False)
                os.replace(gecici, dosya(self.port))
        except Exception:
            pass  # süre sayacı botu asla durdurmasın


def guncel_gunler(port, calisiyor=True):
    """Dosyadaki günler + (bot çalışıyorsa) süren canlı parça."""
    veri = oku(port)
    gunler = veri["gunler"]
    canli = veri.get("canli")
    if calisiyor and canli and canli.get("karakter") and canli.get("son"):
        ekle(gunler, canli["karakter"], canli["son"], time.time(), canli.get("aktif"))
    return gunler
