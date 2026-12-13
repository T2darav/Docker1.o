import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { APP_NAME } from "@/lib/brand";

import "./globals.css";

export const metadata: Metadata = {
  title: APP_NAME,
  description: "AI agents that plan and build out your online store.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="site">
          <Link href="/" className="brand">
            {APP_NAME}
          </Link>
          <nav aria-label="Main">
            <Link href="/pricing">Pricing</Link>
            <Link href="/account">Dashboard</Link>
          </nav>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}
