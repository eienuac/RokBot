import { NextResponse } from "next/server";
import { anahtarDogru } from "../../../../lib/botAnahtari";
import { sinyalOku } from "../../../../lib/sinyal";

export const dynamic = "force-dynamic";

// Ajan yavaş moddayken buraya sık sık bakar; değer değiştiyse hemen tam durum gönderir.
export async function GET(req) {
  if (!anahtarDogru(req.headers.get("x-bot-anahtari"))) {
    return NextResponse.json({ hata: "Yetkisiz" }, { status: 401 });
  }
  return NextResponse.json({ sinyal: await sinyalOku() });
}
