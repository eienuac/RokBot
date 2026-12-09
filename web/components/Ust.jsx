import Link from "next/link";

const SEKMELER = [
  ["/", "Durum"],
  ["/raporlar", "Raporlar"],
  ["/loglar", "Loglar"],
];

// Her sayfanın üstündeki başlık, sekmeler ve çıkış düğmesi
export default function Ust({ aktif, baslik, alt }) {
  return (
    <>
      <nav className="sekmeler">
        <span className="marka">RokBot</span>
        {SEKMELER.map(([yol, ad]) => (
          <Link key={yol} href={yol} className={aktif === yol ? "sekme secili" : "sekme"}>{ad}</Link>
        ))}
        <form action="/api/cikis" method="post" className="cikis"><button type="submit">Çıkış</button></form>
      </nav>
      <div className="ust">
        <div>
          <h1>{baslik}</h1>
          {alt && <div className="alt">{alt}</div>}
        </div>
      </div>
    </>
  );
}
