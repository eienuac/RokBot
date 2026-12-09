import { NextResponse } from "next/server";
import { OTURUM_CEREZI, oturumDogrula } from "./lib/oturum";

// Giriş sayfası, giriş API'si ve botun kendi anahtarıyla veri gönderdiği uç açık; geri kalan her şey oturum ister.
const ACIK = ["/giris", "/api/giris", "/api/rapor", "/api/bot"];

export async function middleware(req) {
  const yol = req.nextUrl.pathname;
  if (ACIK.some((a) => yol === a || yol.startsWith(a + "/"))) return NextResponse.next();

  const oturum = await oturumDogrula(req.cookies.get(OTURUM_CEREZI)?.value);
  if (oturum) return NextResponse.next();

  if (yol.startsWith("/api/")) {
    return NextResponse.json({ hata: "Giriş gerekli" }, { status: 401 });
  }
  const url = req.nextUrl.clone();
  url.pathname = "/giris";
  url.search = "";
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
