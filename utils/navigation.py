import os
import time
import random
from utils.humanizer import rastgele_bekle

# Ek kapatma (X) butonlarının klasörü: Buraya konan her .png otomatik olarak kapatma butonu sayılır.
# Yeni bir teklif/pencere X'i çıkarsa resmini kesip bu klasöre kaydetmek yeterli.
KAPATMA_KLASORU = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vision", "templates", "kapatma")


def kapatma_butonlari():
    """Tüm kapatma butonu şablonları: çarpı, kapat + kapatma/ klasöründeki tüm X resimleri."""
    liste = ["carpi_butonu.png", "kapat_butonu.png"]
    if os.path.isdir(KAPATMA_KLASORU):
        liste += ["kapatma/" + f for f in sorted(os.listdir(KAPATMA_KLASORU)) if f.lower().endswith(".png")]
    return liste


def kapatma_butonu_bul(goz, threshold=0.7):
    """Ekrandaki ilk kapatma butonunu bulur (yoksa None).
    force=True: 25sn 'bulunamadı' önbelleği yüzünden açık bir pencere gözden kaçmasın."""
    for sablon in kapatma_butonlari():
        sonuc = goz.ekranda_resim_bul(sablon, threshold=threshold, force=True)
        if sonuc:
            return sonuc
    return None


def sehre_don_garanti(eller, goz, log_cb):
    """
    Garantili şekilde şehre dönmeyi sağlar. Çarpı varsa basar,
    sonra şehir butonuna basar. Çarpısı olmayan tam ekran pencerelerde
    (etkinlik sayfaları vb.) sol üstteki geri tuşuna basar.
    """
    log_cb("Garantili dönüş protokolü başlatıldı...", "BİLGİ")

    # 1. Çarpı / Kapat / Geri kontrolü (En fazla 3 kez menüleri kapatmaya çalış)
    for _ in range(3):
        carpi = kapatma_butonu_bul(goz, threshold=0.7)

        if carpi:
            log_cb("Açık menü bulundu, kapatılıyor...", "EYLEM")
            eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
            rastgele_bekle(1.5, 2.0)
            continue

        geri = goz.ekranda_resim_bul("geri_butonu.png", threshold=0.8, force=True)
        if geri and not goz.sehirde_miyim():
            log_cb("Açık sayfa bulundu, geri tuşuna basılıyor...", "EYLEM")
            eller.insansi_tikla(merkez_x=geri["x"], merkez_y=geri["y"])
            rastgele_bekle(1.5, 2.0)
        else:
            # Açılmakta olan bir pencere ilk bakışta kaçabiliyor; çoğu pencere sol alttaki harita butonunu
            # örtmediği için "şehirdeyiz" de yanıltır. Kısa bekleyip çarpıya bir kez daha bak.
            rastgele_bekle(0.8, 1.2)
            if kapatma_butonu_bul(goz, threshold=0.7):
                continue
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
