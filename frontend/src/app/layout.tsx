import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/lib/auth";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "AutoClipper AI — Autonomous Short-Form Video Platform",
  description:
    "Discover viral moments, automatically edit 9:16 Reels and YouTube Shorts with face-tracking, animated subtitles, music and SFX, and publish with one click.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable} dark`}>
      <body className="font-sans bg-[#09090b] text-zinc-100 antialiased selection:bg-emerald-500/30 selection:text-emerald-100">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
