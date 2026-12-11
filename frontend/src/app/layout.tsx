import type { Metadata } from "next";
import { Inter } from "next/font/google";

import { Providers } from "@/app/providers";
import { DocumentosEnVentanaNueva } from "@/components/layout/DocumentosEnVentanaNueva";
import { NavHeader } from "@/components/layout/NavHeader";
import { GuardiaMovil } from "@/components/layout/GuardiaMovil";
import { BusquedaGlobal } from "@/components/layout/BusquedaGlobal";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });

export const metadata: Metadata = {
  title: "La Herencia",
  description: "Sistema La Herencia",
  manifest: "/manifest.json",
  appleWebApp: {
    capable: true,
    title: "La Herencia",
    statusBarStyle: "default",
  },
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="es" className={inter.variable}>
      <body className="min-h-screen bg-background font-sans text-ink-primary">
        <Providers>
          <NavHeader />
          <BusquedaGlobal />
          <DocumentosEnVentanaNueva />
          <GuardiaMovil>{children}</GuardiaMovil>
        </Providers>
      </body>
    </html>
  );
}
