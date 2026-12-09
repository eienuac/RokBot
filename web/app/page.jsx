import { sql, tabloyuHazirla } from "../lib/db";
import GunlukGrafik from "../components/GunlukGrafik";
import { kisalt } from "../lib/bicim";

export const dynamic = "force-dynamic";

const KAYNAK_ADI = { gida: "Gıda", odun: "Odun", tas: "Taş", altin: "Altın" };
const sayi = (n) => Number(n || 0).toLocaleString("tr-TR");
const dolar = (n) => "$" + Number(n || 0).toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default async function Rapor({ searchParams }) {
  const p = await searchParams;
  const gun = [1, 7, 30, 0].includes(Number(p.gun)) ? Number(p.gun) : 7;
  const fiyat = Math.max(0, Number(p.fiyat) || 10); // 100M kaynak başına $
  const karakter = typeof p.karakter === "string" ? p.karakter : "";

  await tabloyuHazirla();
  const db = sql();
  // Zamanlar oyundaki yerel saatle (Türkiye) saklanıyor
  const simdi = (await db`SELECT (now() AT TIME ZONE 'Europe/Istanbul') AS s`)[0].s;
  const gunSql = gun || 36500; // "tümü" = 100 yıl
  const k = karakter || null;

  const [ozet, gunluk, karakterler, sonKayitlar, tumKarakterler] = await Promise.all([
    db`SELECT COALESCE(SUM(toplam),0)::bigint AS toplam, COUNT(*)::int AS adet,
              COALESCE(SUM(toplam) FILTER (WHERE zaman > (now() AT TIME ZONE 'Europe/Istanbul') - interval '24 hours'),0)::bigint AS son24,
              MIN(zaman) AS ilk
       FROM toplama WHERE zaman >= (now() AT TIME ZONE 'Europe/Istanbul') - make_interval(days => ${gunSql}) AND (${k}::text IS NULL OR karakter = ${k})`,
    db`SELECT to_char(zaman, 'YYYY-MM-DD') AS gun, kaynak, SUM(toplam)::bigint AS toplam
       FROM toplama WHERE zaman >= (now() AT TIME ZONE 'Europe/Istanbul') - make_interval(days => ${gunSql}) AND (${k}::text IS NULL OR karakter = ${k})
       GROUP BY 1, 2 ORDER BY 1`,
    db`SELECT karakter, SUM(toplam)::bigint AS toplam, COUNT(*)::int AS adet,
              COALESCE(SUM(toplam) FILTER (WHERE zaman > (now() AT TIME ZONE 'Europe/Istanbul') - interval '24 hours'),0)::bigint AS son24,
              MIN(zaman) AS ilk, to_char(MAX(zaman), 'DD.MM HH24:MI') AS son
       FROM toplama WHERE zaman >= (now() AT TIME ZONE 'Europe/Istanbul') - make_interval(days => ${gunSql}) AND (${k}::text IS NULL OR karakter = ${k})
       GROUP BY karakter ORDER BY toplam DESC`,
    db`SELECT karakter, to_char(zaman, 'DD.MM HH24:MI') AS saat, seviye, kaynak, x, y, miktar, bonus, toplam
       FROM toplama WHERE zaman >= (now() AT TIME ZONE 'Europe/Istanbul') - make_interval(days => ${gunSql}) AND (${k}::text IS NULL OR karakter = ${k})
       ORDER BY toplama.zaman DESC LIMIT 50`,
    db`SELECT DISTINCT karakter FROM toplama ORDER BY karakter`,
  ]);

  const o = ozet[0];
  // Ortalama için gün sayısı: ilk kayıttan bugüne geçen süre (seçilen dönemden uzun olamaz, en az 1 gün)
  const kayitGunu = o.ilk ? (new Date(simdi) - new Date(o.ilk)) / 86400000 : 1;
  const gunSayisi = Math.max(1, gun ? Math.min(gun, kayitGunu) : kayitGunu);
  const gunlukOrt = Number(o.toplam) / gunSayisi;
  const deger = (miktar) => (Number(miktar) / 1e8) * fiyat;

  const gunMap = {};
  for (const r of gunluk) {
    gunMap[r.gun] ??= { gun: r.gun, gida: 0, odun: 0, tas: 0, altin: 0 };
    if (r.kaynak in gunMap[r.gun]) gunMap[r.gun][r.kaynak] += Number(r.toplam);
  }
  const gunler = Object.values(gunMap);

  return (
    <div className="sayfa">
      <div className="ust">
        <div>
          <h1>Toplama Raporları</h1>
          <div className="alt">Bot her karakterden ayrılırken oyundaki toplama raporlarını okuyup buraya gönderir.</div>
        </div>
        <form action="/api/cikis" method="post"><button type="submit">Çıkış</button></form>
      </div>

      <form className="filtre" method="get">
        <label>Dönem
          <select name="gun" defaultValue={String(gun)}>
            <option value="1">Son 24 saat</option>
            <option value="7">Son 7 gün</option>
            <option value="30">Son 30 gün</option>
            <option value="0">Tümü</option>
          </select>
        </label>
        <label>Karakter
          <select name="karakter" defaultValue={karakter}>
            <option value="">Hepsi</option>
            {tumKarakterler.map((r) => <option key={r.karakter} value={r.karakter}>{r.karakter}</option>)}
          </select>
        </label>
        <label>Fiyat ($ / 100M)
          <input name="fiyat" type="number" step="0.5" min="0" defaultValue={fiyat} style={{ width: 110 }} />
        </label>
        <button className="ana" type="submit">Uygula</button>
      </form>

      <div className="kutular">
        <div className="kutu">
          <div className="etiket">Toplam kaynak</div>
          <div className="deger">{kisalt(Number(o.toplam))}</div>
          <div className="not">{sayi(o.adet)} kıta dönüşü</div>
        </div>
        <div className="kutu">
          <div className="etiket">Son 24 saat</div>
          <div className="deger">{kisalt(Number(o.son24))}</div>
          <div className="not">saatte ~{kisalt(Math.round(Number(o.son24) / 24))}</div>
        </div>
        <div className="kutu">
          <div className="etiket">Günlük ortalama</div>
          <div className="deger">{kisalt(Math.round(gunlukOrt))}</div>
          <div className="not">{gunSayisi.toLocaleString("tr-TR", { maximumFractionDigits: 1 })} günlük veriye göre</div>
        </div>
        <div className="kutu">
          <div className="etiket">Tahmini değer (dönem)</div>
          <div className="deger">{dolar(deger(o.toplam))}</div>
          <div className="not">günde ~{dolar(deger(gunlukOrt))} · {fiyat} $/100M</div>
        </div>
      </div>

      <div className="kart">
        <h2>Günlük toplanan kaynak</h2>
        <GunlukGrafik gunler={gunler} />
      </div>

      <div className="kart">
        <h2>Karakterler</h2>
        <div className="tablo-kap">
          <table>
            <thead>
              <tr>
                <th>Karakter</th><th className="sag">Toplam</th><th className="sag">Son 24 saat</th>
                <th className="sag">Günlük ort.</th><th className="sag">Kayıt</th><th className="sag">Tahmini $ / gün</th><th>Son rapor</th>
              </tr>
            </thead>
            <tbody>
              {karakterler.map((r) => {
                const ort = Number(r.toplam) / gunSayisi;
                return (
                  <tr key={r.karakter}>
                    <td>{r.karakter}</td>
                    <td className="sag">{sayi(r.toplam)}</td>
                    <td className="sag">{sayi(r.son24)}</td>
                    <td className="sag">{sayi(Math.round(ort))}</td>
                    <td className="sag">{r.adet}</td>
                    <td className="sag">{dolar(deger(ort))}</td>
                    <td>{r.son}</td>
                  </tr>
                );
              })}
              {!karakterler.length && <tr><td colSpan={7} className="bos">Kayıt yok</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      <div className="kart">
        <h2>Günlük tablo</h2>
        <div className="tablo-kap">
          <table>
            <thead>
              <tr><th>Gün</th>{Object.values(KAYNAK_ADI).map((a) => <th key={a} className="sag">{a}</th>)}<th className="sag">Toplam</th></tr>
            </thead>
            <tbody>
              {[...gunler].reverse().map((g) => (
                <tr key={g.gun}>
                  <td>{g.gun.split("-").reverse().join(".")}</td>
                  {Object.keys(KAYNAK_ADI).map((kk) => <td key={kk} className="sag">{sayi(g[kk])}</td>)}
                  <td className="sag">{sayi(g.gida + g.odun + g.tas + g.altin)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="kart">
        <h2>Son 50 kayıt</h2>
        <div className="tablo-kap">
          <table>
            <thead>
              <tr><th>Zaman</th><th>Karakter</th><th>Kaynak noktası</th><th>Koordinat</th>
                <th className="sag">Miktar</th><th className="sag">Bonus</th><th className="sag">Toplam</th></tr>
            </thead>
            <tbody>
              {sonKayitlar.map((r, i) => (
                <tr key={i}>
                  <td>{r.saat}</td>
                  <td>{r.karakter}</td>
                  <td>Sv.{r.seviye} {KAYNAK_ADI[r.kaynak] || r.kaynak}</td>
                  <td>{r.x >= 0 ? `X:${r.x} Y:${r.y}` : "?"}</td>
                  <td className="sag">{sayi(r.miktar)}</td>
                  <td className="sag">+{sayi(r.bonus)}</td>
                  <td className="sag">{sayi(r.toplam)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
