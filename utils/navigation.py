import time
import random
from utils.humanizer import rastgele_bekle

def sehre_don_garanti(eller, goz, log_cb):
    """
    Garantili şekilde şehre dönmeyi sağlar. Çarpı varsa basar,
    sonra şehir butonuna basar. Geri tuşuna basmaz.
    """
    log_cb("Garantili dönüş protokolü başlatıldı...", "BİLGİ")
    
    # 1. Çarpı veya Kapat kontrolü (En fazla 3 kez menüleri kapatmaya çalış)
    for _ in range(3):
        carpi = goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.7)
        if not carpi:
            carpi = goz.ekranda_resim_bul("kapat_butonu.png", threshold=0.7)
            
        if carpi:
            log_cb("Açık menü bulundu, kapatılıyor...", "EYLEM")
            eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
            rastgele_bekle(1.5, 2.0)
        else:
            break

    # 2. Zaten şehirde miyiz kontrolü
    if goz.sehirde_miyim():
        log_cb("Zaten şehirdeyiz (map_butonu_new.png görünüyor).", "BİLGİ")
        return True

    # 3. Haritadaysak Şehre Dön (Kör uçuş)
    log_cb("Şehirde değiliz, haritada (veya menüde) varsayılıp sol alta tıklanıyor...", "EYLEM")
    eller.insansi_tikla(merkez_x=85, merkez_y=995, genislik=40, yukseklik=40)
    rastgele_bekle(3.0, 4.5)

    # Son durum kontrolü
    if goz.sehirde_miyim():
        log_cb("Garantili dönüş başarılı.", "BAŞARILI")
        return True
        
    # Eğer menü açıkken tıkladıysak haritaya geçmiş olabiliriz, bir kez daha tıklayarak şehre dönelim
    log_cb("Hala şehir doğrulanamadı (Yanlışlıkla haritaya geçilmiş olabilir). Tekrar deneniyor...", "UYARI")
    eller.insansi_tikla(merkez_x=85, merkez_y=995, genislik=40, yukseklik=40)
    rastgele_bekle(3.0, 4.5)

    if goz.sehirde_miyim():
        log_cb("Garantili dönüş (2. deneme) başarılı.", "BAŞARILI")
        return True
    
    log_cb("Uyarı: Şehir tam doğrulanamadı ama devam ediliyor.", "UYARI")
    return False
