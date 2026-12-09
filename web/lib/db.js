import { neon } from "@neondatabase/serverless";

let _sql;
export function sql() {
  if (!_sql) {
    const url = process.env.DATABASE_URL || process.env.POSTGRES_URL;
    if (!url) throw new Error("DATABASE_URL ortam değişkeni yok");
    _sql = neon(url);
  }
  return _sql;
}

let tabloHazir = false;
export async function tabloyuHazirla() {
  if (tabloHazir) return;
  await sql()`
    CREATE TABLE IF NOT EXISTS toplama (
      id BIGSERIAL PRIMARY KEY,
      port TEXT NOT NULL,
      karakter TEXT NOT NULL,
      zaman TIMESTAMP NOT NULL,
      seviye INT,
      kaynak TEXT,
      x INT,
      y INT,
      miktar BIGINT NOT NULL,
      bonus BIGINT NOT NULL DEFAULT 0,
      toplam BIGINT NOT NULL,
      okunma TIMESTAMP,
      UNIQUE (port, karakter, zaman, x, y)
    )`;
  tabloHazir = true;
}

let durumHazir = false;
export async function durumTablolariniHazirla() {
  if (durumHazir) return;
  const db = sql();
  await db`
    CREATE TABLE IF NOT EXISTS bot_durum (
      port TEXT PRIMARY KEY,
      veri JSONB NOT NULL,
      guncelleme TIMESTAMPTZ NOT NULL DEFAULT now(),
      son_izlenme TIMESTAMPTZ
    )`;
  await db`
    CREATE TABLE IF NOT EXISTS bot_komut (
      id BIGSERIAL PRIMARY KEY,
      port TEXT NOT NULL,
      komut TEXT NOT NULL,
      arg JSONB,
      olusturma TIMESTAMPTZ NOT NULL DEFAULT now(),
      alindi TIMESTAMPTZ,
      bitti TIMESTAMPTZ,
      sonuc TEXT
    )`;
  await db`
    CREATE TABLE IF NOT EXISTS aktiflik (
      port TEXT NOT NULL,
      karakter TEXT NOT NULL,
      gun DATE NOT NULL,
      aktif_sn INT NOT NULL DEFAULT 0,
      oturum_sn INT NOT NULL DEFAULT 0,
      PRIMARY KEY (port, karakter, gun)
    )`;
  durumHazir = true;
}
