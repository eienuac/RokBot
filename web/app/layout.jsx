import "./globals.css";

export const metadata = {
  title: "RokBot Panel",
  description: "Toplama raporları",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }) {
  return (
    <html lang="tr">
      <body>{children}</body>
    </html>
  );
}
