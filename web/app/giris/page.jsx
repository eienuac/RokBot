"use client";
import { useState } from "react";

export default function Giris() {
  const [hata, setHata] = useState("");
  const [bekliyor, setBekliyor] = useState(false);

  async function gonder(e) {
    e.preventDefault();
    setHata("");
    setBekliyor(true);
    const f = new FormData(e.currentTarget);
    const res = await fetch("/api/giris", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kullanici: f.get("kullanici"), sifre: f.get("sifre") }),
    });
    setBekliyor(false);
    if (res.ok) {
      window.location.href = "/";
    } else {
      const j = await res.json().catch(() => ({}));
      setHata(j.hata || "Giriş başarısız");
    }
  }

  return (
    <div className="giris-kap">
      <form className="giris" onSubmit={gonder}>
        <div>
          <h1>RokBot Panel</h1>
          <div style={{ color: "var(--yazi-2)", fontSize: 13 }}>Devam etmek için giriş yap</div>
        </div>
        <label>
          Kullanıcı adı
          <input name="kullanici" autoComplete="username" required autoFocus />
        </label>
        <label>
          Şifre
          <input name="sifre" type="password" autoComplete="current-password" required />
        </label>
        {hata && <div className="hata">{hata}</div>}
        <button className="ana" type="submit" disabled={bekliyor}>
          {bekliyor ? "Giriş yapılıyor..." : "Giriş yap"}
        </button>
      </form>
    </div>
  );
}
