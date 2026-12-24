import type { Metadata, Viewport } from "next";
import { Host_Grotesk, Newsreader } from "next/font/google";
import { Suspense } from "react";

import { Footer, Header, SampleNotice } from "@/components/site-chrome";
import { MAKER } from "@/lib/site";

import "./globals.css";

const host = Host_Grotesk({ variable: "--font-host", subsets: ["latin"] });
const newsreader = Newsreader({
  variable: "--font-newsreader",
  subsets: ["latin"],
  axes: ["opsz"],
});

export const metadata: Metadata = {
  title: { default: "Pramaan: ask about Indian law", template: "%s | Pramaan" },
  description:
    "Ask about Indian law in plain words. Every answer quotes the Act, and code checks each quote before you see it.",
  authors: [MAKER],
  creator: MAKER.name,
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#0e0b1f" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en-IN" className={`${host.variable} ${newsreader.variable} antialiased`}>
      <body className="flex min-h-dvh flex-col">
        <Suspense>
          <SampleNotice />
        </Suspense>
        <Header />
        <main id="main" className="pb-24">
          {children}
        </main>
        <Footer />
      </body>
    </html>
  );
}
