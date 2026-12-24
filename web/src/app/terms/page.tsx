import type { Metadata } from "next";
import { LegalPage, code, type LegalSection } from "@/components/legal/LegalPage";
import { JAGEX_CREDIT } from "@/lib/jagexCredit";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Terms",
  description: "The rules for using Ryurexflipper: free service, no guarantees, fair use, open-source licence.",
  path: "/terms",
});

const strong = "text-rytext";
const link = "text-accent hover:underline";
const list = "list-disc space-y-1 pl-5";

const sections: LegalSection[] = [
  {
    id: "service",
    title: "What this is",
    body: (
      <>
        <p>
          Ryurexflipper is a free tool for Old School RuneScape Grand Exchange flipping. It comes in three parts that share one account:
          this website, a RuneLite plugin, and a desktop app. All three use the hosted service at ryurexflipper.bond, which I run on my own.
        </p>
        <p>
          Access needs a free API key. You get it by joining the Discord server, getting verified, and typing{" "}
          <code className={code}>!apikey</code>.
        </p>
      </>
    ),
  },
  {
    id: "no-guarantee",
    title: "No promises about profit",
    body: (
      <p>
        Everything here is information. Profits, fill speed and market behaviour are <strong className={strong}>never guaranteed</strong>.
        Grades, scans, Picks and chart patterns are estimates built from past prices. Trade at your own risk, and only with gold you can
        afford to lose.
      </p>
    ),
  },
  {
    id: "gold",
    title: "Game gold only",
    body: (
      <p>
        Amounts on the site are in-game gold. Nothing here is advice about real money, and I do not sell gold, items, accounts or Picks. Do
        not use the tool to trade game currency for real money.
      </p>
    ),
  },
  {
    id: "yours",
    title: "What I ask of you",
    body: (
      <ul className={list}>
        <li>You are at least 16 years old.</li>
        <li>You keep your API key private. Anything done with your key counts as done by you. If it leaks, replace it with <code className={code}>!apikey new</code>.</li>
        <li>You follow Jagex’s game rules and the law where you live.</li>
        <li>You do not abuse the service: no attacking it, no getting around the rate limits, no using other people’s keys.</li>
      </ul>
    ),
  },
  {
    id: "scraping",
    title: "No scraping or AI training",
    body: (
      <>
        <ul className={list}>
          <li>Crawlers, bots and AI agents may not mirror or bulk-copy the website or the API without my written permission.</li>
          <li>Content and data from the hosted service may not be used to train, fine-tune or benchmark machine-learning models.</li>
        </ul>
        <p className="text-xs">The source code has its own licence (below). These limits are about the hosted service.</p>
      </>
    ),
  },
  {
    id: "availability",
    title: "Availability and changes",
    body: (
      <p>
        The service runs on one server on a best-effort basis. There is no uptime promise, and features can change or be removed. I try to
        say so in the Discord server before something big changes. What I store about you is described in the{" "}
        <a href="/privacy" className={link}>
          privacy policy
        </a>
        .
      </p>
    ),
  },
  {
    id: "ending",
    title: "Ending access",
    body: (
      <p>
        You can stop at any time and delete your data yourself. I can remove a key or an account that breaks these terms or harms the
        service.
      </p>
    ),
  },
  {
    id: "liability",
    title: "Liability",
    body: (
      <p>
        To the extent the law allows, the tool is provided <strong className={strong}>as is</strong>, without warranty. I am not
        responsible for losses that come from using it, including trading losses and downtime.
      </p>
    ),
  },
  {
    id: "licence",
    title: "Source code licence",
    body: (
      <>
        <p>
          The first-party code and documentation are under the <strong className={strong}>AGPL-3.0-or-later</strong>. You may use,
          study, change and share it under that licence. Third-party libraries and assets keep their own licences. The licence text is in
          the <code className={code}>LICENSE</code> file of the{" "}
          <a href="https://github.com/Ryurexflipper" target="_blank" rel="noopener noreferrer" className={link}>
            source repository
          </a>
          .
        </p>
        <p>
          Old School RuneScape and Jagex are trademarks of Jagex Ltd. {JAGEX_CREDIT}
        </p>
      </>
    ),
  },
  {
    id: "changes",
    title: "Changes to these terms",
    body: (
      <p>
        I update this page when something changes and move the date at the top. The licence of versions already published cannot be
        changed afterwards.
      </p>
    ),
  },
];

export default function TermsPage() {
  return (
    <LegalPage
      title="Terms of Service"
      updated="23 December 2026"
      summaryTitle="Short version"
      summary={
        <p>
          Free to use, no profit promises, game gold only. Keep your key private, do not abuse the service or scrape it. The code is open
          source under AGPL-3.0-or-later.
        </p>
      }
      glance={[
        { label: "Cost", value: "Free, with a key from the Discord bot" },
        { label: "Guarantee", value: "None. Estimates from past prices, not advice" },
        { label: "Your part", value: "Keep the key private, play by the rules" },
        { label: "Code", value: "AGPL-3.0-or-later, source on GitHub" },
      ]}
      sections={sections}
    />
  );
}
