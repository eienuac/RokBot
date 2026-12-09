import { NextResponse } from "next/server";
import { OTURUM_CEREZI } from "../../../lib/oturum";

export async function POST(req) {
  const res = NextResponse.redirect(new URL("/giris", req.url), 303);
  res.cookies.set(OTURUM_CEREZI, "", { path: "/", maxAge: 0 });
  return res;
}
