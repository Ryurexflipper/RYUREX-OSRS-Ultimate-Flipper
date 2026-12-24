const DONATE_URL = "https://buymeacoffee.com/ryurex";
const REPEATS_PER_HALF = 3;

function Message({ interactive }: { interactive: boolean }) {
  return (
    <span className="mx-5 inline-flex items-center gap-3 whitespace-nowrap text-sm">
      <span aria-hidden className="text-base">☕</span>
      <span className="font-semibold text-gold">Enjoying Ryurexflipper?</span>
      <span className="text-rytext/80">Donations keep the server running and the site free for everyone.</span>
      <a
        href={DONATE_URL}
        target="_blank"
        rel="noopener noreferrer"
        tabIndex={interactive ? undefined : -1}
        className="inline-flex items-center gap-1.5 rounded-full bg-gold px-3 py-0.5 text-xs font-bold text-black shadow-[0_0_12px_rgba(255,200,60,0.45)] transition hover:brightness-110 hover:shadow-[0_0_18px_rgba(255,200,60,0.7)]"
      >
        Buy me a coffee <span aria-hidden>→</span>
      </a>
      <span aria-hidden className="text-gold/50">✦</span>
    </span>
  );
}

/** Slow scrolling donation note for the footer, under the members card. Reuses the shared ticker CSS (two identical halves). */
export function DonationTicker() {
  return (
    <div
      className="ticker group relative mb-5 h-11 overflow-hidden rounded-xl border border-gold/40 bg-gradient-to-r from-gold/10 via-panel/60 to-gold/10 shadow-[0_0_24px_rgba(255,200,60,0.12)] [mask-image:linear-gradient(to_right,transparent,#000_3%,#000_97%,transparent)]"
      role="region"
      aria-label="Support the project: donate at buymeacoffee.com/ryurex"
      data-testid="donation-ticker"
    >
      <div className="ticker-track flex h-full w-max items-center ticker-track-reverse" style={{ animationDuration: "99.7s" }}>
        {[0, 1].map((copy) => (
          <div key={copy} className="flex shrink-0 items-center" aria-hidden={copy === 1 ? true : undefined}>
            {Array.from({ length: REPEATS_PER_HALF }, (_, i) => (
              <Message key={i} interactive={copy === 0} />
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
