import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import "./globals.css";

const ibmPlexSans = IBM_Plex_Sans({
  variable: "--font-ibm-plex-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600"],
});

const ibmPlexMono = IBM_Plex_Mono({
  variable: "--font-ibm-plex-mono",
  subsets: ["latin"],
  weight: ["400", "500", "600"],
});

export const metadata: Metadata = {
  metadataBase: new URL("https://qroute.saaryan.com"),
  title: "QRoute by Aaryan Sharma | Cross-Modality Quantum Circuit Compiler",
  description:
    "Precision cross-modality quantum circuit compiler and noise-aware simulator comparing Superconducting, Trapped-Ion, and Neutral-Atom architectures.",
  authors: [{ name: "Aaryan Sharma" }],
  creator: "Aaryan Sharma",
  openGraph: {
    title: "QRoute by Aaryan Sharma | Cross-Modality Quantum Circuit Compiler",
    description:
      "Compile, route, decompose, and simulate OpenQASM 2.0 circuits across Superconducting, Trapped-Ion, and Neutral-Atom quantum hardware.",
    type: "website",
    url: "https://qroute.saaryan.com",
    siteName: "QRoute by Aaryan Sharma",
  },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${ibmPlexSans.variable} ${ibmPlexMono.variable} dark h-full antialiased`}
    >
      <body className="min-h-full bg-[#0b0c0e] text-[#e6e8ec] font-sans overflow-x-hidden selection:bg-[#23262c] selection:text-[#e6e8ec]">
        {children}
      </body>
    </html>
  );
}
