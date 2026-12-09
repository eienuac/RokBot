import time
import random
import math
from utils.logger import log_yaz


def log_normal_suresi(min_val, max_val):
    """
    Generates a log-normal random variable between min_val and max_val.
    The distribution is skewed towards the lower end (simulating quick human reactions),
    but contains a long tail extending up to max_val (and occasionally slightly beyond).
    
    Anti-Cheat: Sigma değeri sabit değil, saat dilimine göre değişir.
    """
    span = max_val - min_val
    if span <= 0:
        return min_val

    # Median is placed at 30% of the span to skew towards faster times
    median = span * 0.3
    if median <= 0:
        return min_val

    mu = math.log(median)
    
    # Anti-Cheat: Dinamik sigma — saate göre tepki profili değişir
    saat = time.localtime().tm_hour
    if 0 <= saat < 7:
        # Gece: Daha yavaş tepkiler (uykulu oyuncu)
        sigma = random.uniform(0.55, 0.75)
    elif 7 <= saat < 12:
        # Sabah: Orta hız
        sigma = random.uniform(0.40, 0.55)
    elif 12 <= saat < 18:
        # Öğlen/öğleden sonra: Normal
        sigma = random.uniform(0.35, 0.50)
    else:
        # Akşam: Hızlı (uyanık, odaklanmış)
        sigma = random.uniform(0.30, 0.45)

    val = random.lognormvariate(mu, sigma)
    res = min_val + val

    # Allow the long tail to stretch slightly past max_val, but limit extreme cases
    max_limit = max_val + span * 1.0
    return max(min_val, min(res, max_limit))


def rastgele_bekle(min_saniye=0.5, max_saniye=1.5, bilgi_ver=False):
    """
    Anti-Ban odaklı rastgele bekleme. Log-normal dağılım kullanır.
    Anti-Cheat: Mikro-dalgınlık ihtimali artırıldı ve sınır esnemeleri eklendi.
    """
    # 1. Min ve Max sınırlarını %10-25 oranında rastgele esnet (Hep aynı sınırlar kullanılmasın)
    esneme_min = random.uniform(0.75, 1.15)
    esneme_max = random.uniform(0.85, 1.25)
    dinamik_min = min_saniye * esneme_min
    dinamik_max = max_saniye * esneme_max
    
    if dinamik_max <= dinamik_min:
        dinamik_max = dinamik_min + 0.3
        
    bekleme_suresi = log_normal_suresi(dinamik_min, dinamik_max)

    # 2. Şimdilik dalgınlık tamamen kapatıldı (Kullanıcı İsteği)
    if False:  # Eskisi: random.random() < 0.05
        ek_bekleme = random.uniform(30.0, 60.0)
        bekleme_suresi += ek_bekleme
        log_yaz(f"Dalgınlık Simülasyonu: Oyuncu başka bir şeye bakıyor, +{ek_bekleme:.1f}sn eklendi.", "GİZLİ")
    else:
        # Daha kısa (2-8 saniyelik) anlık dalgınlık ihtimalleri (gece/gündüz)
        kisa_dalginlik_ihtimali = 0.00  # Tamamen kapatıldı

        if random.random() < kisa_dalginlik_ihtimali:
            ek_bekleme = random.uniform(2.5, 8.0)
            bekleme_suresi += ek_bekleme
            log_yaz(f"Kısa dalgınlık: +{ek_bekleme:.1f}sn", "GİZLİ")

    # Gece ve uzun oturumda oyuncu yavaşlar
    from utils.dokunma import yorgunluk_carpani
    bekleme_suresi *= yorgunluk_carpani()

    if bilgi_ver:
        log_yaz(f"Rastgele bekleniyor: {bekleme_suresi:.2f} saniye", "BİLGİ")

    time.sleep(bekleme_suresi)


def insansi_bekle(bekleme_ms=1000):
    """İnsansı gecikme. Log-normal dağılım kullanır."""
    bekleme_suresi = bekleme_ms / 1000.0
    if bekleme_suresi <= 0.05:
        time.sleep(max(0.01, bekleme_suresi))
        return

    min_val = bekleme_suresi * 0.6
    max_val = bekleme_suresi * 1.4
    res = log_normal_suresi(min_val, max_val)
    time.sleep(res)


def tepki_gecikmesi():
    """Bir iş hazır olduktan sonra oyuncunun oyuna dönme gecikmesi (saniye).
    Çoğu zaman hızlı döner, arada telefona geç bakar: %80 3-60 sn, %15 1-5 dk, %5 5-15 dk."""
    r = random.random()
    if r < 0.80:
        return min(60.0, log_normal_suresi(3, 60))
    if r < 0.95:
        return min(300.0, log_normal_suresi(60, 300))
    return min(900.0, log_normal_suresi(300, 900))
