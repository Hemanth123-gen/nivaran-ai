import type { Metadata } from "next";
import { Noto_Sans, Noto_Sans_Devanagari } from "next/font/google";
import "./globals.css";

const latin = Noto_Sans({ subsets: ["latin"], weight: ["400", "600", "700"], variable: "--font-latin", display: "swap" });
const deva = Noto_Sans_Devanagari({ subsets: ["devanagari"], weight: ["400", "600", "700"], variable: "--font-deva", display: "swap" });

export const metadata: Metadata = {
  title: "Nivaran AI — Grievance redressal, Nanded",
  description: "File a complaint in Marathi, Hindi or English by voice or text. AI routes it; people decide.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${latin.variable} ${deva.variable}`}>
      <body>{children}</body>
    </html>
  );
}
