import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "US Property Intelligence",
  description: "Jurisdiction-aware US residential property valuation & market intelligence (50 states + DC)",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100 min-h-screen">
        {children}
      </body>
    </html>
  );
}
