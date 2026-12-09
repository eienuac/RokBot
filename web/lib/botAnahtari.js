import { timingSafeEqual } from "crypto";

// Botun gönderdiği "x-bot-anahtari" başlığını BOT_ANAHTARI ile sabit sürede karşılaştırır
export function anahtarDogru(gelen) {
  const beklenen = process.env.BOT_ANAHTARI;
  if (!beklenen || !gelen) return false;
  const a = Buffer.from(gelen);
  const b = Buffer.from(beklenen);
  return a.length === b.length && timingSafeEqual(a, b);
}
