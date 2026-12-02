import type { Metadata } from "next";
import "./globals.css";
import { ThemeProvider } from "@/components/ThemeProvider";

export const metadata: Metadata = {
  title: "PrepCompass — Your preparation command centre",
  description: "Plan. Prepare. Progress. Your connected civil services study companion.",
  manifest: "/manifest.webmanifest",
  applicationName: "PrepCompass",
  appleWebApp: { capable: true, statusBarStyle: "default", title: "PrepCompass" },
  icons: { icon: "/icons/prepcompass.svg" },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  );
}
