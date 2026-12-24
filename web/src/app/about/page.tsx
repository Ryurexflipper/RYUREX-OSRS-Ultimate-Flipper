import type { Metadata } from "next";
import Link from "next/link";
import { Shell } from "@/components/layout/Shell";
import { JAGEX_CREDIT } from "@/lib/jagexCredit";
import { DISCORD_URL, GITHUB_URL, WAYS } from "@/lib/siteFacts";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "About",
  description: "Ryurexflipper is a free Grand Exchange flipping tool for Old School RuneScape: a website, a RuneLite plugin and a desktop app that share one account.",
  path: "/about",
});

const ABOUT_WAYS = [
  { ...WAYS.website, action: "Open the dashboard", href: "/dashboard" },
  { ...WAYS.plugin, action: "Read the plugin steps below", href: "#start" },
  { ...WAYS.desktop, action: "Read the setup steps below", href: "#start" },
];

const SITE: Array<{ title: string; text: string; href: string }> = [
  { title: "Dashboard", text: "Top flips ranked by margin, volume and trade grade. Filters and presets.", href: "/dashboard" },
  { title: "Items", text: "Search every tradeable item. Each has a full chart with drawing tools, indicators and a pattern scanner.", href: "/items" },
  { title: "Intelligence", text: "Market-wide signals, regimes and recipe profits across the Grand Exchange.", href: "/intelligence" },
  { title: "Dumps, Dips and Snipe", text: "Sudden drops and underpriced items, found while you are not looking.", href: "/dip" },
  { title: "Favorites and alerts", text: "A watchlist, plus alerts that fire when an item reaches your price.", href: "/favorites" },
  { title: "Slot advisor", text: "What to put in each of your Grand Exchange slots.", href: "/slot-advisor" },
  { title: "Tracking", text: "Your own flips, with profit after tax.", href: "/tracking" },
  { title: "Analytics", text: "Rolling statistics for items and the market.", href: "/analytics" },
  { title: "News", text: "Game updates, marked on the charts so you can see what moved a price.", href: "/news" },
];

const HONEST = [
  {
    title: "Profit is always after tax",
    text: "Every margin and profit figure already has the 2% Grand Exchange tax taken off.",
  },
  {
    title: "Exact amounts",
    text: "Prices and profits are shown in full, like 1,234,567 gp, not rounded to 1.23M, so you always know the exact figure.",
  },
  {
    title: "Picks are checked against real prices",
    text: "The server records its own top Picks every 15 minutes and later checks whether they would have filled. The results go into a log where every entry is chained to the one before, so a later edit would show.",
  },
  {
    title: "Estimates, not promises",
    text: "Grades, scans and Picks describe what prices did. They do not predict what they will do next. The methodology page explains each one.",
  },
];

const STEPS = [
  "Join the Discord server and get verified.",
  "Type !apikey in the #api channel. The bot sends you a key once, in a direct message. Only a hash of it is stored.",
  "Desktop app: paste the key into its API connection settings.",
  "RuneLite plugin: open its panel and paste the key. RuneLite shows a warning because the server is not run by the RuneLite team. The plugin is not on the RuneLite Plugin Hub yet.",
  "Optional: in the plugin settings, turn on “Send my GE offers” if you want your flips tracked. It is off by default.",
];

const card = "rounded-2xl border border-border bg-panel p-5 sm:p-6";

export default function AboutPage() {
  return (
    <Shell>
      <div className="space-y-5 text-rytext">
        <section className={card}>
          <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-muted">About</p>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight sm:text-3xl">A free Grand Exchange flipping tool</h1>
          <p className="mt-3 max-w-3xl text-sm leading-6 text-muted">
            Ryurexflipper reads live Old School RuneScape prices and turns them into flips you can act on: what to buy, what to sell it
            for, how much profit is left after tax, and how fresh the numbers are. It is made and run by one person, it is free, and the
            code is open source.
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted">
            <Link href="/methodology" className="text-accent hover:underline">
              How everything is calculated
            </Link>
            <a href={DISCORD_URL} target="_blank" rel="noopener noreferrer" className="text-accent hover:underline">
              Discord
            </a>
            <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className="text-accent hover:underline">
              GitHub
            </a>
            <Link href="/contact" className="text-accent hover:underline">
              Contact
            </Link>
          </div>
        </section>

        <section aria-label="Ways to use it" className="grid gap-4 md:grid-cols-3">
          {ABOUT_WAYS.map((way) => (
            <article key={way.name} className={card}>
              <h2 className="text-base font-bold">{way.name}</h2>
              <p className="mt-2 text-sm leading-6 text-muted">{way.text}</p>
              <Link href={way.href} className="mt-3 inline-block text-xs font-semibold text-accent hover:underline">
                {way.action}
              </Link>
            </article>
          ))}
        </section>

        <section id="start" className={`${card} scroll-mt-20`}>
          <h2 className="text-lg font-bold">Getting started</h2>
          <p className="mt-1 text-sm text-muted">Prices, item charts, market intelligence and news are open to everyone. Alerts, favourites, scans and tracking need the free key. So do the plugin and the desktop app.</p>
          <ol className="mt-4 space-y-2.5 text-sm leading-6 text-muted">
            {STEPS.map((step, index) => (
              <li key={step} className="flex gap-3">
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-border bg-panel2 text-xs font-semibold text-rytext">
                  {index + 1}
                </span>
                <span>{step}</span>
              </li>
            ))}
          </ol>
        </section>

        <section className={card}>
          <h2 className="text-lg font-bold">On the website</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
            {SITE.map((feature) => (
              <Link
                key={feature.title}
                href={feature.href}
                className="rounded-xl border border-border bg-panel2/50 p-4 transition hover:border-accent"
              >
                <h3 className="text-sm font-semibold">{feature.title}</h3>
                <p className="mt-1 text-xs leading-5 text-muted">{feature.text}</p>
              </Link>
            ))}
          </div>
        </section>

        <section className={card}>
          <h2 className="text-lg font-bold">How it stays honest</h2>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {HONEST.map((item) => (
              <div key={item.title} className="rounded-xl border border-border bg-panel2/50 p-4">
                <h3 className="text-sm font-semibold">{item.title}</h3>
                <p className="mt-1 text-sm leading-6 text-muted">{item.text}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="grid gap-4 md:grid-cols-2">
          <article className={card}>
            <h2 className="text-base font-bold">Where the data comes from</h2>
            <p className="mt-2 text-sm leading-6 text-muted">
              Prices, item names and buy limits come from the public{" "}
              <a href="https://prices.runescape.wiki/api/v1/osrs" target="_blank" rel="noopener noreferrer" className="text-accent hover:underline">
                OSRS Wiki Prices API
              </a>
              . The server fetches them, stores the history, and calculates everything else itself. Your own flips and settings are stored
              under your account only.
            </p>
          </article>
          <article className={card}>
            <h2 className="text-base font-bold">Licence and credit</h2>
            <p className="mt-2 text-sm leading-6 text-muted">
              The first-party code is AGPL-3.0-or-later. The RuneLite plugin is BSD-2-Clause. Libraries and assets keep their own licences. {JAGEX_CREDIT} Read the <Link href="/terms" className="text-accent hover:underline">terms</Link> and
              the <Link href="/privacy" className="text-accent hover:underline">privacy policy</Link>.
            </p>
          </article>
        </section>
      </div>
    </Shell>
  );
}
