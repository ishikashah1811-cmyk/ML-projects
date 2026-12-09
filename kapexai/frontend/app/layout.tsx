import type { Metadata } from "next";
import type { ReactNode } from "react";

// The two typefaces are served from this site (no request to a font service): headings and text.
import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/dm-sans";
import "./globals.css";

export const metadata: Metadata = {
  title: "KapexAI · Tell us what you want to sell. We'll map the road.",
  description:
    "Turn your business idea into a clear plan: selling in your city, across India or abroad. An honest assessment and a step-by-step plan, with every trade figure sourced.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
