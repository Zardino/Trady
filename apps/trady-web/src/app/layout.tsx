import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Trady Dashboard",
  description: "Premium Trady dashboard for IBKR stock portfolio operations.",
};

// Calcola la scala dello "stage" PRIMA del primo disegno (niente animazione di
// zoom). Lo stage è 1760x940: lo riduciamo per farlo entrare tutto nella
// finestra. Aggiornato anche al resize della finestra.
const STAGE_FIT_SCRIPT = `(function(){var W=1760,H=940;function f(){var s=Math.min(window.innerWidth/W,window.innerHeight/H);document.documentElement.style.setProperty('--stage-scale',String(s));}f();window.addEventListener('resize',f);})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="it" className="dark">
      <head>
        <script dangerouslySetInnerHTML={{ __html: STAGE_FIT_SCRIPT }} />
      </head>
      <body>{children}</body>
    </html>
  );
}