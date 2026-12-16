import type { Metadata } from "next";
import {
  Anton,
  Bebas_Neue,
  Geist,
  Geist_Mono,
  Inter,
  Montserrat,
  Plus_Jakarta_Sans,
  Poppins,
  Space_Grotesk,
} from "next/font/google";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });
const jakarta = Plus_Jakarta_Sans({ variable: "--font-jakarta", weight: ["600", "700", "800"], subsets: ["latin"] });
const montserrat = Montserrat({ variable: "--font-montserrat", weight: ["800", "900"], subsets: ["latin"] });
const bebas = Bebas_Neue({ variable: "--font-bebas", weight: "400", subsets: ["latin"] });
const space = Space_Grotesk({ variable: "--font-space", weight: ["700"], subsets: ["latin"] });
const poppins = Poppins({ variable: "--font-poppins", weight: ["800", "900"], subsets: ["latin"] });
const anton = Anton({ variable: "--font-anton", weight: "400", subsets: ["latin"] });
const inter = Inter({ variable: "--font-inter", weight: ["600", "700", "800"], subsets: ["latin"] });

export const metadata: Metadata = {
  title: "ClipStudio — 7-Layer AI Short-Form Video Editor",
  description: "Turn long videos into 7-layer Hinglish Reels & Shorts with live Remotion timeline editing.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} ${jakarta.variable} ${montserrat.variable} ${bebas.variable} ${space.variable} ${poppins.variable} ${anton.variable} ${inter.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-[#FAF9F6] text-[#18181B]" style={{ fontFamily: "var(--font-jakarta), var(--font-inter), sans-serif" }}>
        {children}
      </body>
    </html>
  );
}
