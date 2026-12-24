import type { Metadata, Viewport } from "next";
import { Anek_Devanagari, Anek_Latin, STIX_Two_Text } from "next/font/google";
import { Suspense } from "react";

import { Footer, Header, SampleNotice } from "@/components/site-chrome";

import "./globals.css";

const anek = Anek_Latin({ variable: "--font-anek", subsets: ["latin"], axes: ["wdth"] });
const anekDevanagari = Anek_Devanagari({
  variable: "--font-anek-devanagari",
  subsets: ["devanagari"],
  weight: "600",
  preload: false,
});
const stix = STIX_Two_Text({ variable: "--font-stix", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "Pramaan: ask about Indian law", template: "%s | Pramaan" },
  description:
    "Ask about Indian law in plain words. Every answer quotes the Act, and code checks each quote before you see it.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#d3e5d3" },
    { media: "(prefers-color-scheme: dark)", color: "#0e1d17" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en-IN"
      className={`${anek.variable} ${anekDevanagari.variable} ${stix.variable} antialiased`}
    >
      <body className="flex min-h-dvh flex-col">
        <Suspense>
          <SampleNotice />
        </Suspense>
        <Header />
        <main id="main" className="pb-20">
          {children}
        </main>
        <Footer />
      </body>
    </html>
  );
}
