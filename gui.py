import ctypes
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except:
        pass

import customtkinter as ctk
import threading
import json
import os
from utils.logger import gui_icin_dinleyici_ekle, log_yaz
from core.bot_engine import BotMotoru
from tasks.recall import KitaGeriCagirici

VARSAYILAN_BINA_KOORD = {
    "kisla": [790, 645], "okculuk": [575, 800], "suvari": [0, 0], "kusatma": [0, 0],
    "hastane": [975, 475], "akademi": [330, 413], "belediye": [685, 360],
    "duvar": [1771, 970], "ciftlik": [985, 755], "kereste": [850, 850],
    "tas_ocagi": [1453, 386], "altin": [1630, 830], "depo": [960, 210],
    "kesif_kampi": [1155, 585], "ittifak": [1145, 380], "ticaret": [150, 540],
    "ahir": [0, 0], "taverna": [460, 547],
}
BINA_ISIMLERI = {
    "belediye": "🏛️ Belediye", "duvar": "🏰 Duvar (Sur)", "taverna": "🍺 Taverna (Han)",
    "kisla": "⚔️ Kışla", "okculuk": "🏹 Okçuluk", "suvari": "🐎 Süvari", "kusatma": "🪨 Kuşatma",
    "hastane": "🏥 Hastane", "akademi": "📚 Akademi",
    "ciftlik": "🍖 Çiftlik", "kereste": "🪵 Kereste", "tas_ocagi": "⛏️ Taş Ocağı",
    "altin": "💰 Altın Madeni", "depo": "📦 Depo (Ambar)",
    "kesif_kampi": "🏕️ Keşif Kampı", "ittifak": "🤝 İttifak Merkezi",
    "ticaret": "🏪 Ticaret Merkezi", "ahir": "🐴 Ahır",
}
KAYNAK_SECENEKLER = ["Gıda", "Odun", "Taş", "Altın"]

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class BotApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Rise of Kingdoms Bot Manager")
        self.geometry("1100x800")
        self.bot_threads = {}
        self.ayarlar_dosyasi = "settings.json"
        self._arayuz_olustur()
        self._ayarlari_yukle()
        gui_icin_dinleyici_ekle(self.konsola_yaz)
        self.geri_cagir_suruyor = set()
        self.seviye_okuma_suruyor = set()
        self.yeni_karakter_suruyor = {}   # idx -> stop_event
        self._telegram_yukle()
        # Uzak panel ajanı (rokbot-panel.vercel.app): her hesap için arka planda durum gönderir, komut alır
        try:
            from gozetim.uzak import arayuzde_baslat
            arayuzde_baslat(self, [(i, w["port"].get().strip()) for i, w in self.hesap_tablari.items()])
        except Exception as e:
            log_yaz(f"Uzak panel ajanı başlatılamadı: {e}", "HATA")
        try:
            from web_server import start_web_server
            start_web_server()
            log_yaz("Web Dashboard 8000 portunda başlatıldı.", "SİSTEM")
        except Exception as e:
            log_yaz(f"Web Dashboard başlatılamadı: {e}", "HATA")

    def _arayuz_olustur(self):
        self.baslik = ctk.CTkLabel(self, text="⚔️ ROK Bot Manager", font=ctk.CTkFont(size=22, weight="bold"))
        self.baslik.pack(pady=8)
        ana = ctk.CTkFrame(self)
        ana.pack(fill="both", expand=True, padx=15, pady=5)
        self.tabview = ctk.CTkTabview(ana, width=620)
        self.tabview.pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.hesap_tablari = {}
        for i in range(1, 5):
            tab = self.tabview.add(f"Hesap {i}")
            self.hesap_tablari[i] = self._hesap_tab_olustur(tab, i)
        sag = ctk.CTkFrame(ana, width=420)
        sag.pack(side="right", fill="both", expand=True)
        # ═══ Telegram ═══
        tg = ctk.CTkFrame(sag); tg.pack(fill="x", padx=8, pady=(8, 0))
        ctk.CTkLabel(tg, text="📱 Telegram", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=2, pady=(4, 2))
        ctk.CTkLabel(tg, text="Bot Token:").grid(row=1, column=0, sticky="w", padx=6)
        self.tg_token = ctk.CTkEntry(tg, width=260, show="*", placeholder_text="@BotFather'dan alınan token")
        self.tg_token.grid(row=1, column=1, padx=6, pady=2)
        ctk.CTkLabel(tg, text="Sohbet ID:").grid(row=2, column=0, sticky="w", padx=6)
        self.tg_chat = ctk.CTkEntry(tg, width=260, placeholder_text="Bota yazınca logda görünür")
        self.tg_chat.grid(row=2, column=1, padx=6, pady=2)
        self.tg_durum = ctk.CTkLabel(tg, text="⚪ Bağlı değil")
        self.tg_durum.grid(row=3, column=0, padx=6, pady=(2, 6), sticky="w")
        ctk.CTkButton(tg, text="💾 Kaydet ve Bağlan", fg_color="#2980b9", width=160,
                      command=self._telegram_kaydet).grid(row=3, column=1, padx=6, pady=(2, 6), sticky="e")
        self.telegram = None

        ctk.CTkLabel(sag, text="📋 Canlı Log", font=ctk.CTkFont(weight="bold")).pack(pady=5)
        self.konsol = ctk.CTkTextbox(sag, font=ctk.CTkFont(family="Consolas", size=10))
        self.konsol.pack(fill="both", expand=True, padx=8, pady=8)
        self.konsol.configure(state="disabled")

    def _hesap_tab_olustur(self, tab, idx):
        w = {}
        sf = ctk.CTkScrollableFrame(tab)
        sf.pack(fill="both", expand=True, padx=5, pady=5)

        # ═══ Port ═══
        r = ctk.CTkFrame(sf, fg_color="transparent"); r.pack(fill="x", pady=2)
        ctk.CTkLabel(r, text="ADB Port:", width=130, anchor="w").pack(side="left")
        w["port"] = ctk.CTkEntry(r, placeholder_text="5555", width=100)
        w["port"].pack(side="left", padx=5)

        # ═══ Kaynaklar ═══
        r2 = ctk.CTkFrame(sf, fg_color="transparent"); r2.pack(fill="x", pady=2)
        ctk.CTkLabel(r2, text="1. Kaynak:", width=130, anchor="w").pack(side="left")
        w["kaynak1"] = ctk.CTkComboBox(r2, values=KAYNAK_SECENEKLER, width=110)
        w["kaynak1"].pack(side="left", padx=5)
        ctk.CTkLabel(r2, text="2. Kaynak:", width=80, anchor="w").pack(side="left")
        w["kaynak2"] = ctk.CTkComboBox(r2, values=["Yok"] + KAYNAK_SECENEKLER, width=110)
        w["kaynak2"].pack(side="left", padx=5)
        # Kapalıysa bot türü dönüşümlü seçer (hep aynı tür toplanmasın); açıksa yukarıdaki türleri toplar
        w["tur_secimi"] = ctk.CTkCheckBox(r2, text="Türü ben seçerim", width=20)
        w["tur_secimi"].pack(side="left", padx=8)

        # ═══ RSS Level ═══
        r3 = ctk.CTkFrame(sf, fg_color="transparent"); r3.pack(fill="x", pady=2)
        ctk.CTkLabel(r3, text="Kaynak Level:", width=130, anchor="w").pack(side="left")
        ctk.CTkLabel(r3, text="Min:", width=35).pack(side="left")
        w["rss_min"] = ctk.CTkEntry(r3, width=45); w["rss_min"].pack(side="left", padx=2)
        ctk.CTkLabel(r3, text="Max:", width=35).pack(side="left")
        w["rss_max"] = ctk.CTkEntry(r3, width=45); w["rss_max"].pack(side="left", padx=2)
        # İttifak etiketi: yazılırsa kaynaklar o ittifakın arazisinden seçilir (toplama hızı bonusu). Boşsa kapalı.
        # Karakterler farklı ittifaklardaysa virgülle birden fazla yazılabilir.
        ctk.CTkLabel(r3, text="İttifak arazisi:", width=95).pack(side="left", padx=(10, 0))
        w["ittifak_etiketi"] = ctk.CTkEntry(r3, width=90, placeholder_text="etiket (boş=kapalı)")
        w["ittifak_etiketi"].pack(side="left", padx=2)

        # ═══════════════════════════════════════
        #  KARAKTER SEÇİMİ + PROFİL YÖNETİMİ
        # ═══════════════════════════════════════
        ctk.CTkLabel(sf, text="───── 👤 Karakter Profili ─────", font=ctk.CTkFont(size=12, weight="bold")).pack(pady=(10, 3))

        profil_fr = ctk.CTkFrame(sf, fg_color="transparent"); profil_fr.pack(fill="x", pady=2)
        ctk.CTkLabel(profil_fr, text="Profil:", width=60, anchor="w", font=ctk.CTkFont(weight="bold")).pack(side="left")
        
        profil_combo = ctk.CTkComboBox(profil_fr, values=["(Port girin)"], width=140, state="readonly")
        profil_combo.pack(side="left", padx=5)
        w["profil_combo"] = profil_combo
        
        # Profil listesini sakla (mutable referans)
        w["_profil_listesi"] = []

        # Oynanacak karakterler: kapatılan karaktere bot hiç geçmez (char_state -> moduller.oynansin)
        oyna_fr = ctk.CTkFrame(sf, fg_color="transparent")
        oyna_fr.pack(fill="x", pady=2)

        def _oynansin_yaz(port, ad, deger):
            dosya = f"char_state_{port}_{ad}.json"
            try:
                data = {}
                if os.path.exists(dosya):
                    with open(dosya, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                data.setdefault("moduller", {})["oynansin"] = bool(deger)
                with open(dosya, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                log_yaz(f"{ad}: {'oynanacak' if deger else 'artık oynanmayacak'}.", "BAŞARILI" if deger else "UYARI")
            except Exception as e:
                log_yaz(f"{ad} oynanma ayarı yazılamadı: {e}", "HATA")

        def _oynansin_listesi(port, profiller):
            for child in oyna_fr.winfo_children():
                child.destroy()
            if not port or profiller == ["varsayilan"]:
                return
            ctk.CTkLabel(oyna_fr, text="🎮 Oynansın:", width=85, anchor="w",
                         font=ctk.CTkFont(weight="bold")).pack(side="left")
            for ad in profiller:
                acik = True
                try:
                    with open(f"char_state_{port}_{ad}.json", 'r', encoding='utf-8') as f:
                        acik = json.load(f).get("moduller", {}).get("oynansin", True) is not False
                except Exception:
                    pass
                var = ctk.BooleanVar(value=acik)
                ctk.CTkCheckBox(oyna_fr, text=ad, variable=var, width=20,
                                command=lambda a=ad, v=var, p=port: _oynansin_yaz(p, a, v.get())).pack(side="left", padx=(0, 8))

        def _profilleri_yukle():
            """Port'a göre mevcut profilleri bul ve combo'yu güncelle."""
            port = w["port"].get().strip()
            if not port:
                profil_combo.configure(values=["(Port girin)"])
                profil_combo.set("(Port girin)")
                w["_profil_listesi"].clear()
                return
            
            profiller = []
            try:
                for d in os.listdir("."):
                    if d.startswith(f"char_state_{port}_") and d.endswith(".json"):
                        profiller.append(d.replace(f"char_state_{port}_", "").replace(".json", ""))
                # Profil = oyundaki karakter: profil resmi (karakter_pp) olmayan artık profilleri gösterme
                pp_klasoru = os.path.join("vision", "templates", "karakter_pp")
                gercek = {os.path.splitext(f)[0] for f in os.listdir(pp_klasoru) if f.lower().endswith(".png")}                     if os.path.isdir(pp_klasoru) else set()
                if gercek and any(p in gercek for p in profiller):
                    profiller = [p for p in profiller if p in gercek]
            except: pass
            
            if not profiller:
                profiller = ["varsayilan"]
            
            w["_profil_listesi"].clear()
            w["_profil_listesi"].extend(profiller)
            profil_combo.configure(values=profiller)
            _oynansin_listesi(port, profiller)
            
            # Aktif karakteri seç
            aktif = "varsayilan"
            cf = f"character_state_{port}.json"
            if os.path.exists(cf):
                try:
                    with open(cf, 'r', encoding='utf-8') as f:
                        aktif = json.load(f).get("aktif_karakter", profiller[0])
                except: pass
            
            if aktif in profiller:
                profil_combo.set(aktif)
            else:
                profil_combo.set(profiller[0])
            
            _profil_degisti(profil_combo.get())

        def _yeni_profil():
            dialog = ctk.CTkInputDialog(text="Yeni profil adı (boşluksuz, İngilizce):", title="Yeni Profil")
            ad = dialog.get_input()
            if ad:
                ad = ad.strip().replace(" ", "_")
                if ad and ad not in w["_profil_listesi"]:
                    w["_profil_listesi"].append(ad)
                    profil_combo.configure(values=w["_profil_listesi"])
                    profil_combo.set(ad)
                    _profil_degisti(ad)

        def _profili_adlandir():
            eski_ad = profil_combo.get().strip()
            if not eski_ad: return
            port = w["port"].get().strip()
            dialog = ctk.CTkInputDialog(text=f"'{eski_ad}' için yeni ad:", title="Yeniden Adlandır")
            yeni_ad = dialog.get_input()
            if yeni_ad:
                yeni_ad = yeni_ad.strip().replace(" ", "_")
                if yeni_ad == eski_ad: return
                if yeni_ad in w["_profil_listesi"]:
                    log_yaz(f"'{yeni_ad}' zaten var!", "HATA"); return
                
                eski_json = f"char_state_{port}_{eski_ad}.json"
                yeni_json = f"char_state_{port}_{yeni_ad}.json"
                if os.path.exists(eski_json):
                    try: os.rename(eski_json, yeni_json)
                    except: pass
                
                eski_png = os.path.join("vision", "templates", "karakterler", f"{eski_ad}.png")
                yeni_png = os.path.join("vision", "templates", "karakterler", f"{yeni_ad}.png")
                if os.path.exists(eski_png):
                    try: os.rename(eski_png, yeni_png)
                    except: pass
                # Sol üst profil resmi de taşınsın (profil listesi karakter_pp'si olanları gösteriyor)
                eski_pp = os.path.join("vision", "templates", "karakter_pp", f"{eski_ad}.png")
                if os.path.exists(eski_pp):
                    try: os.rename(eski_pp, os.path.join("vision", "templates", "karakter_pp", f"{yeni_ad}.png"))
                    except: pass
                _isim_kaydini_tasi(eski_ad, yeni_ad)
                
                i = w["_profil_listesi"].index(eski_ad)
                w["_profil_listesi"][i] = yeni_ad
                profil_combo.configure(values=w["_profil_listesi"])
                profil_combo.set(yeni_ad)
                
                cf = f"character_state_{port}.json"
                if os.path.exists(cf):
                    try:
                        with open(cf, 'r', encoding='utf-8') as f:
                            d = json.load(f)
                        if d.get("aktif_karakter") == eski_ad:
                            d["aktif_karakter"] = yeni_ad
                            with open(cf, 'w', encoding='utf-8') as f:
                                json.dump(d, f)
                    except: pass
                log_yaz(f"Profil '{eski_ad}' → '{yeni_ad}'", "BAŞARILI")

        def _isim_kaydini_tasi(eski_ad, yeni_ad):
            """Adıyla bulunan (yeni) karakterlerin kaydını (karakterler/isimler.json) taşır ya da siler."""
            yol = os.path.join("vision", "templates", "karakterler", "isimler.json")
            try:
                with open(yol, 'r', encoding='utf-8') as f:
                    d = json.load(f)
            except Exception:
                return
            if eski_ad not in d:
                return
            oyundaki = d.pop(eski_ad)
            if yeni_ad:
                d[yeni_ad] = oyundaki
            with open(yol, 'w', encoding='utf-8') as f:
                json.dump(d, f, ensure_ascii=False, indent=2)

        def _profili_sil():
            ad = profil_combo.get().strip()
            port = w["port"].get().strip()
            if not ad or not port: return
            if len(w["_profil_listesi"]) <= 1:
                log_yaz("Tek profil silinemez!", "HATA"); return
            
            json_d = f"char_state_{port}_{ad}.json"
            if os.path.exists(json_d):
                try: os.remove(json_d)
                except: pass
            png_d = os.path.join("vision", "templates", "karakterler", f"{ad}.png")
            if os.path.exists(png_d):
                try: os.remove(png_d)
                except: pass
            _isim_kaydini_tasi(ad, None)
            
            w["_profil_listesi"].remove(ad)
            profil_combo.configure(values=w["_profil_listesi"])
            profil_combo.set(w["_profil_listesi"][0])
            _profil_degisti(w["_profil_listesi"][0])
            log_yaz(f"Profil '{ad}' silindi.", "BAŞARILI")

        ctk.CTkButton(profil_fr, text="+ Yeni", width=55, fg_color="#2980b9", command=_yeni_profil).pack(side="left", padx=3)
        ctk.CTkButton(profil_fr, text="✏️", width=30, fg_color="#e67e22", command=_profili_adlandir).pack(side="left", padx=2)
        ctk.CTkButton(profil_fr, text="🗑️", width=30, fg_color="#c0392b", command=_profili_sil).pack(side="left", padx=2)
        ctk.CTkButton(profil_fr, text="🔄", width=30, fg_color="#16a085", command=_profilleri_yukle).pack(side="left", padx=2)

        # ═══════════════════════════════════════
        #  KARAKTER BAZLI COOLDOWN & MODÜL AYARLARI
        # ═══════════════════════════════════════
        
        # Dinamik içerik alanı (profil değişince güncellenir)
        ayar_frame = ctk.CTkFrame(sf)
        ayar_frame.pack(fill="x", padx=2, pady=5)
        
        # Widget referanslarını saklayacak dict
        w["_char_widgets"] = {}

        def _ayar_icerigini_olustur():
            """Karakter ayar widget'larını oluşturur."""
            # Önceki içeriği temizle
            for child in ayar_frame.winfo_children():
                child.destroy()
            w["_char_widgets"].clear()

            cw = w["_char_widgets"]  # kısa referans

            ctk.CTkLabel(ayar_frame, text="── Cooldown Ayarları ──", font=ctk.CTkFont(size=11, weight="bold")).pack(pady=(5, 2))

            def cd_satir(ebeveyn, etiket, mod_key, cd_key, varsayilan_cd):
                fr = ctk.CTkFrame(ebeveyn, fg_color="transparent"); fr.pack(fill="x", pady=1)
                var = ctk.BooleanVar(value=True)
                ctk.CTkCheckBox(fr, text=etiket, variable=var, width=195).pack(side="left")
                cw[f"chk_{mod_key}"] = var
                ctk.CTkLabel(fr, text="Cooldown:", width=68).pack(side="left")
                entry = ctk.CTkEntry(fr, width=50, placeholder_text=str(varsayilan_cd))
                entry.insert(0, str(varsayilan_cd))
                entry.pack(side="left", padx=2)
                ctk.CTkLabel(fr, text="dk").pack(side="left")
                cw[f"cd_{cd_key}"] = entry

            cd_satir(ayar_frame, "📦 Otomatik Toplama", "rss_aktif", "rss", 30)
            cd_satir(ayar_frame, "⚔️ Asker Eğitimi", "egitim_aktif", "egitim", 40)
            cd_satir(ayar_frame, "🏗️ Bina Yükseltme", "bina_aktif", "bina", 1)
            cd_satir(ayar_frame, "🏥 Otomatik Hastane", "hastane_aktif", "hastane", 15)
            cd_satir(ayar_frame, "👥 Karakter Döngüsü", "karakter_dongusu", "karakter", 10)
            cd_satir(ayar_frame, "😴 Dinamik Mola", "yorgunluk_aktif", "mola", 45)
            cd_satir(ayar_frame, "📋 Görevleri Al", "gorev_aktif", "gorev", 240)

            ctk.CTkLabel(ayar_frame, text="── Sürekli Görevler ──", font=ctk.CTkFont(size=11, weight="bold")).pack(pady=(8, 2))

            def mod_satir(ebeveyn, etiket, mod_key, varsayilan=True):
                fr = ctk.CTkFrame(ebeveyn, fg_color="transparent"); fr.pack(fill="x", pady=1)
                var = ctk.BooleanVar(value=varsayilan)
                ctk.CTkCheckBox(fr, text=etiket, variable=var, width=195).pack(side="left")
                cw[f"chk_{mod_key}"] = var

            mod_satir(ayar_frame, "🔭 Otomatik Keşifçi", "kesif_aktif")
            # Toplamayı hızlandıran araştırmalar (Tekerlek'e kadar); hangi karakterde yapılacağını kullanıcı seçer
            mod_satir(ayar_frame, "🎓 Akademi Araştırması", "akademi_aktif", varsayilan=False)
            mod_satir(ayar_frame, "🌾 Şehir Kaynaklarını Topla", "sehir_kaynak_aktif")
            
            # Barbar (level ayarı ile)
            barbar_fr = ctk.CTkFrame(ayar_frame, fg_color="transparent"); barbar_fr.pack(fill="x", pady=1)
            barbar_var = ctk.BooleanVar(value=True)
            ctk.CTkCheckBox(barbar_fr, text="⚔️ Otomatik Barbar", variable=barbar_var, width=195).pack(side="left")
            cw["chk_barbar_aktif"] = barbar_var
            ctk.CTkLabel(barbar_fr, text="Level:", width=45).pack(side="left")
            barbar_level = ctk.CTkEntry(barbar_fr, width=45, placeholder_text="6")
            barbar_level.insert(0, "6")
            barbar_level.pack(side="left", padx=2)
            cw["barbar_level"] = barbar_level

        _ayar_icerigini_olustur()

        def _profil_degisti(secili):
            """Seçili profil değiştiğinde ayarları yükle."""
            port = w["port"].get().strip()
            if not port or not secili or secili == "(Port girin)": return
            
            dosya = f"char_state_{port}_{secili}.json"
            data = {}
            if os.path.exists(dosya):
                try:
                    with open(dosya, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                except: pass
            
            cw = w["_char_widgets"]
            if not cw: return
            
            # Modülleri yükle
            m = data.get("moduller", {})
            for key in ["rss_aktif", "egitim_aktif", "bina_aktif", "karakter_dongusu",
                         "yorgunluk_aktif", "kesif_aktif", "hastane_aktif", "gorev_aktif", "barbar_aktif",
                         "akademi_aktif", "sehir_kaynak_aktif"]:
                chk = cw.get(f"chk_{key}")
                if chk: chk.set(m.get(key, key != "akademi_aktif"))
            
            # Cooldownları yükle
            cd = data.get("cooldownlar", {})
            cd_defaults = {"rss": 30, "egitim": 40, "bina": 1, "karakter": 10, "mola": 45, "gorev": 240, "hastane": 15}
            for key, default in cd_defaults.items():
                entry = cw.get(f"cd_{key}")
                if entry:
                    entry.delete(0, "end")
                    entry.insert(0, str(cd.get(f"{key}_dk", default)))
            
            # Barbar level
            bl_entry = cw.get("barbar_level")
            if bl_entry:
                bl_entry.delete(0, "end")
                bl_entry.insert(0, str(data.get("barbar_level", 6)))
            
            # Aktif karakter kaydet
            cf = f"character_state_{port}.json"
            try:
                with open(cf, 'w', encoding='utf-8') as f:
                    json.dump({"aktif_karakter": secili}, f)
            except: pass

        profil_combo.configure(command=_profil_degisti)

        # Port değiştiğinde profilleri güncelle
        def _port_degisti(event=None):
            self.after(100, _profilleri_yukle)
        w["port"].bind("<FocusOut>", _port_degisti)
        w["port"].bind("<Return>", _port_degisti)

        # ═══ Araçlar ═══
        ctk.CTkLabel(sf, text="─── Araçlar ───", font=ctk.CTkFont(size=11)).pack(pady=(8, 2))
        btn_fr = ctk.CTkFrame(sf, fg_color="transparent"); btn_fr.pack(fill="x", pady=3)
        ctk.CTkButton(btn_fr, text="🏗️ Bina Koordinatları", width=185, fg_color="#2c3e50",
                      command=lambda i=idx: self._bina_koord_ac(i)).pack(side="left", padx=3)
        ctk.CTkButton(btn_fr, text="🏢 Bina Seviyeleri", width=185, fg_color="#2c3e50",
                      command=lambda i=idx: self._bina_seviyeleri_ac(i)).pack(side="right", padx=3)
        btn_fr4 = ctk.CTkFrame(sf, fg_color="transparent"); btn_fr4.pack(fill="x", pady=3)
        w["btn_seviye_oku"] = ctk.CTkButton(btn_fr4, text="📖 Bina Seviyelerini Oku", fg_color="#16a085",
                                            command=lambda i=idx: self.bina_seviyelerini_oku(i))
        w["btn_seviye_oku"].pack(fill="x", padx=3)
        btn_fr3 = ctk.CTkFrame(sf, fg_color="transparent"); btn_fr3.pack(fill="x", pady=3)
        w["btn_geri_cagir"] = ctk.CTkButton(btn_fr3, text="↩️ Kıtaları Geri Çağır", fg_color="#8e44ad",
                                            command=lambda i=idx: self.kitalari_geri_cagir(i))
        w["btn_geri_cagir"].pack(fill="x", padx=3)
        btn_fr5 = ctk.CTkFrame(sf, fg_color="transparent"); btn_fr5.pack(fill="x", pady=3)
        w["btn_yeni_karakter"] = ctk.CTkButton(btn_fr5, text="🆕 Yeni Karakter Aç (Maya + Eğitim)", fg_color="#d35400",
                                               command=lambda i=idx: self.yeni_karakter_ac(i))
        w["btn_yeni_karakter"].pack(fill="x", padx=3)

        btn_fr2 = ctk.CTkFrame(sf, fg_color="transparent"); btn_fr2.pack(fill="x", pady=5)
        w["btn_baslat"] = ctk.CTkButton(btn_fr2, text="▶ BAŞLAT", fg_color="#27ae60", width=185,
                                         command=lambda i=idx: self.botu_baslat(i))
        w["btn_baslat"].pack(side="left", padx=3)
        w["btn_durdur"] = ctk.CTkButton(btn_fr2, text="⏹ DURDUR", fg_color="#e74c3c", width=185,
                                         state="disabled", command=lambda i=idx: self.botu_durdur(i))
        w["btn_durdur"].pack(side="right", padx=3)

        # Kaydetme helper fonksiyonu
        def _char_kaydet():
            """Aktif profil ayarlarını diske kaydet."""
            port = w["port"].get().strip()
            secili = profil_combo.get().strip()
            if not port or not secili or secili == "(Port girin)": return
            
            cw = w["_char_widgets"]
            if not cw: return
            
            dosya = f"char_state_{port}_{secili}.json"
            data = {}
            if os.path.exists(dosya):
                try:
                    with open(dosya, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                except: pass
            
            # Modüller (oynansin gibi bu formda olmayan anahtarlar korunur)
            data["moduller"] = {k: v for k, v in data.get("moduller", {}).items() if k == "oynansin"}
            for key in ["rss_aktif", "egitim_aktif", "bina_aktif", "karakter_dongusu",
                         "yorgunluk_aktif", "kesif_aktif", "hastane_aktif", "gorev_aktif", "barbar_aktif",
                         "akademi_aktif", "sehir_kaynak_aktif"]:
                chk = cw.get(f"chk_{key}")
                if chk: data["moduller"][key] = chk.get()
            
            # Cooldownlar
            data["cooldownlar"] = {}
            for key in ["rss", "egitim", "bina", "karakter", "mola", "gorev", "hastane"]:
                entry = cw.get(f"cd_{key}")
                if entry:
                    try: data["cooldownlar"][f"{key}_dk"] = int(entry.get())
                    except: pass
            
            # Barbar level
            bl = cw.get("barbar_level")
            if bl:
                try: data["barbar_level"] = int(bl.get())
                except: data["barbar_level"] = 6
            
            with open(dosya, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

        w["_char_kaydet"] = _char_kaydet
        w["_profilleri_yukle"] = _profilleri_yukle

        return w

    def _bina_koord_ac(self, idx):
        port = self.hesap_tablari[idx]["port"].get()
        if not port:
            log_yaz("Port girilmedi!", "HATA"); return

        bina_koord = self._bina_koord_yukle(port)
        # Resimden seçme için: bot motoru, ekran görüntüsü önbelleği ve aktif karakter
        secim = {"motor": None, "ekran": None, "karakter": None}
        
        # Koordinat Listesi Penceresi (Genişletilmiş, referans resimli)
        pencere = ctk.CTkToplevel(self)
        pencere.title(f"Bina Editörü — {port}")
        pencere.geometry("1100x680")
        pencere.grab_set()
        pencere.resizable(False, False)

        # Main frame
        main_fr = ctk.CTkFrame(pencere, fg_color="transparent")
        main_fr.pack(fill="both", expand=True, padx=10, pady=10)

        # ─── Sol Taraf: Koordinat Girişleri ───
        left_fr = ctk.CTkFrame(main_fr, width=400)
        left_fr.pack(side="left", fill="y", padx=(0, 10))

        ctk.CTkLabel(left_fr, text="Bina Koordinatları", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(10, 0))
        karakter_lbl = ctk.CTkLabel(left_fr, text="Karakter tespit ediliyor...", text_color="gray")
        karakter_lbl.pack(pady=(0, 6))
        
        sf = ctk.CTkScrollableFrame(left_fr, width=350, height=500)
        sf.pack(fill="both", expand=True, padx=5, pady=5)

        header = ctk.CTkFrame(sf, fg_color="transparent")
        header.pack(fill="x")
        ctk.CTkLabel(header, text="Bina Adı", width=140, anchor="w", font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkLabel(header, text="X", width=80, font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkLabel(header, text="Y", width=80, font=ctk.CTkFont(weight="bold")).pack(side="left")

        entries = {}
        for bina_adi, isim in BINA_ISIMLERI.items():
            fr = ctk.CTkFrame(sf, fg_color="transparent"); fr.pack(fill="x", pady=4)
            ctk.CTkLabel(fr, text=isim, width=140, anchor="w").pack(side="left")
            
            xy = bina_koord.get(bina_adi, VARSAYILAN_BINA_KOORD.get(bina_adi, [0, 0]))
            
            ex = ctk.CTkEntry(fr, width=70)
            ex.insert(0, str(xy[0]))
            ex.pack(side="left", padx=5)
            
            ey = ctk.CTkEntry(fr, width=70)
            ey.insert(0, str(xy[1]))
            ey.pack(side="left", padx=5)
            ctk.CTkButton(fr, text="📍", width=34, fg_color="#2980b9",
                          command=lambda b=bina_adi: resimden_al(b)).pack(side="left", padx=3)
            
            entries[bina_adi] = (ex, ey)

        def tumunu_kaydet():
            yeni_koord = {}
            try:
                for b_adi, (ex, ey) in entries.items():
                    x = int(ex.get())
                    y = int(ey.get())
                    yeni_koord[b_adi] = [x, y]
                
                if secim["karakter"]:
                    self._karakter_koord_kaydet(port, secim["karakter"], yeni_koord)
                    log_yaz(f"Koordinatlar '{secim['karakter']}' karakteri için kaydedildi (Port {port})", "BAŞARILI")
                else:
                    self._bina_koord_kaydet(port, yeni_koord)
                    log_yaz(f"Koordinatlar manuel kaydedildi (Port {port})", "BAŞARILI")
                pencere.destroy()
            except ValueError:
                log_yaz("Lütfen sadece sayısal değerler girin!", "HATA")


        # ─── Resimden koordinat seçme ───
        def girisleri_doldur(koordlar):
            for b_adi, (ex, ey) in entries.items():
                if b_adi in koordlar and any(koordlar[b_adi]):
                    ex.delete(0, "end"); ex.insert(0, str(koordlar[b_adi][0]))
                    ey.delete(0, "end"); ey.insert(0, str(koordlar[b_adi][1]))

        def karakter_tespit():
            try:
                from tasks.character_switch import KarakterGorevi
                motor = BotMotoru(self._ayarlari_topla(idx))
                secim["motor"] = motor
                aktif, _ = KarakterGorevi(port=motor.port, goz=motor.goz, eller=motor.eller).pp_ile_karakter_bul(
                    ekran=motor.goz.ekran_goruntusu_al(force=True))
                secim["karakter"] = aktif
            except Exception as e:
                log_yaz(f"Bina Editörü: karakter tespit edilemedi: {e}", "UYARI")

            def bitti():
                if not pencere.winfo_exists():
                    return
                if secim["karakter"]:
                    karakter_lbl.configure(text=f"Karakter: {secim['karakter']} (kayıt bu karaktere)", text_color="#2ecc71")
                    girisleri_doldur(self._karakter_koord_yukle(port, secim["karakter"]))
                else:
                    karakter_lbl.configure(text="Karakter bulunamadı (kayıt porta)", text_color="orange")
            self.after(0, bitti)

        threading.Thread(target=karakter_tespit, daemon=True).start()

        def ekran_al(sonra):
            """Kamerayı yükseltmedeki konuma sabitleyip ekran görüntüsü alır (arka planda)."""
            def calis():
                ekran = None
                try:
                    from tasks.build import BinaGorevi
                    motor = secim["motor"] or BotMotoru(self._ayarlari_topla(idx))
                    secim["motor"] = motor
                    log_yaz("Bina Editörü: kamera sabitleniyor, ekran görüntüsü alınıyor...", "SİSTEM")
                    BinaGorevi(motor.port, karakter_adi=secim["karakter"], goz=motor.goz, eller=motor.eller).kamera_sabitle()
                    ekran = motor.goz.ekran_goruntusu_al(force=True)
                except Exception as e:
                    log_yaz(f"Bina Editörü: ekran görüntüsü alınamadı: {e}", "HATA")
                secim["ekran"] = ekran
                self.after(0, lambda: sonra() if ekran is not None and pencere.winfo_exists() else None)
            threading.Thread(target=calis, daemon=True).start()

        def resimden_al(b_adi, yenile=False):
            if secim["ekran"] is None or yenile:
                ekran_al(lambda: resimden_al(b_adi))
                return
            secici_ac(b_adi)

        def secici_ac(b_adi):
            import cv2
            from PIL import Image, ImageDraw, ImageTk
            import tkinter as tk
            OLCEK = 1.5  # 1920x1080 -> 1280x720
            img = Image.fromarray(cv2.cvtColor(secim["ekran"], cv2.COLOR_BGR2RGB)).resize((1280, 720))
            ciz = ImageDraw.Draw(img)
            # Mevcut noktaları göster (seçilen bina kırmızı)
            for diger, (ex, ey) in entries.items():
                try:
                    x, y = int(ex.get()) / OLCEK, int(ey.get()) / OLCEK
                except ValueError:
                    continue
                if not (x or y):
                    continue
                renk = "red" if diger == b_adi else "yellow"
                ciz.ellipse((x - 6, y - 6, x + 6, y + 6), outline=renk, width=3)
                ciz.text((x + 9, y - 8), diger, fill=renk)

            sec = ctk.CTkToplevel(pencere)
            sec.title(f"{BINA_ISIMLERI.get(b_adi, b_adi)} — binanın üstüne tıkla (ikonların dışına)")
            sec.geometry("1290x790")
            sec.resizable(False, False)
            ust = ctk.CTkFrame(sec, fg_color="transparent")
            ust.pack(fill="x", padx=5, pady=4)
            ctk.CTkLabel(ust, text=f"{BINA_ISIMLERI.get(b_adi, b_adi)}: binanın ikon/balon olmayan bir yerine tıkla. "
                                   "Sarı: diğer binalar, kırmızı: bu binanın şu anki noktası.").pack(side="left")
            ctk.CTkButton(ust, text="🔄 Yeni görüntü", width=120,
                          command=lambda: (sec.destroy(), resimden_al(b_adi, yenile=True))).pack(side="right")
            foto = ImageTk.PhotoImage(img)
            lbl = tk.Label(sec, image=foto, cursor="crosshair", bd=0)
            lbl.image = foto
            lbl.pack()

            def tikla(olay):
                x, y = int(olay.x * OLCEK), int(olay.y * OLCEK)
                ex, ey = entries[b_adi]
                ex.delete(0, "end"); ex.insert(0, str(x))
                ey.delete(0, "end"); ey.insert(0, str(y))
                log_yaz(f"Bina Editörü: {b_adi} -> ({x}, {y})", "BİLGİ")
                sec.grab_release()
                sec.destroy()
                pencere.grab_set()
            lbl.bind("<Button-1>", tikla)
            sec.protocol("WM_DELETE_WINDOW", lambda: (sec.grab_release(), sec.destroy(), pencere.grab_set()))
            sec.after(100, sec.grab_set)
            sec.focus_force()

        bf = ctk.CTkFrame(left_fr, fg_color="transparent")
        bf.pack(fill="x", side="bottom", pady=15)
        ctk.CTkButton(bf, text="💾 Kaydet", fg_color="#27ae60", command=tumunu_kaydet).pack(side="left", expand=True, padx=10)
        ctk.CTkButton(bf, text="✖ İptal", fg_color="#e74c3c", command=pencere.destroy).pack(side="right", expand=True, padx=10)

        # ─── Sağ Taraf: Referans Görsel ───
        right_fr = ctk.CTkFrame(main_fr)
        right_fr.pack(side="right", fill="both", expand=True)
        
        ctk.CTkLabel(right_fr, text="Köy Düzeni Referansı", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)
        
        img_path = "referans_koy.jpg"
        if os.path.exists(img_path):
            try:
                from PIL import Image
                img = Image.open(img_path)
                # Orijinal oranları koruyarak ekrana sığacak boyuta getir (yaklaşık 650x365)
                img_ctk = ctk.CTkImage(light_image=img, dark_image=img, size=(650, 365))
                lbl = ctk.CTkLabel(right_fr, text="", image=img_ctk)
                lbl.pack(expand=True, pady=10)
                
                bilgi = ("👆 Yukarıdaki referans görsele bakarak köyünüzü dizayn ediniz ve\n"
                         "sol tarafa binaların yeni koordinatlarını giriniz.\n"
                         "(Kullanılmayan/Kapalı binalar için 0, 0 giriniz)")
                ctk.CTkLabel(right_fr, text=bilgi, text_color="gray", font=ctk.CTkFont(size=12)).pack(pady=10)
            except Exception as e:
                ctk.CTkLabel(right_fr, text=f"Görsel yüklenemedi: {e}", text_color="red").pack(expand=True)
        else:
            ctk.CTkLabel(right_fr, text="referans_koy.jpg bulunamadı.\n(Lütfen resmi ana dizine ekleyin)", text_color="red").pack(expand=True)

    def _karakter_koord_yukle(self, port, karakter):
        dosya = f"char_state_{port}_{karakter}.json"
        try:
            with open(dosya, 'r', encoding='utf-8') as f:
                return json.load(f).get("bina_koordinatlari") or {}
        except Exception:
            return {}

    def _karakter_koord_kaydet(self, port, karakter, veri):
        """Koordinatları karakterin state dosyasına yazar (diğer alanlara dokunmaz)."""
        dosya = f"char_state_{port}_{karakter}.json"
        durum = {}
        if os.path.exists(dosya):
            with open(dosya, 'r', encoding='utf-8') as f:
                durum = json.load(f)
        durum["bina_koordinatlari"] = veri
        with open(dosya, 'w', encoding='utf-8') as f:
            json.dump(durum, f, indent=2, ensure_ascii=False)

    def _bina_koord_dosyasi(self, port):
        return f"bina_koord_{port}.json"

    def _bina_koord_yukle(self, port):
        dosya = self._bina_koord_dosyasi(port)
        if os.path.exists(dosya):
            try:
                with open(dosya, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except: pass
        return dict(VARSAYILAN_BINA_KOORD)

    def _bina_koord_kaydet(self, port, veri):
        dosya = self._bina_koord_dosyasi(port)
        with open(dosya, 'w', encoding='utf-8') as f:
            json.dump(veri, f, indent=2)

    def _bina_seviyeleri_ac(self, index):
        """Aktif karakter profili için bina seviyeleri düzenleme penceresi."""
        port = self.hesap_tablari[index]["port"].get()
        if not port:
            log_yaz(f"Port girilmedi!", "HATA"); return
        
        # Aktif profili bul
        aktif = "varsayilan"
        cf = f"character_state_{port}.json"
        if os.path.exists(cf):
            try:
                with open(cf, 'r', encoding='utf-8') as f:
                    aktif = json.load(f).get("aktif_karakter", "varsayilan")
            except: pass
        
        pencere = ctk.CTkToplevel(self)
        pencere.title(f"Bina Seviyeleri — {aktif} (Port {port})")
        pencere.geometry("400x650"); pencere.grab_set(); pencere.resizable(False, False)

        ctk.CTkLabel(pencere, text=f"── 🏢 Bina Seviyeleri ({aktif}) ──", font=ctk.CTkFont(size=14, weight="bold")).pack(pady=10)

        bina_isimleri = {
            "Belediye_Binasi": "🏛️ Belediye", "Duvar": "🧱 Duvar", "Taverna": "🍺 Taverna",
            "Tas_Ocagi": "⛏️ Taş Ocağı", "Hastane": "🏥 Hastane", "Kisla": "⚔️ Kışla",
            "Ciftlik": "🌾 Çiftlik", "Kesif_Kampi": "🔭 Keşif Kampı", "Depo": "📦 Depo",
            "Akademi": "📚 Akademi", "Okculuk_Alani": "🏹 Okçuluk", "Kereste_Fabrikasi": "🪵 Kereste",
            "Altin_Madeni": "🪙 Altın Madeni", "Ittifak_Merkezi": "🤝 İttifak Merkezi",
            "Ticaret_Merkezi": "🏪 Ticaret Merkezi", "Kusatma_Atolyesi": "🪨 Kuşatma Atölyesi",
            "Ahir": "🐴 Ahır (Süvari)",
        }
        seviye_entries = {}
        sf = ctk.CTkScrollableFrame(pencere, height=450)
        sf.pack(fill="both", expand=True, padx=10, pady=5)
        
        # Mevcut verileri yükle
        dosya = f"char_state_{port}_{aktif}.json"
        data = {}
        if os.path.exists(dosya):
            try:
                with open(dosya, 'r', encoding='utf-8') as f: data = json.load(f)
            except: pass
        
        for kod, isim in bina_isimleri.items():
            satir = ctk.CTkFrame(sf, fg_color="transparent"); satir.pack(fill="x", padx=5, pady=2)
            ctk.CTkLabel(satir, text=isim, width=200, anchor="w").pack(side="left")
            entry = ctk.CTkEntry(satir, width=60); entry.pack(side="right", padx=5)
            entry.insert(0, str(data.get("seviyeler", {}).get(kod, 1)))
            seviye_entries[kod] = entry

        def kaydet():
            # Mevcut dosyayı oku (modüller/cooldownlar vs kaybolmasın)
            dosya = f"char_state_{port}_{aktif}.json"
            mevcut = {}
            if os.path.exists(dosya):
                try:
                    with open(dosya, 'r', encoding='utf-8') as f: mevcut = json.load(f)
                except: pass
            
            mevcut["seviyeler"] = {k: int(e.get()) if e.get().isdigit() else 1 for k, e in seviye_entries.items()}
            
            with open(dosya, 'w', encoding='utf-8') as f:
                json.dump(mevcut, f, indent=2, ensure_ascii=False)
            
            log_yaz(f"Bina seviyeleri '{aktif}' için kaydedildi!", "BAŞARILI")
            pencere.destroy()

        bf = ctk.CTkFrame(pencere, fg_color="transparent"); bf.pack(fill="x", side="bottom", pady=10)
        ctk.CTkButton(bf, text="💾 Kaydet", fg_color="#27ae60", command=kaydet).pack(side="left", expand=True, padx=10)
        ctk.CTkButton(bf, text="✖ İptal", fg_color="#e74c3c", command=pencere.destroy).pack(side="right", expand=True, padx=10)

    def _w_int(self, widget, varsayilan):
        try: return int(widget.get())
        except: return varsayilan

    def _ayarlari_topla(self, idx):
        w = self.hesap_tablari[idx]
        port = w["port"].get()
        k2 = w["kaynak2"].get()
        cw = w.get("_char_widgets", {})
        
        # Modülleri karakter widget'larından oku
        moduller = {}
        for key in ["rss_aktif", "egitim_aktif", "bina_aktif", "karakter_dongusu",
                     "yorgunluk_aktif", "kesif_aktif", "hastane_aktif", "gorev_aktif", "barbar_aktif",
                         "akademi_aktif", "sehir_kaynak_aktif"]:
            chk = cw.get(f"chk_{key}")
            moduller[key] = bool(chk.get()) if chk else True
        
        # Cooldownları karakter widget'larından oku
        cooldownlar = {}
        cd_defaults = {"rss": 30, "egitim": 40, "bina": 1, "karakter": 10, "mola": 45, "gorev": 240, "hastane": 15}
        for key, default in cd_defaults.items():
            entry = cw.get(f"cd_{key}")
            try: cooldownlar[f"{key}_dk"] = int(entry.get()) if entry else default
            except: cooldownlar[f"{key}_dk"] = default
        
        # Barbar level
        bl = cw.get("barbar_level")
        try: barbar_level = int(bl.get()) if bl else 6
        except: barbar_level = 6
        
        return {
            "id": str(idx), "name": f"Hesap {idx}", "port": port,
            "moduller": moduller,
            "cooldownlar": cooldownlar,
            "rss_ayarlari": {
                "hedef_kaynak":   w["kaynak1"].get().lower(),
                "hedef_kaynak_2": "" if k2 == "Yok" else k2.lower(),
                "min_level":      self._w_int(w["rss_min"], 2),
                "max_level":      self._w_int(w["rss_max"], 5),
                "tur_secimi":     bool(w["tur_secimi"].get()),
                "ittifak_etiketi": w["ittifak_etiketi"].get().strip(),
            },
            "bina_koordinatlari": self._bina_koord_yukle(port),
            "barbar_level": barbar_level,
        }

    def _ayarlari_kaydet(self):
        accounts = [self._ayarlari_topla(i) for i in range(1, 5)]
        with open(self.ayarlar_dosyasi, 'w', encoding='utf-8') as f:
            json.dump({"accounts": accounts}, f, indent=2, ensure_ascii=False)

    def _ayarlari_yukle(self):
        if not os.path.exists(self.ayarlar_dosyasi): return
        try:
            with open(self.ayarlar_dosyasi, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except: return
        for i, acc in enumerate(data.get("accounts", []), 1):
            if i > 4: break
            w = self.hesap_tablari[i]
            w["port"].insert(0, acc.get("port", ""))
            rss_a = acc.get("rss_ayarlari", acc.get("toplama_ayarlari", {}))
            w["kaynak1"].set(rss_a.get("hedef_kaynak", "gıda").capitalize())
            k2 = rss_a.get("hedef_kaynak_2", "") or rss_a.get("hedef_kaynak_2", "")
            w["kaynak2"].set(k2.capitalize() if k2 else "Yok")
            w["rss_min"].delete(0, "end"); w["rss_min"].insert(0, str(rss_a.get("min_level", 2)))
            w["rss_max"].delete(0, "end"); w["rss_max"].insert(0, str(rss_a.get("max_level", 5)))
            if rss_a.get("tur_secimi", False):
                w["tur_secimi"].select()
            else:
                w["tur_secimi"].deselect()
            w["ittifak_etiketi"].delete(0, "end")
            if rss_a.get("ittifak_etiketi"):
                w["ittifak_etiketi"].insert(0, rss_a["ittifak_etiketi"])
            
            # Port yüklendikten sonra profilleri yükle (karakter bazlı ayarlar otomatik gelir)
            yukle_fn = w.get("_profilleri_yukle")
            if yukle_fn:
                self.after(200, yukle_fn)

    def _bekciyi_baslat(self):
        """İlk bot başlarken loglar gozetim/bot.log'a da yazılmaya başlar ve bekçi açılır.
        Bekçi sorun görünce Telegram'dan haber verir; bot bilerek durdurulunca kendisi kapanır."""
        try:
            from utils.logger import log_dosyasina_da_yaz
            from gozetim import bekci_nobeti
            gozetim = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gozetim")
            log_dosyasina_da_yaz(os.path.join(gozetim, "bot.log"))
            if getattr(self, "_bekci_nobet", None) and self._bekci_nobet["thread"].is_alive():
                return
            # Önceki bilerek durdurmanın işareti kalırsa bekçi hiç alarm vermez
            for ad in ("UZAKTAN_DURDURULDU", "DUR"):
                yol = os.path.join(gozetim, ad)
                if os.path.exists(yol):
                    os.remove(yol)
            pid_dosyasi = os.path.join(gozetim, "arayuz.pid")
            with open(pid_dosyasi, "w") as f:
                f.write(str(os.getpid()))
            dur = threading.Event()
            t = threading.Thread(target=bekci_nobeti.nobet, args=(dur,),
                                 kwargs={"pid_dosyasi": pid_dosyasi,
                                         "log": lambda m, tur: log_yaz(m, tur, etiket="Gözetim")},
                                 daemon=True)
            self._bekci_nobet = {"thread": t, "dur": dur}
            t.start()
        except Exception as e:
            log_yaz(f"Bekçi başlatılamadı: {e}", "UYARI")

    def _calisan_bot_var_mi(self, haric=None):
        return any(i != haric and k["thread"].is_alive() for i, k in self.bot_threads.items())

    def botu_baslat(self, idx):
        if idx in self.yeni_karakter_suruyor:
            log_yaz(f"Hesap {idx}: Yeni karakter açma bitmeden bot başlatılamaz.", "UYARI"); return
        if idx in self.geri_cagir_suruyor:
            log_yaz(f"Hesap {idx}: Kıta geri çağırma bitmeden bot başlatılamaz.", "UYARI"); return
        if idx in self.seviye_okuma_suruyor:
            log_yaz(f"Hesap {idx}: Bina seviyesi okuma bitmeden bot başlatılamaz.", "UYARI"); return
        # Karakter ayarlarını diske kaydet
        w = self.hesap_tablari[idx]
        char_kaydet = w.get("_char_kaydet")
        if char_kaydet:
            char_kaydet()
        
        self._ayarlari_kaydet()
        ayar = self._ayarlari_topla(idx)
        port = ayar["port"]
        if not port:
            log_yaz(f"Hesap {idx}: Port girilmedi!", "HATA"); return
        stop_event = threading.Event()
        thread = threading.Thread(target=self._motor_thread, args=(ayar, stop_event, idx), daemon=True)
        self.bot_threads[idx] = {"thread": thread, "stop_event": stop_event}
        w["btn_baslat"].configure(state="disabled")
        w["btn_durdur"].configure(state="normal")
        self._bekciyi_baslat()
        thread.start()
        log_yaz(f"Hesap {idx} (Port {port}) başlatıldı.", "SİSTEM")

    def _motor_thread(self, ayar, stop_event, idx):
        try:
            motor = BotMotoru(ayar)
            motor.calistir(stop_event=stop_event)
        except Exception:
            import traceback
            log_yaz(f"Bot beklenmeyen bir hatayla çöktü: {traceback.format_exc()[-400:]}", "HATA", etiket="Gözetim")
        # Bekçiye haber: bilerek durdurulduysa sessizce kapanır, değilse "Bot durdu" alarmı verir
        # (bekçi bu satırdan sonra kapanır; nöbet de biter, bot yeniden başlatılınca yeni bekçi açılır)
        if not self._calisan_bot_var_mi(haric=idx):
            if stop_event.is_set():
                log_yaz("BOT_BITTI (arayüzden bilerek durduruldu)", "SİSTEM", etiket="Gözetim")
            else:
                log_yaz("BOT_BITTI", "SİSTEM", etiket="Gözetim")
            nobet = getattr(self, "_bekci_nobet", None)
            if nobet:
                nobet["dur"].set()
        self.after(0, lambda: self._bot_durdu(idx))

    def botu_durdur(self, idx):
        if idx in self.yeni_karakter_suruyor:
            self.yeni_karakter_suruyor[idx].set()
            log_yaz(f"Hesap {idx}: Yeni karakter açma durduruluyor...", "SİSTEM")
        if idx in self.bot_threads:
            self.bot_threads[idx]["stop_event"].set()
            self.hesap_tablari[idx]["btn_durdur"].configure(state="disabled")

    def kitalari_geri_cagir(self, idx):
        """Toplayan tüm kıtaları geri çağırır. Bot aynı hesapta çalışırken çalışmaz (tıklamalar karışır)."""
        calisan = self.bot_threads.get(idx)
        if calisan and calisan["thread"].is_alive():
            log_yaz(f"Hesap {idx}: Bot çalışırken kıtalar geri çağrılamaz, önce botu durdurun.", "UYARI"); return
        ayar = self._ayarlari_topla(idx)
        if not ayar["port"]:
            log_yaz(f"Hesap {idx}: Port girilmedi!", "HATA"); return
        if idx in self.geri_cagir_suruyor:
            log_yaz(f"Hesap {idx}: Kıta geri çağırma zaten sürüyor.", "UYARI"); return
        if idx in self.seviye_okuma_suruyor:
            log_yaz(f"Hesap {idx}: Bina seviyesi okuma sürerken kıtalar geri çağrılamaz.", "UYARI"); return
        self.geri_cagir_suruyor.add(idx)
        w = self.hesap_tablari[idx]
        w["btn_geri_cagir"].configure(state="disabled")
        w["btn_baslat"].configure(state="disabled")
        threading.Thread(target=self._geri_cagir_thread, args=(ayar, idx), daemon=True).start()

    def _geri_cagir_thread(self, ayar, idx):
        try:
            motor = BotMotoru(ayar)
            # Dönüşü bekle: kaynağa hâlâ yürüyen kıtalar varınca onlar da çağrılır
            KitaGeriCagirici(port=motor.port, goz=motor.goz, eller=motor.eller).baslat(donmelerini_bekle=True, max_bekleme_sn=900)
        except Exception as e:
            log_yaz(f"Hesap {idx}: Kıta geri çağırma hatası: {e}", "HATA")
        self.after(0, lambda: self._geri_cagir_bitti(idx))

    def _geri_cagir_bitti(self, idx):
        self.geri_cagir_suruyor.discard(idx)
        w = self.hesap_tablari[idx]
        w["btn_geri_cagir"].configure(state="normal")
        w["btn_baslat"].configure(state="normal")

    def bina_seviyelerini_oku(self, idx):
        """Kayıtlı koordinatlardaki binalara tıklayıp seviyelerini okur, aktif karakterin profiline kaydeder."""
        calisan = self.bot_threads.get(idx)
        if calisan and calisan["thread"].is_alive():
            log_yaz(f"Hesap {idx}: Bot çalışırken bina seviyeleri okunamaz, önce botu durdurun.", "UYARI"); return
        if idx in self.geri_cagir_suruyor or idx in self.seviye_okuma_suruyor:
            log_yaz(f"Hesap {idx}: Başka bir işlem sürüyor, bitmesini bekleyin.", "UYARI"); return
        ayar = self._ayarlari_topla(idx)
        if not ayar["port"]:
            log_yaz(f"Hesap {idx}: Port girilmedi!", "HATA"); return
        self.seviye_okuma_suruyor.add(idx)
        w = self.hesap_tablari[idx]
        for b in ("btn_seviye_oku", "btn_baslat", "btn_geri_cagir"):
            w[b].configure(state="disabled")
        threading.Thread(target=self._seviye_oku_thread, args=(ayar, idx), daemon=True).start()

    def _seviye_oku_thread(self, ayar, idx):
        try:
            from tasks.build import BinaGorevi
            from tasks.character_switch import KarakterGorevi
            motor = BotMotoru(ayar)
            port = motor.port

            # Hangi karakterdeyiz: önce sol üstteki profil resmi, olmazsa kayıtlı durum
            aktif = None
            try:
                aktif, _ = KarakterGorevi(port=port, goz=motor.goz, eller=motor.eller).pp_ile_karakter_bul(
                    ekran=motor.goz.ekran_goruntusu_al(force=True))
            except Exception:
                pass
            if not aktif:
                cf = f"character_state_{port}.json"
                if os.path.exists(cf):
                    with open(cf, 'r', encoding='utf-8') as f:
                        aktif = json.load(f).get("aktif_karakter")
            log_yaz(f"Hesap {idx}: Bina seviyeleri '{aktif or 'varsayilan'}' profili için okunuyor.", "SİSTEM")

            BinaGorevi(port, karakter_adi=aktif, goz=motor.goz, eller=motor.eller).seviyeleri_seritten_tara()
        except Exception as e:
            log_yaz(f"Hesap {idx}: Bina seviyesi okuma hatası: {e}", "HATA")
        self.after(0, lambda: self._seviye_oku_bitti(idx))

    # ═══ Yeni karakter ═══
    def yeni_karakter_ac(self, idx):
        """Yeni karakter açar (Maya), oyunun başlangıç eğitimini geçer ve karakteri bota tanıtır
        (karakter döngüsüne girer, kendi profili oluşur). Bot aynı hesapta çalışırken başlamaz."""
        calisan = self.bot_threads.get(idx)
        if calisan and calisan["thread"].is_alive():
            log_yaz(f"Hesap {idx}: Bot çalışırken yeni karakter açılamaz, önce botu durdurun.", "UYARI"); return
        if idx in self.geri_cagir_suruyor or idx in self.seviye_okuma_suruyor or idx in self.yeni_karakter_suruyor:
            log_yaz(f"Hesap {idx}: Başka bir işlem sürüyor, bitmesini bekleyin.", "UYARI"); return
        ayar = self._ayarlari_topla(idx)
        if not ayar["port"]:
            log_yaz(f"Hesap {idx}: Port girilmedi!", "HATA"); return
        sira = ctk.CTkInputDialog(
            title="Yeni Karakter",
            text="Hangi krallıkta açılsın? Yeni karakter yaratma listesindeki sıra (1-4, 1 = en yeni krallık).\n"
                 "Her krallıkta en fazla 2 karakter olabilir.").get_input()
        if sira is None:
            return
        try:
            sira = int(sira.strip())
            if not 1 <= sira <= 4:
                raise ValueError
        except ValueError:
            log_yaz(f"Hesap {idx}: Krallık sırası 1-4 arası bir sayı olmalı.", "HATA"); return
        ad = ctk.CTkInputDialog(
            title="Yeni Karakter",
            text="Botta görünecek profil adı (boşluksuz). Boş bırakılırsa oyundaki adı kullanılır.").get_input()
        if ad is None:
            return
        stop_event = threading.Event()
        self.yeni_karakter_suruyor[idx] = stop_event
        w = self.hesap_tablari[idx]
        for b in ("btn_yeni_karakter", "btn_baslat", "btn_geri_cagir", "btn_seviye_oku"):
            w[b].configure(state="disabled")
        w["btn_durdur"].configure(state="normal")
        log_yaz(f"Hesap {idx}: Yeni karakter açılıyor ({sira}. krallık). Eğitim ~25 dk sürer; DURDUR ile kesilebilir.", "SİSTEM")
        threading.Thread(target=self._yeni_karakter_thread, args=(ayar, idx, sira - 1, ad.strip(), stop_event),
                         daemon=True).start()

    def _yeni_karakter_thread(self, ayar, idx, krallik_sira, ad, stop_event):
        try:
            from tasks.tutorial import EgitimGorevi
            from tasks.character_switch import KarakterGorevi
            motor = BotMotoru(ayar)
            eg = EgitimGorevi(motor.port, stop_event=stop_event, goz=motor.goz, eller=motor.eller,
                              krallik_sira=krallik_sira)
            if not eg.karakter_olustur():
                log_yaz(f"Hesap {idx}: Yeni karakter oluşturulamadı.", "HATA")
            elif not eg.egitimi_gec():
                log_yaz(f"Hesap {idx}: Eğitim tamamlanamadı; karakter açıldı ama bota eklenmedi.", "HATA")
            elif not stop_event.is_set():
                kayit = KarakterGorevi(port=motor.port, stop_event=stop_event, goz=motor.goz,
                                       eller=motor.eller).yeni_karakteri_kaydet(ad or None)
                if kayit:
                    log_yaz(f"Hesap {idx}: '{kayit}' hazır; bot başlatılınca karakter döngüsüne girer.", "BAŞARILI")
        except Exception as e:
            log_yaz(f"Hesap {idx}: Yeni karakter açma hatası: {e}", "HATA")
        self.after(0, lambda: self._yeni_karakter_bitti(idx))

    def _yeni_karakter_bitti(self, idx):
        self.yeni_karakter_suruyor.pop(idx, None)
        w = self.hesap_tablari[idx]
        for b in ("btn_yeni_karakter", "btn_baslat", "btn_geri_cagir", "btn_seviye_oku"):
            w[b].configure(state="normal")
        w["btn_durdur"].configure(state="disabled")
        yenile = w.get("_profilleri_yukle")
        if yenile:
            yenile()

    def _seviye_oku_bitti(self, idx):
        self.seviye_okuma_suruyor.discard(idx)
        w = self.hesap_tablari[idx]
        for b in ("btn_seviye_oku", "btn_baslat", "btn_geri_cagir"):
            w[b].configure(state="normal")

    # ═══ Telegram ═══
    def _telegram_yukle(self):
        """Kayıtlı Telegram ayarlarını alanlara koyar, token varsa bağlanır."""
        from utils.telegram_kontrol import ayar_oku
        ayar = ayar_oku()
        if ayar.get("token"):
            self.tg_token.insert(0, ayar["token"])
            self.tg_chat.insert(0, ayar.get("chat_id", ""))
            self._telegram_baglan(ayar["token"], ayar.get("chat_id", ""))

    def _telegram_kaydet(self):
        from utils.telegram_kontrol import ayar_kaydet
        token, chat_id = self.tg_token.get().strip(), self.tg_chat.get().strip()
        if not token:
            log_yaz("Telegram: token girilmedi.", "HATA"); return
        ayar_kaydet(token, chat_id)
        self._telegram_baglan(token, chat_id)

    def _telegram_baglan(self, token, chat_id):
        from utils.telegram_kontrol import TelegramKontrol
        if self.telegram:
            self.telegram.durdur()
        self.tg_durum.configure(text="🟡 Bağlanıyor...")
        self.telegram = TelegramKontrol(self, token, chat_id)
        tg = self.telegram

        def _baglan():
            basarili = tg.baslat()  # Ağ isteği: arayüzü dondurmasın diye ayrı thread'de
            if basarili and not chat_id:
                metin = "🟡 Bağlı — sohbet ID bekleniyor"
            else:
                metin = "🟢 Bağlı" if basarili else "🔴 Bağlanamadı"
            self.after(0, lambda: self.tg_durum.configure(text=metin))
        threading.Thread(target=_baglan, daemon=True).start()

    def _bot_durdu(self, idx):
        w = self.hesap_tablari[idx]
        w["btn_baslat"].configure(state="normal")
        w["btn_durdur"].configure(state="disabled")

    def konsola_yaz(self, mesaj):
        self.after(0, self._konsola_yaz_safe, mesaj)

    def _konsola_yaz_safe(self, mesaj):
        self.konsol.configure(state="normal")
        self.konsol.insert("end", mesaj + "\n")
        self.konsol.see("end")
        self.konsol.configure(state="disabled")


if __name__ == "__main__":
    app = BotApp()
    app.mainloop()
