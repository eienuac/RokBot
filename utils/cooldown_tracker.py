import json
import os
import time


class CooldownTracker:
    """
    Her port için cooldown sürelerini diske kaydeder.
    Bot kapanıp açılsa bile son çalışma zamanı hatırlanır.
    """
    def __init__(self, port):
        self.port = str(port)
        self.dosya = f"cooldown_state_{self.port}.json"
        self.veriler = self._yukle()

    def _yukle(self):
        if os.path.exists(self.dosya):
            try:
                with open(self.dosya, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {}

    def _kaydet(self):
        try:
            with open(self.dosya, 'w', encoding='utf-8') as f:
                json.dump(self.veriler, f, indent=2)
        except:
            pass

    def hazir_mi(self, modul, cooldown_sn):
        """Modülün cooldown süresi doldu mu?"""
        son = self.veriler.get(modul, 0)
        return (time.time() - son) >= cooldown_sn

    def guncelle(self, modul):
        """Modülün son çalışma zamanını şu an olarak güncelle."""
        self.veriler[modul] = time.time()
        self._kaydet()

    def sifirla(self, modul):
        """Modülün cooldownını sıfırla (hemen çalışsın)."""
        self.veriler[modul] = 0
        self._kaydet()

    def kalan_sure_sn(self, modul, cooldown_sn):
        """Kalan süreyi saniye cinsinden döner."""
        son = self.veriler.get(modul, 0)
        kalan = cooldown_sn - (time.time() - son)
        return max(0, kalan)

    def kalan_sure_str(self, modul, cooldown_sn):
        """Kalan süreyi okunabilir formatta döner."""
        son = self.veriler.get(modul, 0)
        kalan = cooldown_sn - (time.time() - son)
        kalan = max(0, kalan)
        if kalan == 0:
            return "✅ Hazır"
        dakika = int(kalan // 60)
        saniye = int(kalan % 60)
        if dakika >= 60:
            saat = dakika // 60
            dk = dakika % 60
            return f"⏳ {saat}sa {dk}dk"
        if dakika > 0:
            return f"⏳ {dakika}dk {saniye}sn"
        return f"⏳ {saniye}sn"
