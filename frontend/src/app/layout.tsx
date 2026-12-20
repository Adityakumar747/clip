import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import "./studio.css";

const jakarta = localFont({ src: "./fonts/PlusJakartaSans-ExtraBold.ttf", variable: "--font-jakarta", display: "swap" });
const montserrat = localFont({ src: "./fonts/Montserrat-ExtraBold.ttf", variable: "--font-montserrat", display: "swap" });
const bebas = localFont({ src: "./fonts/BebasNeue-Regular.ttf", variable: "--font-bebas", display: "swap" });
const space = localFont({ src: "./fonts/SpaceGrotesk-Bold.ttf", variable: "--font-space", display: "swap" });
const poppins = localFont({ src: "./fonts/Poppins-Black.ttf", variable: "--font-poppins", display: "swap" });
const anton = localFont({ src: "./fonts/Anton-Regular.ttf", variable: "--font-anton", display: "swap" });
const inter = localFont({ src: "./fonts/Inter-Bold.ttf", variable: "--font-inter", display: "swap" });

export const metadata: Metadata = {
  title: "ClipStudio · Video editor",
  icons: { icon: "/piku.svg" },
  description: "Find, edit and publish short videos in English, Hindi and Hinglish.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${jakarta.variable} ${montserrat.variable} ${bebas.variable} ${space.variable} ${poppins.variable} ${anton.variable} ${inter.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-[#FAF9F6] text-[#18181B]" style={{ fontFamily: "Segoe UI, Arial, sans-serif" }}>
        {children}
      </body>
    </html>
  );
}
