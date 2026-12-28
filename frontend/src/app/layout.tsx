import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "LeadHunter AI — Autonomous Lead Generation SaaS",
  description:
    "Multi-tenant B2B lead discovery, AI business intelligence, explainable lead scoring, and human-approved outreach.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
