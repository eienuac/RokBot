import sys
import time
from vision.screen_reader import EkranOkuyucu

def test_benzerlik(port="5555"):
    print(f"[{port}] Ekran Okuyucu başlatılıyor...")
    goz = EkranOkuyucu(port=port)
    
    print("Ekran görüntüsü alınıyor...")
    img = goz.ekran_goruntusu_al(force=True)
    if img is None:
        print("HATA: Ekran görüntüsü alınamadı! (ADB sorunu olabilir)")
        sys.exit(1)
        
    print(f"Başarılı! Ekran çözünürlüğü: {img.shape[1]}x{img.shape[0]}\n")
    
    # Kontrol edilecek şablonlar
    sablonlar = [
        "map_butonu_new.png", 
        "sehir_butonu_new.png", 
        "map_butonu.png", 
        "sehir_butonu.png"
    ]
    
    print("=== BENZERLİK TESTİ BAŞLIYOR ===")
    for template in sablonlar:
        # Soğuma listesini temizle ki engellemesin
        goz.bulunamayan_resimler.clear()
        
        # Çok düşük threshold veriyoruz ki ne kadar benzediğini görelim
        sonuc = goz.ekranda_resim_bul(template, threshold=0.10)
        
        if sonuc:
            guven = sonuc['guven']
            print(f"Resim: {template:25} -> Maksimum Benzerlik: %{guven*100:.2f} (X:{sonuc['x']}, Y:{sonuc['y']})")
            if guven >= 0.70:
                print(f"   >>> {template} ekranda net bir şekilde görünüyor!")
            elif guven >= 0.50:
                print(f"   >>> {template} ekranda silik/değişmiş görünüyor veya hiç yok.")
            else:
                print(f"   >>> {template} ekranda YOK.")
        else:
            print(f"Resim: {template:25} -> Test edilemedi (Dosya templates klasöründe yok!)")

if __name__ == "__main__":
    test_benzerlik()
