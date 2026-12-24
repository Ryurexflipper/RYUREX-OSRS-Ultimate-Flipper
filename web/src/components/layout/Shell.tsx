import { ChristmasLights, PageSnow } from "@/components/christmas/ChristmasDecor";
import { Navbar } from "@/components/layout/Navbar";
import { Footer } from "@/components/layout/Footer";
import { GlobalSearch } from "@/components/layout/GlobalSearch";
import { MarketTicker } from "@/components/layout/MarketTicker";
import { WorldBanner } from "@/components/layout/WorldSwitch";
import { isLiveSite } from "@/lib/siteMode";

export function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen">
      <Navbar />
      <ChristmasLights />
      <WorldBanner />
      <MarketTicker />
      <GlobalSearch />
      <main className="mx-auto w-full max-w-[calc(var(--page-maxw)*var(--container-scale))] px-[var(--gutter)] py-5" suppressHydrationWarning>
        <PageSnow />
        {children}
      </main>
      {/* The footer (links, member list, Discord roles) belongs to the live site only; local installs show none. */}
      {isLiveSite() ? <Footer /> : null}
    </div>
  );
}
