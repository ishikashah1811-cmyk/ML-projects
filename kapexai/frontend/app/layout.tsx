import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = {
  title: "KapexAI · Export & import advisory",
  description:
    "Find out if your trade idea is worth pursuing: an advisory report with an honest assessment, the market in numbers and a step-by-step plan, every figure sourced.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
