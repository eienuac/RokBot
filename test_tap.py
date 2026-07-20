import sys
import time
from core.adb_client import EmulatorBaglantisi

def test_clicks(port):
    print(f"Test baslatiliyor: Port {port}")
    client = EmulatorBaglantisi(port=port)
    
    print("\n[TEST] 5 adet hizli modsuz normal tiklama yapilacak...")
    for i in range(5):
        print(f" Tiklama {i+1}...")
        client.insansi_tikla(500, 500, genislik=10, yukseklik=10, hizli_mod=False)
        time.sleep(0.5)
        
    print("\n[TEST] 5 adet hizli mod aktif tiklama yapilacak...")
    for i in range(5):
        print(f" Hizli Tiklama {i+1}...")
        client.insansi_tikla(500, 500, genislik=10, yukseklik=10, hizli_mod=True)
        time.sleep(0.2)
        
    print("\n[TEST] Kaydirma (Swipe) testi yapilacak...")
    client.insansi_kaydir(800, 500, 400, 500)
    
    print("\nTest tamamlandi. Oyun icerisinde butonlarin nasil tepki verdigini gozlemleyebilirsiniz.")

if __name__ == "__main__":
    port = "5555" # Varsayilan LDPlayer portu
    if len(sys.argv) > 1:
        port = sys.argv[1]
    test_clicks(port)
