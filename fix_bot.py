import os
import re

file_path = r'c:\riseofkingdom\core\bot_engine.py'
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update the kurtarma_kontrolu method
new_method = """    def kurtarma_kontrolu(self):
        self.goz.ekran_goruntusu_al(force=True)
        sehir_var = self.goz.ekranda_resim_bul("map_butonu.png", threshold=0.75) is not None
        harita_var = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.65) is not None
        
        if not sehir_var and not harita_var:
            self.log("Supheli durum: Ana ekran bulunamadi, 3 saniye bekleniyor...", "BILGI")
            import time
            time.sleep(3.0)
            self.goz.ekran_goruntusu_al(force=True)
            sehir_var = self.goz.ekranda_resim_bul("map_butonu.png", threshold=0.75) is not None
            harita_var = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.65) is not None
            
            if not sehir_var and not harita_var:
                self.log("⚠️ Kurtarma Protokolu Aktif: Yanlis ekranda kalindi!", "UYARI")
                for i in range(5):
                    carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.7)
                    if not carpi:
                        carpi = self.goz.ekranda_resim_bul("kapat_butonu.png", threshold=0.7)
                    
                    if carpi:
                        self.log(f"Carpi/Kapat butonu bulundu, basiliyor (Adim {i+1})...", "EYLEM")
                        self.eller.insansi_tikla(carpi["x"], carpi["y"])
                        time.sleep(1.5)
                        self.goz.ekran_goruntusu_al(force=True)
                    else:
                        import random
                        random_x = random.randint(300, 800)
                        random_y = random.randint(300, 600)
                        self.log(f"Carpi butonu yok. Bosluga tiklaniyor: ({random_x}, {random_y})", "EYLEM")
                        self.eller.insansi_tikla(random_x, random_y, genislik=100, yukseklik=100)
                        time.sleep(1.2)
                        self.goz.ekran_goruntusu_al(force=True)
                    
                    sehir_var = self.goz.ekranda_resim_bul("map_butonu.png", threshold=0.75) is not None
                    harita_var = self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.65) is not None
                    if sehir_var or harita_var:
                        self.log("Kurtarma Protokolu: Carpi/Bosluk ile ana ekran dogrulandi.", "BASARILI")
                        break
                
                self.log("Kurtarma Protokolu: Sehre don komutu deneniyor...", "BILGI")
                try:
                    from utils.navigation import sehre_don_garanti
                    sehre_don_garanti(self.eller, self.goz, self.log)
                except Exception as e:
                    self.log(f"Sehre donme basarisiz: {e}", "HATA")"""

# Finding the boundaries of the old method
start_idx = content.find("    def kurtarma_kontrolu(self):")
if start_idx != -1:
    end_idx = content.find("    def get_aktif_karakter_adi(self):", start_idx)
    if end_idx != -1:
        content = content[:start_idx] + new_method + "\n\n" + content[end_idx:]

# 2. Restore all commented out self.kurtarma_kontrolu() calls
content = re.sub(r'#\s*self\.kurtarma_kontrolu\(\) iptal edildi', r'self.kurtarma_kontrolu()', content)

# 3. Specifically fix the empty try blocks with pass that we just added, to run kurtarma_kontrolu
content = content.replace(
'''                try:
                    pass
                finally:''',
'''                try:
                    self.kurtarma_kontrolu()
                finally:''')

content = content.replace(
'''                    try:
                        pass
                    finally:''',
'''                    try:
                        self.kurtarma_kontrolu()
                    finally:''')

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("bot_engine.py guncellendi.")
