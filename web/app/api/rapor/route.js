import { NextResponse } from "next/server";
import { timingSafeEqual } from "crypto";
import { sql, tabloyuHazirla } from "../../../lib/db";

// Bot, yeni toplama kayıtlarını buraya gönderir: Header "x-bot-anahtari: <BOT_ANAHTARI>"
// Gövde: { port: "5555", kayitlar: [{ karakter, zaman, seviye, kaynak, x, y, miktar, bonus, toplam, okunma }] }

function anahtarDogru(gelen) {
  const beklenen = process.env.BOT_ANAHTARI;
  if (!beklenen || !gelen) return false;
  const a = Buffer.from(gelen);
  const b = Buffer.from(beklenen);
  return a.length === b.length && timingSafeEqual(a, b);
}

const sayi = (v) => (v === "" || v === null || v === undefined || isNaN(Number(v)) ? null : Math.round(Number(v)));
const zamanMi = (v) => typeof v === "string" && /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(v);

export async function POST(req) {
  if (!anahtarDogru(req.headers.get("x-bot-anahtari"))) {
    return NextResponse.json({ hata: "Yetkisiz" }, { status: 401 });
  }
  const govde = await req.json().catch(() => null);
  const port = String(govde?.port ?? "").slice(0, 10);
  const kayitlar = Array.isArray(govde?.kayitlar) ? govde.kayitlar.slice(0, 2000) : [];
  if (!port || kayitlar.length === 0) {
    return NextResponse.json({ hata: "port ve kayitlar gerekli" }, { status: 400 });
  }

  await tabloyuHazirla();
  const s = { karakter: [], zaman: [], seviye: [], kaynak: [], x: [], y: [], miktar: [], bonus: [], toplam: [], okunma: [] };
  let gecersiz = 0;
  for (const k of kayitlar) {
    const miktar = sayi(k.miktar);
    if (!k.karakter || !zamanMi(k.zaman) || miktar === null) {
      gecersiz++;
      continue;
    }
    const bonus = sayi(k.bonus) ?? 0;
    s.karakter.push(String(k.karakter).slice(0, 40));
    s.zaman.push(k.zaman);
    s.seviye.push(sayi(k.seviye));
    s.kaynak.push(String(k.kaynak ?? "").slice(0, 20));
    // Koordinat okunamadıysa -1 (NULL olsaydı UNIQUE tekrarları yakalayamazdı)
    s.x.push(sayi(k.x) ?? -1);
    s.y.push(sayi(k.y) ?? -1);
    s.miktar.push(miktar);
    s.bonus.push(bonus);
    s.toplam.push(sayi(k.toplam) ?? miktar + bonus);
    s.okunma.push(zamanMi(k.okunma) ? k.okunma : null);
  }
  let eklenen = 0;
  if (s.karakter.length) {
    // Tek sorguda toplu ekleme; aynı kayıt (port+karakter+zaman+koordinat) tekrar gelirse atlanır
    const sonuc = await sql()`
      INSERT INTO toplama (port, karakter, zaman, seviye, kaynak, x, y, miktar, bonus, toplam, okunma)
      SELECT ${port}, * FROM unnest(
        ${s.karakter}::text[], ${s.zaman}::timestamp[], ${s.seviye}::int[], ${s.kaynak}::text[],
        ${s.x}::int[], ${s.y}::int[], ${s.miktar}::bigint[], ${s.bonus}::bigint[], ${s.toplam}::bigint[],
        ${s.okunma}::timestamp[])
      ON CONFLICT (port, karakter, zaman, x, y) DO NOTHING
      RETURNING id`;
    eklenen = sonuc.length;
  }
  return NextResponse.json({ eklenen, tekrar: s.karakter.length - eklenen, gecersiz });
}
