// Büyük sayıları kısaltır: 25.573.777 -> "25,6M"
export const kisalt = (n) => {
  if (n >= 1e9) return (n / 1e9).toLocaleString("tr-TR", { maximumFractionDigits: 2 }) + "B";
  if (n >= 1e6) return (n / 1e6).toLocaleString("tr-TR", { maximumFractionDigits: 1 }) + "M";
  if (n >= 1e3) return (n / 1e3).toLocaleString("tr-TR", { maximumFractionDigits: 0 }) + "K";
  return String(n);
};
