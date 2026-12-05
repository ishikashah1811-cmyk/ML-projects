import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = {
  title: "KapexAI · Small business advisory",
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
