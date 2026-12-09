import { NextResponse } from "next/server";
import { sql, durumTablolariniHazirla } from "../../../../lib/db";
import { anahtarDogru } from "../../../../lib/botAnahtari";

// Bilgisayardaki ajan (gozetim/uzak.py) buraya düzenli olarak durum gönderir.
// Gövde: { port, veri: {...}, tamamlanan: [{ id, sonuc }] }
// Yanıt: { komutlar: [{ id, komut, arg }], izleniyor: bool }
export async function POST(req) {
  if (!anahtarDogru(req.headers.get("x-bot-anahtari"))) {
    return NextResponse.json({ hata: "Yetkisiz" }, { status: 401 });
  }
  const govde = await req.json().catch(() => null);
  const port = String(govde?.port ?? "").slice(0, 10);
  const veri = govde?.veri;
  if (!port || !veri || typeof veri !== "object") {
    return NextResponse.json({ hata: "port ve veri gerekli" }, { status: 400 });
  }
  const metin = JSON.stringify(veri);
  if (metin.length > 200_000) return NextResponse.json({ hata: "veri çok büyük" }, { status: 413 });

  await durumTablolariniHazirla();
  const db = sql();
  const tamamlanan = Array.isArray(govde.tamamlanan) ? govde.tamamlanan.slice(0, 50) : [];
  for (const t of tamamlanan) {
    const id = Number(t?.id);
    if (!Number.isInteger(id)) continue;
    await db`UPDATE bot_komut SET bitti = now(), sonuc = ${String(t.sonuc ?? "").slice(0, 300)} WHERE id = ${id} AND port = ${port}`;
  }
  const [satir] = await db`
    INSERT INTO bot_durum (port, veri, guncelleme) VALUES (${port}, ${metin}::jsonb, now())
    ON CONFLICT (port) DO UPDATE SET veri = EXCLUDED.veri, guncelleme = now()
    RETURNING (son_izlenme IS NOT NULL AND son_izlenme > now() - interval '3 minutes') AS izleniyor`;
  // 10 dakikadan eski, alınmamış komutlar bayatlamış sayılır (yanlışlıkla geç çalışmasın)
  await db`UPDATE bot_komut SET alindi = now(), bitti = now(), sonuc = 'Zaman aşımı: bot komutu 10 dk içinde almadı'
           WHERE port = ${port} AND alindi IS NULL AND olusturma < now() - interval '10 minutes'`;
  const komutlar = await db`
    UPDATE bot_komut SET alindi = now() WHERE port = ${port} AND alindi IS NULL
    RETURNING id, komut, arg`;
  return NextResponse.json({ komutlar, izleniyor: satir.izleniyor });
}
