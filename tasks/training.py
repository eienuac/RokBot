from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle
from utils.navigation import kapatma_butonu_bul
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi


class EgitimGorevi:
    def __init__(self, port, stop_event=None, goz=None, eller=None, bina_koordinatlari=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)
        self.bina_koord = bina_koordinatlari or {}
        # Q menüsünden okunan en kısa eğitimin bitişi (+5-10 dk pay); okunamazsa None
        self.sonraki_kontrol = None

    def log(self, mesaj, tur="GÖREV"):
        log_yaz(mesaj, tur, etiket=f"Eğitim-{self.port}")

    def stop_kontrol(self):
        if self.stop_event and self.stop_event.is_set():
            self.log("Durdurma sinyali (Eğitim içinde), çıkılıyor...", "UYARI")
            return True
        return False

    def fresh_bul(self, template, threshold=0.7):
        """Cooldown cache'i baypas ederek taze screenshot üzerinden arama yapar."""
        if hasattr(self.goz, 'bulunamayan_resimler'):
            self.goz.bulunamayan_resimler.pop(template, None)
        self.goz.ekran_goruntusu_al(force=True)
        return self.goz.ekranda_resim_bul(template, threshold=threshold)

    # Bina menüsündeki eğit simgeleri (kışla/okçuluk/ahır/kuşatma)
    EGIT_IKONLARI = [
        "egit_ikon_kisla.png",
        "egit_ikon_okculuk.png",
        "egit_ikon_ahir.png",
        "egit_ikon_kusatma.png",
        "egit_ikon_kisla2.png",
        "egit_ikon_okculuk2.png",
        "egit_ikon_ahir2.png",
        # Eski bina menüsü butonları (ör. eiennn'de kuşatma simgesi mancınık, egit_ikon_kusatma tutmuyor)
        "kilic_buton.png",
        "yay_buton.png",
        "suvari_buton.png",
        "kocbasi_buton.png",
    ]

    def baslat(self):
        self.log("--- ASKER EĞİTİM PROTOKOLÜ BAŞLADI ---")
        if self.stop_kontrol(): return

        # 1. Sol menüyü aç (Q butonu)
        q_koord = self.fresh_bul("q_butonu.png", threshold=0.75)
        if q_koord:
            self.log("Q butonu bulundu, tıklanıyor...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=q_koord["x"], merkez_y=q_koord["y"],
                                     genislik=q_koord.get("w", 0), yukseklik=q_koord.get("h", 0), iskalama=True)
            rastgele_bekle(1.5, 2.0)
            self.birim_egitimi_bolumunu_ac()
        else:
            self.log("Q butonu bulunamadı!", "UYARI")
            rastgele_bekle(1.0, 1.5)

        # Tamamlanmış asker template listesi
        tamamlanan_askerler = [
            "kilic_tamamlandi.png",
            "yay_tamamlandi.png",
            "suvari_tamamlandi.png",
            "kocbasi_tamamlandi.png",
        ]

        # Bina menüsündeki eğit simgeleri (eski kilic/yay/suvari/kocbasi şablonları artık tutmuyor)
        tum_butonlar = self.EGIT_IKONLARI

        # 2. Birden fazla tamamlanan asker olabileceği için döngüye alıyoruz
        tur = 0
        while True:
            if self.stop_kontrol(): break
            tur += 1
            if tur > 6:
                self.log("Eğitim döngüsü 6 turu aştı, aynı askerde takılmış olabilir; çıkılıyor.", "UYARI")
                kapat_koord = self.fresh_bul("kapat_butonu.png", threshold=0.7)
                if kapat_koord:
                    self.eller.insansi_tikla(merkez_x=kapat_koord["x"], merkez_y=kapat_koord["y"])
                break

            # --- Tamamlanan askeri bul ---
            bulunan_koordinat = None
            bulunan_resim = None

            for resim in tamamlanan_askerler:
                if self.stop_kontrol(): break
                koordinat = self.fresh_bul(resim, threshold=0.75)
                if koordinat:
                    bulunan_resim = resim
                    bulunan_koordinat = koordinat
                    break

            if not bulunan_koordinat:
                # Hiçbir tamamlanmış asker bulunamadı: önce "Boşta" duran eğitim binalarını eğit
                self.log("Tamamlanmış asker bulunamadı, boşta duran eğitim binaları kontrol ediliyor...", "BİLGİ")
                self.bostakileri_egit()
                if self.stop_kontrol(): break
                self.egitim_surelerini_oku()
                self.log("Menü kapatılıyor.", "BİLGİ")
                kapat_koord = self.fresh_bul("kapat_butonu.png", threshold=0.7)
                if kapat_koord:
                    self.eller.insansi_tikla(merkez_x=kapat_koord["x"], merkez_y=kapat_koord["y"],
                                             genislik=kapat_koord.get("w", 0), yukseklik=kapat_koord.get("h", 0))
                rastgele_bekle(0.5, 1.0)
                break

            # --- Tamamlanan askere tıkla (sol menüdeki ikon) ---
            self.log(f"Eğitimi tamamlanan asker bulundu ({bulunan_resim})! "
                     f"(Güven: {bulunan_koordinat['guven']:.2f}) Tıklanıyor...", "BAŞARILI")
            self.eller.insansi_tikla(merkez_x=bulunan_koordinat["x"], merkez_y=bulunan_koordinat["y"],
                                     genislik=bulunan_koordinat.get("w", 0),
                                     yukseklik=bulunan_koordinat.get("h", 0))
            rastgele_bekle(1.5, 2.0)
            if self.stop_kontrol(): break

            # --- Ekranın ortasına tıkla (binayı seç / topla) - 2 kere ---
            merkez_x = 960
            merkez_y = 533

            self.log(f"Ekranın ortasına tıklanıyor (1/2): ({merkez_x}, {merkez_y})", "EYLEM")
            self.eller.insansi_tikla(merkez_x=merkez_x, merkez_y=merkez_y, genislik=150, yukseklik=150)
            rastgele_bekle(1.5, 2.0)
            if self.stop_kontrol(): break

            self.log(f"Ekranın ortasına tıklanıyor (2/2): ({merkez_x}, {merkez_y})", "EYLEM")
            self.eller.insansi_tikla(merkez_x=merkez_x, merkez_y=merkez_y, genislik=150, yukseklik=150)
            rastgele_bekle(1.5, 2.0)
            if self.stop_kontrol(): break

            # --- Asker tipi butonunu bul ve tıkla ---
            # Bina menüsü bazen geç açılır ya da ilk dokunuş sadece askerleri toplar / seçimi kaldırır:
            # buton çıkmazsa binaya tekrar dokunup birkaç kez daha bak.
            buton_koordinat = None
            buton_resim = None
            for bina_denemesi in range(3):
                for btn_resim in tum_butonlar:
                    if self.stop_kontrol(): break
                    koordinat = self.fresh_bul(btn_resim, threshold=0.8)
                    if koordinat:
                        buton_koordinat = koordinat
                        buton_resim = btn_resim
                        break
                if buton_koordinat or self.stop_kontrol():
                    break
                self.log(f"Bina menüsü görünmedi, binaya tekrar dokunuluyor ({bina_denemesi + 1}/3)...", "EYLEM")
                self.eller.insansi_tikla(merkez_x=merkez_x, merkez_y=merkez_y, genislik=60, yukseklik=60)
                rastgele_bekle(2.0, 2.5)
            if not buton_koordinat:
                try:
                    import cv2, os, time as _t
                    ekran = self.goz.ekran_goruntusu_al(force=True)
                    if ekran is not None:
                        cv2.imwrite(os.path.join("gozetim", f"egitim_buton_yok_{_t.strftime('%H%M%S')}.png"), ekran)
                except Exception:
                    pass

            if buton_koordinat:
                self.log(f"Asker tipi butonu bulundu ({buton_resim}), tıklanıyor...", "EYLEM")
                self.eller.insansi_tikla(merkez_x=buton_koordinat["x"], merkez_y=buton_koordinat["y"],
                                         genislik=buton_koordinat.get("w", 0),
                                         yukseklik=buton_koordinat.get("h", 0))
                rastgele_bekle(1.5, 2.0)
                if self.stop_kontrol(): break

                # --- Eğit butonunu bul ve tıkla ---
                # Dikkat: Yanındaki ANINDA butonu elmas harcar, sadece EĞİT şablonuna basılır.
                egit_koordinat = self.fresh_bul("egit_butonu_2.png", threshold=0.8)
                if not egit_koordinat:
                    egit_koordinat = self.fresh_bul("egit_buton.png", threshold=0.7)
                if egit_koordinat:
                    self.log("Eğit butonu bulundu, tıklanıyor...", "BAŞARILI")
                    self.eller.insansi_tikla(merkez_x=egit_koordinat["x"], merkez_y=egit_koordinat["y"],
                                             genislik=egit_koordinat.get("w", 0),
                                             yukseklik=egit_koordinat.get("h", 0))
                    rastgele_bekle(1.0, 1.5)
                    self._kaynak_eksikse_tamamla()
                    carpi = self.fresh_bul("carpi_butonu.png", threshold=0.8)
                    if carpi:
                        self.log("Eğitim penceresi kapanmadı (kaynak yetersiz olabilir), kapatılıyor.", "UYARI")
                        self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                        rastgele_bekle(1.0, 1.5)
                    else:
                        self.log("Eğitim başarıyla başlatıldı!", "BAŞARILI")
                else:
                    self.log("Eğit butonu bulunamadı! Eğitim zaten devam ediyor olabilir.", "UYARI")
            else:
                self.log("Asker tipi butonu bulunamadı, menü açılmamış olabilir.", "UYARI")

            if self.stop_kontrol(): break

            # --- Menüyü kapat ve Q menüsünü tekrar aç (bir sonraki asker için) ---
            kapat_koord = self.fresh_bul("kapat_butonu.png", threshold=0.7)
            if kapat_koord:
                self.log("Menü kapatılıyor...", "EYLEM")
                self.eller.insansi_tikla(merkez_x=kapat_koord["x"], merkez_y=kapat_koord["y"],
                                         genislik=kapat_koord.get("w", 0),
                                         yukseklik=kapat_koord.get("h", 0))
                rastgele_bekle(0.8, 1.2)

            # Q menüsünü tekrar aç (bir sonraki tamamlanan askeri aramak için)
            q_koord = self.fresh_bul("q_butonu.png", threshold=0.75)
            if q_koord:
                self.eller.insansi_tikla(merkez_x=q_koord["x"], merkez_y=q_koord["y"],
                                         genislik=q_koord.get("w", 0), yukseklik=q_koord.get("h", 0))
            rastgele_bekle(1.5, 2.0)

        self.log("--- ASKER EĞİTİM PROTOKOLÜ TAMAMLANDI ---")

    def _kaynak_eksikse_tamamla(self):
        """EĞİT'e basıldıktan sonra 'Yeterli kaynağın yok' çıktıysa kaynağı tamamlar (Hızlı Yenile /
        çantadaki paketler) ve EĞİT'e tekrar basar."""
        from utils.kaynak_paketi import kaynak_eksikse_tamamla

        def egit_tekrar():
            egit = self.fresh_bul("egit_butonu_2.png", threshold=0.8) or self.fresh_bul("egit_buton.png", threshold=0.7)
            if not egit:
                return False
            self.log("Kaynak tamamlandı, EĞİT'e tekrar basılıyor...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=egit["x"], merkez_y=egit["y"],
                                     genislik=egit.get("w", 0), yukseklik=egit.get("h", 0))
            return True

        return kaynak_eksikse_tamamla(self.goz, self.eller, self.log, egit_tekrar)

    def egitim_surelerini_oku(self):
        """
        Q menüsündeki 'Birim Eğitimi' satırlarından kalan eğitim sürelerini okur ("Eğitim 01:38:49").
        En kısa süre + 5-10 dk rastgele pay -> self.sonraki_kontrol (bot o zamana kadar eğitime bakmaz).
        Hiç süre okunamazsa None kalır, bot normal eğitim beklemesini kullanır.
        """
        import re
        import time
        import random
        from tasks.build import BinaGorevi

        self.sonraki_kontrol = None
        try:
            # Q menüsü kapalıysa (boştaki binaya gidilince kapanır) tekrar aç
            if not self.q_menusu_acik_mi():
                carpi = kapatma_butonu_bul(self.goz, threshold=0.7)
                if carpi:
                    self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                    rastgele_bekle(1.0, 1.5)
                q_koord = self.fresh_bul("q_butonu.png", threshold=0.75)
                if q_koord:
                    self.eller.insansi_tikla(merkez_x=q_koord["x"], merkez_y=q_koord["y"],
                                             genislik=q_koord.get("w", 0), yukseklik=q_koord.get("h", 0))
                    rastgele_bekle(1.5, 2.0)
            self.birim_egitimi_bolumunu_ac()

            egitim_baslik = self.fresh_bul("birim_egitimi_baslik.png", threshold=0.85)
            sonraki_baslik = self.q_menusu_acik_mi()
            if not egitim_baslik or not sonraki_baslik or sonraki_baslik["y"] <= egitim_baslik["y"]:
                self.log("Eğitim süreleri okunamadı (Q menüsü başlıkları bulunamadı).", "UYARI")
                return None

            # Satırlar başlığın ~102 px altından başlar, 98 px arayla dizilir; süre çubuğun içinde yazar
            sureler, bosta = [], 0
            cubuk_y = egitim_baslik["y"] + 102
            while cubuk_y < sonraki_baslik["y"] - 30:
                metin = self.goz.bolgesel_yazi_oku(125, cubuk_y - 16, 440, cubuk_y + 16, lang='tur') or ""
                sure = BinaGorevi.sure_metnini_coz(metin) if re.search(r'\d', metin) else None
                if sure:
                    sureler.append(sure)
                else:
                    bosta += 1
                cubuk_y += 98

            if not sureler:
                self.log("Eğitimde olan bina yok ya da süreler okunamadı, normal eğitim beklemesi kullanılacak.", "BİLGİ")
                return None

            en_kisa = min(sureler)
            if bosta:
                # Boşta/tamamlanmış bina kaldıysa (bu turda eğitilemedi) ilk bitişi beklemeden kısa süre sonra tekrar bak:
                # yoksa bina saatlerce boş kalıyordu
                en_kisa = min(en_kisa, random.randint(10 * 60, 20 * 60))
            pay = random.randint(20, 60)  # boşa bekleme yok: bitişin hemen ardından
            self.sonraki_kontrol = time.time() + en_kisa + pay
            ek = f", {bosta} bina boşta/tamamlanmış" if bosta else ""
            self.log(f"⏱️ Eğitim süreleri: {', '.join(f'{s_ // 60} dk' for s_ in sureler)}{ek}. "
                     f"İlk biten eğitim için {time.strftime('%H:%M', time.localtime(self.sonraki_kontrol))}'de "
                     f"tekrar bakılacak (+{pay} sn pay).", "BİLGİ")
            return self.sonraki_kontrol
        except Exception as e:
            self.log(f"Eğitim süreleri okunurken hata: {e}", "UYARI")
            return None

    def q_menusu_acik_mi(self):
        """Q menüsünde 'Birim İyileştirme' başlığı görünüyorsa menü açıktır, başlığın konumunu döner.
        Bazı karakterlerde bu bölüm yok, o zaman Birim Eğitimi'nden sonra gelen 'İnşa Kuyrukları' başlığı kullanılır."""
        baslik = self.fresh_bul("birim_iyilestirme_baslik.png", threshold=0.85)
        if not baslik:
            baslik = self.fresh_bul("insa_kuyruklari_baslik.png", threshold=0.85)
        return baslik

    def birim_egitimi_bolumunu_ac(self):
        """'Birim Eğitimi' bölümü kapalıysa (altındaki başlık hemen bitişikse) başlığa tıklayıp açar."""
        egitim_baslik = self.fresh_bul("birim_egitimi_baslik.png", threshold=0.85)
        sonraki_baslik = self.q_menusu_acik_mi()
        if egitim_baslik and sonraki_baslik and 0 < sonraki_baslik["y"] - egitim_baslik["y"] < 150:
            self.log("'Birim Eğitimi' bölümü kapalı, açılıyor...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=egitim_baslik["x"], merkez_y=egitim_baslik["y"],
                                     genislik=egitim_baslik.get("w", 0), yukseklik=egitim_baslik.get("h", 0))
            rastgele_bekle(1.0, 1.5)
            return True
        return False

    def bostakileri_egit(self):
        """
        Q menüsündeki 'Birim Eğitimi' bölümünde 'Boşta' yazan binaları eğitir.
        Akış: Boşta satırına tıkla -> kamera binaya gider -> eğit simgesine tıkla -> EĞİT butonuna bas.
        Not: 'Boşta' yazısı İnşa Kuyruklarında da var, bu yüzden sadece 'Birim İyileştirme' başlığının üstündekiler sayılır.
        """
        egit_ikonlari = self.EGIT_IKONLARI
        denenen_satirlar = []  # Başarısız olan satırları tekrar denememek için (y koordinatı)
        egitilen = 0

        for _ in range(4):  # En fazla 4 eğitim binası var
            if self.stop_kontrol(): break

            # Q menüsü açık değilse aç
            baslik = self.q_menusu_acik_mi()
            if not baslik:
                # Eğitimden sonra açılan teklif penceresi vb. Q butonunu örtüyor olabilir, önce kapat
                carpi = kapatma_butonu_bul(self.goz, threshold=0.7)
                if carpi:
                    self.log("Açık pencere bulundu, kapatılıyor...", "EYLEM")
                    self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                    rastgele_bekle(1.2, 1.6)
                q_koord = self.fresh_bul("q_butonu.png", threshold=0.75)
                if q_koord:
                    self.eller.insansi_tikla(merkez_x=q_koord["x"], merkez_y=q_koord["y"],
                                             genislik=q_koord.get("w", 0), yukseklik=q_koord.get("h", 0))
                    rastgele_bekle(1.5, 2.0)
                baslik = self.q_menusu_acik_mi()
            if not baslik:
                self.log("Q menüsünde 'Birim İyileştirme' başlığı bulunamadı, boşta kontrolü atlanıyor.", "UYARI")
                break
            if self.birim_egitimi_bolumunu_ac():
                baslik = self.q_menusu_acik_mi()
                if not baslik:
                    break

            # Sadece Birim Eğitimi bölümündeki (başlığın üstündeki) 'Boşta' satırları
            bostalar = [
                b for b in self.goz.ekranda_coklu_bul("egitim_bosta.png", threshold=0.85)
                if b["y"] < baslik["y"] and all(abs(b["y"] - y) > 20 for y in denenen_satirlar)
            ]
            if not bostalar:
                break

            satir = bostalar[0]
            denenen_satirlar.append(satir["y"])
            self.log(f"Boşta eğitim binası bulundu (satır y={satir['y']}), binaya gidiliyor...", "EYLEM")
            # 'Boşta' yazısının biraz sağ-üstü satırın ortasıdır (birlik adı + durum)
            self.eller.insansi_tikla(merkez_x=satir["x"] + 80, merkez_y=satir["y"] - 20,
                                     genislik=200, yukseklik=50)
            rastgele_bekle(2.0, 2.5)
            if self.stop_kontrol(): break

            # Binanın altındaki eğit simgesini bul (kışla/okçuluk/ahır/kuşatma)
            ikon = None
            for ikon_resmi in egit_ikonlari:
                ikon = self.fresh_bul(ikon_resmi, threshold=0.8)
                if ikon:
                    break
            if not ikon:
                self.log("Eğit simgesi bulunamadı, bu bina atlanıyor.", "UYARI")
                continue

            self.eller.insansi_tikla(merkez_x=ikon["x"], merkez_y=ikon["y"],
                                     genislik=ikon.get("w", 0), yukseklik=ikon.get("h", 0))
            rastgele_bekle(2.0, 2.5)
            if self.stop_kontrol(): break

            # EĞİT butonu (yeni görünüm: altında süre yazıyor), bulunamazsa eski şablon
            # Dikkat: Yanındaki ANINDA butonu elmas harcar, sadece EĞİT şablonuna basılır.
            egit_koordinat = self.fresh_bul("egit_butonu_2.png", threshold=0.8)
            if not egit_koordinat:
                egit_koordinat = self.fresh_bul("egit_buton.png", threshold=0.7)

            if egit_koordinat:
                self.log(f"EĞİT butonu bulundu (Güven: {egit_koordinat['guven']:.2f}), tıklanıyor...", "EYLEM")
                self.eller.insansi_tikla(merkez_x=egit_koordinat["x"], merkez_y=egit_koordinat["y"],
                                         genislik=egit_koordinat.get("w", 0),
                                         yukseklik=egit_koordinat.get("h", 0))
                rastgele_bekle(1.5, 2.0)
                self._kaynak_eksikse_tamamla()

            # Eğitim penceresi hala açıksa eğitim başlamamıştır (kaynak yetersiz vb.) -> kapat
            carpi = self.fresh_bul("carpi_butonu.png", threshold=0.8)
            if carpi:
                if egit_koordinat:
                    self.log("EĞİT'e basıldı ama pencere kapanmadı (kaynak yetersiz olabilir), kapatılıyor.", "UYARI")
                else:
                    self.log("EĞİT butonu bulunamadı, pencere kapatılıyor.", "UYARI")
                    try:
                        import cv2, os, time as _t
                        cv2.imwrite(os.path.join("gozetim", f"egitim_buton_yok_{_t.strftime('%H%M%S')}.png"),
                                    self.goz.ekran_goruntusu_al(force=True))
                    except Exception:
                        pass
                self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                rastgele_bekle(1.0, 1.5)
            elif egit_koordinat:
                egitilen += 1
                self.log("Boştaki bina için eğitim başlatıldı!", "BAŞARILI")

        if egitilen:
            self.log(f"Toplam {egitilen} boştaki binada eğitim başlatıldı.", "BAŞARILI")
        return egitilen