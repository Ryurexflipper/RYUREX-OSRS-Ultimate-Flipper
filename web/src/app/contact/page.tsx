import type { Metadata } from "next";
import Link from "next/link";
import { Shell } from "@/components/layout/Shell";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Contact",
  description: "How to reach Ryurexflipper for help, bug reports and privacy requests.",
  path: "/contact",
});

const card = "rounded-2xl border border-border bg-panel p-5 sm:p-6";
const field = "mt-1 w-full rounded-lg border border-border bg-[color:var(--dashboard-bg)] px-3 py-2 text-sm outline-none focus:border-accent";

const WAYS = [
  {
    title: "Discord",
    text: "The quickest way for help with a key, the plugin or the desktop app, and for bug reports.",
    href: "https://discord.gg/kYqgq2uDvB",
    action: "Join the server",
    external: true,
  },
  {
    title: "Email",
    text: "For privacy requests (a copy of your data, deletion), business questions, and anything private.",
    href: "mailto:ryurex@duck.com",
    action: "ryurex@duck.com",
    external: false,
  },
  {
    title: "Your data",
    text: "You can download or delete your data yourself in your account panel, or with !mydata and !deletedata in Discord.",
    href: "/privacy#rights",
    action: "Read how",
    external: false,
  },
];

export default function ContactPage() {
  return (
    <Shell>
      <div className="space-y-5 text-rytext">
        <section className={card}>
          <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">Contact</h1>
          <p className="mt-3 max-w-3xl text-sm leading-6 text-muted">
            This is a one-person project, so replies are not instant. A bug report helps most when it says what you clicked, what you
            expected, and what happened instead. Never send your API key.
          </p>
        </section>

        <section aria-label="Ways to get in touch" className="grid gap-4 md:grid-cols-3">
          {WAYS.map((way) => (
            <article key={way.title} className={card}>
              <h2 className="text-base font-bold">{way.title}</h2>
              <p className="mt-2 text-sm leading-6 text-muted">{way.text}</p>
              {way.external ? (
                <a href={way.href} target="_blank" rel="noopener noreferrer" className="mt-3 inline-block text-sm font-semibold text-accent hover:underline">
                  {way.action}
                </a>
              ) : way.href.startsWith("mailto:") ? (
                <a href={way.href} className="mt-3 inline-block text-sm font-semibold text-accent hover:underline">
                  {way.action}
                </a>
              ) : (
                <Link href={way.href} className="mt-3 inline-block text-sm font-semibold text-accent hover:underline">
                  {way.action}
                </Link>
              )}
            </article>
          ))}
        </section>

        <form className={`${card} max-w-3xl space-y-3`} action="mailto:ryurex@duck.com" method="post" encType="text/plain">
          <h2 className="text-base font-bold">Or write from here</h2>
          <label className="block text-sm">
            Name
            <input name="name" required className={field} />
          </label>
          <label className="block text-sm">
            Email
            <input type="email" name="email" required className={field} />
          </label>
          <label className="block text-sm">
            Message
            <textarea name="message" required rows={6} className={field} />
          </label>
          <button type="submit" className="rounded-lg border border-border bg-panel2 px-4 py-2 text-sm transition hover:border-accent">
            Open in my email app
          </button>
          <p className="text-xs leading-5 text-muted">
            This form only opens your own email program; nothing is sent to this site. I use your name, address and message to answer you and
            delete them when the matter is closed. See the{" "}
            <Link href="/privacy" className="text-accent hover:underline">
              privacy policy
            </Link>
            .
          </p>
        </form>
      </div>
    </Shell>
  );
}
