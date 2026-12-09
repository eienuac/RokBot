"use client";
import { useState } from "react";
import { kisalt } from "../lib/bicim";

const KAYNAKLAR = [
  { k: "gida", ad: "Gıda", renk: "var(--gida)" },
  { k: "odun", ad: "Odun", renk: "var(--odun)" },
  { k: "tas", ad: "Taş", renk: "var(--tas)" },
  { k: "altin", ad: "Altın", renk: "var(--altin)" },
];

function yuvarlakUst(x, y, w, h, r) {
  r = Math.min(r, h, w / 2);
  return `M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h} Z`;
}

// Günlük toplanan kaynak, kaynak türüne göre yığılmış çubuk. gunler: [{gun:"2026-12-08", gida, odun, tas, altin}]
export default function GunlukGrafik({ gunler }) {
  const [secili, setSecili] = useState(null);
  if (!gunler.length) return <div className="bos">Bu dönemde kayıt yok.</div>;

  const G = 900, Y = 260, sol = 56, alt = 28, ust = 10;
  const enBuyuk = Math.max(...gunler.map((g) => KAYNAKLAR.reduce((t, r) => t + (g[r.k] || 0), 0)), 1);
  const adim = Math.pow(10, Math.floor(Math.log10(enBuyuk)));
  const tavan = Math.ceil(enBuyuk / adim) * adim;
  const cizgiler = [0, 0.25, 0.5, 0.75, 1].map((o) => o * tavan);
  const alanG = G - sol - 8;
  const slot = alanG / gunler.length;
  const cubukG = Math.max(4, Math.min(36, slot * 0.6));
  const yy = (v) => ust + (Y - ust - alt) * (1 - v / tavan);
  const etiketAtla = Math.ceil(gunler.length / 12);

  return (
    <div className="grafik">
      <div className="lejant">
        {KAYNAKLAR.map((r) => (
          <span key={r.k}><i style={{ background: r.renk }} />{r.ad}</span>
        ))}
      </div>
      <svg viewBox={`0 0 ${G} ${Y}`} width="100%" role="img" aria-label="Günlük toplanan kaynak"
        onMouseLeave={() => setSecili(null)}>
        {cizgiler.map((v) => (
          <g key={v}>
            <line x1={sol} x2={G - 8} y1={yy(v)} y2={yy(v)} stroke="var(--cizgi)" strokeWidth="1" />
            <text x={sol - 8} y={yy(v) + 4} textAnchor="end" fontSize="11" fill="var(--yazi-2)">{kisalt(v)}</text>
          </g>
        ))}
        {gunler.map((g, i) => {
          const cx = sol + slot * i + slot / 2;
          let taban = 0;
          const dolu = KAYNAKLAR.filter((r) => g[r.k] > 0);
          return (
            <g key={g.gun}>
              {dolu.map((r, j) => {
                const y1 = yy(taban + g[r.k]);
                const y0 = yy(taban);
                taban += g[r.k];
                const h = Math.max(0, y0 - y1 - (j > 0 ? 2 : 0)); // segmentler arası 2px boşluk
                const enUst = j === dolu.length - 1;
                return enUst ? (
                  <path key={r.k} d={yuvarlakUst(cx - cubukG / 2, y1, cubukG, h, 4)} fill={r.renk} />
                ) : (
                  <rect key={r.k} x={cx - cubukG / 2} y={y1} width={cubukG} height={h} fill={r.renk} />
                );
              })}
              {i % etiketAtla === 0 && (
                <text x={cx} y={Y - 8} textAnchor="middle" fontSize="11" fill="var(--yazi-2)">
                  {g.gun.slice(8, 10)}.{g.gun.slice(5, 7)}
                </text>
              )}
              {/* Fareyle üzerine gelme alanı: çubuktan geniş */}
              <rect x={sol + slot * i} y={ust} width={slot} height={Y - ust - alt} fill="transparent"
                onMouseEnter={() => setSecili({ i, x: cx })} />
            </g>
          );
        })}
        {secili && (
          <line x1={secili.x} x2={secili.x} y1={ust} y2={Y - alt} stroke="var(--yazi-2)" strokeDasharray="3 3" strokeWidth="1" />
        )}
      </svg>
      {secili && (() => {
        const g = gunler[secili.i];
        const toplam = KAYNAKLAR.reduce((t, r) => t + (g[r.k] || 0), 0);
        const solYuzde = (secili.x / G) * 100;
        return (
          <div className="ipucu" style={{ top: 30, left: `${solYuzde}%`, transform: solYuzde > 60 ? "translateX(-105%)" : "translateX(5%)" }}>
            <b>{g.gun.split("-").reverse().join(".")} — {kisalt(toplam)}</b>
            {KAYNAKLAR.filter((r) => g[r.k] > 0).map((r) => (
              <div key={r.k}>
                <span style={{ display: "inline-block", width: 8, height: 8, borderRadius: 2, background: r.renk, marginRight: 6 }} />
                {r.ad}: {g[r.k].toLocaleString("tr-TR")}
              </div>
            ))}
          </div>
        );
      })()}
    </div>
  );
}
