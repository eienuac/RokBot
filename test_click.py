"""Test: Ekrandaki bir seyi bul ve tikla."""
import sys
import time
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi

port = "5555"
goz = EkranOkuyucu(port=port)
eller = EmulatorBaglantisi(port=port)

img = goz.ekran_goruntusu_al(force=True)
if img is not None:
    print(f"Screenshot boyutu: {img.shape[1]}x{img.shape[0]}")
else:
    print("Screenshot alinamadi!")
    sys.exit(1)

print(f"Input cihazi: {eller.input_manager.device_node}")
print(f"Protokol: {eller.input_manager.protocol}")
print(f"Tus kodu: {eller.input_manager.btn_code}")
print(f"Max range: {eller.input_manager.max_x}x{eller.input_manager.max_y}")

# Soguma listesini temizle
goz.bulunamayan_resimler.clear()

for template in ["map_butonu.png", "sehir_butonu_new.png", "caocao.png", "help_hand.png"]:
    sonuc = goz.ekranda_resim_bul(template, threshold=0.50)
    if sonuc:
        print(f"\nBULUNDU: '{template}'")
        print(f"  Piksel koord: ({sonuc['x']}, {sonuc['y']})")
        print(f"  Boyut: {sonuc['w']}x{sonuc['h']}")
        print(f"  Guven: {sonuc['guven']:.3f}")
        
        # Koordinat donusumu
        abs_x, abs_y = eller.input_manager._coord_to_abs(sonuc['x'], sonuc['y'])
        print(f"  Abs donusum: ({abs_x}, {abs_y})")
        
        # Tikla
        print(f"  >>> TIKLANIYOR: ({sonuc['x']}, {sonuc['y']})")
        eller.insansi_tikla(sonuc['x'], sonuc['y'], genislik=sonuc['w'], yukseklik=sonuc['h'])
        print(f"  >>> Tiklama gonderildi!")
        break
    else:
        # Soguma listesini tekrar temizle
        goz.bulunamayan_resimler.clear()
        print(f"  BULUNAMADI: '{template}'")

time.sleep(2)
print("\nTest 2: Ekran ortasina (960,540) tikla...")
eller.insansi_tikla(960, 540)
print("Bitti!")
