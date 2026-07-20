import time
import random
import sys
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.logger import log_yaz

def aktif_test(port="5555"):
    log_yaz(f"🧪 AŞAMA 2: Aktif Tıklama Testi Başlatıldı (Port: {port})", "SİSTEM")
    log_yaz("Amacı: Sadece sendevent üzerinden yapılan tıklama ve kaydırmaların ban sebebi olup olmadığını test etmektir.", "BİLGİ")
    log_yaz("Oyun açıkken ve harita/şehir ekranındayken bu testi çalıştırın.", "UYARI")
    
    try:
        goz = EkranOkuyucu(port=port)
        eller = EmulatorBaglantisi(port=port)
    except Exception as e:
        log_yaz(f"Bağlantı hatası: {e}", "HATA")
        sys.exit(1)
        
    test_baslangic = time.time()
    son_mola_zamani = time.time()
    
    try:
        dongu = 0
        while True:
            dongu += 1
            
            # Anti-Cheat Simülasyonu: Botun mola/uyku moduna girmesini taklit et
            if time.time() - son_mola_zamani > random.randint(180, 400):  # 3 ile 6 dakikada bir mola
                # %20 ihtimalle UZUN MOLA (5-15 dakika arası)
                if random.random() < 0.20:
                    mola_suresi = random.randint(300, 900)
                    log_yaz(f"☕ [Uzun Mola Simülasyonu] Bot {mola_suresi//60} dakika dinleniyor...", "BİLGİ")
                else:
                    mola_suresi = random.randint(15, 45)
                    log_yaz(f"💤 [Kısa Mola Simülasyonu] {mola_suresi} saniye dinleniliyor...", "BİLGİ")
                
                time.sleep(mola_suresi)
                son_mola_zamani = time.time()
                
            log_yaz(f"--- [Döngü {dongu}] Rastgele Etkileşim ---", "GİZLİ")
            
            # Etkileşim türünü seç: %60 ihtimalle haritayı kaydır, %40 ihtimalle zararsız bir yere tıkla
            # Oyunda sürekli boş tıklamak yerine haritada gezinmek daha "insancıl" ve güvenlidir.
            if random.random() < 0.6:
                # Rastgele bir yöne kaydır (swipe)
                x1 = random.randint(600, 1300)
                y1 = random.randint(400, 700)
                
                # Yön belirle
                yon = random.choice(["yukari", "asagi", "sola", "saga"])
                mesafe_x = random.randint(150, 350)
                mesafe_y = random.randint(150, 350)
                
                if yon == "yukari":
                    x2 = x1 + random.randint(-50, 50)
                    y2 = y1 - mesafe_y
                elif yon == "asagi":
                    x2 = x1 + random.randint(-50, 50)
                    y2 = y1 + mesafe_y
                elif yon == "sola":
                    x2 = x1 - mesafe_x
                    y2 = y1 + random.randint(-50, 50)
                else:  # saga
                    x2 = x1 + mesafe_x
                    y2 = y1 + random.randint(-50, 50)
                
                # Sınırların dışına çıkmayı engelle
                x2 = max(100, min(1820, x2))
                y2 = max(100, min(980, y2))
                
                log_yaz(f"Geziniliyor (Swipe): {yon.upper()} yönüne...", "BİLGİ")
                eller.insansi_kaydir(x1, y1, x2, y2)
            else:
                # Ekranda güvenli kabul edilebilecek, buton olmayan (ortaya yakın) bir yere tıkla
                x = random.randint(700, 1200)
                y = random.randint(300, 700)
                log_yaz(f"Boşluğa tıklanıyor: ({x}, {y})", "BİLGİ")
                eller.insansi_tikla(x, y)
                
            # Gerçek insan gibi işlemler arası bekleme
            bekleme = random.uniform(3.0, 10.0)
            log_yaz(f"{bekleme:.1f} saniye bekleniyor...\n", "GİZLİ")
            time.sleep(bekleme)
            
    except KeyboardInterrupt:
        gecen_sure = (time.time() - test_baslangic) / 60
        log_yaz(f"\n⏹️ Aktif test kullanıcı tarafından sonlandırıldı. Toplam Süre: {gecen_sure:.1f} dakika", "SİSTEM")
        if hasattr(eller, 'persistent_shell') and eller.persistent_shell:
            eller.persistent_shell.close()

if __name__ == "__main__":
    print("="*50)
    print("ROK BOT İZOLASYON TESTİ - AŞAMA 2 (AKTİF TIKLAMA)")
    print("="*50)
    port_giris = input("Test edilecek emülatör portunu girin [Varsayılan: 5555]: ")
    port_no = port_giris.strip() if port_giris.strip() else "5555"
    
    aktif_test(port_no)
