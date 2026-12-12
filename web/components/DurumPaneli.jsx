"use client";
import { useEffect, useState } from "react";
import { useDurum, goreli, saatMetni } from "../lib/useDurum";
import { MODULLER, OYNANSIN } from "../lib/moduller";
import { kisalt } from "../lib/bicim";

const KOMUT_ADI = { durdur: "Botu durdur", baslat: "Botu başlat", modul: "Modül" };

// Botun genel durumu: ajan haberleşmesi, süreç, mola
function botDurumu(d, simdi) {
  if (!d) return { ad: "Veri yok", sinif: "sonuk", aciklama: "Ajan henüz hiç durum göndermedi." };
  const v = d.veri;
  const gecikme = simdi - d.guncelleme;
  if (gecikme > (v.aralik_sn || 600) * 1000 + 120000) {
    return { ad: "Bağlantı yok", sinif: "sonuk", aciklama: `Bilgisayardaki ajan ${goreli(-gecikme)} haber verdi. Bilgisayar kapalı ya da internet yok olabilir.` };
  }
  if (!v.calisiyor) {
    return { ad: "Durdu", sinif: "kritik", aciklama: v.uzaktan_durduruldu ? "Panelden durduruldu." : "Bot süreci çalışmıyor." };
  }
  if (v.durduruluyor) return { ad: "Duruyor…", sinif: "uyari", aciklama: "Elindeki işi bitirince duracak." };
  if (v.mola && v.mola.bitis * 1000 > simdi) {
    return { ad: v.mola.tur, sinif: "uyari", aciklama: `Bitiş: ${saatMetni(v.mola.bitis * 1000)} (${goreli(v.mola.bitis * 1000 - simdi)})` };
  }
  return { ad: "Çalışıyor", sinif: "iyi", aciklama: v.aktif_karakter ? `Aktif karakter: ${v.aktif_karakter}` : "" };
}

// 13530 sn -> "3 sa 45 dk"
function sureMetni(sn) {
  const dk = Math.round(sn / 60);
  return dk < 60 ? `${dk} dk` : `${Math.floor(dk / 60)} sa ${dk % 60} dk`;
}

function zamanlayici(sn, simdi) {
  if (!sn) return "—";
  const fark = sn * 1000 - simdi;
  return fark <= 0 ? "hazır" : goreli(fark);
}

