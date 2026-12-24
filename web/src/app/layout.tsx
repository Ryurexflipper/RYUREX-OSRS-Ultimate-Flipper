import type { Metadata } from "next";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";

import { Providers } from "@/components/layout/Providers";
import { ResizableColumns } from "@/components/ui/ResizableColumns";
import { BackToTopButton } from "@/components/ui/BackToTopButton";
import { DEFAULT_DESCRIPTION, OG_IMAGE, SITE_NAME } from "@/lib/siteMeta";
import { THEME_BOOTSTRAP_SCRIPT } from "@/lib/christmasTheme";
import "@/styles/globals.css";
import "@/styles/christmas.css";

export const metadata: Metadata = {
  title: {
    default: "Ryurexflipper",
    template: "%s | Ryurexflipper",
  },
  description: DEFAULT_DESCRIPTION,
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL || "https://ryurexflipper.bond"),
  // No canonical or og:url here: every page would inherit it. Each page sets its own with pageMetadata().
  openGraph: {
    type: "website",
    title: SITE_NAME,
    description: DEFAULT_DESCRIPTION,
    siteName: SITE_NAME,
    images: [OG_IMAGE],
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_NAME,
    description: DEFAULT_DESCRIPTION,
    images: [OG_IMAGE],
  },
    icons: {
      icon: [
        { url: "/favicon.ico", type: "image/x-icon" },
        { url: "/favicon.svg", type: "image/svg+xml", sizes: "any" },
        { url: "/favicon-96x96.png", type: "image/png", sizes: "96x96" },
      ],
      shortcut: "/favicon.ico",
      apple: "/apple-touch-icon.png",
    },
  robots: {
    index: true,
    follow: true,
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  // Runs before first paint so the saved theme and page width are already applied (no flash / width jump on refresh).
  const themeBootstrapScript = `(function(){try{var w=parseInt(localStorage.getItem('ryurex_page_maxw'),10);if(isFinite(w)){document.documentElement.style.setProperty('--page-maxw',Math.min(2600,Math.max(1100,Math.round(w)))+'px')}}catch(e){}})();${THEME_BOOTSTRAP_SCRIPT}`;

  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`} suppressHydrationWarning>
      <head>
        <link rel="icon" type="image/png" sizes="96x96" href="/favicon-96x96.png" />
        <link rel="icon" href="/favicon.svg" type="image/svg+xml" sizes="any" />
        <link rel="icon" href="/favicon.ico" />
        <link rel="apple-touch-icon" href="/apple-touch-icon.png" />
        <link rel="manifest" href="/site.webmanifest" />
        <meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)" />
        <meta name="theme-color" content="#0f172a" media="(prefers-color-scheme: dark)" />
        <script dangerouslySetInnerHTML={{ __html: themeBootstrapScript }} />
      </head>
      <body>
        <Providers>{children}</Providers>
        <BackToTopButton />
        <ResizableColumns />
      </body>
    </html>
  );
}
