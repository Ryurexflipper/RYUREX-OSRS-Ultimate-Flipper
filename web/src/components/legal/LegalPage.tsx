import type { ReactNode } from "react";
import { Shell } from "@/components/layout/Shell";

export interface LegalSection {
  id: string;
  title: string;
  body: ReactNode;
}

/**
 * Shared layout for the About / Terms / Privacy pages. It lives inside the normal page shell, so the
 * content follows the Page Width and gutter settings, and it uses the page's own theme colours.
 * Wide screens get a section index on the left and the sections in two columns; phones get one column.
 */
export function LegalPage({
  title,
  updated,
  summaryTitle,
  summary,
  glance,
  sections,
  intro,
}: {
  title: string;
  updated?: string;
  summaryTitle: string;
  summary: ReactNode;
  glance?: Array<{ label: string; value: string }>;
  sections: LegalSection[];
  intro?: ReactNode;
}) {
  return (
    <Shell>
      <div className="space-y-5 text-rytext">
        <header className="rounded-2xl border border-border bg-panel p-5 sm:p-6">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">{title}</h1>
            {updated ? <p className="text-xs text-muted">Last updated: {updated}</p> : null}
          </div>
          {intro}
          <div className="mt-4 rounded-xl border border-border bg-[color:var(--dashboard-bg)] p-4 text-sm text-muted">
            <p className="font-semibold text-rytext">{summaryTitle}</p>
            <div className="mt-2 leading-6">{summary}</div>
          </div>
        </header>

        {glance && glance.length > 0 ? (
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {glance.map((item) => (
              <div key={item.label} className="rounded-2xl border border-border bg-panel p-4">
                <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted">{item.label}</p>
                <p className="mt-1.5 text-sm leading-5 text-rytext">{item.value}</p>
              </div>
            ))}
          </div>
        ) : null}

        <div className="grid items-start gap-5 lg:grid-cols-[13rem_minmax(0,1fr)]">
          <nav aria-label={`${title} sections`} className="hidden rounded-2xl border border-border bg-panel p-4 text-sm lg:sticky lg:top-20 lg:block">
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted">On this page</p>
            <ol className="space-y-1.5">
              {sections.map((section, index) => (
                <li key={section.id}>
                  <a href={`#${section.id}`} className="block rounded-md px-2 py-1 text-muted transition hover:bg-panel2 hover:text-rytext">
                    {index + 1}. {section.title}
                  </a>
                </li>
              ))}
            </ol>
          </nav>

          <div className="max-w-4xl">
            {sections.map((section, index) => (
              <section
                key={section.id}
                id={section.id}
                className="mb-4 scroll-mt-20 rounded-2xl border border-border bg-panel p-5 text-sm leading-6 text-muted sm:p-6"
              >
                <h2 className="text-base font-semibold text-rytext">
                  {index + 1}. {section.title}
                </h2>
                <div className="mt-2 space-y-2">{section.body}</div>
              </section>
            ))}
          </div>
        </div>
      </div>
    </Shell>
  );
}

/** Simple responsive table for legal pages: a header row and plain-text rows. */
export function LegalTable({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-border">
      <table className="w-full min-w-[34rem] border-collapse text-left text-xs">
        <thead className="bg-[color:var(--dashboard-bg)] text-muted">
          <tr>
            {head.map((h) => (
              <th key={h} scope="col" className="px-3 py-2 font-semibold uppercase tracking-wide">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-t border-border align-top">
              {row.map((cell, j) => (
                <td key={j} className={j === 0 ? "px-3 py-2 font-semibold text-rytext" : "px-3 py-2"}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const code = "rounded bg-[color:var(--dashboard-bg)] px-1 py-0.5 text-xs";
