from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, insansi_bekle
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
import time
import json
import os
from datetime import datetime
import re

# Bina Editörü (GUI) anahtarı -> dahili bina adı
GUI_BINA_ANAHTARLARI = {
    "belediye": "Belediye_Binasi", "duvar": "Duvar", "taverna": "Taverna",
    "tas_ocagi": "Tas_Ocagi", "hastane": "Hastane", "kisla": "Kisla",
    "ciftlik": "Ciftlik", "kesif_kampi": "Kesif_Kampi", "depo": "Depo",
    "ittifak": "Ittifak_Merkezi", "akademi": "Akademi", "okculuk": "Okculuk_Alani",
    "kereste": "Kereste_Fabrikasi", "ticaret": "Ticaret_Merkezi", "altin": "Altin_Madeni",
    "ahir": "Ahir", "suvari": "Ahir", "kusatma": "Kusatma_Atolyesi",
}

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
                if gk in gui_map and any(val):  # [0,0] = ayarlanmamış (aynı binanın diğer anahtarını ezmesin)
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
                        if gk in gui_map and any(val):  # [0,0] = ayarlanmamış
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
        # Karakterin kendi bina koordinatları (Bina Editörü'nde resimden seçilir; her şehrin düzeni farklı)
        # port ayarlarını ezer. Anahtarlar GUI adlarıdır (belediye, kisla...).
        for ad, k in (self.state.get("bina_koordinatlari") or {}).items():
            if k and any(k):
                self.bina_koordinatlari[GUI_BINA_ANAHTARLARI.get(ad, ad)] = tuple(k)

        # Bina adı eşleştirme sözlüğü (OCR -> Dahili Anahtar)
        self.bina_adi_haritasi = {
            "belediye": "Belediye_Binasi",
            "sur": "Duvar",
            "duvar": "Duvar",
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
            "tarla": "Ciftlik",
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

    def _yukseltme_suresi_oku(self, mavi_buton):
        """Mavi 'Yükselt' butonunun içindeki süreyi okur ("1 g 2 sa", "21 dk 3 sn", "02:03:04"). Saniye ya da None."""
        mx, my = mavi_buton["x"], mavi_buton["y"]
        for deneme in range(2):
            metin = self.goz.bolgesel_yazi_oku(mx - 50, my + 24, mx + 150, my + 66, lang='tur') or ""
            sure = self.sure_metnini_coz(metin)
            if sure:
                self.log(f"⏱️ Yükseltme süresi: {metin.strip()} ({sure // 60} dk)", "BİLGİ")
                return sure
            if deneme == 0:
                self.goz.ekran_goruntusu_al(force=True)
        self.log(f"Yükseltme süresi okunamadı (Ham OCR: {metin.strip()[:30]})", "UYARI")
        return None

    @staticmethod
    def sure_metnini_coz(metin):
        """'2g8sa', '21dk3sn', '1 g 02:03:04' gibi süre yazısını saniyeye çevirir (okunamazsa None)."""
        t = metin.lower().replace(" ", "")
        t = re.sub(r'[oO]', '0', t)
        # OCR birimden önceki 1'i harf okuyabiliyor ("idk15sn" = 1dk15sn)
        t = re.sub(r'(?<!\d)[il|!](?=(sa|sn|dk|g)(?![a-zçğıöşü]))', '1', t)
        toplam = 0
        m = re.search(r'(\d{1,2}):(\d{2}):(\d{2})', t)
        if m:
            toplam += int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            t = t[:m.start()] + t[m.end():]
        carpanlar = {"g": 86400, "sa": 3600, "dk": 60, "sn": 1}
        for sayi, birim in re.findall(r'(\d{1,3})(sa|sn|dk|g)', t):
            toplam += int(sayi) * carpanlar[birim]
        return toplam if toplam > 0 else None

    def _aktif_insaatlar(self):
        """Botun başlattığı ve hâlâ sürmekte olan inşaatlar: [{"bina", "bitis"}] (bitenler ayıklanır)."""
        simdi = time.time()
        return [i for i in self.state.get("insaatlar", []) if i.get("bitis", 0) > simdi]

    def _insaat_bitisini_kaydet(self, bina_adi, sure_sn):
        """İnşaatın bitiş zamanını (süre + 5-10 dk rastgele pay) bu inşaatçı için kaydeder."""
        if not sure_sn:
            return
        import random
        pay = random.randint(20, 60)  # boşa bekleme yok: bitişin hemen ardından
        bitis = time.time() + sure_sn + pay
        self.state["insaatlar"] = self._aktif_insaatlar() + [{"bina": bina_adi, "bitis": bitis}]
        if self.state.get("aktif_insaat"):
            self.state["aktif_insaat"]["bitis"] = datetime.fromtimestamp(bitis).strftime("%Y-%m-%d %H:%M:%S")
        self.state_kaydet()
        self.log(f"🕒 {bina_adi} inşaatı ~{sure_sn // 60} dk sürecek, inşaatçı "
                 f"{datetime.fromtimestamp(bitis).strftime('%H:%M')}'de boşalmış sayılacak (+{pay} sn pay).", "BİLGİ")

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

    def baslat(self, max_insaatci=2):
        """
        Boş inşaatçı kaldıkça (en fazla max_insaatci kez) yükseltme başlatır.
        Sonra bir sonraki kontrol zamanını kaydeder:
        - Tüm inşaatçılar doluysa: botun bildiği inşaatlardan ilk biteninin zamanı
        - Boş inşaatçı kaldı ama yükseltilecek bina yoksa / süre bilinmiyorsa: None (normal bina beklemesi)
        """
        self.log("═══ BİNA YÜKSELTME PROTOKOLÜ BAŞLADI ═══")
        self.state["insaatlar"] = self._aktif_insaatlar()
        self.state.pop("insaat_bitis", None)

        baslatilan = 0
        self.insaatcilar_dolu = False
        for _ in range(max_insaatci):
            if self.stop_kontrol(): break
            if not self._tek_yukseltme():
                break
            baslatilan += 1
            if baslatilan < max_insaatci:
                self.log("Diğer inşaatçı boş mu diye bakılıyor...", "EYLEM")

        if baslatilan >= max_insaatci:
            self.insaatcilar_dolu = True  # Tüm inşaatçılara iş verildi

        aktif = self._aktif_insaatlar()
        self.state["insaatlar"] = aktif
        if self.insaatcilar_dolu and aktif:
            sonraki = min(i["bitis"] for i in aktif)
            self.state["insaat_sonraki_kontrol"] = sonraki
            self.log(f"👷 Tüm inşaatçılar meşgul. İlk boşalacak inşaatçı için "
                     f"{datetime.fromtimestamp(sonraki).strftime('%H:%M')}'de tekrar bakılacak.", "BİLGİ")
        else:
            self.state["insaat_sonraki_kontrol"] = None
        self.state_kaydet()
        return baslatilan > 0

    def _tek_yukseltme(self):
        """Boş bir inşaatçıyla tek bir yükseltme başlatmayı dener (başladıysa True)."""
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

            bos_insaat_koord = self.goz.ekranda_resim_bul("bos_insaat.png", threshold=0.8, force=True)  # Q menüsü yeni açıldı: önbellekteki eski görüntüye bakma
            if not bos_insaat_koord:
                self.log("Tüm inşaatçılar meşgul. Yükseltme atlanıyor.", "BİLGİ")
                self.insaatcilar_dolu = True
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

        # Önce Belediye Binası doğrudan denenir: gereksinim tablosu oyunla her zaman uyuşmuyor (ör. CH 11 için
        # tablo Kışla 10 istiyordu, oyun istemedi). Oyun mavi Yükselt düğmesini gösterirse yükseltilir,
        # göstermezse ("gereksinim karşılanmamış") tablodaki zincire geçilir.
        ch_dogrudan = []
        if ch_seviye < 25 and kuyruk_ch_1 != [("Belediye_Binasi", ch_seviye + 1, ch_seviye)]:
            ch_dogrudan = [("Belediye_Binasi", ch_seviye + 1)]

        tum_kuyruklar = [
            ("Belediye Binası (doğrudan)", ch_dogrudan),
            ("CH+1 Gereksinimleri", kuyruk_ch_1),
            ("Akademi (Yedek)", akademi_hedef),
            ("İttifak Merkezi (Yedek)", ittifak_hedef),
            ("CH+2 Hazırlığı", kuyruk_ch_2),
            ("CH+3 Hazırlığı", kuyruk_ch_3)
        ]

        denenen_binalar = {i["bina"] for i in self._aktif_insaatlar()}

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
                
                nokta = self._binaya_dokun(koord)
                if not nokta:
                    self.log(f"⚠️ {bina_adi}: binaya kaydırılamadı, atlanıyor.", "UYARI")
                    continue

                # Kaynak veya asker toplama binalarında ilk tıklama sadece toplamayı yapabilir.
                # Bu yüzden kamerayı sıfırlayıp (haritaya çık-gir yapıp) tekrar tıklıyoruz.
                toplanabilir_binalar = ["Tas_Ocagi", "Ciftlik", "Kereste_Fabrikasi", "Altin_Madeni", 
                                       "Kisla", "Okculuk_Alani", "Ahir", "Kusatma_Atolyesi", "Taverna", "Hastane"]
                if bina_adi in toplanabilir_binalar:
                    self.log(f"🧹 {bina_adi} toplama ihtimaline karşı kamera sıfırlanıp tekrar tıklanıyor...", "EYLEM")
                    nokta = self._binaya_dokun(koord) or nokta

                # Doğru binaya mı tıklandı? (Şehir düzeni karakterden karaktere farklı; koordinat başka binaya denk gelebilir)
                okunan_bina, okunan_seviye, ham_isim = self._seritten_seviye_oku(nokta[0], nokta[1])
                if okunan_bina != bina_adi:
                    # Nokta etkinlik ikonu / kaynak balonu altında kalmış olabilir: çevresini dene
                    okunan_bina, okunan_seviye, ham_isim = self._cevresini_dene(bina_adi, koord, okunan_bina, okunan_seviye, ham_isim)
                if okunan_bina != bina_adi:
                    if okunan_bina:
                        self.log(f"⚠️ {bina_adi} koordinatı '{ham_isim}' binasına denk geliyor, yükseltilmeden atlanıyor.", "UYARI")
                        if okunan_seviye:
                            self.state["seviyeler"][okunan_bina] = okunan_seviye
                    else:
                        self.log(f"⚠️ {bina_adi}: Tıklanan yerin bina adı okunamadı, yanlış binayı yükseltmemek için atlanıyor.", "UYARI")
                    self.bosa_tikla()
                    continue
                if okunan_seviye and okunan_seviye != mevcut:
                    self.log(f"{bina_adi} seviyesi kayıtta {mevcut}, oyunda {okunan_seviye}; kayıt düzeltildi.", "BİLGİ")
                    self.state["seviyeler"][bina_adi] = okunan_seviye
                    self.state_kaydet()
                    if okunan_seviye >= hedef_seviye:
                        self.bosa_tikla()
                        continue

                # Yeşil yükseltme oku var mı?
                yukselt_oku = self.goz.ekranda_resim_bul("yukseltme_oku.png", threshold=0.80)
                if not yukselt_oku:
                    self.log(f"{bina_adi}: Yükseltme oku yok, atlanıyor.", "UYARI")
                    self.bosa_tikla()
                    continue

                self.eller.insansi_tikla(merkez_x=yukselt_oku["x"], merkez_y=yukselt_oku["y"])
                rastgele_bekle(2.0, 2.5)

                # Mavi yükselt butonu var mı?
                mavi_buton = self.goz.ekranda_resim_bul("mavi_yukselt_butonu.png", threshold=0.90)
                if mavi_buton:
                    # Yükseltme süresi butonun içinde yazar ("21 dk 3 sn"); basmadan önce oku
                    yukseltme_suresi = self._yukseltme_suresi_oku(mavi_buton)
                    self.log(f"🎉 {bina_adi} yükseltilebilir! İnşaat başlatılıyor...", "BAŞARILI")
                    self.eller.insansi_tikla(merkez_x=mavi_buton["x"], merkez_y=mavi_buton["y"])
                    rastgele_bekle(2.0, 3.0)

                    # Hata kontrolleri (Sıra dolu / Kaynak yetersiz)
                    if self.goz.ekranda_resim_bul("hizlandir_butonu.png", threshold=0.7):
                        self.log("İnşaat sırası dolu. İşlem iptal.", "UYARI")
                        self.insaatcilar_dolu = True
                        self.kapat_ve_resetle()
                        return False
                    
                    if self.goz.ekranda_resim_bul("kaynaklari_sec_butonu.png", threshold=0.7, force=True):
                        from utils.kaynak_paketi import kaynak_eksikse_tamamla

                        def yukselt_tekrar():
                            m = self.goz.ekranda_resim_bul("mavi_yukselt_butonu.png", threshold=0.90, force=True)
                            if not m:
                                return False
                            self.log("Kaynak tamamlandı, Yükselt'e tekrar basılıyor...", "EYLEM")
                            self.eller.insansi_tikla(merkez_x=m["x"], merkez_y=m["y"])
                            return True

                        if not kaynak_eksikse_tamamla(self.goz, self.eller, self.log, yukselt_tekrar):
                            self.log("Kaynak tamamlanamadı. İşlem iptal.", "UYARI")
                            self.kapat_ve_resetle()
                            return False
                        rastgele_bekle(1.0, 1.5)
                        if self.goz.ekranda_resim_bul("mavi_yukselt_butonu.png", threshold=0.90, force=True):
                            self.log("Yükseltme penceresi hâlâ açık, inşaat başlamadı. İşlem iptal.", "UYARI")
                            self.kapat_ve_resetle()
                            return False

                    self.insaat_kaydet(bina_adi)
                    self._insaat_bitisini_kaydet(bina_adi, yukseltme_suresi)
                    rastgele_bekle(1.5, 2.0)
                    
                    # Kamerayı sıfırla (haritaya çık → şehre dön) ki koordinatlar doğru olsun
                    self.log(f"🎥 Kamera sıfırlanıyor (yardım tıklaması için)...", "EYLEM")
                    self.log(f"🤝 Yardım istemek için {bina_adi} üzerine tekrar tıklanıyor...", "EYLEM")
                    self._binaya_dokun(koord)
                    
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
                    self.menuyu_kapat()

        self.log("Kuyruklardaki hiçbir bina şu an yükseltilemiyor.", "BİLGİ")
        return False


    # ============================================================
    # YARDIMCI FONKSİYONLAR
    # ============================================================
    def _cevresini_dene(self, bina_adi, koord, okunan_bina, okunan_seviye, ham_isim):
        """Kayıtlı nokta binayı seçmediyse (ikon/balon/başka bina) çevresindeki noktaları dener."""
        from utils.navigation import sehre_don_garanti
        for dx, dy in ((0, 40), (-45, 15), (45, 15), (0, -35), (0, 75)):
            if self.stop_kontrol():
                break
            # Önceki tıklama pencere açtıysa kapat, seçimi bırakmak için kamerayı sıfırla
            if not self.goz.sehirde_miyim():
                sehre_don_garanti(self.eller, self.goz, self.log)
            self.log(f"{bina_adi}: kayıtlı nokta tutmadı ('{ham_isim or 'şerit yok'}'), "
                     f"({koord[0] + dx},{koord[1] + dy}) deneniyor...", "EYLEM")
            nokta = self._binaya_dokun((koord[0] + dx, koord[1] + dy), genislik=8)
            if not nokta:
                continue
            okunan_bina, okunan_seviye, ham_isim = self._seritten_seviye_oku(nokta[0], nokta[1])
            if okunan_bina == bina_adi:
                break
        return okunan_bina, okunan_seviye, ham_isim

    def _binaya_dokun(self, koord, genislik=None):
        """Kamerayı sabitleyip binaya dokunur. Koordinat şehir haritasındaki gibi kanonik görünüme göredir;
        nokta ekranın güvenli bölgesinde değilse (kenarda ya da ekran dışında) kamera binayı ortaya getirecek
        kadar kaydırılır ve kayma ölçülür. Dönüş: dokunulan ekran noktası ya da kaydırılamadıysa None."""
        from utils.sehir_haritasi import SehirHaritasi, GUVENLI
        self.kamera_sabitle()
        x, y = int(koord[0]), int(koord[1])
        gx1, gy1, gx2, gy2 = GUVENLI
        if not (gx1 <= x <= gx2 and gy1 <= y <= gy2):
            # En az kaydırma: binayı ortaya değil, güvenli bölgenin 90 px içine getirecek kadar (oyun kamerayı
            # yatayda ~+370/-320 px'ten öteye bırakmıyor; aşılırsa dokununca geri çekip dokunuşu kaçırıyor)
            hx = (gx1 + 90 - x) if x < gx1 + 90 else ((gx2 - 90 - x) if x > gx2 - 90 else 0)
            hy = (gy1 + 90 - y) if y < gy1 + 90 else ((gy2 - 90 - y) if y > gy2 - 90 else 0)
            harita = SehirHaritasi(self.port, self.goz, self.eller, self.stop_event, log=self.log)
            img, kayma = harita.kaydir_ve_olc(self.goz.ekran_goruntusu_al(force=True), hx, hy)
            if img is None:
                return None
            x, y = x + kayma[0], y + kayma[1]
            self.log(f"Bina ekranın dışında/kenarında; kamera ({kayma[0]}, {kayma[1]}) kaydırıldı.", "GİZLİ")
        ek = {"genislik": genislik, "yukseklik": genislik} if genislik else {}
        self.eller.insansi_tikla(merkez_x=x, merkez_y=y, **ek)
        rastgele_bekle(1.5, 2.0)
        return (x, y)

    def menuyu_kapat(self):
        """Açık pencereyi kapatır: çarpı, kapat ve kapatma/ klasöründeki tüm X şablonları denenir
        (yükseltme penceresinin çarpısı kapat_butonu.png ile eşleşmiyordu)."""
        from utils.navigation import kapatma_butonu_bul
        for _ in range(2):
            kapat_koord = kapatma_butonu_bul(self.goz, threshold=0.7)
            if not kapat_koord:
                break
            self.log("Menü kapatılıyor...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=kapat_koord["x"], merkez_y=kapat_koord["y"])
            rastgele_bekle(1.0, 1.5)
        rastgele_bekle(0.5, 1.0)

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
            self._harita_sehir_dugmesine_bas()
            rastgele_bekle(2.0, 2.5, bilgi_ver=False)
        else:
            # Şehirdeysek haritaya çık, sonra tekrar şehre dön
            self._harita_sehir_dugmesine_bas()
            rastgele_bekle(2.0, 2.5, bilgi_ver=False)
            self._harita_sehir_dugmesine_bas()
            rastgele_bekle(2.0, 2.5, bilgi_ver=False)
            
        # Son bir kontrol, başarısızsa garanti dönüş yap
        if not self.goz.sehirde_miyim():
            from utils.navigation import sehre_don_garanti
            sehre_don_garanti(self.eller, self.goz, self.log)

    def bosa_tikla(self):
        """Seçili binayı / açık pencereyi bırakır. Eskiden sol üstte rastgele bir yere tıklıyordu;
        orası Q butonu ve görev paneliyle çakışıyordu. Artık açık pencere varsa çarpısıyla kapatır,
        bina seçimini ise bir sonraki kamera sabitleme (harita çık-gir) zaten kaldırır."""
        from utils.navigation import kapatma_butonu_bul
        kapat = kapatma_butonu_bul(self.goz, threshold=0.7)
        if kapat:
            self.eller.insansi_tikla(merkez_x=kapat["x"], merkez_y=kapat["y"])
        rastgele_bekle(0.5, 1.0)

    def _harita_sehir_dugmesine_bas(self):
        """Sol alttaki harita/şehir düğmesine basar: yeri ekrandan bulunur (sabit nokta yalnızca bulunamazsa)."""
        # Önbellekteki görüntü yeter: iki düğme de aynı yerde durur (fazladan ekran görüntüsü alınmaz)
        dugme = (self.goz.ekranda_resim_bul("map_butonu_new.png", threshold=0.75)
                 or self.goz.ekranda_resim_bul("sehir_butonu_new.png", threshold=0.75))
        if dugme:
            self.eller.insansi_tikla(dugme["x"], dugme["y"], genislik=dugme.get("w", 35), yukseklik=dugme.get("h", 35),
                                     iskalama=True)
        else:
            self.eller.insansi_tikla(80, 980, genislik=35, yukseklik=35)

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
            self._harita_sehir_dugmesine_bas() # Haritaya çık
            rastgele_bekle(3.5, 4.5, bilgi_ver=False)
            
            self._harita_sehir_dugmesine_bas() # Şehre dön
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
            
            # 1-2. Kamerayı sabitleyip binaya dokun (ekran dışındaysa kaydırarak)
            if not self._binaya_dokun(koord):
                continue
            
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

    # ============================================================
    # SEVİYE OKUMA (BİNAYA TIKLAYINCA ÇIKAN İSİM ŞERİDİNDEN)
    # ============================================================
    @staticmethod
    def _sade(metin):
        """Türkçe harfleri sadeleştirir (OCR bazen noktaları/kuyrukları düşürüyor)."""
        tablo = str.maketrans("ıİişŞçÇğĞöÖüÜ", "iiissccggoouu")
        return metin.translate(tablo).lower().strip()

    def _seritteki_bina_anahtari(self, isim):
        """Şeritte okunan bina adını dahili anahtara çevirir (dekorasyon vb. ise None)."""
        isim = self._sade(re.sub(r'[^A-Za-zÇçĞğİıÖöŞşÜü ]', '', isim))
        if not isim:
            return None
        # Önce birebir/başlangıç eşleşmesi (kısa adlar: "han", "sur", "ahır")
        for anahtar, ic_ad in self.bina_adi_haritasi.items():
            a = self._sade(anahtar)
            if isim == a or isim.startswith(a + " "):
                return ic_ad
        # Sonra uzun adlarda içerme ("belediye binası", "birlik merkezi"...)
        for anahtar, ic_ad in self.bina_adi_haritasi.items():
            a = self._sade(anahtar)
            if len(a) >= 5 and a in isim:
                return ic_ad
        return None

    def _isim_seridi_bul(self, ekran, x, y):
        """Tıklanan noktanın üstündeki mavi isim şeridini renkle bulur: (x, y, w, h) ya da None."""
        import cv2
        import numpy as np
        x1, y1 = max(0, x - 450), max(0, y - 500)
        x2, y2 = min(ekran.shape[1], x + 450), max(1, y - 40)
        if x2 <= x1 or y2 <= y1:
            return None
        hsv = cv2.cvtColor(ekran[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
        maske = cv2.inRange(hsv, (100, 150, 90), (115, 255, 255))
        maske = cv2.morphologyEx(maske, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        n, _, st, _ = cv2.connectedComponentsWithStats(maske)
        en_iyi = None
        for i in range(1, n):
            bx, by, bw, bh, alan = st[i]
            if 300 <= bw <= 560 and 45 <= bh <= 110 and alan > bw * bh * 0.5:
                if en_iyi is None or alan > en_iyi[4]:
                    en_iyi = (int(bx) + x1, int(by) + y1, int(bw), int(bh), int(alan))
        return en_iyi[:4] if en_iyi else None

    def _seritten_seviye_oku(self, x, y):
        """Binaya tıklandıktan sonra şeritteki adı ve 'Seviye N' yazısını okur: (bina_anahtari|None, seviye|None, ham_isim)."""
        for deneme in range(2):
            ekran = self.goz.ekran_goruntusu_al(force=True)
            if ekran is None:
                return None, None, ""
            # Önce şehir haritasının etiket okuyucusu: seviyeyi daha doğru okuyor (bu dosyadaki rakam
            # okuyucu Keresteci 5'i 9, Tarla 3'ü 4, Okçuluk 5'i 7 okuyordu)
            from utils.sehir_haritasi import SehirHaritasi
            e = SehirHaritasi(self.port, self.goz, self.eller).etiket_oku(ekran)
            if e and abs(e["x"] - x) < 500:
                anahtar = self._seritteki_bina_anahtari(e["ad"])
                if anahtar and e["seviye"] and 1 <= e["seviye"] <= 25:
                    return anahtar, e["seviye"], e["ad"]
            serit = self._isim_seridi_bul(ekran, x, y)
            if not serit:
                if deneme == 0:
                    rastgele_bekle(0.8, 1.2, bilgi_ver=False)
                    continue
                return None, None, ""
            bx, by, bw, bh = serit
            ham_isim = self.goz.bolgesel_yazi_oku(bx + 70, by + 12, bx + bw - 70, by + bh - 22, lang='tur').strip()
            cx = bx + bw // 2
            seviye = self._seritten_seviye_rakami(ekran, serit)
            if seviye is None:
                ham_seviye = self.goz.bolgesel_yazi_oku(cx - 100, by + bh - 8, cx + 100, by + bh + 32, lang='eng')
                # OCR'ın rakamlarla karıştırdığı harfleri düzelt ("Sevivel6" -> 16)
                duz = re.sub(r'[lI|!]', '1', ham_seviye).replace('O', '0').replace('o', '0')
                sayilar = [int(s) for s in re.findall(r'\d{1,2}', duz)]
                seviye = sayilar[-1] if sayilar and 1 <= sayilar[-1] <= 25 else None
            anahtar = self._seritteki_bina_anahtari(ham_isim)
            if anahtar and seviye:
                return anahtar, seviye, ham_isim
            if deneme == 0:
                rastgele_bekle(0.6, 1.0, bilgi_ver=False)
        return anahtar, seviye, ham_isim

    def _seritten_seviye_rakami(self, ekran, serit):
        """Şeridin altındaki 'Seviye N' yazısından sadece sayıyı okur (beyaz yazı maskesi + rakam OCR)."""
        import cv2
        import numpy as np
        try:
            import pytesseract
            bx, by, bw, bh = serit
            cx = bx + bw // 2
            c = ekran[max(0, by + bh - 22):by + bh + 30, max(0, cx - 120):cx + 120]
            w = cv2.inRange(cv2.cvtColor(c, cv2.COLOR_BGR2HSV), (0, 0, 150), (180, 90, 255))
            cols = np.where(w.sum(0) > 0)[0]
            if len(cols) == 0:
                return None
            # Sütun boşluklarına göre kelimelere ayır: "Seviye" ve sayı; en sağdaki kelime sayıdır
            gruplar = [[cols[0], cols[0]]]
            for cc in cols[1:]:
                if cc - gruplar[-1][1] > 7:
                    gruplar.append([cc, cc])
                else:
                    gruplar[-1][1] = cc
            if len(gruplar) < 2:
                return None
            a, b = gruplar[-1]
            d = w[:, max(0, a - 3):b + 4]
            d = cv2.resize(d, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
            d = cv2.copyMakeBorder(255 - d, 25, 25, 25, 25, cv2.BORDER_CONSTANT, value=255)
            t = pytesseract.image_to_string(d, config="--psm 7 -c tessedit_char_whitelist=0123456789")
            sayi = re.findall(r"\d{1,2}", t)
            if sayi and 1 <= int(sayi[0]) <= 25:
                return int(sayi[0])
        except Exception:
            pass
        return None

    def seviyeleri_seritten_tara(self):
        """
        Kayıtlı koordinatlardaki binalara tek tek tıklar, çıkan isim şeridinden
        bina adını ve seviyesini okuyup karakterin state dosyasına kaydeder.
        Koordinat başka bir binaya denk geliyorsa seviyeyi o binanın adına kaydeder ve uyarır.
        Dönüş: {"okunan": {bina: seviye}, "hatali": [(koordinat_adi, sebep)]}
        """
        self.log("📖 Bina seviyeleri okunuyor...", "SİSTEM")
        okunan, hatali = {}, []
        binalar = [(ad, k) for ad, k in self.bina_koordinatlari.items() if k and (k[0] or k[1])]
        if not binalar:
            self.log("Kayıtlı bina koordinatı yok.", "UYARI")
            return {"okunan": okunan, "hatali": hatali}

        self.kamera_sabitle()
        for i, (bina_adi, koord) in enumerate(binalar, 1):
            if self.stop_kontrol(): break
            x, y = int(koord[0]), int(koord[1])
            self.log(f"🔍 {bina_adi} ({i}/{len(binalar)}) okunuyor...", "EYLEM")
            from utils.sehir_haritasi import GUVENLI
            if GUVENLI[0] <= x <= GUVENLI[2] and GUVENLI[1] <= y <= GUVENLI[3]:
                self.eller.insansi_tikla(merkez_x=x, merkez_y=y, genislik=10, yukseklik=10)
                rastgele_bekle(1.5, 2.0, bilgi_ver=False)
                kaydirildi = False
            else:
                # Ekranın kenarında/dışında: kaydırıp dokun, sonra kamerayı yine sabitle
                nokta = self._binaya_dokun(koord, genislik=10)
                if not nokta:
                    hatali.append((bina_adi, "binaya kaydırılamadı"))
                    self.kamera_sabitle()
                    continue
                x, y = nokta
                kaydirildi = True

            anahtar, seviye, ham_isim = self._seritten_seviye_oku(x, y)
            if anahtar and seviye:
                okunan[anahtar] = max(seviye, okunan.get(anahtar, 0))
                self.state["seviyeler"][anahtar] = okunan[anahtar]
                if anahtar != bina_adi:
                    self.log(f"  ⚠️ {bina_adi} koordinatı '{ham_isim}' binasına denk geliyor ({anahtar} = {seviye}).", "UYARI")
                    hatali.append((bina_adi, f"{ham_isim} binasına denk geliyor"))
                else:
                    self.log(f"  👉 {bina_adi} -> Seviye {seviye}", "BAŞARILI")
                if kaydirildi:
                    self.kamera_sabitle()
                continue

            if ham_isim:
                sebep = f"'{ham_isim}' (bina değil ya da seviye okunamadı)"
            else:
                sebep = "isim şeridi çıkmadı"
            self.log(f"  ❌ {bina_adi}: {sebep}", "UYARI")
            hatali.append((bina_adi, sebep))

            # Tıklama bir pencere açtıysa (etkinlik, teklif vb.) kapat; kamerayı tekrar sabitle
            if not self.goz.sehirde_miyim():
                from utils.navigation import sehre_don_garanti
                sehre_don_garanti(self.eller, self.goz, self.log)
            self.kamera_sabitle()

        if okunan:
            self.state_kaydet()
            self.log(f"✅ {len(okunan)} binanın seviyesi kaydedildi: " +
                     ", ".join(f"{k}={v}" for k, v in okunan.items()), "BAŞARILI")
        else:
            self.log("⚠️ Hiçbir binanın seviyesi okunamadı.", "UYARI")
        if hatali:
            self.log("Koordinatı düzeltilmesi gereken binalar: " + ", ".join(a for a, _ in hatali), "UYARI")

        # Son seçimi kaldırmak için kamerayı sıfırla
        self.kamera_sabitle()
        return {"okunan": okunan, "hatali": hatali}

