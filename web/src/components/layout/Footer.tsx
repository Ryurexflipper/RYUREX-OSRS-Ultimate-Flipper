"use client";

import Image from "next/image";
import Link from "next/link";
import { DonationTicker } from "@/components/layout/DonationTicker";
import { Users } from "lucide-react";
import { useEffect, useState } from "react";
import { getActiveMembers } from "@/lib/api/dashboard";
import { JAGEX_CREDIT } from "@/lib/jagexCredit";
import { roleColour, sortMembers, type ActiveMember } from "@/features/members/roleStyle";

const BRAND_LINKS = [
  {
    label: "GitHub",
    href: "https://github.com/Ryurexflipper",
    icon: "/assets/brand/github.svg",
  },
  {
    label: "Website",
    href: "https://ryurexflipper.bond/dashboard",
    icon: "/assets/ryurex_mascot.png",
  },
  {
    label: "Discord",
    href: "https://discord.gg/kYqgq2uDvB",
    icon: "/assets/brand/discord.svg",
  },
];

type FooterLink = {
  label: string;
  href: string;
};

const DOCS_URL = "https://ryurexflipper.bond/docs";

// The footer only shows on the live site, so local-only pages (Fleet Simulator & Market Intel) are left out.
// Labels match the navbar.
const PLATFORM_LINKS: FooterLink[] = [
  { label: "Start here", href: "/start" },
  { label: "Dashboard", href: "/dashboard" },
  { label: "Market Watch", href: "/items" },
  { label: "GE Slots", href: "/slot-advisor" },
  { label: "Tracking", href: "/tracking" },
  { label: "Favorites & Blocklist", href: "/blocklist" },
  { label: "Alerts", href: "/alerts" },
  { label: "Members", href: "/members" },
];

const WORKFLOW_LINKS: FooterLink[] = [
  { label: "Opportunities", href: "/opportunities" },
  { label: "Analytics", href: "/analytics" },
  { label: "Intelligence", href: "/intelligence" },
  { label: "Dip Scanner", href: "/dip" },
  { label: "Dumps", href: "/dumps" },
  { label: "Snipe", href: "/snipe" },
  { label: "News", href: "/news" },
  { label: "Methodology", href: `${DOCS_URL}/methodology` },
];

const SUPPORT_LINKS: FooterLink[] = [
  { label: "Documentation", href: DOCS_URL },
  { label: "Desktop App Guide", href: `${DOCS_URL}/gui-tools` },
  { label: "RuneLite Plugin Guide", href: `${DOCS_URL}/plugin` },
  { label: "About", href: `${DOCS_URL}/about` },
  { label: "Contact", href: "/contact" },
  { label: "Terms & Conditions", href: `${DOCS_URL}/terms` },
  { label: "Privacy Policy", href: `${DOCS_URL}/privacy` },
];

const FOOTER_MEMBER_CAP = 60;

/**
 * Members who opted in to the public list, highest role first, each name in its role colour. Renders nothing when the
 * members data is not available (local use without the live site) or nobody is listed.
 */
function MemberList() {
  const [members, setMembers] = useState<ActiveMember[]>([]);

  useEffect(() => {
    getActiveMembers()
      .then((res) => {
        setMembers(sortMembers(res.members ?? []));
      })
      .catch(() => {
        // silently ignore: the footer degrades gracefully
      });
  }, []);

  if (members.length === 0) return null;
  const shown = members.slice(0, FOOTER_MEMBER_CAP);

  return (
    <div
      className="mb-5 rounded-[1.25rem] border border-border p-4 text-center"
      style={{
        background: "var(--footer-card-bg)",
        boxShadow: "var(--footer-card-shadow)",
      }}
      data-testid="footer-members"
    >
      <h3 className="inline-flex items-center gap-1.5 text-sm font-semibold text-rytext">
        <Users size={12} />
        {members.length} active {members.length === 1 ? "member" : "members"}
      </h3>
      <ul className="mt-3 flex flex-wrap items-center justify-center gap-x-3 gap-y-1.5 text-xs">
        {shown.map((m, index) => {
          const colour = roleColour(m.role);
          return (
            <li
              key={`${index}-${m.displayName}`}
              className="max-w-[12rem] truncate font-medium text-rytext"
              style={colour ? { color: colour } : undefined}
              title={m.role?.name || undefined}
            >
              {m.displayName}
            </li>
          );
        })}
        {members.length > shown.length ? (
          <li className="text-muted">+{members.length - shown.length} more</li>
        ) : null}
      </ul>
      <Link href="/members" className="mt-3 inline-block text-[11px] text-muted hover:text-rytext">
        see all members
      </Link>
    </div>
  );
}

