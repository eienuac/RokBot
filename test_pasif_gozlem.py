import time
import random
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.logger import log_yaz

def pasif_test(port="5555"):
    log_yaz(f"🧪 AŞAMA 1: Pasif Gözlem Testi Başlatıldı (Port: {port})", "SİSTEM")
    log_yaz("⚠️ Bu test HİÇBİR YERE TIKLAMAZ. Sadece ekranı okur ve durumu loglar.", "BİLGİ")
    log_yaz("Amacı: PrintWindow ve Persistent ADB Shell varlığının ban sebebi olup olmadığını test etmektir.", "BİLGİ")
    
    goz = EkranOkuyucu(port=port)
    
    log_yaz("🔌 ADB Bağlantısı kuruluyor ve arka planda açık bırakılıyor...", "SİSTEM")
    eller = EmulatorBaglantisi(port=port)
    
    test_baslangic = time.time()
    son_mola_zamani = time.time()
    
    try:
        dongu_sayisi = 0
        while True:
            dongu_sayisi += 1
            
            # Anti-Cheat Simülasyonu: Botun mola/uyku moduna girmesini ve shell'i kapatmasını taklit et
            if time.time() - son_mola_zamani > random.randint(120, 300):  # 2 ile 5 dakikada bir mola simülasyonu
                log_yaz("💤 [Mola Simülasyonu] Görev bitti, Persistent ADB Shell Kapatılıyor...", "GİZLİ")
                eller.persistent_shell.close()
                mola_suresi = random.randint(15, 30)
                log_yaz(f"Bot {mola_suresi} saniye dinlenecek (Arka planda ADB yok).", "BİLGİ")
                time.sleep(mola_suresi)
                
                log_yaz("⏰ [Uyanış Simülasyonu] Yeni görev için ADB Shell tekrar başlatılıyor...", "GİZLİ")
                eller.persistent_shell._baslat()
                son_mola_zamani = time.time()
                
            log_yaz(f"--- [Döngü {dongu_sayisi}] Ekran taranıyor ---", "GİZLİ")
            
            # Cache'i baypas edip ekranı tazele
            if hasattr(goz, '_bulunamayan_cache'):
                goz._bulunamayan_cache.clear()
            goz.ekran_goruntusu_al(force=True)
            
            # Temel durum kontrolü
            if goz.sehirde_miyim():
                log_yaz("Durum: Şehir görünümündeyiz.", "BAŞARILI")
            elif goz.haritada_miyim():
                log_yaz("Durum: Harita görünümündeyiz.", "BAŞARILI")
            else:
                log_yaz("Durum: Şehir/Harita tespit edilemedi (Menüde/Sohbette olabilirsiniz).", "UYARI")
                
            # Detaylı objeleri ara (OCR / Görüntü işleme motorunu yormak için)
            hastane = goz.ekranda_resim_bul("hospital_injured.png", threshold=0.7)
            if hastane:
                log_yaz("Tespit: Yaralı asker simgesi (+) ekranda.", "BAŞARILI")
                
            arama_btn = goz.ekranda_resim_bul("arama_butonu.png", threshold=0.7)
            if arama_btn:
                log_yaz("Tespit: Harita arama büyüteci ekranda.", "BAŞARILI")
                
            yeni_kita = goz.ekranda_resim_bul("yeni_kita.png", threshold=0.7)
            if yeni_kita:
                log_yaz("Tespit: Yeni kıta gönder butonu ekranda.", "BAŞARILI")

            # Gerçek bot gibi 5-15 saniye arası bekleme
            bekleme = random.randint(5, 15)
            log_yaz(f"{bekleme} saniye sonra tekrar taranacak...\n", "GİZLİ")
            time.sleep(bekleme)
            
    except KeyboardInterrupt:
        log_yaz("\n⏹️ Pasif test kullanıcı tarafından sonlandırıldı.", "SİSTEM")
        if hasattr(eller, 'persistent_shell') and eller.persistent_shell:
            eller.persistent_shell.close()

if __name__ == "__main__":
    print("="*50)
    print("ROK BOT İZOLASYON TESTİ - AŞAMA 1 (PASİF GÖZLEM)")
    print("="*50)
    port_giris = input("Test edilecek emülatör portunu girin [Varsayılan: 5555]: ")
    port_no = port_giris.strip() if port_giris.strip() else "5555"
    
    pasif_test(port_no)
