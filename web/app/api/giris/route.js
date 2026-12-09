import { NextResponse } from "next/server";
import { timingSafeEqual } from "crypto";
import { OTURUM_CEREZI, oturumOlustur, cerezAyari } from "../../../lib/oturum";

function esit(a, b) {
  const x = Buffer.from(String(a ?? ""));
  const y = Buffer.from(String(b ?? ""));
  return x.length === y.length && timingSafeEqual(x, y);
}

export async function POST(req) {
  const { kullanici, sifre } = await req.json().catch(() => ({}));
  const beklenenK = process.env.PANEL_KULLANICI;
  const beklenenS = process.env.PANEL_SIFRE;
  if (!beklenenK || !beklenenS) {
    return NextResponse.json({ hata: "Panel kullanıcısı ayarlanmamış" }, { status: 500 });
  }
  // İki karşılaştırma da her zaman yapılır (hangisinin yanlış olduğu süreden anlaşılmasın)
  const kOk = esit(kullanici, beklenenK);
  const sOk = esit(sifre, beklenenS);
  if (!(kOk && sOk)) {
    await new Promise((r) => setTimeout(r, 800));
    return NextResponse.json({ hata: "Kullanıcı adı veya şifre yanlış" }, { status: 401 });
  }
  const res = NextResponse.json({ tamam: true });
  res.cookies.set(OTURUM_CEREZI, await oturumOlustur(kullanici), cerezAyari);
  return res;
}
