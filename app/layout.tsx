import type { Metadata, Viewport } from "next"
import { Literata, Schibsted_Grotesk } from "next/font/google"
import "./globals.css"

const reading = Literata({ subsets: ["latin"], variable: "--font-reading" })
const interfaceFont = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-interface" })

export const metadata: Metadata = {
  title: "Learning Aid",
  description:
    "Record or upload what you're studying and get a transcript, its key concepts and openly licensed sources.",
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f3f5f9" },
    { media: "(prefers-color-scheme: dark)", color: "#10172a" },
  ],
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${reading.variable} ${interfaceFont.variable}`}>
      <body>{children}</body>
    </html>
  )
}
