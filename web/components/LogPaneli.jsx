"use client";
import { useMemo, useState } from "react";
import { useDurum, goreli, saatMetni } from "../lib/useDurum";

const SATIR = /^\[(\d\d:\d\d:\d\d)\] (?:\[[^\]]*\] )?\[([^\]]+)\] -> (.*)$/;
const TUR_SINIF = { HATA: "kritik", UYARI: "uyari", BAŞARILI: "iyi", SİSTEM: "vurgu" };
const SUZGECLER = [
  ["hepsi", "Tümü"],
  ["onemli", "Uyarı + hata"],
  ["hata", "Sadece hata"],
];

export default function LogPaneli() {
  const { veri, hata } = useDurum(10000);
  const [suzgec, setSuzgec] = useState("hepsi");
  const [ara, setAra] = useState("");
  const [gizliler, setGizliler] = useState(false);
  const [acikSorun, setAcikSorun] = useState(false);

  const d = veri?.durumlar?.[0];
  const v = d?.veri;
  const satirlar = useMemo(() => {
    const liste = (v?.loglar || []).map((ham) => {
      const m = ham.match(SATIR);
      return m ? { saat: m[1], tur: m[2], metin: m[3], ham } : { saat: "", tur: "", metin: ham, ham };
    });
    const a = ara.trim().toLocaleLowerCase("tr-TR");
    return liste
      .filter((s) => gizliler || s.tur !== "GİZLİ")
      .filter((s) => suzgec === "hepsi" || s.tur === "HATA" || (suzgec === "onemli" && s.tur === "UYARI") || (!s.tur && suzgec !== "hepsi" && /Traceback|Error/.test(s.metin)))
      .filter((s) => !a || s.ham.toLocaleLowerCase("tr-TR").includes(a))
      .reverse();
  }, [v, suzgec, ara, gizliler]);

  if (!veri) return <div className="bos">{hata || "Yükleniyor…"}</div>;
  if (!v) return <div className="bos">Ajan henüz durum göndermedi.</div>;
  const an = veri.simdi;

  return (
    <>
      <div className="kart">
        <h2>Bekçinin yakaladığı sorunlar</h2>
        {v.sorun ? (
          <div className="uyari-serit kritik">
            <b>Şu an açık: {v.sorun.baslik}</b> — {v.sorun.ozet}
            <div className="soluk">{saatMetni(v.sorun.zaman * 1000)} ({goreli(v.sorun.zaman * 1000 - an)})</div>
            <button className="kucuk-dugme" onClick={() => setAcikSorun(!acikSorun)}>{acikSorun ? "Ayrıntıyı gizle" : "Ayrıntıyı göster"}</button>
            {acikSorun && <pre className="sorun-ayrinti">{v.sorun.ayrinti}</pre>}
          </div>
        ) : (
          <p className="soluk">Şu an açık sorun yok.</p>
        )}
        {v.sorun_gecmisi?.length > 0 && (
          <div className="tablo-kap">
            <table>
              <thead><tr><th>Zaman</th><th>Sorun</th><th>Özet</th></tr></thead>
              <tbody>
                {[...v.sorun_gecmisi].reverse().map((s) => (
                  <tr key={s.zaman}>
                    <td>{saatMetni(s.zaman * 1000)}</td>
                    <td>{s.baslik}</td>
                    <td className="kirp">{s.ozet}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="kart">
        <div className="log-ust">
          <h2>Son log satırları <span className="soluk">({satirlar.length})</span></h2>
          <div className="filtre satir-ici">
            <div className="secim-grubu" role="group" aria-label="Log süzgeci">
              {SUZGECLER.map(([a, ad]) => (
                <button key={a} className={suzgec === a ? "secili" : ""} onClick={() => setSuzgec(a)}>{ad}</button>
              ))}
            </div>
            <input placeholder="Ara…" value={ara} onChange={(e) => setAra(e.target.value)} style={{ width: 180 }} />
            <label className="kutucuk"><input type="checkbox" checked={gizliler} onChange={(e) => setGizliler(e.target.checked)} /> Gizli satırlar</label>
          </div>
        </div>
        <div className="loglar">
          {satirlar.length === 0 && <div className="bos">Eşleşen satır yok.</div>}
          {satirlar.map((s, i) => (
            <div key={i} className="log-satir">
              <span className="log-saat">{s.saat}</span>
              <span className={`log-tur ${TUR_SINIF[s.tur] || ""}`}>{s.tur}</span>
              <span className="log-metin">{s.metin}</span>
            </div>
          ))}
        </div>
        <div className="not soluk">En yeni satır üstte. Son {v.loglar?.length || 0} satır, {goreli(d.guncelleme - an)} alındı.</div>
      </div>
    </>
  );
}
