import type { Metadata } from "next";
import { Lexend_Deca } from "next/font/google";
import { Providers } from "@/components/Providers";
import "./globals.css";

const lexendDeca = Lexend_Deca({
  subsets: ["latin"],
  variable: "--font-lexend-deca",
  display: "swap",
});

export const metadata: Metadata = {
  title: "BizVoice Console",
  description: "AI calling product console — Voice, WhatsApp, and Agents",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`h-full antialiased ${lexendDeca.variable}`}>
      <body className="flex min-h-full flex-col font-sans text-text">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
