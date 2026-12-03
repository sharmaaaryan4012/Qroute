import type { Metadata, Viewport } from "next";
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

const softwareSchema = {
  "@context": "https://schema.org",
  "@type": "SoftwareApplication",
  name: "QRoute",
  applicationCategory: "DeveloperApplication",
  operatingSystem: "Web",
  url: "https://qroute.saaryan.com/",
  description:
    "Open-source cross-modality quantum circuit compiler and noise-aware simulator that compiles OpenQASM 2.0 circuits onto superconducting, trapped-ion, and neutral-atom hardware models and compares SWAP overhead, depth, runtime, and estimated success probability.",
  codeRepository: "https://github.com/sharmaaaryan4012/qroute",
  offers: {
    "@type": "Offer",
    price: "0",
    priceCurrency: "USD",
  },
  author: {
    "@type": "Person",
    name: "Aaryan Sharma",
    url: "https://www.saaryan.com",
    sameAs: [
      "https://github.com/sharmaaaryan4012",
      "https://www.linkedin.com/in/sharmaaaryan",
    ],
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#0b0c0e",
  colorScheme: "dark",
};

export const metadata: Metadata = {
  metadataBase: new URL("https://qroute.saaryan.com"),
  title: "QRoute by Aaryan Sharma | Cross-Modality Quantum Circuit Compiler",
  description:
    "Precision cross-modality quantum circuit compiler and noise-aware simulator comparing Superconducting, Trapped-Ion, and Neutral-Atom architectures.",
  authors: [{ name: "Aaryan Sharma", url: "https://www.saaryan.com" }],
  creator: "Aaryan Sharma",
  openGraph: {
    title: "QRoute by Aaryan Sharma | Cross-Modality Quantum Circuit Compiler",
    description:
      "Compile, route, decompose, and simulate OpenQASM 2.0 circuits across Superconducting, Trapped-Ion, and Neutral-Atom quantum hardware.",
    type: "website",
    url: "https://qroute.saaryan.com/",
    siteName: "QRoute by Aaryan Sharma",
  },
  twitter: {
    card: "summary_large_image",
    title: "QRoute by Aaryan Sharma | Cross-Modality Quantum Circuit Compiler",
    description:
      "Compile, route, decompose, and simulate OpenQASM 2.0 circuits across Superconducting, Trapped-Ion, and Neutral-Atom quantum hardware.",
  },
  alternates: {
    canonical: "/",
  },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${ibmPlexSans.variable} ${ibmPlexMono.variable} dark h-full antialiased`}
    >
      <body className="min-h-full bg-[#0b0c0e] text-[#e6e8ec] font-sans overflow-x-hidden selection:bg-[#23262c] selection:text-[#e6e8ec]">
        <script
          id="schema-software-application"
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(softwareSchema) }}
        />
        {children}
      </body>
    </html>
  );
}
