import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { Shell } from "@/components/layout/Shell";
import { DISCORD_URL, GITHUB_URL, WAYS } from "@/lib/siteFacts";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Start here",
  description:
    "New to Ryurexflipper? What the free Grand Exchange flipping tools do, three ways to use them, and how to get a free API key.",
  path: "/start",
});

// globals.css sets `a { color: inherit }` outside any layer, so link colours need the important modifier.
const inlineLink = "text-accent! hover:underline!";
const heading = "text-xl font-bold tracking-tight";
const card = "rounded-2xl border border-border bg-panel p-5";

const START_WAYS = [
  { ...WAYS.website, note: "Prices, item charts, market intelligence and news are open to everyone. Alerts, favourites, scans and tracking need the free key.", action: "Open the dashboard", href: "/dashboard" },
  {
    ...WAYS.plugin,
    note: "Needs a key. The plugin is not on the RuneLite Plugin Hub yet.",
    action: "Plugin guide",
    href: "/docs/plugin",
  },
  { ...WAYS.desktop, note: "Needs a key.", action: "Desktop app guide", href: "/docs/gui-tools" },
];

const KEY_STEPS = [
  {
    title: "Join the Discord server",
    text: "Use the invite link below this list.",
  },
  {
    title: "Press Verify Me in #how-to-get-verified",
    text: "Your Discord account must be at least 7 days old, and you must have been in the server for 5 minutes.",
  },
  {
    title: "Wait for approval",
    text: "Approval is normally automatic. Some requests are checked by a person.",
  },
  {
    title: "Type !apikey in #api",
    text: "The bot makes your free key.",
  },
  {
    title: "Read your private message",
    text: "The key arrives by private message, so allow messages from server members. It is shown once, so keep it somewhere safe and do not share it.",
  },
];

const FAQ: Array<{ question: string; answer: React.ReactNode }> = [
  {
    question: "Is it free?",
    answer:
      "Yes, and so is the API key. Everyone gets the same limits.",
  },
  {
    question: "Can I get banned for using it?",
    answer:
      "Ryurexflipper only displays information. It does not click, type or automate anything in the game: you place every offer yourself. We cannot speak for Jagex, so follow the game rules and decide for yourself which tools you use.",
  },
  {
    question: "Why do I need Discord for a key?",
    answer:
      "The key is handed out by the bot in our Discord server, and it is tied to your Discord account so your lists and flips stay yours. Verification protects the server from spam. Prices, item charts and news on the website work without a key.",
  },
  {
    question: "What data is sent?",
    answer: (
      <>
        Like any website, the server keeps logs of requests. With a key, your Discord user ID, display name and what you sync (such as
        favourites, alerts and flips) are stored. The plugin sends your Grand Exchange offers only if you turn that on; it is off by
        default. There are no ads, analytics or tracking, and you are never asked for your RuneScape password. The{" "}
        <Link href="/privacy" className={inlineLink}>
          privacy policy
        </Link>{" "}
        has the details.
      </>
    ),
  },
  {
    question: "Does it guarantee profit?",
    answer:
      "No. Prices move and offers may not fill. Every figure is an estimate built from past prices, shown after tax, and you trade at your own risk.",
  },
  {
    question: "Is it open source?",
    answer: (
      <>
        Yes. The first-party code is AGPL-3.0-or-later and the RuneLite plugin is BSD-2-Clause. It is on{" "}
        <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className={inlineLink}>
          GitHub
        </a>
        .
      </>
    ),
  },
];

