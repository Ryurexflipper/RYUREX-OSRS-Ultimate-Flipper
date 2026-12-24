"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { ChevronDown, ExternalLink, Newspaper } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { getGameUpdates } from "@/lib/api/dashboard";
import type { GameUpdateEntry } from "@/lib/schemas/gameUpdates";

/** News newer than this is always shown; older posts (up to about a year) sit behind "Show more". */
const RECENT_DAYS = 183;
const DAY_MS = 86_400_000;

function NewsCard({ entry }: { entry: GameUpdateEntry }) {
  return (
    <article className="overflow-hidden rounded-[1.5rem] border border-border bg-panel2 shadow-[0_14px_38px_rgba(0,0,0,0.2)]">
      <div
        className="h-36 border-b border-border"
        style={{
          background: entry.image_url
            ? `linear-gradient(180deg, rgba(8,12,20,0.18), rgba(8,12,20,0.68)), url(${entry.image_url}) center/cover no-repeat`
            : "var(--panel)",
        }}
      />
      <div className="p-5">
        <div className="flex flex-wrap items-center gap-2 text-[11px] uppercase tracking-[0.18em] text-muted">
          <span>{entry.category}</span>
          <span>•</span>
          <span>{formatNewsDate(entry.date)}</span>
        </div>
        <h3 className="mt-3 text-lg font-semibold text-rytext">{entry.title}</h3>
        <p className="mt-3 text-sm leading-6 text-muted">{entry.description || "Open the original article for more details."}</p>
        {entry.link ? (
          <a
            href={entry.link}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-4 inline-flex items-center gap-2 text-sm font-medium text-accent transition hover:text-rytext"
          >
            Read original <ExternalLink size={15} />
          </a>
        ) : null}
      </div>
    </article>
  );
}

function formatNewsDate(value: string) {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value || "Unknown date";
  }
  return parsed.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
}

export function NewsClient() {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["game-updates"],
    queryFn: getGameUpdates,
    staleTime: 10 * 60_000,
  });

  const [showOlder, setShowOlder] = useState(false);
  const [loadedAt] = useState(() => Date.now());

  const updates = useMemo(() => data?.updates ?? [], [data]);
  const featured = updates[0];
  // Posts from the last ~6 months are shown straight away; older ones (up to about a year) are revealed on demand.
  const { recent, older } = useMemo(() => {
    const cutoff = loadedAt - RECENT_DAYS * DAY_MS;
    const rest = updates.slice(1);
    const isRecent = (entry: GameUpdateEntry) => {
      const time = Date.parse(entry.date);
      return Number.isNaN(time) || time >= cutoff;
    };
    return { recent: rest.filter(isRecent), older: rest.filter((entry) => !isRecent(entry)) };
  }, [updates, loadedAt]);

  if (isLoading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-[260px] rounded-[1.75rem] bg-panel2" />
        <div className="grid gap-4 lg:grid-cols-3">
          {Array.from({ length: 3 }).map((_, index) => (
            <Skeleton key={index} className="h-[220px] rounded-[1.5rem] bg-panel2" />
          ))}
        </div>
      </div>
    );
  }

  if (isError) {
    const isAuthError = error instanceof ApiError && (error.status === 401 || error.status === 403);
    return (
      <section className="rounded-[1.5rem] border border-bad/40 bg-[rgba(255,92,122,0.08)] p-6 text-sm text-rytext">
        {isAuthError
          ? "News feed rejected by the engine (unauthorized). The server-to-server engine API key is likely missing or invalid — check ENGINE_INTERNAL_API_KEY."
          : "Failed to load OSRS news right now. Check the local API runtime and refresh."}
      </section>
    );
  }

  return (
    <div className="space-y-5">
      <section
        className="overflow-hidden rounded-[1.75rem] border border-border shadow-[0_18px_48px_rgba(0,0,0,0.24)]"
        style={{ backgroundColor: "var(--panel)" }}
      >
        <div className="border-b border-border/70 bg-panel2 p-6">
          <div className="flex flex-wrap items-center gap-3 text-xs uppercase tracking-[0.24em] text-muted">
            <span className="inline-flex items-center gap-2 rounded-full border border-border bg-panel/70 px-3 py-1 text-[11px] tracking-[0.18em]">
              <Newspaper size={13} /> OSRS News
            </span>
            <span>{data?.fetched_live ? "Live RSS mirror" : "Local fallback feed"}</span>
            <span>{data?.source}</span>
          </div>
          <h1 className="mt-4 text-3xl font-extrabold tracking-tight text-rytext">News & updates adapted for Ryurexflipper</h1>
          <p className="mt-3 max-w-3xl text-sm leading-6 text-muted">
            Original Old School RuneScape news surfaced in a cleaner local-first layout, with quick scanning for market-moving patches, leagues, merch drops, and economy changes.
          </p>
        </div>

        {featured ? (
          <div className="grid gap-0 lg:grid-cols-[1.15fr_0.85fr]">
            <div
              className="min-h-[260px] border-b border-border lg:border-b-0 lg:border-r"
              style={{
                background: featured.image_url
                  ? `linear-gradient(180deg, rgba(8,12,20,0.2), rgba(8,12,20,0.72)), url(${featured.image_url}) center/cover no-repeat`
                  : "var(--panel)",
              }}
            />
            <div className="p-6">
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                <span className="rounded-full border border-border bg-panel2 px-2.5 py-1">{featured.category}</span>
                <span>{formatNewsDate(featured.date)}</span>
              </div>
              <h2 className="mt-4 text-2xl font-bold text-rytext">{featured.title}</h2>
              <p className="mt-3 text-sm leading-6 text-muted">{featured.description || "Open the original article for the full update."}</p>
              <div className="mt-5 flex flex-wrap gap-3">
                {featured.link ? (
                  <a
                    href={featured.link}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-2 rounded-full border border-accent/40 bg-[rgba(77,163,255,0.12)] px-4 py-2 text-sm font-semibold text-rytext transition hover:border-accent hover:bg-[rgba(77,163,255,0.18)]"
                  >
                    Open original <ExternalLink size={15} />
                  </a>
                ) : null}
                <Link href="/items" className="inline-flex items-center gap-2 rounded-full border border-border bg-panel2 px-4 py-2 text-sm text-muted transition hover:text-rytext">
                  Back to market watch
                </Link>
              </div>
            </div>
          </div>
        ) : (
          <div className="p-6 text-sm text-muted">No news entries are available right now.</div>
        )}
      </section>

      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {recent.map((entry) => (
          <NewsCard key={entry.guid || `${entry.date}-${entry.title}`} entry={entry} />
        ))}
        {showOlder ? older.map((entry) => (
          <NewsCard key={entry.guid || `${entry.date}-${entry.title}`} entry={entry} />
        )) : null}
      </section>

      {older.length > 0 ? (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setShowOlder((value) => !value)}
            aria-expanded={showOlder}
            className="inline-flex items-center gap-2 rounded-full border border-border bg-panel2 px-5 py-2 text-sm font-medium text-rytext transition hover:border-accent hover:text-accent"
          >
            {showOlder ? "Show less" : `Show more (${older.length} older posts)`}
            <ChevronDown size={15} className={showOlder ? "rotate-180" : undefined} />
          </button>
        </div>
      ) : null}
    </div>
  );
}
