import { NextResponse } from "next/server";
import { sql, durumTablolariniHazirla, tabloyuHazirla } from "../../../lib/db";
import { sinyalVer } from "../../../lib/sinyal";

export const dynamic = "force-dynamic";

// Panel (oturumlu) canlı durumu buradan okur. Okuma, ajana "izleniyor" bilgisi verir: ajan daha sık güncelleme yapar.
export async function GET() {
  sinyalVer();
  await Promise.all([durumTablolariniHazirla(), tabloyuHazirla()]);
  const db = sql();
  const [durumlar, komutlar, son24] = await Promise.all([
    db`UPDATE bot_durum SET son_izlenme = now()
       RETURNING port, veri, (extract(epoch FROM guncelleme) * 1000)::bigint AS guncelleme`,
    db`SELECT id, port, komut, arg, (extract(epoch FROM olusturma) * 1000)::bigint AS olusturma,
              alindi IS NOT NULL AS alindi, bitti IS NOT NULL AS bitti, sonuc
       FROM bot_komut ORDER BY id DESC LIMIT 15`,
    db`SELECT port, karakter, SUM(toplam)::bigint AS toplam FROM toplama
       WHERE zaman > (now() AT TIME ZONE 'Europe/Istanbul') - interval '24 hours' GROUP BY port, karakter`,
  ]);
  return NextResponse.json({
    simdi: Date.now(),
    durumlar: durumlar.sort((a, b) => a.port.localeCompare(b.port)).map((d) => ({ ...d, guncelleme: Number(d.guncelleme) })),
    komutlar: komutlar.map((k) => ({ ...k, olusturma: Number(k.olusturma) })),
    son24: son24.map((r) => ({ ...r, toplam: Number(r.toplam) })),
  });
}
