"""toplama_raporu_<port>.csv'deki tüm kayıtları web paneline yükler (tekrar yüklemek zararsız; aynı kayıtlar atlanır).
Kullanım: venv\\Scripts\\python.exe gozetim\\raporlari_siteye_gonder.py 5555"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.web_gonder import _ayar, _gonder, KOK  # noqa: E402

port = sys.argv[1] if len(sys.argv) > 1 else "5555"
ayar = _ayar()
if not ayar:
    sys.exit("web_ayar.json yok ya da eksik (url, anahtar).")
with open(os.path.join(KOK, f"toplama_raporu_{port}.csv"), encoding="utf-8", newline="") as f:
    kayitlar = list(csv.DictReader(f))
toplam_eklenen = 0
for i in range(0, len(kayitlar), 500):
    sonuc = _gonder(ayar, port, kayitlar[i:i + 500])
    toplam_eklenen += sonuc.get("eklenen", 0)
print(f"{len(kayitlar)} kayıt gönderildi, {toplam_eklenen} tanesi yeni eklendi.")
