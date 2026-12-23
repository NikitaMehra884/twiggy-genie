import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Twiggy Genie — Intelligent Food Ordering Agent",
  description:
    "AI-native food ordering ecosystem with deterministic allergen & diet safety, authenticated Streamable HTTP MCP server, and live order tracking.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-navy-950 text-slate-100 antialiased selection:bg-brand-500/30 selection:text-brand-100">
        {children}
      </body>
    </html>
  );
}
