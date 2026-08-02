import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ResumeSignal — AI Resume Reviewer",
  description:
    "Upload a resume, paste a job description, and get explainable scores, ATS guidance, and rewrite suggestions.",
  icons: {
    icon: [{ url: "/fav.svg", type: "image/svg+xml" }],
    shortcut: "/fav.svg",
    apple: "/fav.svg",
  },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" style={{ colorScheme: "dark" }}>
      <body>{children}</body>
    </html>
  );
}
