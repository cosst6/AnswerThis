import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Paper Map – find papers, including preprints, with checked citations",
  description: "Search arXiv preprints and published papers together, get a short answer where every sentence cites a paper, and see each paper's citation map.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
