import { unstable_cache, revalidateTag } from "next/cache";

// Ajanın veritabanını uyandırmadan "biri paneli açtı / komut verdi mi?" diye bakabilmesi için
// Vercel önbelleğinde tutulan tek bir zaman damgası. Panel okununca ya da komut gelince yenilenir.
export const sinyalOku = unstable_cache(async () => Date.now(), ["bot-sinyal"], { tags: ["bot-sinyal"] });

export function sinyalVer() {
  revalidateTag("bot-sinyal");
}
