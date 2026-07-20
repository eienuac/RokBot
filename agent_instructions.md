# Rise of Kingdoms Bot - Agent ve Geliştirici Kılavuzu

Bu belge, bu projenin yapısını anlamak, yeni özellikler eklemek, hataları ayıklamak ve kod yazarken dikkat edilmesi gereken standartları öğrenmek için tasarlanmış bir **AI Agent ve Geliştirici Kılavuzudur**. Projeyi geliştirmeden veya değiştirmeden önce bu kuralları mutlaka okuyunuz.

---

## 📂 Proje Dizin Yapısı

Proje modüler bir yapıya sahiptir. Klasörlerin görevleri ve içerdikleri anahtar dosyalar aşağıda belirtilmiştir:

*   **`/core`**: Botun temel motoru, bağlantı ve giriş (input) altyapısı.
    *   [adb_client.py](file:///c:/riseofkingdom/core/adb_client.py): Emulator (`EmulatorBaglantisi`) bağlantısı, gaussian sapmalı insansı tıklama ve tuş basımı.
    *   [input_manager.py](file:///c:/riseofkingdom/core/input_manager.py): Alt seviye `sendevent` ve Bezier eğrisi tabanlı insansı kaydırma (`human_swipe`) işlemleri.
    *   [bot_engine.py](file:///c:/riseofkingdom/core/bot_engine.py): Ana bot döngüsü (`BotMotoru`), cooldown takibi ve insansı mola/dikkat dağıtma mekanizmaları.
    *   [app_state.py](file:///c:/riseofkingdom/core/app_state.py): Çalışma zamanı durum değişkenleri.
*   **`/tasks`**: Botun gerçekleştirdiği spesifik oyun içi görevler.
    *   [rss.py](file:///c:/riseofkingdom/tasks/rss.py): Haritada kaynak arama ve kıtaları toplamaya gönderme.
    *   [barbar.py](file:///c:/riseofkingdom/tasks/barbar.py): AP takibi ve otomatik barbar avlama.
    *   [build.py](file:///c:/riseofkingdom/tasks/build.py): Şehir içi bina geliştirme takibi.
    *   [training.py](file:///c:/riseofkingdom/tasks/training.py): Asker eğitimi ve boş kışla takibi.
    *   [hospital.py](file:///c:/riseofkingdom/tasks/hospital.py): Yaralı askerleri iyileştirme.
    *   [scout.py](file:///c:/riseofkingdom/tasks/scout.py) & [scout_v2.py](file:///c:/riseofkingdom/tasks/scout_v2.py): Keşifçi gönderme otomasyonu.
    *   [character_switch.py](file:///c:/riseofkingdom/tasks/character_switch.py): Hesaplar arası geçiş.
*   **`/vision`**: Ekran okuma, OCR ve şablon eşleştirme modülleri.
    *   [screen_reader.py](file:///c:/riseofkingdom/vision/screen_reader.py): Ekran görüntüsü alma (cache'li), görsel arama (`ekranda_resim_bul`), OCR (`bolgesel_yazi_oku`) ve şehir/harita tespiti.
    *   [ocr_parser.py](file:///c:/riseofkingdom/vision/ocr_parser.py): Metin işleme ve filtreleme.
    *   `/templates`: Görsel eşleştirme için kullanılan şablon resimler (`.png`).
*   **`/utils`**: Yardımcı kütüphaneler.
    *   [cooldown_tracker.py](file:///c:/riseofkingdom/utils/cooldown_tracker.py): Görevlerin cooldown (bekleme süresi) takibi.
    *   [logger.py](file:///c:/riseofkingdom/utils/logger.py): Bot loglama altyapısı (`log_yaz`).
    *   [navigation.py](file:///c:/riseofkingdom/utils/navigation.py): Şehre geri dönme gibi navigasyon yardımcıları.
    *   [humanizer.py](file:///c:/riseofkingdom/utils/humanizer.py): Rastgele gecikme süreleri.
*   **`/dashboard`**: Botun web tabanlı izleme ve yönetim arayüzü (HTML/JS).
*   **Kök Dizin (Root)**:
    *   [main.py](file:///c:/riseofkingdom/main.py): Uygulama giriş noktası, Windows konsol gizleme ve Tkinter başlatma.
    *   [gui.py](file:///c:/riseofkingdom/gui.py): CustomTkinter tabanlı kullanıcı arayüzü.
    *   [web_server.py](file:///c:/riseofkingdom/web_server.py): Arayüz ve bot motoru iletişimi için FastAPI sunucusu.
    *   [requirements.txt](file:///c:/riseofkingdom/requirements.txt): Gerekli Python kütüphaneleri.

---

## 🛠️ Temel API'ler ve Kullanım Şekilleri

Kod yazarken veya düzenlerken aşağıdaki sınıfları ve metotları kullanmalısınız. **Asla doğrudan `subprocess` ile ADB tıklaması yapmayın.**

### 1. Tıklama ve Giriş İşlemleri (`EmulatorBaglantisi`)
*Sınıf:* `core.adb_client.EmulatorBaglantisi` (bot motorunda `self.eller` olarak tanımlıdır).

*   **İnsansı Tıklama:**
    ```python
    # Merkez x, y koordinatlarına butonun genişlik ve yüksekliğini belirterek gaussian sapma ile tıklar.
    # %50 ihtimalle tıklama öncesi kısa bir tepki süresi simüle eder.
    self.eller.insansi_tikla(merkez_x=500, merkez_y=300, genislik=50, yukseklik=20)
    ```
*   **İnsansı Kaydırma:**
    ```python
    # (x1, y1) noktasından (x2, y2) noktasına Bezier eğrisi çizerek insansı hızla kaydırır.
    self.eller.insansi_kaydir(x1=800, y1=450, x2=200, y2=450)
    ```
*   **Fiziksel Tuş Basımı:**
    ```python
    # Geri tuşu (Android Keycode 4) gibi tuşlara bas-bırak simülasyonu ile basar.
    self.eller.tus_bas(tus_kodu=4)
    ```

### 2. Ekran Okuma ve Görsel Algılama (`EkranOkuyucu`)
*Sınıf:* `vision.screen_reader.EkranOkuyucu` (bot motorunda `self.goz` olarak tanımlıdır).

*   **Şablon Bulma (Template Matching):**
    ```python
    # Ekranda belirtilen png şablonunu arar.
    btn = self.goz.ekranda_resim_bul("map_butonu.png", threshold=0.75)
    if btn:
        # Bulunduğunda merkez koordinatları ve boyutları döner: btn["x"], btn["y"], btn["w"], btn["h"]
        self.eller.insansi_tikla(btn["x"], btn["y"], btn["w"], btn["h"])
    ```
*   **Çoklu Şablon Bulma:**
    ```python
    # Aynı görselden birden fazla varsa (örn: 'Git' butonu listesi) hepsini bulur ve yukarıdan aşağıya (Y eksenine) göre sıralar.
    git_butonlari = self.goz.ekranda_coklu_bul("git_butonu.png", threshold=0.7)
    for buton in git_butonlari:
        self.log(f"Buton bulundu: {buton['x']}, {buton['y']}")
    ```
*   **Bölgesel OCR (Yazı Okuma):**
    ```python
    # Ekranın belirli bir bölgesini kırpar, çözünürlüğü artırır ve tesseract ile Türkçe OCR yapar.
    metin = self.goz.bolgesel_yazi_oku(x1=200, y1=10, x2=800, y2=60, lang='tur')
    ```
*   **Şehir/Harita Durum Kontrolü:**
    ```python
    if self.goz.sehirde_miyim():
        self.log("Şehir içerisindeyiz.")
    elif self.goz.haritada_miyim():
        self.log("Dünya haritasındayız.")
    ```

### 3. Loglama (`logger`)
*Modül:* `utils.logger`

*   **Log Yazma:**
    ```python
    from utils.logger import log_yaz
    # log_yaz(mesaj, kategori, etiket)
    log_yaz("Asker eğitimi başlatıldı", "EĞİTİM", etiket=self.port)
    ```

---

## 🛡️ Hile Koruması ve Anti-Detection Mekanizmaları

Bu bot, oyun yönetiminin makro tespit algoritmalarını (Anti-Cheat) atlatmak için gelişmiş teknikler kullanır. Bu yapıyı bozacak kodlar yazmayın:

1.  **Ekran Görüntüsü Önbelleği (Screencap Cache):**
    `EkranOkuyucu` ardışık ADB ekran görüntüsü isteklerini engeller. Son ekran görüntüsü `0.8 saniye` boyunca önbelleğe alınır. Hızlı döngülerde sürekli ekran görüntüsü çekerek CPU ve ADB hattını yormayın.
2.  **Görsel Arama Soğuma Süresi (Image Search Cooldown):**
    Eğer bir şablon resim ekranda arandıysa ve **bulunamadıysa**, o görsel 8 saniye boyunca tekrar aranmaz, doğrudan `None` dönülür. Bu sayede botun ekranda olmayan bir şeyi çılgınca arayarak şüpheli davranış sergilemesi engellenir.
3.  **Gaussian Tıklama Sapması:**
    Tıklamalar hiçbir zaman tam olarak aynı piksele gitmez. Butonun merkezine yakın yoğunlaşan ancak kenarlara doğru doğal olarak yayılan rastgele piksel sapmaları eklenir.
4.  **İnsansı Mola ve Dikkat Dağıtma (`BotMotoru.calistir`):**
    Bot motoru çalışırken rastgele zamanlarda duraklar (`dikkati_dagil`), haritayı rastgele sürükler (`rastgele_davranis`), profile tıklar (`rastgele_profil_bak`), sohbeti açar (`rastgele_sohbet_bak`) veya menüyü kurcalar. Bu davranışlar botun organik bir oyuncu gibi görünmesini sağlar.

---

## 📝 Yeni Görev (Task) Ekleme Standartları

Yeni bir otomatik görev (örneğin: `tasks/vip_collect.py` - Günlük VIP puanı toplama) eklerken şu adımları izleyin:

1.  **Görevi Tanımlayın:** `tasks/` klasöründe yeni bir dosya oluşturun.
2.  **Standart Sınıf Yapısını Kurun:**
    ```python
    import time
    from utils.logger import log_yaz
    from utils.humanizer import rastgele_bekle

    class VipToplayici:
        def __init__(self, port, stop_event, goz, eller):
            self.port = str(port)
            self.stop_event = stop_event
            self.goz = goz
            self.eller = eller

        def log(self, mesaj, tur="VIP"):
            log_yaz(mesaj, tur, etiket=self.port)

        def baslat(self):
            self.log("VIP Toplama görevi başladı.")
            # Görev adımları
            # Her kritik adımda stop_event kontrolü yapın!
            if self.stop_event and self.stop_event.is_set():
                return False
            
            # Navigasyon ve eylemler...
            return True
    ```
3.  **Bot Motoruna Entegre Edin:** `core/bot_engine.py` dosyasına import edin, cooldown tanımlayın ve `calistir()` döngüsünün uygun yerine ekleyin.

---

## ⚠️ AI Agent Geliştirme Kuralları (Kritik Kurallar)

1.  **Statik Bekleme Yapmayın:** Kodda `time.sleep(5)` gibi sabit süreler yerine, insan davranışını taklit etmek için `time.sleep(random.uniform(0.5, 1.8))` veya `utils.humanizer.rastgele_bekle` kullanın.
2.  **Çözünürlük Standardı:** Tüm koordinatlar **1920x1080** ekran çözünürlüğüne göre hesaplanmalıdır. `InputManager` alt seviyede bu koordinatları otomatik olarak emülatörün gerçek dokunmatik paneli boyutuna (`ABS_X`/`ABS_Y`) dönüştürür. Koordinat eklerken kesinlikle 1920x1080 oranını bozmayın.
3.  **Durdurulabilir Döngüler:** Tüm uzun döngüler ve görevler `stop_event` nesnesini dinlemelidir. Kullanıcı arayüzden botu durdurduğunda botun anında durabilmesi için `if self.stop_event and self.stop_event.is_set(): break` kontrollerini eksik etmeyin.
4.  **Hata Yönetimi (Try-Except):** Görüntü işleme ve ADB işlemlerinde beklenmeyen çökmeleri engellemek için kritik operasyonları `try-except` bloklarına alın ve hataları `log_yaz(..., "HATA")` ile kaydedin.
5.  **Navigasyonu Garanti Altına Alın:** Bir göreve başlamadan önce botun nerede olduğunu (`sehirde_miyim()`) kontrol edin. Görev bittikten veya başarısız olduktan sonra mutlaka `utils.navigation.sehre_don_garanti` kullanarak botu güvenli durum olan şehre geri döndürün.
