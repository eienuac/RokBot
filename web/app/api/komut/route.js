import { NextResponse } from "next/server";
import { sql, durumTablolariniHazirla } from "../../../lib/db";
import { MODUL_ANAHTARLARI } from "../../../lib/moduller";
import { sinyalVer } from "../../../lib/sinyal";

// Panelden bota komut: { port, komut: "durdur" | "baslat" | "modul", arg }
export async function POST(req) {
  const govde = await req.json().catch(() => null);
  const port = String(govde?.port ?? "").slice(0, 10);
  const komut = govde?.komut;
  let arg = null;
  if (!port || !["durdur", "baslat", "modul"].includes(komut)) {
    return NextResponse.json({ hata: "Geçersiz komut" }, { status: 400 });
  }
  if (komut === "modul") {
    const { karakter, modul, deger } = govde.arg ?? {};
    if (typeof karakter !== "string" || !/^[\w.-]{1,40}$/.test(karakter) || !MODUL_ANAHTARLARI.includes(modul) || typeof deger !== "boolean") {
      return NextResponse.json({ hata: "Geçersiz modül komutu" }, { status: 400 });
    }
    arg = { karakter, modul, deger };
  }
  await durumTablolariniHazirla();
  const [k] = await sql()`INSERT INTO bot_komut (port, komut, arg) VALUES (${port}, ${komut}, ${arg ? JSON.stringify(arg) : null}::jsonb) RETURNING id`;
  sinyalVer();
  return NextResponse.json({ id: k.id });
}
