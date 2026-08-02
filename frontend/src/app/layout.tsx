import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ResumeSignal — AI Resume Reviewer",
  description:
    "Upload a resume, paste a job description, and get explainable scores, ATS guidance, and rewrite suggestions.",
  icons: {
    icon: [
      { url: "/fav.png", type: "image/png", sizes: "64x64" },
      { url: "/fav.svg", type: "image/svg+xml" },
    ],
    shortcut: "/fav.png",
    apple: "/apple-touch-icon.png",
  },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" style={{ colorScheme: "dark" }}>
      <body>{children}</body>
    </html>
  );
}
