import type { Metadata } from "next";
import localFont from "next/font/local";
import ThemeButton from "./theme-button";
import "./globals.css";

const display = localFont({
  src: "../fonts/space-grotesk.woff2",
  variable: "--font-display",
  weight: "100 900",
});
const mono = localFont({
  src: "../fonts/jetbrains-mono.woff2",
  variable: "--font-mono",
  weight: "100 900",
});

export const metadata: Metadata = {
  title: "Pricelo — Compare gaming prices in Tunisia",
  description: "Gaming and PC price comparison across Tunisian stores. Live prices, stock status and price history.",
};

const themeInit = `(function(){try{var t=localStorage.getItem("pricelo-theme");if(t==="light"){document.documentElement.setAttribute("data-theme","light");}}catch(e){}})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${mono.variable}`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInit }} />
      </head>
      <body>
        <header className="topbar">
          <a href="/" className="brand">
            Pricelo<span className="brand-tn">.tn</span>
          </a>
          <nav className="topbar-right" aria-label="Primary">
            <ThemeButton />
          </nav>
        </header>
        <main className="shell">{children}</main>
        <div className="shell">
          <footer className="footer">
            <span>PRICELO.TN — gaming price comparison, Tunisia · prices in TND</span>
            <span>updated every 2 hours</span>
          </footer>
        </div>
      </body>
    </html>
  );
}