export default function DurumPaneli() {
  const { veri, hata, yenile } = useDurum(10000);
  const [simdi, setSimdi] = useState(Date.now());
  const [port, setPort] = useState(null);
  const [bekleyen, setBekleyen] = useState({}); // "karakter:modul" -> istenen değer
  const [gonderiliyor, setGonderiliyor] = useState(false);

  useEffect(() => { const t = setInterval(() => setSimdi(Date.now()), 1000); return () => clearInterval(t); }, []);

  const durumlar = veri?.durumlar ?? [];
  const d = durumlar.find((x) => x.port === port) ?? durumlar[0];
  const v = d?.veri;
  // Sunucu ile tarayıcı saati farkı (ajan zamanları bilgisayar saatine göre)
  const saatFarki = veri ? veri.simdi - Date.now() : 0;
  const an = simdi + saatFarki;

  // Ajan yeni değeri bildirince bekleyen işaretini kaldır
  useEffect(() => {
    if (!v) return;
    setBekleyen((b) => {
      const yeni = { ...b };
      for (const anahtar of Object.keys(b)) {
        const [kar, mod] = anahtar.split(":");
        const k = v.karakterler?.find((x) => x.ad === kar);
        if (k && k.moduller[mod] === b[anahtar]) delete yeni[anahtar];
      }
      return yeni;
    });
  }, [v]);

  async function komutGonder(komut, arg) {
    setGonderiliyor(true);
    try {
      const r = await fetch("/api/komut", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ port: d.port, komut, arg }),
      });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).hata || "Gönderilemedi");
      await yenile();
      return true;
    } catch (e) {
      alert(e.message);
      return false;
    } finally {
      setGonderiliyor(false);
    }
  }

  async function modulDegistir(karakter, modul, deger) {
    const anahtar = `${karakter}:${modul}`;
    setBekleyen((b) => ({ ...b, [anahtar]: deger }));
    if (!(await komutGonder("modul", { karakter, modul, deger }))) {
      setBekleyen((b) => { const y = { ...b }; delete y[anahtar]; return y; });
    }
  }

  if (!veri) return <div className="bos">{hata || "Yükleniyor…"}</div>;
  if (!d) {
    return (
      <div className="kart">
        <h2>Ajan bağlı değil</h2>
        <p className="soluk">Bilgisayarda <code>gozetim\uzak.py</code> henüz durum göndermedi.</p>
      </div>
    );
  }

  const bd = botDurumu(d, an);
  const gecikme = an - d.guncelleme;
  const yavas = (v.aralik_sn || 0) >= 60;
  const son24 = Object.fromEntries(veri.son24.filter((r) => r.port === d.port).map((r) => [r.karakter, r.toplam]));
  const komutlar = veri.komutlar.filter((k) => k.port === d.port).slice(0, 8);

  return (
    <>
      {hata && <div className="uyari-serit">Bağlantı sorunu: {hata}</div>}
      {durumlar.length > 1 && (
        <div className="filtre">
          <label>Hesap (port)
            <select value={d.port} onChange={(e) => setPort(e.target.value)}>
              {durumlar.map((x) => <option key={x.port} value={x.port}>{x.port}</option>)}
            </select>
          </label>
        </div>
      )}

      <div className="durum-ust">
        <div className={`durum-rozet ${bd.sinif}`}>
          <span className="nokta" aria-hidden="true" />
          <div>
            <div className="durum-ad">{bd.ad}</div>
            <div className="soluk">{bd.aciklama}</div>
          </div>
        </div>
        <div className="durum-dugmeler">
          {v.calisiyor ? (
            <button className="tehlike" disabled={gonderiliyor || v.durduruluyor}
              onClick={() => confirm("Bot elindeki işi bitirip duracak. Emin misin?") && komutGonder("durdur")}>
              ■ Botu durdur
            </button>
          ) : (
            <button className="ana" disabled={gonderiliyor}
              onClick={() => confirm("Bot bilgisayarda yeniden başlatılsın mı?") && komutGonder("baslat")}>
              ▶ Botu başlat
            </button>
          )}
        </div>
      </div>

      <div className="kutular">
        <div className="kutu">
          <div className="etiket">Aktif karakter</div>
          <div className="deger kucuk">{v.aktif_karakter || "—"}</div>
        </div>
        <div className="kutu genis">
          <div className="etiket">Son eylem</div>
          <div className="eylem">{v.son_eylem?.metin || "—"}</div>
          {v.son_eylem && <div className="not">{goreli(v.son_eylem.zaman * 1000 - an)}</div>}
        </div>
        <div className="kutu">
          <div className="etiket">Ajan bağlantısı</div>
          <div className="deger kucuk">{goreli(-gecikme)}</div>
          <div className="not">{yavas ? "Yavaş mod: panel açıldı, birkaç saniyede canlıya geçer" : "Canlı: 10 sn'de bir güncelleniyor"}</div>
        </div>
      </div>

      {v.sorun && (
        <div className="uyari-serit kritik">
          <b>Bekçi sorun yakaladı:</b> {v.sorun.baslik} — {v.sorun.ozet} <span className="soluk">({goreli(v.sorun.zaman * 1000 - an)})</span>
          {" "}<a href="/loglar">Ayrıntı</a>
        </div>
      )}

      {komutlar.length > 0 && (
        <div className="kart">
          <h2>Son komutlar</h2>
          <ul className="komutlar">
            {komutlar.map((k) => (
              <li key={k.id}>
                <span className={`komut-durum ${k.bitti ? "iyi" : k.alindi ? "uyari" : "sonuk"}`}>
                  {k.bitti ? "✓ Tamam" : k.alindi ? "… Uygulanıyor" : "⏳ Bekliyor"}
                </span>
                <span>{KOMUT_ADI[k.komut]}{k.komut === "modul" && k.arg ? `: ${k.arg.karakter} · ${k.arg.modul === OYNANSIN ? "Oynansın" : MODULLER.find(([a]) => a === k.arg.modul)?.[1] ?? k.arg.modul} ${k.arg.deger ? "aç" : "kapat"}` : ""}</span>
                <span className="soluk">{k.sonuc || goreli(k.olusturma - an)}</span>
              </li>
            ))}
          </ul>
          {yavas && komutlar.some((k) => !k.alindi) && (
            <div className="not soluk">Ajan şu an yavaş modda; bekleyen komut birkaç saniye içinde alınır.</div>
          )}
        </div>
      )}

      <h2 className="bolum">Karakterler</h2>
      <div className="karakterler">
        {(v.karakterler || []).map((k) => {
          const oAnahtar = `${k.ad}:${OYNANSIN}`;
          const oBekliyor = oAnahtar in bekleyen;
          const oynansin = oBekliyor ? bekleyen[oAnahtar] : k.moduller[OYNANSIN] !== false;
          return (
          <div key={k.ad} className={`kart karakter ${k.aktif ? "aktif" : ""} ${oynansin ? "" : "kapali"}`}>
            <div className="karakter-ust">
              <h3>{k.ad}</h3>
              {k.aktif && <span className="etiket-rozet">Aktif</span>}
              {!oynansin && <span className="etiket-rozet kapali-rozet">Oynanmıyor</span>}
              <label className={`anahtar oynansin ${oBekliyor ? "bekliyor" : ""}`} title="Kapalıysa bot bu karaktere geçmez">
                <input type="checkbox" checked={oynansin} disabled={oBekliyor}
                  onChange={(e) => modulDegistir(k.ad, OYNANSIN, e.target.checked)} />
                <span className="kaydirici" aria-hidden="true" />
                <span>Oynansın</span>
              </label>
            </div>
            <dl className="bilgiler">
              {[
                ["Bugün aktif", k.bugun_aktif ? sureMetni(k.bugun_aktif) : null],
                ["Bugün oturum açık", k.bugun_oturum ? sureMetni(k.bugun_oturum) : null],
                ["Son 24 saat", son24[k.ad] ? kisalt(son24[k.ad]) : null],
                ["Eğitim", k.moduller.egitim_aktif && k.egitim_sonraki ? zamanlayici(k.egitim_sonraki, an) : null],
                ["Toplama", k.moduller.rss_aktif && k.rss_sonraki ? zamanlayici(k.rss_sonraki, an) : null],
                ["İnşaat", k.moduller.bina_aktif && k.insaat_sonraki ? zamanlayici(k.insaat_sonraki, an) : null],
                ["Akademi", k.moduller.akademi_aktif && k.akademi_sonraki ? zamanlayici(k.akademi_sonraki, an) : null],
                ["Rapor okuma", k.rapor_son_okuma ? goreli(k.rapor_son_okuma * 1000 - an) : null],
              ].filter(([, deger]) => deger).map(([ad, deger]) => (
                <div key={ad} className="bilgi"><dt>{ad}</dt><dd>{deger}</dd></div>
              ))}
            </dl>
            <div className="moduller">
              {MODULLER.map(([anahtar, ad]) => {
                const bekliyor = `${k.ad}:${anahtar}` in bekleyen;
                const acik = bekliyor ? bekleyen[`${k.ad}:${anahtar}`] : k.moduller[anahtar];
                return (
                  <label key={anahtar} className={`anahtar ${bekliyor ? "bekliyor" : ""}`}>
                    <input type="checkbox" checked={!!acik} disabled={bekliyor}
                      onChange={(e) => modulDegistir(k.ad, anahtar, e.target.checked)} />
                    <span className="kaydirici" aria-hidden="true" />
                    <span>{ad}</span>
                  </label>
                );
              })}
            </div>
          </div>
          );
        })}
      </div>
    </>
  );
}
