import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "SwarHaq · Your work, your record",
  description:
    "A voice-first work and wage record for home-based garment workers.",
};
export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
