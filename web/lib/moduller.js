// Karakter başına açılıp kapatılabilen bot modülleri (char_state_<port>_<karakter>.json -> moduller)
export const MODULLER = [
  ["rss_aktif", "Kaynak toplama"],
  ["egitim_aktif", "Asker eğitimi"],
  ["bina_aktif", "Bina yükseltme"],
  ["barbar_aktif", "Barbar"],
  ["hastane_aktif", "Hastane"],
  ["gorev_aktif", "Görevler"],
  ["kesif_aktif", "Keşif"],
  ["akademi_aktif", "Akademi araştırması"],
  ["sehir_kaynak_aktif", "Şehir kaynaklarını topla"],
  ["rapor_aktif", "Rapor okuma"],
  ["karakter_dongusu", "Karakter döngüsü"],
  ["yorgunluk_aktif", "Yorgunluk / mola"],
];
// Karakterin bot tarafından oynanıp oynanmayacağı (kapalıysa bot o karaktere hiç geçmez)
export const OYNANSIN = "oynansin";
export const MODUL_ANAHTARLARI = [...MODULLER.map(([a]) => a), OYNANSIN];
