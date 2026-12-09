"use client";
import { useCallback, useEffect, useRef, useState } from "react";

// /api/durum'u düzenli aralıkla çeker. Sekme gizliyken çekmez.
export function useDurum(aralikMs = 10000) {
  const [veri, setVeri] = useState(null);
  const [hata, setHata] = useState("");
  const zamanlayici = useRef(null);

  const yenile = useCallback(async () => {
    try {
      const r = await fetch("/api/durum", { cache: "no-store" });
      if (r.status === 401) { window.location.href = "/giris"; return; }
      if (!r.ok) throw new Error("Sunucu hatası " + r.status);
      setVeri(await r.json());
      setHata("");
    } catch (e) {
      setHata(String(e.message || e));
    }
  }, []);

  useEffect(() => {
    yenile();
    zamanlayici.current = setInterval(() => { if (!document.hidden) yenile(); }, aralikMs);
    const gorunur = () => { if (!document.hidden) yenile(); };
    document.addEventListener("visibilitychange", gorunur);
    return () => { clearInterval(zamanlayici.current); document.removeEventListener("visibilitychange", gorunur); };
  }, [yenile, aralikMs]);

  return { veri, hata, yenile };
}

// "3 dk önce", "12 sn sonra" gibi göreli zaman
export function goreli(msFark) {
  const ileri = msFark > 0;
  let s = Math.round(Math.abs(msFark) / 1000);
  let metin;
  if (s < 60) metin = `${s} sn`;
  else if (s < 3600) metin = `${Math.floor(s / 60)} dk`;
  else if (s < 86400) metin = `${Math.floor(s / 3600)} sa ${Math.floor((s % 3600) / 60)} dk`;
  else metin = `${Math.floor(s / 86400)} gün`;
  return ileri ? `${metin} sonra` : `${metin} önce`;
}

export const saatMetni = (ms) =>
  new Date(ms).toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