function FooterColumn({ title, links }: { title: string; links: FooterLink[] }) {
  return (
    <div
      className="rounded-[1.25rem] border border-border p-5 text-center"
      style={{
        background: "var(--footer-card-bg)",
        boxShadow: "var(--footer-card-shadow)",
      }}
    >
      <h3 className="text-sm font-semibold text-rytext">{title}</h3>
      <div className="mt-3 flex flex-col gap-2.5 text-sm">
        {links.map((link) =>
          // The docs are static files outside the app router, so they need a normal page load.
          link.href.startsWith(DOCS_URL) ? (
            <a key={`${title}-${link.href}`} href={link.href} className="text-muted transition hover:text-rytext">
              {link.label}
            </a>
          ) : (
            <Link key={`${title}-${link.href}`} href={link.href} className="text-muted transition hover:text-rytext">
              {link.label}
            </Link>
          ),
        )}
      </div>
    </div>
  );
}

export function Footer() {
  return (
    <footer
      className="mt-14 border-t border-border py-10 text-sm text-muted"
      style={{ background: "var(--footer-bg)" }}
    >
      <div className="mx-auto w-full max-w-[calc(var(--page-maxw)*var(--container-scale))] px-[var(--gutter)]">
        <MemberList />
        <DonationTicker />

        <div className="grid gap-5 border-b border-border/80 pb-8 lg:grid-cols-[1.35fr_repeat(3,minmax(0,1fr))]">
          <div
            className="rounded-[1.5rem] border border-border p-5 text-center"
            style={{
              background: "var(--footer-card-bg)",
              boxShadow: "var(--footer-card-shadow)",
            }}
          >
            <div className="flex flex-col items-center gap-3">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-border bg-panel2">
                <Image
                  src="/assets/ryurex_mascot.png"
                  alt="RYUREX mascot"
                  width={44}
                  height={44}
                  className="h-11 w-11 object-contain"
                  unoptimized
                />
              </div>
              <div className="text-center">
                <p className="text-[11px] uppercase tracking-[0.24em] text-muted">Ryurexflipper</p>
                <h2 className="text-lg font-semibold text-rytext">Local-first OSRS market intelligence</h2>
              </div>
            </div>

            <p className="mt-3 text-sm leading-6 text-muted">
              Fast charting, market scans, alerts, and local-first decision support for Old School RuneScape flipping workflows.
            </p>

            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {BRAND_LINKS.map((link) => (
                <a
                  key={link.label}
                  href={link.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 rounded-full border border-border bg-panel px-3 py-1.5 text-xs text-muted transition hover:text-rytext"
                >
                  <Image
                    src={link.icon}
                    alt={link.label}
                    width={14}
                    height={14}
                    className="h-[14px] w-[14px] shrink-0 rounded-sm opacity-70"
                    unoptimized
                  />
                  {link.label}
                </a>
              ))}
            </div>
          </div>

          <FooterColumn title="Platform" links={PLATFORM_LINKS} />
          <FooterColumn title="Workflows" links={WORKFLOW_LINKS} />
          <FooterColumn title="Support" links={SUPPORT_LINKS} />
        </div>

        <div className="flex flex-col items-center gap-4 pt-5 text-center">
          <p className="max-w-4xl text-xs leading-5 text-muted">
            {JAGEX_CREDIT}
          </p>
          <p className="max-w-4xl text-[10px] leading-5 text-muted">Old School RuneScape and Jagex are trademarks of Jagex Ltd.</p>

          <div className="text-xs text-muted">
            <p>Ryurexflipper © 2026</p>
            <p className="mt-1">Built for Old School RuneScape</p>
            <p className="mt-1">
              Licensed under{" "}
              <a href="https://www.gnu.org/licenses/agpl-3.0.html" target="_blank" rel="noopener noreferrer" className="underline hover:text-rytext">
                AGPL-3.0-or-later
              </a>
            </p>
          </div>
        </div>
      </div>
    </footer>
  );
}
