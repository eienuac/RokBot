import pytesseract  # Okuma motorumuz
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, insansi_bekle
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi


class KesifciGorevi:
    def __init__(self):
        # Botun gözleri (Görüntü İşleme + OCR)
        self.goz = EkranOkuyucu()
        # Botun kasları (ADB Tıklama)
        self.eller = EmulatorBaglantisi()

    def baslat(self):
        log_yaz("--- KEŞİFÇİ PROTOKOLÜ V2 (YAZI VE RESİM GÜDÜMLÜ) ---", "GÖREV")

        # -----------------------------------------------------------------------
        # ADIM 1: Sol Üstteki Menüden Yazı Okuma ( image_1.png Kontrolü)
        log_yaz("Adım 1: Sol üst menüden 'Saygıdeğer Derebeyi' yazısı okunuyor...", "EYLEM")
        okunan_metin = self.goz.ekranda_yazi_oku()  # Tüm ekranı okuyacak

        # 'derebeyi' yazısını (VIP menüsünü) gördüyse kampa gitmez!
        if "derebeyi" not in okunan_metin:
            log_yaz("Yazı görülmedi, sol menü kapalı sanırım. Operasyon iptal.", "UYARI")
            return

        # Yazıyı gördü, şimdi Görüntü İşleme ile Keşifçinin Zzz (Boşta) ikonunu ara
        # Bu, VIP tuzağından kurtulmamızı sağlayacak çünkü VIP menüsünde Zzz ikonu yok!
        bosta_mi = self.goz.ekranda_resim_bul("kesif_tamamlandi.png", threshold=0.65)
        if bosta_mi is not None:
            log_yaz("Boşta keşifçi (Zzz) ikonu görüldü! Kampa gidiliyor...", "BAŞARILI")
        else:
            log_yaz("Sol menü açık ama boşta keşifçi ikonu (Zzz) yok. Hepsi çalışıyor.", "UYARI")
            return
        # -----------------------------------------------------------------------

        # ADIM 2: Koordinatlarını bildiğimiz Keşif Kampına tıklanıyor ( image_5.png)
        log_yaz("Adım 2: Keşif Kampına tıklanıyor...", "EYLEM")
        kamp_x = 1400  # Sen 1400 demiştin, logda 1400 buldu. Ama logda 1399 tıkladığı için sola kaydıralım.
        kamp_y = 470
        self.eller.insansi_tikla(merkez_x=kamp_x, merkez_y=kamp_y)
        rastgele_bekle(2.0, 3.0)

        # ADIM 3: Binanın üstünde çıkan Dürbün Simgesine tıklanıyor ( image_2.png)
        log_yaz("Adım 3: Dürbün simgesine tıklanıyor...", "EYLEM")
        simge_x = 1418  # Çadırla aynı hizada
        simge_y = 380  # Çadırın 90 piksel yukarısı
        self.eller.insansi_tikla(merkez_x=simge_x, merkez_y=simge_y)
        rastgele_bekle(2.5, 3.5)  # Keşifçiler listesinin yüklenmesini bekle

        # -----------------------------------------------------------------------
        # ADIM 4: Keşifçiler Listesinde 'Keşfet' Butonunu Gözlüyor ( image_7.png)
        # Burası kritik! Görüntü İşleme ile listenin en tepesindeki sarı Keşfet butonunu arıyoruz.
        log_yaz("Adım 4: Keşifçiler listesinde ilk sarı 'Keşfet' butonu aranıyor...", "EYLEM")
        kesif_kesfet_butonu = self.goz.ekranda_resim_bul("kesif_kesfet.png", threshold=0.65)  # Listenin tepesindekini bulmalı

        if kesif_kesfet_butonu is not None:
            log_yaz("İlk keşfet butonu bulundu! Tıklanıyor...", "BAŞARILI")
            self.eller.insansi_tikla(merkez_x=kesif_kesfet_butonu["x"], merkez_y=kesif_kesfet_butonu["y"])
            rastgele_bekle(2.0, 3.0)  # Mapin açılmasını ve 'Keşfet' yazısının çıkmasını bekle

            # -------------------------------------------------------------------
            # ADIM 5: Map Üstünde Çıkan 'Keşfet' Yazısına Tıklama ( image_8.png)
            # Burası OCR ile çözülemez çünkü yazı küçük ve şablon gibi.
            # Şablon araması (Görüntü İşleme) ile Keşfet butonunu arıyoruz.
            log_yaz("Adım 5: Map üzerinde sarı 'Keşfet' butonu aranıyor...", "EYLEM")
            map_kesfet = self.goz.ekranda_resim_bul("kesif_map_kesfet.png", threshold=0.65)  # Yeni bir PNG kırpmalısın!

            if map_kesfet is not None:
                log_yaz("Map keşfet butonu bulundu! Tıklanıyor...", "BAŞARILI")
                self.eller.insansi_tikla(merkez_x=map_kesfet["x"], merkez_y=map_kesfet["y"])
                insansi_bekle(1200)  # 1.2 saniye bekle

                # ---------------------------------------------------------------
                # ADIM 6: Son Onay Ekranındaki 'Gönder' Butonuna Tıklama ( image_9.png)
                log_yaz("Adım 6: 'Gönder' butonu aranıyor...", "EYLEM")
                gonder_butonu = self.goz.ekranda_resim_bul("kesif_gonder.png", threshold=0.65)  # Yeni bir PNG kırpmalısın!

                if gonder_butonu is not None:
                    log_yaz("'Gönder' butonu bulundu! Tıklanıyor...", "BAŞARILI")
                    self.eller.insansi_tikla(merkez_x=gonder_butonu["x"], merkez_y=gonder_butonu["y"])
                    log_yaz("Operasyon Tamam! Keşifçi sisleri açmak için yola çıktı.", "BAŞARILI")
                else:
                    log_yaz("'Gönder' butonu bulunamadı, operasyon iptal.", "HATA")
            else:
                log_yaz("Map üzerinde 'Keşfet' butonu bulunamadı, operasyon iptal.", "HATA")
        else:
            log_yaz("Keşifçiler listesinde sarı 'Keşfet' butonu bulunamadı (Hepsi haritadadır).", "UYARI")
