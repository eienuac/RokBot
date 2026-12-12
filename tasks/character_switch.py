import os
import json
import time
import random
import cv2
from utils.logger import log_yaz
from utils.humanizer import rastgele_bekle, insansi_bekle, oynat
from vision.screen_reader import EkranOkuyucu
from core.adb_client import EmulatorBaglantisi
from utils.navigation import sehre_don_garanti

# Yükleme ekranında sabırsızca boş yere dokunma ihtimali (her 2 sn'lik bekleme turunda)
BOSA_DOKUNMA_OLASILIGI = 0.2

# Karakter listesinde yeşil tikten avatarın merkezine uzaklık; avatar şablonu 112x112
TIK_AVATAR = (85, -38)
AVATAR_YARI = 56
LISTE_UST, LISTE_ALT = 200, 955   # karakter listesinin görünen alanı (y)
# Oyundaki adıyla bulunan karakterler (yeni karakterlerin varsayılan avatarı aynı): {"dosya_adi": "OyundakiAd"}
ISIMLER_DOSYASI = "isimler.json"


class KarakterGorevi:
    def __init__(self, port, stop_event=None, goz=None, eller=None):
        self.port = str(port)
        self.stop_event = stop_event
        # Motorun mevcut bağlantıları verilirse onları kullan (her seferinde yeni ADB bağlantısı açılmasın)
        self.goz = goz if goz else EkranOkuyucu(port=self.port)
        self.eller = eller if eller else EmulatorBaglantisi(port=self.port)
        
        # Kullanıcıdan gelen koordinatlar
        self.koordinatlar = {
            "profil": (76, 59),
            "ayarlar": (1630, 900),
            "karakterler": (1385, 280)
        }
        
        self.state_dosyasi = f"character_state_{self.port}.json"
        self.template_dizini = os.path.join("vision", "templates", "karakterler")
        self.profil_koord = self.koordinatlar["profil"] # (76, 59)
        # Sol üstteki küçük profil resminin karakter başına şablonu (geçiş başarılı olunca otomatik kaydedilir)
        self.pp_dizini = os.path.join("vision", "templates", "karakter_pp")

    def log(self, mesaj, tur="GÖREV"):
        log_yaz(mesaj, tur, etiket=self.port)

    def stop_kontrol(self):
        if self.stop_event and self.stop_event.is_set():
            self.log("Durdurma sinyali (Karakter Görevi içinde), çıkılıyor...", "UYARI")
            return True
        return False

    def state_yukle(self):
        if os.path.exists(self.state_dosyasi):
            try:
                with open(self.state_dosyasi, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {"son_index": 0}

    def state_kaydet(self, index, isim):
        with open(self.state_dosyasi, 'w', encoding='utf-8') as f:
            json.dump({"son_index": index, "aktif_karakter": isim}, f)

    def pp_sablonu_kaydet(self, isim):
        """Şehir yüklendikten sonra sol üst profil resmini bu karakterin şablonu olarak kaydeder.
        (Listedeki avatar şablonları sol üstteki küçük resimle eşleşmiyor.)"""
        ekran = self.goz.ekran_goruntusu_al(force=True)
        if ekran is None: return
        x, y = self.profil_koord
        os.makedirs(self.pp_dizini, exist_ok=True)
        # Sağ üstteki kırmızı bildirim noktası dışarıda kalsın diye y-30'dan başlanır
        cv2.imwrite(os.path.join(self.pp_dizini, f"{isim}.png"), ekran[y - 30:y + 40, x - 35:x + 35])

    # ─── Oyundaki adıyla tanınan karakterler ───
    def isimler(self):
        yol = os.path.join(self.template_dizini, ISIMLER_DOSYASI)
        try:
            with open(yol, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    def isim_kaydet(self, ad, oyundaki_ad):
        d = self.isimler()
        d[ad] = oyundaki_ad
        with open(os.path.join(self.template_dizini, ISIMLER_DOSYASI), 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _sade(metin):
        return "".join(c for c in (metin or "").lower() if c.isalnum())

    def _isim_oku(self, img, cx, cy):
        """Listede avatarı (cx, cy) merkezli kartın adını okur."""
        import pytesseract
        h, w = img.shape[:2]
        r = img[max(0, cy - 75):max(0, cy - 15), min(w, cx + 95):min(w, cx + 480)]
        if r.size == 0:
            return ""
        g = cv2.cvtColor(r, cv2.COLOR_BGR2GRAY)
        g = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        _, t = cv2.threshold(g, 170, 255, cv2.THRESH_BINARY_INV)
        try:
            return pytesseract.image_to_string(t, config="--psm 7").strip()
        except Exception:
            return ""

    def _isim_uyar(self, okunan, oyundaki_ad):
        import difflib
        a, b = self._sade(okunan), self._sade(oyundaki_ad)
        return bool(a and b) and (a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.85)

    def _avatarlar(self, img, k_file, esik=0.8):
        """Listede bu avatar şablonunun göründüğü bütün yerlerin merkezleri."""
        import numpy as np
        sablon = cv2.imread(os.path.join(self.template_dizini, k_file))
        if sablon is None or img is None:
            return []
        r = cv2.matchTemplate(img, sablon, cv2.TM_CCOEFF_NORMED)
        sh, sw = sablon.shape[:2]
        merkezler = []
        for y, x in zip(*np.where(r >= esik)):
            m = (int(x) + sw // 2, int(y) + sh // 2)
            if all(abs(m[0] - a[0]) > 40 or abs(m[1] - a[1]) > 40 for a in merkezler):
                merkezler.append(m)
        return merkezler

    def _gorunende_bul(self, k_file):
        ad = os.path.splitext(k_file)[0]
        oyundaki = self.isimler().get(ad)
        if not oyundaki:
            return self.goz.ekranda_resim_bul(f"karakterler/{k_file}", threshold=0.7, force=True)
        img = self.goz.ekran_goruntusu_al(force=True)
        for cx, cy in self._avatarlar(img, k_file):
            okunan = self._isim_oku(img, cx, cy)
            if self._isim_uyar(okunan, oyundaki):
                return {"x": cx, "y": cy, "w": 112, "h": 112, "guven": 1.0}
        return None

    def _listeyi_kaydir(self, asagi=True):
        """Karakter listesini kaydırır (asagi=True: alttaki kartlar görünür)."""
        x = random.randint(880, 1040)
        y1, y2 = (random.randint(790, 840), random.randint(400, 450))
        if not asagi:
            y1, y2 = y2, y1
        self.eller.insansi_kaydir(x, y1, x + random.randint(-15, 15), y2)
        rastgele_bekle(1.2, 1.8)

    def karakter_kartini_bul(self, k_file):
        """Listede karakterin kartını bulur; görünmüyorsa listeyi aşağı, sonra yukarı kaydırıp yeniden bakar."""
        bulunan = self._gorunende_bul(k_file)
        if bulunan:
            return bulunan
        for asagi in (True, False):
            if self.stop_kontrol():
                return None
            self._listeyi_kaydir(asagi)
            bulunan = self._gorunende_bul(k_file)
            if bulunan:
                return bulunan
        return None

    def pp_ile_karakter_bul(self, ekran=None, esik=0.9):
        """Sol üst profil resmini karakter_pp şablonlarıyla karşılaştırır. Dönüş: (isim ya da None, skor).
        İki karakterin resmi aynıysa (yeni karakterler varsayılan avatarla gelir) karar verilmez: (None, skor)."""
        if not os.path.isdir(self.pp_dizini): return None, 0.0
        if ekran is None: ekran = self.goz.ekran_goruntusu_al(force=True)
        if ekran is None: return None, 0.0
        alan = ekran[0:160, 0:180]
        en_iyi, skor, ikinci = None, 0.0, 0.0
        for f in os.listdir(self.pp_dizini):
            if not f.lower().endswith(".png"): continue
            sablon = cv2.imread(os.path.join(self.pp_dizini, f))
            if sablon is None or sablon.shape[0] > alan.shape[0] or sablon.shape[1] > alan.shape[1]: continue
            s = float(cv2.matchTemplate(alan, sablon, cv2.TM_CCOEFF_NORMED).max())
            if s > skor:
                en_iyi, skor, ikinci = os.path.splitext(f)[0], s, skor
            elif s > ikinci:
                ikinci = s
        if skor >= esik and ikinci >= esik and skor - ikinci < 0.03:
            return None, skor
        return (en_iyi if skor >= esik else None), skor

    def aktif_karakter_ismini_bul(self):
        """Sol üstteki profil resmini templates içindekilerle karşılaştırır."""
        karakterler = self.karakter_listesi_al()
        if not karakterler: return None

        # Önce karakterin kendi sol üst resmi (karakter_pp) varsa onunla bak
        pp_isim, pp_skor = self.pp_ile_karakter_bul()
        if pp_isim and pp_isim in [os.path.splitext(k)[0] for k in karakterler]:
            self.log(f"Tespit edilen karakter: {pp_isim} (sol üst resim, Güven: {pp_skor:.2f})", "BAŞARILI")
            return pp_isim

        # Sol üst profil alanını kırp ve tara
        # (76, 59) civarında bir alan
        profil_alani = (self.profil_koord[0]-40, self.profil_koord[1]-40, 
                        self.profil_koord[0]+40, self.profil_koord[1]+40)
        
        self.log("Mevcut karakter profil resminden tespit edilmeye çalışılıyor...", "BİLGİ")
        
        en_iyi_match = None
        en_yuksek_skor = 0
        
        adla_bulunan = self.isimler()
        for k_file in karakterler:
            if os.path.splitext(k_file)[0] in adla_bulunan:
                continue  # aynı avatarlı yeni karakterler resimden ayırt edilemez
            match = self.goz.ekranda_resim_bul(f"karakterler/{k_file}", threshold=0.6)
            if match and match["guven"] > en_yuksek_skor:
                # Profil resmi genellikle sol üstte olur, koordinat kontrolü yapalım
                dist = ((match["x"] - self.profil_koord[0])**2 + (match["y"] - self.profil_koord[1])**2)**0.5
                if dist < 100: # Profil ikonuna yakınsa
                    en_yuksek_skor = match["guven"]
                    en_iyi_match = k_file.replace(".png", "")

        if en_iyi_match:
            self.log(f"Tespit edilen karakter: {en_iyi_match} (Güven: {en_yuksek_skor:.2f})", "BAŞARILI")
            return en_iyi_match
        
        return None

    def oynansin(self, ad):
        """Kullanıcı bu karakterin oynanmasını kapatmadıysa True (char_state -> moduller.oynansin)."""
        try:
            with open(f"char_state_{self.port}_{ad}.json", encoding="utf-8") as f:
                return json.load(f).get("moduller", {}).get("oynansin", True) is not False
        except Exception:
            return True

    def karakter_listesi_al(self):
        """vision/templates/karakterler dizinindeki .png dosyalarını döner."""
        if not os.path.exists(self.template_dizini):
            os.makedirs(self.template_dizini, exist_ok=True)
            return []
        
        dosyalar = [f for f in os.listdir(self.template_dizini) if f.lower().endswith(".png")]
        # Sıralı döngü için alfabetik sıralayalım
        return sorted(dosyalar)

    def baslat(self, hedef=None):
        """hedef: işi hazır olan karakter (verilirse önce ona geçilir), yoksa sıradaki karakter."""
        self.log("═══ KARAKTER DEĞİŞTİRME PROTOKOLÜ BAŞLADI ═══" + (f" (hedef: {hedef})" if hedef else ""), "SİSTEM")
        
        karakterler = self.karakter_listesi_al()
        if not karakterler:
            self.log("Templates/karakterler klasöründe hiç karakter .png dosyası bulunamadı!", "HATA")
            return False

        if self.stop_kontrol(): return False

        # 0. Menüleri açmadan önce, şehir ekranındayken sol üst PP'den mevcut karakteri bulalım
        mevcut_karakter = self.aktif_karakter_ismini_bul()
        state = self.state_yukle()
        
        if mevcut_karakter:
            self.log(f"Şu anki karakter PP'den tespit edildi: {mevcut_karakter}", "BİLGİ")
            aktif_karakter = mevcut_karakter
            # State'i güncelleyelim ki tutarlı olsun
            idx = 0
            for i, k_file in enumerate(karakterler):
                if os.path.splitext(k_file)[0] == mevcut_karakter:
                    idx = i
                    break
            self.state_kaydet(idx, mevcut_karakter)
        else:
            self.log("PP'den mevcut karakter tespit edilemedi, State dosyasındaki son karakter baz alınacak.", "UYARI")
            aktif_karakter = state.get("aktif_karakter")

        # Hangi index'teyiz?
        son_index = 0
        if aktif_karakter:
            for idx, k_file in enumerate(karakterler):
                isim = os.path.splitext(k_file)[0]
                if isim == aktif_karakter:
                    son_index = idx
                    break
        else:
            son_index = state.get("son_index", 0)

        # 1. Menüye giriş (Profil -> Ayarlar -> Karakterler)
        if not self._listeyi_ac():
            return False

        # Aktif karakteri listedeki yeşil tikten bul (sol üst profil resmi listedeki avatardan küçük, şablonla eşleşmiyor)
        listedeki_aktif = self.listedeki_aktif_karakter(karakterler)
        if listedeki_aktif and listedeki_aktif != aktif_karakter:
            self.log(f"Listede aktif karakter: {listedeki_aktif} (kayıtta {aktif_karakter} yazıyordu)", "BİLGİ")
            aktif_karakter = listedeki_aktif
            son_index = [os.path.splitext(k)[0] for k in karakterler].index(listedeki_aktif)
            self.state_kaydet(son_index, listedeki_aktif)

        sira = [(son_index + 1 + d) % len(karakterler) for d in range(len(karakterler))]
        adlar = [os.path.splitext(k)[0] for k in karakterler]
        # Her seferinde aynı sırayla dönülmesin (aktif karakter son denemede kalır)
        digerleri = sira[:-1]
        random.shuffle(digerleri)
        sira = digerleri + sira[-1:]
        # Oynanması kapatılan karakterlere geçilmez (aktif karakter son denemede kalır)
        sira = [i for i in sira if i == sira[-1] or self.oynansin(adlar[i])]
        if hedef in adlar and hedef != aktif_karakter and adlar.index(hedef) in sira:
            sira.remove(adlar.index(hedef))
            sira.insert(0, adlar.index(hedef))
        for sıradaki_index in sira:
            hedef_karakter_adi = os.path.splitext(karakterler[sıradaki_index])[0]
            
            # Eğer sıradaki karakter aktif karakterin kendisiyse, bunu zaten biliyoruz, es geç.
            # (Bu sadece tüm karakterlere geçiş başarısız olursa son denemede olur)
            if aktif_karakter == hedef_karakter_adi:
                self.log(f"Sıradaki karakter ({hedef_karakter_adi}) zaten şu anki aktif karakter, döngü sonlanıyor.", "BİLGİ")
                # Menüler açık kalmasın (boşa tıklama başlık çubuğuna denk gelip pencereyi kapatmıyordu)
                self.menuleri_kapat()
                # Tek karakter varsa yapılacak bir şey yok; birden fazlaysa diğerlerine geçilemedi demektir
                return len(sira) == 1

            self.log(f"Sıradaki karakter aranıyor: {hedef_karakter_adi}", "BİLGİ")
        
            # 3. Karakteri bul ve tıkla
            hedef_template = f"karakterler/{karakterler[sıradaki_index]}"
            # force=True: Açılıştaki profil resmi kontrolünde bulunamayan şablon 25 sn "yok" listesinde kalıp burada aranmıyordu
            # Yeni karakterlerin avatarı birbirinin aynı: onlar adlarıyla bulunur; görünmüyorlarsa liste kaydırılır
            bulunan = self.karakter_kartini_bul(karakterler[sıradaki_index])
            if bulunan:
                self.log(f"Karakter PP bulundu: {hedef_karakter_adi}, tıklanıyor...", "BAŞARILI")
                self.eller.insansi_tikla(merkez_x=bulunan["x"], merkez_y=bulunan["y"])
                rastgele_bekle(2.0, 3.0)
                if self.stop_kontrol(): return False

                # 4. EVET onayı
                # force=True: Önbellekteki ekran onay penceresi açılmadan önce alınmış olabiliyor (canlı testte EVET ekrandayken "çıkmadı" dedi)
                evet_butonu = self.goz.ekranda_resim_bul("karakter_evet_butonu.png", threshold=0.8, force=True)
                if evet_butonu:
                    self.log("Karakter girişi onaylanıyor (EVET)...", "EYLEM")
                    self.eller.insansi_tikla(merkez_x=evet_butonu["x"], merkez_y=evet_butonu["y"])
                    rastgele_bekle(1.5, 2.0)

                    # Tıklama tutmadıysa onay penceresi açık kalır ve karakter değişmez:
                    # kayıt yeni karaktere geçmesin (yoksa bot yanlış karakterin ayarlarıyla çalışıyor)
                    if self.goz.ekranda_resim_bul("karakter_evet_butonu.png", threshold=0.8, force=True):
                        self.log("EVET tıklaması tutmadı, tekrar basılıyor...", "UYARI")
                        self.eller.insansi_tikla(merkez_x=evet_butonu["x"], merkez_y=evet_butonu["y"])
                        rastgele_bekle(1.5, 2.0)
                        if self.goz.ekranda_resim_bul("karakter_evet_butonu.png", threshold=0.8, force=True):
                            self.log("Karakter girişi onaylanamadı, geçiş iptal.", "HATA")
                            self.menuleri_kapat()
                            return False

                    # Başarılı switch sonrası state güncelle
                    self.state_kaydet(sıradaki_index, hedef_karakter_adi)
                    
                    self.log("Onay verildi. Giriş süreci başladı (12-13 sn beklenecek)...", "BİLGİ")
                    if self.stop_event:
                        self.stop_event.wait(12)
                    else:
                        time.sleep(oynat(12))
                    
                    # Giriş ekranı (Tap to Start) ve yükleme sürecini bekle
                    self.log("Giriş yapılıyor, şehir yüklenene kadar bekleniyor...", "BİLGİ")
                    
                    baslangic = time.time()
                    while time.time() - baslangic < 45:
                        if self.stop_kontrol(): return False
                        
                        if self.goz.sehirde_miyim():
                            self.log("Şehir başarıyla yüklendi! Döngüye devam ediliyor.", "BAŞARILI")
                            self.pp_sablonu_kaydet(hedef_karakter_adi)
                            return True
                        
                        # Girişte "Danışman: Evine hoş geldin vali" penceresi harita butonunu kapatıyor, şehir tanınmıyordu
                        devam = self.goz.ekranda_resim_bul("danisman_devam_ok.png", threshold=0.9, force=True)
                        if devam:
                            self.log("Danışman penceresi açık, geçiliyor...", "EYLEM")
                            self.eller.insansi_tikla(merkez_x=devam["x"], merkez_y=devam["y"], genislik=20, yukseklik=20)
                            rastgele_bekle(1.0, 1.5)
                            continue

                        self.log("Hala yükleniyor veya giriş ekranında... (2 sn bekleniyor)", "EYLEM")
                        if random.random() < BOSA_DOKUNMA_OLASILIGI:
                            self.eller.bosa_dokun()  # sabırsız oyuncu yüklenirken ekrana dokunur
                        if self.stop_event:
                            self.stop_event.wait(2)
                        else:
                            time.sleep(oynat(2))
                    
                    self.log("45 saniye geçti ama şehir yüklenemedi!", "HATA")
                    return False
                else:
                    self.log("EVET butonu çıkmadı! Muhtemelen şu an bu karakterdeyiz. Sıradakine geçiliyor...", "UYARI")
                    self.onay_penceresini_kapat()  # Pencere yine de açıldıysa sıradaki karakter tıklanabilsin
                    # Mevcut karaktere tıkladığı için EVET çıkmadı, döngü sıradakine geçecek.
            else:
                self.log(f"Ekranda hedef karakter PP'si bulunamadı: {karakterler[sıradaki_index]}", "UYARI")
                # Döngü sıradakine geçecek

        self.log("Tüm karakterler denendi ama hiçbirine geçiş yapılamadı!", "HATA")
        self.menuleri_kapat()
        return False

    def _listeyi_ac(self):
        """Profil -> Ayarlar -> Karakterler listesini açar (başlık daraltılmışsa açar). Açılamazsa False."""
        self.log("Profil menüsü açılıyor...", "EYLEM")
        p = self.koordinatlar["profil"]
        self.eller.insansi_tikla(merkez_x=p[0], merkez_y=p[1])
        rastgele_bekle(2.0, 3.0)
        if self.stop_kontrol(): return False

        self.log("Ayarlar menüsü açılıyor...", "EYLEM")
        # Profil penceresi açıldı mı? Açılmadıysa (1630,900) şehirde bir binaya (ör. surdaki gözetleme kulesi)
        # denk gelip yükseltme penceresi açabiliyor: o yüzden "Ayarlar" yazısını görmeden basma.
        ayarlar_btn = None
        for deneme in range(4):
            ayarlar_btn = self.goz.ekranda_resim_bul("profil_ayarlar.png", threshold=0.9, force=True)
            if ayarlar_btn:
                break
            if deneme == 1 and self.goz.sehirde_miyim():
                # Şehirde bir bina seçiliyken ilk dokunuş yalnızca seçimi kaldırıyor: profile bir kez daha bas
                self.log("Profil açılmadı, profil resmine tekrar basılıyor...", "EYLEM")
                self.eller.insansi_tikla(merkez_x=p[0], merkez_y=p[1])
            rastgele_bekle(1.0, 1.4)
        if not ayarlar_btn:
            self.log("Profil penceresi açılmadı (Ayarlar butonu görünmüyor), karakter değişimi iptal ediliyor.", "UYARI")
            sehre_don_garanti(self.eller, self.goz, self.log)
            return False
        # Yazının hemen üstündeki çark simgesine bas
        self.eller.insansi_tikla(merkez_x=ayarlar_btn["x"], merkez_y=ayarlar_btn["y"] - 60)
        rastgele_bekle(2.0, 3.0)
        if self.stop_kontrol(): return False

        self.log("Karakter listesi açılıyor...", "EYLEM")
        # Ayarlar penceresi geç açılabiliyor: birkaç kez bekleyerek ara. Sabit koordinata basma:
        # menü dizilişi hesaba göre değişiyor, (1385,280) bazı hesaplarda "Vali ara"ya denk geliyor.
        k_btn = None
        for _ in range(4):
            k_btn = self.goz.ekranda_resim_bul("karakter_karakterler.png", threshold=0.8, force=True)
            if k_btn:
                break
            rastgele_bekle(1.2, 1.6)
        if k_btn:
            self.eller.insansi_tikla(merkez_x=k_btn["x"], merkez_y=k_btn["y"])
        else:
            self.log("Karakterler butonu (karakter_karakterler.png) bulunamadı, karakter değişimi iptal ediliyor.", "UYARI")
            sehre_don_garanti(self.eller, self.goz, self.log)
            return False
        
        rastgele_bekle(3.0, 4.0)
        if self.stop_kontrol(): return False

        # Liste başlığı daraltılmışsa (oyun son durumu hatırlıyor) aç
        kapali = self.goz.ekranda_resim_bul("karakter_liste_kapali.png", threshold=0.85, force=True)
        if kapali:
            self.log("Karakter listesi kapalı, açılıyor...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=kapali["x"] - 660, merkez_y=kapali["y"], genislik=200, yukseklik=20)
            rastgele_bekle(1.5, 2.0)
        return True

    # ─── Yeni karakteri bota tanıtma ───
    YENI_KARAKTER_MODULLERI = {"rss_aktif": True, "egitim_aktif": True, "bina_aktif": False, "karakter_dongusu": True,
                               "yorgunluk_aktif": True, "kesif_aktif": False, "hastane_aktif": True,
                               "gorev_aktif": True, "barbar_aktif": False, "akademi_aktif": False}

    def yeni_karakteri_kaydet(self, ad=None):
        """Şu an oynanan (yeni açılmış) karakteri bota tanıtır: listedeki avatarı ve oyundaki adı kaydedilir,
        sol üst profil resmi ve karakter profili (char_state) oluşturulur. Dönüş: dosya adı ya da None."""
        sehre_don_garanti(self.eller, self.goz, self.log)
        if not self._listeyi_ac():
            return None
        tik = None
        for deneme in range(3):
            tik = self.goz.ekranda_resim_bul("karakter_aktif_tik.png", threshold=0.85, force=True)
            # Avatar listenin görünen alanında tam olmalı (kenarda yarım kesilmesin)
            if tik and LISTE_UST < tik["y"] + TIK_AVATAR[1] - AVATAR_YARI and \
                    tik["y"] + TIK_AVATAR[1] + AVATAR_YARI < LISTE_ALT:
                break
            if deneme == 2:
                tik = None
                break
            yukarida = tik and tik["y"] + TIK_AVATAR[1] - AVATAR_YARI <= LISTE_UST
            self._listeyi_kaydir(asagi=not yukarida)
            rastgele_bekle(0.8, 1.2)  # liste kaymayı bitirsin
        if not tik:
            self.log("Karakter listesinde aktif karakterin işareti bulunamadı, yeni karakter kaydedilemedi.", "HATA")
            self.menuleri_kapat()
            return None
        img = self.goz.ekran_goruntusu_al(force=True)
        cx, cy = tik["x"] + TIK_AVATAR[0], tik["y"] + TIK_AVATAR[1]
        avatar = img[cy - AVATAR_YARI:cy + AVATAR_YARI, cx - AVATAR_YARI:cx + AVATAR_YARI]
        oyundaki = self._isim_oku(img, cx, cy)
        if not self._sade(oyundaki) or avatar.shape[:2] != (2 * AVATAR_YARI, 2 * AVATAR_YARI):
            self.log(f"Yeni karakterin adı okunamadı ('{oyundaki}'), kaydedilmedi.", "HATA")
            self.menuleri_kapat()
            return None
        ad = (ad or "").strip().replace(" ", "_") or self._sade(oyundaki)
        os.makedirs(self.template_dizini, exist_ok=True)
        cv2.imwrite(os.path.join(self.template_dizini, f"{ad}.png"), avatar)
        self.isim_kaydet(ad, oyundaki)
        self.menuleri_kapat()
        rastgele_bekle(1.0, 1.6)
        self.pp_sablonu_kaydet(ad)

        dosya = f"char_state_{self.port}_{ad}.json"
        if not os.path.exists(dosya):
            with open(dosya, 'w', encoding='utf-8') as f:
                json.dump({"moduller": dict(self.YENI_KARAKTER_MODULLERI)}, f, ensure_ascii=False, indent=2)
        adlar = [os.path.splitext(k)[0] for k in self.karakter_listesi_al()]
        self.state_kaydet(adlar.index(ad) if ad in adlar else 0, ad)
        self.log(f"Yeni karakter bota eklendi: {ad} (oyundaki adı: {oyundaki})", "BAŞARILI")
        return ad

    def listedeki_aktif_karakter(self, karakterler):
        """Karakter listesinde yeşil tikin yanındaki avatarı bulur (tik avatarın sol altında). Bulamazsa None."""
        tik = self.goz.ekranda_resim_bul("karakter_aktif_tik.png", threshold=0.85, force=True)
        if not tik:
            return None
        adla_bulunan = self.isimler()
        if adla_bulunan:
            img = self.goz.ekran_goruntusu_al(force=True)
            okunan = self._isim_oku(img, tik["x"] + TIK_AVATAR[0], tik["y"] + TIK_AVATAR[1])
            for ad, oyundaki in adla_bulunan.items():
                if self._isim_uyar(okunan, oyundaki):
                    return ad
        en_yakin, en_kisa = None, 200
        for k_file in karakterler:
            if os.path.splitext(k_file)[0] in adla_bulunan:
                continue
            avatar = self.goz.ekranda_resim_bul(f"karakterler/{k_file}", threshold=0.8, force=True)
            if avatar:
                mesafe = ((avatar["x"] - tik["x"]) ** 2 + (avatar["y"] - tik["y"]) ** 2) ** 0.5
                if mesafe < en_kisa:
                    en_yakin, en_kisa = os.path.splitext(k_file)[0], mesafe
        return en_yakin

    def onay_penceresini_kapat(self):
        """'Karakter Girişi' onay penceresinin çarpısı yok; açıksa HAYIR'a basar.
        (Açık kalırsa arkadaki pencerelerin çarpılarına yapılan tıklamalar boşa gider, oyun kilitli kalır.)"""
        hayir = self.goz.ekranda_resim_bul("karakter_hayir_butonu.png", threshold=0.85, force=True)
        if hayir:
            self.log("Karakter girişi onay penceresi açık, HAYIR'a basılıyor...", "EYLEM")
            self.eller.insansi_tikla(merkez_x=hayir["x"], merkez_y=hayir["y"], genislik=hayir["w"], yukseklik=hayir["h"])
            rastgele_bekle(1.0, 1.5)
            return True
        return False

    def menuleri_kapat(self):
        """Karakterler / Ayarlar / Profil pencerelerini çarpılarından kapatıp şehre döner."""
        self.onay_penceresini_kapat()
        return sehre_don_garanti(self.eller, self.goz, self.log)

    def bosa_tikla(self):
        import random
        # Ekranın güvenli bölgesinde rastgele bir yere tıklayıp menüleri kapatmaya çalışalım
        random_x = random.randint(800, 1100)
        random_y = random.randint(60, 180)
        self.eller.insansi_tikla(merkez_x=random_x, merkez_y=random_y)
        rastgele_bekle(1.0, 1.5)
