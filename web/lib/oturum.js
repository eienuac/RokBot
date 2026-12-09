import { SignJWT, jwtVerify } from "jose";

export const OTURUM_CEREZI = "rokbot_oturum";
const SURE_SN = 7 * 24 * 3600;

function anahtar() {
  const gizli = process.env.PANEL_GIZLI;
  if (!gizli || gizli.length < 32) throw new Error("PANEL_GIZLI ortam değişkeni en az 32 karakter olmalı");
  return new TextEncoder().encode(gizli);
}

export async function oturumOlustur(kullanici) {
  return new SignJWT({ k: kullanici })
    .setProtectedHeader({ alg: "HS256" })
    .setIssuedAt()
    .setExpirationTime(`${SURE_SN}s`)
    .sign(anahtar());
}

export async function oturumDogrula(token) {
  if (!token) return null;
  try {
    const { payload } = await jwtVerify(token, anahtar());
    return payload;
  } catch {
    return null;
  }
}

export const cerezAyari = {
  httpOnly: true,
  secure: process.env.NODE_ENV === "production",
  sameSite: "lax",
  path: "/",
  maxAge: SURE_SN,
};
