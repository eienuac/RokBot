from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, insansi_bekle
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
import time
import json
import os
from datetime import datetime
import re

class BinaGorevi:
    def __init__(self, port, stop_event=None, karakter_adi=None, goz=None, eller=None, bina_koordinatlari=None):
        self.port = str(port)
        self.stop_event = stop_event
        self.karakter_adi = karakter_adi
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)
        
        # Bina koordinatları (1920x1080 çözünürlük)
        self.bina_koordinatlari = {
            "Belediye_Binasi": (685, 360),
            "Duvar": (1771, 970),
            "Taverna": (460, 547),
            "Tas_Ocagi": (1453, 386),
            "Hastane": (975, 475),
            "Kisla": (790, 645),
            "Ciftlik": (985, 755),
            "Kesif_Kampi": (1155, 585),
            "Depo": (960, 210),
            "Ittifak_Merkezi": (1300, 280),
            "Akademi": (330, 413),
            "Okculuk_Alani": (575, 800),
            "Kereste_Fabrikasi": (850, 850),
            "Ticaret_Merkezi": (150, 540),
            "Altin_Madeni": (1630, 830)
        }

        # Eğer dışarıdan koordinat sözlüğü gelmişse, onu kullan (BotMotoru'ndan)
        if bina_koordinatlari:
            # Dışarıdan gelen sözlük GUI anahtarlarıyla gelebilir
            gui_map = {
                "belediye": "Belediye_Binasi", "duvar": "Duvar", "taverna": "Taverna",
                "tas_ocagi": "Tas_Ocagi", "hastane": "Hastane", "kisla": "Kisla",
                "ciftlik": "Ciftlik", "kesif_kampi": "Kesif_Kampi", "depo": "Depo",
                "ittifak": "Ittifak_Merkezi", "akademi": "Akademi", "okculuk": "Okculuk_Alani",
                "kereste": "Kereste_Fabrikasi", "ticaret": "Ticaret_Merkezi", "altin": "Altin_Madeni",
                "ahir": "Ahir", "suvari": "Ahir", "kusatma": "Kusatma_Atolyesi"
            }
            for gk, val in bina_koordinatlari.items():
                if gk in gui_map:
                    self.bina_koordinatlari[gui_map[gk]] = tuple(val)
        else:
            # Fallback: GUI'den ayarlanan güncel koordinatları yükleyip varsayılanların üzerine yaz
            try:
                b_dosya = f"bina_koord_{self.port}.json"
                if os.path.exists(b_dosya):
                    with open(b_dosya, "r", encoding="utf-8") as f:
                        gui_coords = json.load(f)
                    
                    gui_map = {
                        "belediye": "Belediye_Binasi", "duvar": "Duvar", "taverna": "Taverna",
                        "tas_ocagi": "Tas_Ocagi", "hastane": "Hastane", "kisla": "Kisla",
                        "ciftlik": "Ciftlik", "kesif_kampi": "Kesif_Kampi", "depo": "Depo",
                        "ittifak": "Ittifak_Merkezi", "akademi": "Akademi", "okculuk": "Okculuk_Alani",
                        "kereste": "Kereste_Fabrikasi", "ticaret": "Ticaret_Merkezi", "altin": "Altin_Madeni",
                        "ahir": "Ahir", "suvari": "Ahir", "kusatma": "Kusatma_Atolyesi"
                    }
                    
                    for gk, val in gui_coords.items():
                        if gk in gui_map:
                            self.bina_koordinatlari[gui_map[gk]] = tuple(val)
            except Exception as e:
                pass

        # BİNA AÇILIŞ (KİLİT) SEVİYELERİ
        # Ana Bina (Belediye) bu seviyeye gelmeden bu binalar tıklanamaz/açılmaz.
        self.bina_kilit_seviyeleri = {
            "Tas_Ocagi": 5,
            "Akademi": 4,
            "Okculuk_Alani": 5,
            "Altin_Madeni": 10,
            "Ticaret_Merkezi": 13,
            "Ahir": 10,
            "Kusatma_Atolyesi": 10,
            "Taverna": 2,
            "Kereste_Fabrikasi": 2
        }

        # BİNA BAĞIMLILIKLARI (ZİNCİR)
        # Bir binayı X seviyesine basmak için, bağımlı olduğu binanın da X seviyesi olması gerekir.
        self.bina_bagimliliklari = {
            "Duvar": "Taverna",
            "Taverna": "Tas_Ocagi",
            "Okculuk_Alani": "Kereste_Fabrikasi",
            "Kisla": "Ciftlik",
            "Ahir": "Tas_Ocagi",
            "Kusatma_Atolyesi": "Altin_Madeni",
            "Ticaret_Merkezi": "Altin_Madeni"
        }

        # ======================================================
        # BELEDİYE BİNASI YÜKSELTME ZİNCİRİ (1 → 17)
        # ======================================================
        # Artık bağımlılıklar otomatik çözüldüğü için sadece doğrudan CH'ın istediklerini yazmak yeterlidir,
        # ancak kodun geçmiş uyumluluğu ve logların güzelliği için mevcut listeleri koruyoruz.
        # Eksik olan Kereste_Fabrikasi ve Altin_Madeni gibi binalar otomatik olarak zincire eklenecektir.
        self.ch_gereksinimleri = {
            2: [],
            3: [("Duvar", 2)],
            4: [("Duvar", 3), ("Hastane", 3)],
            5: [("Duvar", 4), ("Hastane", 4)],
            6: [("Tas_Ocagi", 5), ("Taverna", 5), ("Duvar", 5), ("Kesif_Kampi", 5)],
            7: [("Tas_Ocagi", 6), ("Taverna", 6), ("Duvar", 6), ("Depo", 6)],
            8: [("Tas_Ocagi", 7), ("Taverna", 7), ("Duvar", 7), ("Ciftlik", 7), ("Kisla", 7)],
            9: [("Tas_Ocagi", 8), ("Taverna", 8), ("Duvar", 8), ("Ittifak_Merkezi", 8)],
            10: [("Tas_Ocagi", 9), ("Taverna", 9), ("Duvar", 9), ("Akademi", 9)],
            11: [("Tas_Ocagi", 10), ("Taverna", 10), ("Duvar", 10), ("Ciftlik", 10), ("Kisla", 10), ("Hastane", 10)],
            12: [("Tas_Ocagi", 11), ("Taverna", 11), ("Duvar", 11), ("Depo", 11)],
            13: [("Tas_Ocagi", 12), ("Taverna", 12), ("Duvar", 12), ("Okculuk_Alani", 12)],
            14: [("Tas_Ocagi", 13), ("Taverna", 13), ("Duvar", 13), ("Ittifak_Merkezi", 13), ("Ticaret_Merkezi", 13)],
            15: [("Tas_Ocagi", 14), ("Taverna", 14), ("Duvar", 14), ("Kesif_Kampi", 14)],
            16: [("Tas_Ocagi", 15), ("Taverna", 15), ("Duvar", 15), ("Akademi", 15)],
            17: [("Tas_Ocagi", 16), ("Taverna", 16), ("Duvar", 16), ("Ciftlik", 16), ("Kisla", 16), ("Hastane", 16)],
        }

        # State dosyası tanımlama (GUI ile aynı dosyayı kullanmalı)
        if self.karakter_adi:
            self.state_dosyasi = f"char_state_{self.port}_{self.karakter_adi}.json"
        else:
            self.state_dosyasi = f"char_state_{self.port}.json"


        self.state = self.state_yukle()

        # Bina adı eşleştirme sözlüğü (OCR -> Dahili Anahtar)
        self.bina_adi_haritasi = {
            "belediye": "Belediye_Binasi",
            "sur": "Duvar",
            "han": "Taverna",
            "taş ocağı": "Tas_Ocagi",
            "tas ocagi": "Tas_Ocagi",
            "akademi": "Akademi",
            "ambar": "Depo",
            "hastane": "Hastane",
            "birlik merkezi": "Ittifak_Merkezi",
            "birlik": "Ittifak_Merkezi",
            "keşif": "Kesif_Kampi",
            "ticaret": "Ticaret_Merkezi",
            "kışla": "Kisla",
            "okçuluk": "Okculuk_Alani",
            "ahır": "Ahir",
            "kuşatma": "Kusatma_Atolyesi",
            "çiftlik": "Ciftlik",
            "kereste": "Kereste_Fabrikasi",
            "altın": "Altin_Madeni"
        }

    # ============================================================
    # STATE (DURUM) YÖNETİMİ
    # ============================================================
    def state_yukle(self):
        varsayilan = {"moduller": {}, "gecmis": [], "aktif_insaat": None, "seviyeler": {}}
        if os.path.exists(self.state_dosyasi):
            try:
                with open(self.state_dosyasi, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for k, v in varsayilan.items():
                        if k not in data:
                            data[k] = v
                    return data
            except:
                pass
        return varsayilan

    def state_kaydet(self):
        with open(self.state_dosyasi, 'w', encoding='utf-8') as f:
            json.dump(self.state, f, indent=2, ensure_ascii=False)

    def insaat_kaydet(self, bina_adi):
        kayit = {
            "bina": bina_adi,
            "zaman": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        self.state["aktif_insaat"] = kayit
        self.state["gecmis"].append(kayit)
        if len(self.state["gecmis"]) > 50:
            self.state["gecmis"] = self.state["gecmis"][-50:]

        # Seviyeyi otomatik artır
        seviyeler = self.state.get("seviyeler", {})
        eski_seviye = seviyeler.get(bina_adi, 1)
        seviyeler[bina_adi] = eski_seviye + 1
        self.state["seviyeler"] = seviyeler

        self.state_kaydet()
        self.log(f"✅ {bina_adi}: Seviye {eski_seviye} → {eski_seviye + 1} yükseltmesi başladı!", "BAŞARILI")

    def seviye_al(self, bina_adi):
        """Bir binanın mevcut seviyesini döndürür."""
        return self.state.get("seviyeler", {}).get(bina_adi, 1)

    def _bina_zinciri_al(self, bina_adi, hedef_seviye, ch_seviye, gelecek_planlama):
        """Bir binanın ve onun gereksinimlerinin eksik seviyelerini özyineli (recursive) hesaplar."""
        sonuclar = []
        mevcut = self.seviye_al(bina_adi)
        
        if mevcut >= hedef_seviye:
            return [] # Zaten hedefe ulaşmış
            
        # Önce bağımlı olduğu binayı kontrol et
        bagimli = self.bina_bagimliliklari.get(bina_adi)
        if bagimli:
            bagimli_mevcut = self.seviye_al(bagimli)
            # Bağımlı bina, asıl binanın en az "mevcut + 1" seviyesinde olmalı ki 1 seviye atlayabilelim.
            if bagimli_mevcut < mevcut + 1:
                # Bağımlı bina yetersiz! Asıl binayı HİÇ listeye eklemeden SADECE bağımlıyı ekliyoruz.
                return self._bina_zinciri_al(bagimli, hedef_seviye, ch_seviye, gelecek_planlama)
            else:
                # Bağımlı bina asıl binanın önünde (veya eşit). Asıl binayı basabiliriz.
                # Ama bağımlı binanın da nihai hedefe (hedef_seviye) ulaşması lazım, o yüzden onu da listeye ekle.
                sonuclar.extend(self._bina_zinciri_al(bagimli, hedef_seviye, ch_seviye, gelecek_planlama))
            
        # Sonra kendini kontrol et
        kilit_seviyesi = self.bina_kilit_seviyeleri.get(bina_adi, 1)
        if ch_seviye >= kilit_seviyesi:
            if not (gelecek_planlama and mevcut >= ch_seviye):
                # Listede zaten yoksa ekle (tekrarları önlemek için)
                yeni_kayit = (bina_adi, hedef_seviye, mevcut)
                if yeni_kayit not in sonuclar:
                    sonuclar.append(yeni_kayit)
                    
        return sonuclar

    # ============================================================
    # AKILLI YÜKSELTME KUYRUĞU
    # ============================================================
    def yukseltme_kuyrugu_olustur(self, hedef_ch=None):
        """
        Belirlenen Belediye Binası hedefi için eksik binaları döndürür.
        hedef_ch verilmezse bir sonraki seviyeyi (CH+1) baz alır.
        """
        ch_seviye = self.seviye_al("Belediye_Binasi")
        if hedef_ch is None:
            hedef_ch = ch_seviye + 1
        
        # Gelecek planlaması yapılıyorsa (hedef_ch > ch_seviye + 1)
        # Mevcut belediye binası seviyesinden yüksek bina inşa edemeyiz (bazı istisnalar hariç)
        # Bu yüzden gelecek planlamasında sadece mevcut CH seviyesine kadar olanları listeleriz.
        gelecek_planlama = hedef_ch > (ch_seviye + 1)

        if hedef_ch > 17:
            return []

        if hedef_ch not in self.ch_gereksinimleri:
            return []

        gereksinimler = self.ch_gereksinimleri[hedef_ch]
        if gelecek_planlama:
            self.log(f"🔮 Gelecek Planlaması: CH {hedef_ch} hazırlığı yapılıyor...", "SİSTEM")
        else:
            self.log(f"🎯 Mevcut Hedef: Belediye Binası Seviye {hedef_ch}", "SİSTEM")

        eksik_binalar = []
        for bina_adi, gereken_seviye in gereksinimler:
            zincir = self._bina_zinciri_al(bina_adi, gereken_seviye, ch_seviye, gelecek_planlama)
            for z in zincir:
                if z not in eksik_binalar:
                    eksik_binalar.append(z)
                    
        # Log yazdırma
        for bina_adi, hedef, mevcut in eksik_binalar:
            self.log(f"  ❌ {bina_adi}: {mevcut}/{hedef} (eksik)", "UYARI")

        if not eksik_binalar and not gelecek_planlama:
            # Tüm gereksinimler tamam! Belediye Binasını yükselt
            self.log(f"🏛️ Tüm gereksinimler tamam! Belediye Binası → {hedef_ch} yükseltilebilir!", "BAŞARILI")
            return [("Belediye_Binasi", hedef_ch, ch_seviye)]
        
        return eksik_binalar

    # ============================================================
    # ANA YÜKSELTME PROTOKOLÜ
    # ============================================================
    def log(self, mesaj, tur="GÖREV"):
        log_yaz(mesaj, tur, etiket=self.port)

    def stop_kontrol(self):
        if self.stop_event and self.stop_event.is_set():
            self.log("Durdurma sinyali (İnşaat içinde), çıkılıyor...", "UYARI")
            return True
        return False

    def baslat(self):
        self.log("═══ BİNA YÜKSELTME PROTOKOLÜ BAŞLADI ═══")
        if self.stop_kontrol(): return False

        # 0. Seviye kontrolü: Eğer Belediye Binası seviyesi bilinmiyorsa otomatik tara
        ch_seviye = self.seviye_al("Belediye_Binasi")
        if ch_seviye < 1:
            self.log("Belediye Binası seviyesi bilinmiyor, otomatik tarama başlatılıyor...", "UYARI")
            self.seviyeleri_otomatik_tara()
            ch_seviye = self.seviye_al("Belediye_Binasi")
            if ch_seviye < 1:
                self.log("Otomatik tarama başarısız oldu veya seviyeler hala girilmedi.", "HATA")
                return False

        # 1. Boşta inşaatçı var mı kontrol et
        q_koord = self.goz.ekranda_resim_bul("q_butonu.png")
        if q_koord:
            self.eller.insansi_tikla(merkez_x=q_koord["x"], merkez_y=q_koord["y"])
            rastgele_bekle(1.5, 2.0)
            
            if self.stop_kontrol(): return False

            bos_insaat_koord = self.goz.ekranda_resim_bul("bos_insaat.png", threshold=0.8)
            if not bos_insaat_koord:
                self.log("Tüm inşaatçılar meşgul. Yükseltme atlanıyor.", "BİLGİ")
                self.menuyu_kapat()
                return False

            self.log("Boşta inşaatçı bulundu! Zincir analiz ediliyor...", "BAŞARILI")
            self.menuyu_kapat()
            rastgele_bekle(1.0, 1.5)
        else:
            self.log("Q butonu bulunamadı! Sıradaki inşaatı doğrudan deneyeceğiz.", "UYARI")

        if self.stop_kontrol(): return False

        # 2. Akıllı kuyrukları ve yedek hedefleri belirle
        ch_seviye = self.seviye_al("Belediye_Binasi")
        
        # Öncelik 1: CH + 1 Gereksinimleri
        kuyruk_ch_1 = self.yukseltme_kuyrugu_olustur(hedef_ch=ch_seviye + 1)
        
        # Öncelik 2: Akademi (Mevcut CH seviyesine kadar)
        akademi_hedef = []
        if self.seviye_al("Akademi") < ch_seviye:
            akademi_hedef = [("Akademi", ch_seviye)]
            
        # Öncelik 3: İttifak Merkezi (Mevcut CH seviyesine kadar)
        ittifak_hedef = []
        if self.seviye_al("Ittifak_Merkezi") < ch_seviye:
            ittifak_hedef = [("Ittifak_Merkezi", ch_seviye)]
            
        # Öncelik 4: CH + 2 Gereksinimleri (Gelecek planlama)
        kuyruk_ch_2 = self.yukseltme_kuyrugu_olustur(hedef_ch=ch_seviye + 2)
        
        # Öncelik 5: CH + 3 Gereksinimleri (Daha ileri gelecek planlama)
        kuyruk_ch_3 = self.yukseltme_kuyrugu_olustur(hedef_ch=ch_seviye + 3)

        tum_kuyruklar = [
            ("CH+1 Gereksinimleri", kuyruk_ch_1),
            ("Akademi (Yedek)", akademi_hedef),
            ("İttifak Merkezi (Yedek)", ittifak_hedef),
            ("CH+2 Hazırlığı", kuyruk_ch_2),
            ("CH+3 Hazırlığı", kuyruk_ch_3)
        ]

        denenen_binalar = set()

        for isim, kuyruk in tum_kuyruklar:
            if not kuyruk: continue
            if self.stop_kontrol(): return False

            self.log(f"📋 {isim} işleniyor ({len(kuyruk)} bina)...", "SİSTEM")

            # 3. Kuyruktaki uygun binaları yükseltmeye çalış
            for bina_adi, hedef_seviye, *_ in kuyruk:
                if self.stop_kontrol(): return False
                
                if bina_adi in denenen_binalar: continue
                denenen_binalar.add(bina_adi)
                
                koord = self.bina_koordinatlari.get(bina_adi, (0, 0))
                if koord == (0, 0): continue

                mevcut = self.seviye_al(bina_adi)
                self.log(f"🔨 {bina_adi} deneniyor (Mevcut: {mevcut} → Hedef: {hedef_seviye})", "EYLEM")
                
                self.kamera_sabitle()
                self.eller.insansi_tikla(merkez_x=koord[0], merkez_y=koord[1])
                rastgele_bekle(1.5, 2.0)

                # Kaynak veya asker toplama binalarında ilk tıklama sadece toplamayı yapabilir.
                # Bu yüzden kamerayı sıfırlayıp (haritaya çık-gir yapıp) tekrar tıklıyoruz.
                toplanabilir_binalar = ["Tas_Ocagi", "Ciftlik", "Kereste_Fabrikasi", "Altin_Madeni", 
                                       "Kisla", "Okculuk_Alani", "Ahir", "Kusatma_Atolyesi", "Taverna", "Hastane"]
                if bina_adi in toplanabilir_binalar:
                    self.log(f"🧹 {bina_adi} toplama ihtimaline karşı kamera sıfırlanıp tekrar tıklanıyor...", "EYLEM")
                    self.kamera_sabitle()
                    self.eller.insansi_tikla(merkez_x=koord[0], merkez_y=koord[1])
                    rastgele_bekle(1.5, 2.0)

                # Yeşil yükseltme oku var mı?
                yukselt_oku = self.goz.ekranda_resim_bul("yukseltme_oku.png", threshold=0.85)
                if not yukselt_oku:
                    self.log(f"{bina_adi}: Yükseltme oku yok, atlanıyor.", "UYARI")
                    self.bosa_tikla()
                    continue

                self.eller.insansi_tikla(merkez_x=yukselt_oku["x"], merkez_y=yukselt_oku["y"])
                rastgele_bekle(2.0, 2.5)

                # Mavi yükselt butonu var mı?
                mavi_buton = self.goz.ekranda_resim_bul("mavi_yukselt_butonu.png", threshold=0.90)
                if mavi_buton:
                    self.log(f"🎉 {bina_adi} yükseltilebilir! İnşaat başlatılıyor...", "BAŞARILI")
                    self.eller.insansi_tikla(merkez_x=mavi_buton["x"], merkez_y=mavi_buton["y"])
                    rastgele_bekle(2.0, 3.0)

                    # Hata kontrolleri (Sıra dolu / Kaynak yetersiz)
                    if self.goz.ekranda_resim_bul("hizlandir_butonu.png", threshold=0.7):
                        self.log("İnşaat sırası dolu. İşlem iptal.", "UYARI")
                        self.kapat_ve_resetle()
                        return False
                    
                    if self.goz.ekranda_resim_bul("kaynaklari_sec_butonu.png", threshold=0.7):
                        self.log("Kaynak yetersiz! Kaynak paketleri kullanılmaya çalışılıyor...", "EYLEM")
                        kaynak_saglanacak = self._kaynak_paketlerini_kullan()
                        if kaynak_saglanacak:
                            # Kaynaklar sağlandı, çarpıya basıp yükseltmeyi tekrar dene
                            carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.7)
                            if carpi:
                                self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                                rastgele_bekle(1.5, 2.0)
                            # Yükselt butonuna tekrar bas
                            mavi_buton2 = self.goz.ekranda_resim_bul("mavi_yukselt_butonu.png", threshold=0.90)
                            if mavi_buton2:
                                self.eller.insansi_tikla(merkez_x=mavi_buton2["x"], merkez_y=mavi_buton2["y"])
                                rastgele_bekle(2.0, 3.0)
                                # Tekrar kaynak kontrolü
                                if self.goz.ekranda_resim_bul("kaynaklari_sec_butonu.png", threshold=0.7):
                                    self.log("Kaynak paketleri yeterli olmadı. İşlem iptal.", "UYARI")
                                    self.kapat_ve_resetle()
                                    return False
                            else:
                                self.log("Yükselt butonu tekrar bulunamadı.", "UYARI")
                                self.kapat_ve_resetle()
                                return False
                        else:
                            # Kaynak paketleri yetersiz, çık
                            self.log("Kaynak paketleri yetersiz. İşlem iptal.", "UYARI")
                            # İlk çarpı: kaynak seçim ekranını kapat
                            carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.7)
                            if carpi:
                                self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                                rastgele_bekle(1.0, 1.5)
                            # İkinci çarpı: bina menüsünü kapat
                            carpi2 = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.7)
                            if carpi2:
                                self.eller.insansi_tikla(merkez_x=carpi2["x"], merkez_y=carpi2["y"])
                                rastgele_bekle(1.0, 1.5)
                            return False

                    self.insaat_kaydet(bina_adi)
                    rastgele_bekle(1.5, 2.0)
                    
                    # Kamerayı sıfırla (haritaya çık → şehre dön) ki koordinatlar doğru olsun
                    self.log(f"🎥 Kamera sıfırlanıyor (yardım tıklaması için)...", "EYLEM")
                    self.kamera_sabitle()
                    
                    self.log(f"🤝 Yardım istemek için {bina_adi} üzerine tekrar tıklanıyor...", "EYLEM")
                    self.eller.insansi_tikla(merkez_x=koord[0], merkez_y=koord[1])
                    rastgele_bekle(1.5, 2.0)
                    
                    yardim = self.goz.ekranda_resim_bul("yardim_butonu.png", threshold=0.7)
                    if yardim:
                        self.eller.insansi_tikla(merkez_x=yardim["x"], merkez_y=yardim["y"])
                        rastgele_bekle(0.5, 1.0)
                        # Garanti tıklaması (yardım butonuna bazen 2 kez basmak gerekebilir veya ilkini kaçırabilir)
                        self.eller.insansi_tikla(merkez_x=yardim["x"], merkez_y=yardim["y"])
                        rastgele_bekle(1.0, 1.5)

                    return True
                else:
                    self.log(f"{bina_adi}: Mavi buton yok (gereksinim karşılanmamış).", "UYARI")
                    kapat_koord = self.goz.ekranda_resim_bul("kapat_butonu.png")
                    if kapat_koord:
                        self.eller.insansi_tikla(merkez_x=kapat_koord["x"], merkez_y=kapat_koord["y"])
                    else:
                        self.bosa_tikla()
                    rastgele_bekle(1.0, 1.5)

        self.log("Kuyruklardaki hiçbir bina şu an yükseltilemiyor.", "BİLGİ")
        return False


    # ============================================================
    # YARDIMCI FONKSİYONLAR
    # ============================================================
    def menuyu_kapat(self):
        kapat_koord = self.goz.ekranda_resim_bul("kapat_butonu.png")
        if kapat_koord:
            self.log("Menü kapatılıyor...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=kapat_koord["x"], merkez_y=kapat_koord["y"])
        rastgele_bekle(1.0, 1.5)

    def _kaynak_paketlerini_kullan(self):
        """Kaynak yetersiz olduğunda kaynak paketlerini kullanmaya çalışır.
        
        Akış:
        1. Kaynakları seç butonuna tıkla
        2. Kullan butonuna tıkla
        3. Kaynak X butonuna tıkla
        4. Kaynak yeşil kontrolü yap
        5. Yeşil yoksa başka kullan butonu ara, tekrarla
        6. Yeşil varsa True, yoksa False döndür
        """
        # 1. Kaynakları seç butonuna tıkla
        kaynak_sec = self.goz.ekranda_resim_bul("kaynaklari_sec_butonu.png", threshold=0.7)
        if kaynak_sec:
            self.eller.insansi_tikla(merkez_x=kaynak_sec["x"], merkez_y=kaynak_sec["y"])
            rastgele_bekle(1.5, 2.0)
        else:
            self.log("Kaynakları seç butonu bulunamadı.", "UYARI")
            return False

        # 2-5. Kullan döngüsü (Birden fazla kaynak tipi eksik olabilir)
        max_deneme = 4  # En fazla 4 farklı kaynak tipi denenebilir
        for deneme in range(max_deneme):
            if self.stop_kontrol(): return False

            # Kullan butonunu bul ve tıkla
            kullan = self.goz.ekranda_resim_bul("kullan_butonu.png", threshold=0.7)
            if not kullan:
                self.log(f"Kullan butonu bulunamadı (Deneme {deneme+1}).", "UYARI")
                break

            self.log(f"Kullan butonuna tıklanıyor (Deneme {deneme+1})...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=kullan["x"], merkez_y=kullan["y"])
            rastgele_bekle(1.0, 1.5)

            # Kaynak X butonuna tıkla (kaynağı uygula/onayla)
            kaynak_x = self.goz.ekranda_resim_bul("kaynak_x_butonu.png", threshold=0.7)
            if kaynak_x:
                self.eller.insansi_tikla(merkez_x=kaynak_x["x"], merkez_y=kaynak_x["y"])
                rastgele_bekle(1.0, 1.5)

            # Kaynak yeşil kontrolü (yeterli hale geldi mi?)
            yesil = self.goz.ekranda_resim_bul("kaynak_yesil.png", threshold=0.7)
            if yesil:
                self.log("✅ Kaynak paketleri ile gereksinim karşılandı!", "BAŞARILI")
                return True
            else:
                self.log(f"Kaynak hala yetersiz, başka paket aranıyor... (Deneme {deneme+1})", "EYLEM")
                # Bir sonraki kullan butonunu aramak için devam et

        # Tüm denemelerden sonra hala yeşil yoksa başarısız
        self.log("Tüm kaynak paketleri denendi, hala yetersiz.", "UYARI")
        return False

    def kapat_ve_resetle(self):
        """
        Ekranda ne kadar çarpı varsa hepsine tıklar, sonra haritaya çıkıp şehre geri döner.
        """
        import random
        self.log("Açık menüler temizleniyor...", "EYLEM")
        for _ in range(3):
            carpi = self.goz.ekranda_resim_bul("carpi_butonu.png", threshold=0.7)
            if carpi:
                self.eller.insansi_tikla(merkez_x=carpi["x"], merkez_y=carpi["y"])
                rastgele_bekle(1.0, 1.5)
            else:
                break
        
        self.log("Kamera sıfırlanıyor...", "GİZLİ")
        if not self.goz.sehirde_miyim():
            # Haritadaysak sadece şehre dönmek kamerayı sıfırlar
            self.eller.insansi_tikla(80, 980, genislik=35, yukseklik=35)
            rastgele_bekle(2.0, 2.5, bilgi_ver=False)
        else:
            # Şehirdeysek haritaya çık, sonra tekrar şehre dön
            self.eller.insansi_tikla(80, 980, genislik=35, yukseklik=35)
            rastgele_bekle(2.0, 2.5, bilgi_ver=False)
            self.eller.insansi_tikla(80, 980, genislik=35, yukseklik=35)
            rastgele_bekle(2.0, 2.5, bilgi_ver=False)
            
        # Son bir kontrol, başarısızsa garanti dönüş yap
        if not self.goz.sehirde_miyim():
            from utils.navigation import sehre_don_garanti
            sehre_don_garanti(self.eller, self.goz, self.log)

    def bosa_tikla(self):
        import random
        # Ekranın ortasına değil, güvenli bir köşeye tıkla ki başka bir bina açılmasın
        random_x = random.randint(50, 150)
        random_y = random.randint(150, 250)
        self.eller.insansi_tikla(random_x, random_y)
        rastgele_bekle(0.5, 1.0)

    def kamera_sabitle(self):
        """Kamerayı resetlemek için harita/şehir butonuna duruma göre tıklar."""
        self.log("Kamera sabitleniyor...", "GİZLİ")
        
        # Eğer şehirde olduğumuzu doğrulayamıyorsak (örneğin bir menü açıksa) önce garanti dönüş yap!
        if not self.goz.sehirde_miyim():
            self.log("Kamera sabitleme öncesi menüler kontrol ediliyor...", "GİZLİ")
            from utils.navigation import sehre_don_garanti
            sehre_don_garanti(self.eller, self.goz, self.log)
            
        # Garanti dönüş sonrası veya zaten şehirdeysek, kamerayı merkeze oturtmak için haritaya çık-gir yap
        if self.goz.sehirde_miyim():
            self.eller.insansi_tikla(80, 980, genislik=35, yukseklik=35) # Haritaya çık
            rastgele_bekle(3.5, 4.5, bilgi_ver=False)
            
            self.eller.insansi_tikla(80, 980, genislik=35, yukseklik=35) # Şehre dön
            rastgele_bekle(3.5, 4.5, bilgi_ver=False)
        else:
            self.log("Kamera sabitleme BAŞARISIZ: Garanti dönüşe rağmen şehir bulunamadı!", "HATA")

    # ============================================================
    # OTOMATİK SEVİYE TESPİTİ (TÜM ŞEHİR)
    # ============================================================
    def seviyeleri_otomatik_tara(self):
        """
        Koordinatları bilinen tüm binaları sırayla gezer, 
        menülerini açar ve seviyelerini OCR ile tespit eder.
        """
        self.log("🚀 TÜM ŞEHİR TARAMA PROTOKOLÜ BAŞLATILDI", "SİSTEM")
        
        basarili_binalar = 0
        toplam_binalar = len(self.bina_koordinatlari)
        
        for i, (bina_adi, koord) in enumerate(self.bina_koordinatlari.items(), 1):
            if self.stop_kontrol(): break
            
            self.log(f"🔍 Tarama: {bina_adi} ({i}/{toplam_binalar})...", "EYLEM")
            
            # 1. Kamerayı sabitle (Her bina öncesi merkeze alalım ki koordinat şaşmasın)
            self.kamera_sabitle()
            
            # 2. Binaya tıkla
            self.eller.insansi_tikla(merkez_x=koord[0], merkez_y=koord[1])
            rastgele_bekle(1.5, 2.0)
            
            # 3. Yükseltme okunu bul ve tıkla (Seviye ekranına girmek için)
            # Threshold düşürüldü (0.7 -> 0.65) ve eğitim olan binalarda okunmaması normaldir
            yukselt_oku = self.goz.ekranda_resim_bul("yukseltme_oku.png", threshold=0.65)
            if not yukselt_oku:
                self.log(f"  ⚠️ {bina_adi}: Yükseltme oku bulunamadı (Eğitim var veya menü kapalı), atlanıyor.", "UYARI")
                self.bosa_tikla()
                continue
                
            self.eller.insansi_tikla(merkez_x=yukselt_oku["x"], merkez_y=yukselt_oku["y"])
            rastgele_bekle(2.5, 3.0) # Bekleme süresi artırıldı (Animasyonlar için)
            
            # 4. OCR ile seviyeyi oku
            text = self.goz.bolgesel_yazi_oku(450, 250, 1450, 450, lang='tur')
            text_lower = text.lower()
            
            # --- GELİŞMİŞ AYRIŞTIRMA (Wildcard & Numerik Düzeltme) ---
            # 1. Seviye/Saviye/Seniye/Sayer gibi tüm bozulmaları yakala
            # Regex: s veya 5 ile başla, e ile bit, arada 1-6 harf olsun
            m = re.search(r'[s5][a-zşğüçı]{1,6}e\s*(\d{1,3})', text_lower)
            
            # 2. Fallback: "Seviye" kelimesi hiç okunamazsa ama "16 > 17" yapısı varsa
            if not m:
                m = re.search(r'(\d{1,2})\s*[\>\*x]\s*(\d{1,2})', text_lower)
            
            if m:
                ham_rakam = m.group(1)
                # 3. Sayı düzeltme (Örn: 168 aslında 16+'dır, Tesseract bazen yanındaki ikonu 8 gibi okur)
                if len(ham_rakam) >= 3 and ham_rakam.startswith(('1', '2')):
                    seviye = int(ham_rakam[:2])
                else:
                    seviye = int(ham_rakam)
                
                if 0 < seviye <= 25:
                    self.state["seviyeler"][bina_adi] = seviye
                    self.log(f"  👉 TESPİT: {bina_adi} -> {seviye}", "BAŞARILI")
                    basarili_binalar += 1
                else:
                    self.log(f"  ❌ {bina_adi}: Geçersiz seviye ({seviye})", "UYARI")
            else:
                self.log(f"  ❌ {bina_adi}: Seviye tespiti başarısız.", "UYARI")
                self.log(f"  (Ham OCR: {text.strip()[:60]}...)", "GİZLİ")
            
            # 5. Kapat ve temizle
            self.menuyu_kapat()
            self.bosa_tikla()
            rastgele_bekle(0.5, 1.0)

        # Sonuçları kaydet
        if basarili_binalar > 0:
            self.state_kaydet()
            self.log(f"✅ Tarama bitti. {basarili_binalar} binanın seviyesi güncellendi.", "BAŞARILI")
        else:
            self.log("⚠️ Hiçbir binanın seviyesi güncellenemedi.", "UYARI")
            
        return basarili_binalar > 0