export default function StartPage() {
  return (
    <Shell>
      <div className="mx-auto max-w-3xl space-y-10 py-2 text-rytext sm:py-6">
        <section>
          <p className="text-sm font-semibold text-muted">Ryurexflipper</p>
          <h1 className="mt-2 text-balance text-3xl font-extrabold leading-tight tracking-tight sm:text-4xl">
            Free Grand Exchange flipping tools for Old School RuneScape
          </h1>
          <p className="mt-3 text-base leading-7 text-muted">
            See live prices, item charts and your own flips, with every profit shown after tax.
          </p>
          <div className="mt-5 flex flex-col gap-3 sm:flex-row">
            <Link
              href="/dashboard"
              className="rounded-xl border border-accent bg-accent px-5 py-3 text-center text-sm font-bold text-bg! transition hover:opacity-90"
            >
              Open the dashboard
            </Link>
            <a
              href="#key"
              className="rounded-xl border border-border bg-panel px-5 py-3 text-center text-sm font-bold transition hover:border-accent"
            >
              Get a free key
            </a>
          </div>
          <p className="mt-3 text-xs text-muted">The dashboard needs no key and no account.</p>
        </section>

        <figure className="mx-auto max-w-[436px]">
          <Image
            src="/start-item.webp"
            alt="The item page for a Dragon scimitar on a phone. It shows a buy price of 59,250 gp, a sell price of 61,750 gp, 1,235 gp tax and 1,265 gp net profit per item."
            width={420}
            height={613}
            sizes="(max-width: 468px) 100vw, 436px"
            className="h-auto w-full rounded-2xl border border-border"
            priority
          />
          <figcaption className="mt-2 text-xs text-muted">
            An item page on the website, with prices from 23 December 2026. The net profit is what is left after tax.
          </figcaption>
        </figure>

        <section aria-labelledby="ways-title">
          <h2 id="ways-title" className={heading}>
            Three ways to use it
          </h2>
          <div className="mt-4 space-y-3">
            {START_WAYS.map((way) => (
              <article key={way.name} className={card}>
                <h3 className="text-base font-bold">{way.name}</h3>
                <p className="mt-1.5 text-sm leading-6 text-muted">{way.text}</p>
                <p className="mt-1.5 text-sm leading-6">{way.note}</p>
                {way.href.startsWith("/docs") ? (
                  // The guides are static files outside the app router, so they need a normal page load.
                  <a href={way.href} className={`mt-2 inline-block py-1 text-sm font-semibold ${inlineLink}`}>
                    {way.action}
                  </a>
                ) : (
                  <Link href={way.href} className={`mt-2 inline-block py-1 text-sm font-semibold ${inlineLink}`}>
                    {way.action}
                  </Link>
                )}
              </article>
            ))}
          </div>
        </section>

        <section id="key" aria-labelledby="key-title" className="scroll-mt-20">
          <h2 id="key-title" className={heading}>
            Get a free key
          </h2>
          <ol className={`${card} mt-4 space-y-4`}>
            {KEY_STEPS.map((step, index) => (
              <li key={step.title} className="flex gap-3">
                <span
                  aria-hidden
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-border bg-panel2 text-xs font-semibold"
                >
                  {index + 1}
                </span>
                <div className="min-w-0">
                  <h3 className="text-sm font-semibold leading-7">{step.title}</h3>
                  <p className="text-sm leading-6 text-muted">{step.text}</p>
                </div>
              </li>
            ))}
          </ol>
          <a
            href={DISCORD_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-3 block rounded-xl border border-border bg-panel px-5 py-3 text-center text-sm font-bold transition hover:border-accent sm:inline-block"
          >
            Join the Discord server
          </a>
        </section>

        <section aria-labelledby="faq-title">
          <h2 id="faq-title" className={heading}>
            Questions
          </h2>
          <div className="mt-4 divide-y divide-border rounded-2xl border border-border bg-panel">
            {FAQ.map((item) => (
              <details key={item.question} className="group px-5">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 py-4 text-sm font-semibold [&::-webkit-details-marker]:hidden">
                  {item.question}
                  <span aria-hidden className="text-lg leading-none text-muted group-open:rotate-45">
                    +
                  </span>
                </summary>
                <p className="pb-4 text-sm leading-6 text-muted">{item.answer}</p>
              </details>
            ))}
          </div>
        </section>

        <nav aria-label="More" className="flex flex-wrap gap-x-5 gap-y-1 border-t border-border pt-5 text-sm">
          <a href={DISCORD_URL} target="_blank" rel="noopener noreferrer" className={`py-1 ${inlineLink}`}>
            Discord
          </a>
          <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className={`py-1 ${inlineLink}`}>
            GitHub
          </a>
          <Link href="/methodology" className={`py-1 ${inlineLink}`}>
            How it is calculated
          </Link>
          <a href="/docs" className={`py-1 ${inlineLink}`}>
            Docs
          </a>
          <Link href="/privacy" className={`py-1 ${inlineLink}`}>
            Privacy
          </Link>
        </nav>
      </div>
    </Shell>
  );
}
