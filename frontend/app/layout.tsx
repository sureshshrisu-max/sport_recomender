import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = { title: "FanForge", description: "Find a football match worth watching" };
export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body><header className="border-b border-white/10"><div className="mx-auto flex max-w-5xl items-center justify-between px-5 py-5"><Link href="/" className="text-lg font-bold tracking-tight">FAN<span className="text-lime-300">FORGE</span></Link><Link href="/clubs" className="text-xs uppercase tracking-widest text-neutral-400 hover:text-lime-300">Your clubs</Link></div></header><main className="mx-auto max-w-5xl px-5 py-12">{children}</main><footer className="mx-auto max-w-5xl px-5 py-10 text-xs leading-6 text-neutral-500">Football data provided by the Football-Data.org API · Scores are untuned estimates, not match quality or win probabilities.</footer></body></html>;
}
