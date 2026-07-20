import sys
import time
import cv2
from vision.screen_reader import EkranOkuyucu

def test_sehir():
    port = "5555"
    print(f"[{port}] Ekran Okuyucu başlatılıyor...")
    goz = EkranOkuyucu(port=port)
    
    print("Ekran görüntüsü alınıyor...")
    img = goz.ekran_goruntusu_al(force=True)
    if img is None:
        print("HATA: Ekran görüntüsü alınamadı! (ADB sorunu olabilir)")
        sys.exit(1)
        
    print(f"Başarılı! Ekran çözünürlüğü: {img.shape[1]}x{img.shape[0]}\n")
    
    # Ekran görüntüsünü kaydet ki kullanıcı görebilsin
    cv2.imwrite("debug_ekran_goruntusu.png", img)
    print(">>> O anki ekran görüntüsü 'debug_ekran_goruntusu.png' olarak kaydedildi! Lütfen bu resmi kontrol edin.\n")
    
    # Kontrol edilecek şablonlar
    sablonlar = [
        "map_butonu_new.png", 
        "sehir_butonu_new.png", 
        "map_butonu.png"
    ]
    
    print("=== BENZERLİK TESTİ BAŞLIYOR ===")
    for template in sablonlar:
        goz.bulunamayan_resimler.clear()
        
        # Threshold'u 0.01 verip asıl güven skorunu öğreniyoruz
        sonuc = goz.ekranda_resim_bul(template, threshold=0.01)
        
        if sonuc:
            guven = sonuc['guven']
            print(f"[{template}] -> Maksimum Benzerlik: %{guven*100:.2f} (X:{sonuc['x']}, Y:{sonuc['y']})")
            if guven >= 0.70:
                print("   >>> DURUM: Ekranda NET bir şekilde GÖRÜNÜYOR (Eşik 0.70'i geçiyor!).\n")
            elif guven >= 0.50:
                print("   >>> DURUM: Ekranda SİLİK görünüyor. Threshold'u düşürmek gerekebilir!\n")
            else:
                print("   >>> DURUM: Ekranda KESİNLİKLE YOK (veya tamamen alakasız bir yere benziyor).\n")
        else:
            print(f"[{template}] -> Test edilemedi (Dosya templates klasöründe yok!)\n")

if __name__ == "__main__":
    test_sehir()
