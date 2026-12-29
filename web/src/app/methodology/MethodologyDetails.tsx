import type { ReactNode } from "react";

/**
 * The detailed methodology: how the chart, indicators, scans and grades work. Every number here is read from the
 * code that computes it (web/src/features/items/chart, components/layout/tickerPicks.ts, lib/api/live-prices.ts,
 * lib/market-watch.ts, gui/app/backend/analysis_engine.py, regime.py, slot_advisor.py); change them together.
 */

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="scroll-mt-24 rounded-2xl border border-border bg-panel p-6">
      <h2 className="text-lg font-bold text-rytext">{title}</h2>
      <div className="mt-3 space-y-3 text-sm leading-relaxed text-muted">{children}</div>
    </section>
  );
}

function Formula({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-border bg-panel2 p-4 font-mono text-xs leading-6 text-muted">{children}</div>;
}

function Term({ name, children }: { name: string; children: ReactNode }) {
  return (
    <li className="flex items-start gap-2">
      <span className="mt-0.5 text-rytext">▸</span>
      <span>
        <strong className="text-rytext">{name}</strong> — {children}
      </span>
    </li>
  );
}

function Terms({ children }: { children: ReactNode }) {
  return <ul className="space-y-2">{children}</ul>;
}

function Note({ children }: { children: ReactNode }) {
  return <p className="rounded-xl border border-border/70 bg-panel2 px-4 py-3 text-xs text-muted">{children}</p>;
}

export const METHODOLOGY_CONTENTS: Array<{ id: string; label: string }> = [
  { id: "picks", label: "Picks and how they are checked" },
  { id: "chart-basics", label: "How the chart is built" },
  { id: "indicators", label: "Indicators" },
  { id: "scan", label: "The Scan button" },
  { id: "scan-tracking", label: "Scan self-tracking and alerts" },
  { id: "quality", label: "Trade quality grade" },
  { id: "trend-label", label: "Bull / Bear / Side" },
  { id: "ticker", label: "Ticker and dip finder" },
  { id: "market-watch", label: "Market Watch indexes" },
  { id: "analytics", label: "Analytics scan" },
  { id: "slot-advisor", label: "GE slot advisor" },
  { id: "limits", label: "What none of this can do" },
];

export function MethodologyDetails() {
  return (
    <>
      <Section id="picks" title="Picks and how they are checked">
          <p >
            A Pick is a flip the Stat Engine ranks highly for a given amount of capital. The reason shown with it reads, for example,
            “Spread stayed positive after tax in 62% of recent hourly prices, about 3 round trips per day”. That describes how often the
            price gap was wide enough to profit in the past. It is not a win rate of finished trades.
          </p>
          <p >
            To measure real results, the server writes down its top 10 Picks for three capital levels (10M, 100M and 1B, members items) every
            15 minutes. Each entry is chained to the one before it, and a daily fingerprint is stored, so an entry cannot be changed later
            without showing. Later the Pick is judged against the one-minute price history:
          </p>
          <ul className="space-y-2">
            <li className="flex items-start gap-2">
              <span className="mt-0.5 text-rytext">▸</span>
              <span>The buy fills at the first minute where the price traded at or below the buy price, after the Pick was logged, within 4 hours. No fill in that time is recorded as no fill.</span>
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-0.5 text-rytext">▸</span>
              <span>The sell fills at the first later trade at or above the sell price, within 8 hours of the buy. If it never does, the position is closed at the last low price seen, and that loss counts.</span>
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-0.5 text-rytext">▸</span>
              <span>The quantity is capped by the buy limit and by 10% of the hourly volume, and the 2% tax is taken off every sale.</span>
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-0.5 text-rytext">▸</span>
              <span>Minutes the collector missed are marked as data gaps, not as results.</span>
            </li>
          </ul>
          <p >
            This test is generous: one trade at your price fills the whole order, and it ignores your place in the queue. Real fills are
            slower and smaller, so treat the results as an upper bound. A stricter fill rule is planned.
          </p>
        </Section>

      <Section id="chart-basics" title="How the chart is built">
        <p>
          The Grand Exchange has no single price, so every candle on the item chart is built from the two sides of the market.
          The Wiki price feed gives, for each time bucket, the <strong className="text-rytext">average price people paid
          (buy side, the &quot;low&quot;)</strong> and the <strong className="text-rytext">average price people received
          (sell side, the &quot;high&quot;)</strong>, plus how many items traded at each.
        </p>
        <Formula>
          <p>buy  = average low price of the bucket</p>
          <p>sell = average high price of the bucket</p>
          <p>mid  = (buy + sell) / 2</p>
          <p>candle: high = sell, low = buy, close = mid, open = the previous bar&apos;s mid</p>
        </Formula>
        <p>
          That means a candle is <em>not</em> a real open/high/low/close like on a stock chart. Its body shows how the middle of
          the market moved from one bucket to the next, and its wick spans the buy-to-sell spread. A bucket with no trades on
          either side is left blank rather than guessed.
        </p>
        <Terms>
          <Term name="Line view">a green buy line, a red sell line and a thin blue mid line (default colours; Chart Settings changes them). The gap between buy and sell is the spread you flip into.</Term>
          <Term name="Candles">the construction above, one candle per bucket.</Term>
          <Term name="Heikin Ashi">the same candles smoothed to cut noise: close = (open + high + low + close) / 4; open = the average of the previous smoothed open and close; high and low stretch to include both. Good for judging direction, not for exact prices.</Term>
          <Term name="Live line">the current live mid price from the latest feed, so you can see where the market is right now against the last finished bucket.</Term>
          <Term name="Lowest buy / highest sell">dashed lines at the cheapest buy and the best sell price inside the loaded window.</Term>
          <Term name="Volume panes">units bought at the buy price rise above zero, units sold at the sell price hang below it, so the two never hide each other.</Term>
          <Term name="Game updates">yellow marks along the top at the dates of game updates, so a price jump can be matched to its cause.</Term>
        </Terms>
        <p>
          How far back you see depends on the timeframe: 5-minute candles cover about 30 hours (the feed holds 365 five-minute
          points), hourly candles about 15 days, daily candles up to a year. The 15-minute and 4-hour views are made by merging
          5-minute and hourly candles. Scroll to zoom, drag to pan, and drag the bar under the chart to make the whole chart
          taller or shorter.
        </p>
      </Section>

      <Section id="indicators" title="Indicators">
        <p>
          Open <strong className="text-rytext">Indicators</strong> on the chart to switch these on. They are tuned for thin,
          gappy Grand Exchange data, where the buy/sell spread and the 2% sell tax matter more than for a stock. Unless noted,
          they work on the <strong className="text-rytext">mid price</strong>.
        </p>
        <p>
          <strong className="text-rytext">Gaps:</strong> a window with missing buckets is still used once at least 60% of it has
          data; a bar with no price is skipped instead of being counted as zero.
        </p>
        <Terms>
          <Term name="SMA (default 20)">the plain average of the last N mids. Slow and smooth.</Term>
          <Term name="EMA (default 20)">an average that weights recent bars more (weight 2 / (N + 1)), so it reacts faster than the SMA.</Term>
          <Term name="Bollinger (20, 2 SD)">the 20-bar average of the mid with a band two standard deviations above and below. A price outside the band is unusually far from its recent norm; mean-reversion traders look for it to come back.</Term>
          <Term name="VWAP (default 48 bars)">the volume-weighted average price: buy prices weighted by buy volume and sell prices weighted by sell volume over the last 48 bars. It is the price the volume actually traded around, not the simple middle.</Term>
          <Term name="RSI (14, own pane)">Wilder&apos;s relative strength on the mid price, from 0 to 100. Above ~70 the price has risen fast; below ~30 it has fallen fast. It does not say it must reverse.</Term>
          <Term name="Support / resistance (pivot window 6)">price levels where the market turned around repeatedly. A bar counts as a pivot high (using the sell price) or pivot low (using the buy price) if it is the extreme within 6 bars either side. Pivots within 0.5% of each other are merged into one zone; zones are ranked by how often they were touched, then by how recent they are, and the top 4 are drawn. A zone below the latest price is called support, above it resistance.</Term>
          <Term name="Donchian channel (20)">the highest sell price and the lowest buy price of the last 20 bars. Price breaking out of the channel means a new short-term high or low.</Term>
          <Term name="Trend lines">a least-squares straight line through all buy prices and another through all sell prices in the loaded window, shown dotted. They are continued into the empty space to the right at the same slope. They describe the average direction of the window, not a prediction.</Term>
          <Term name="Adaptive Supertrend">a trend-following band built from the average true range (ATR, 10 bars, Wilder smoothing) times a factor of 3. The twist is that the ATR is replaced by the nearest of three &quot;volatility levels&quot; (high, medium, low) found by k-means clustering over the previous 100 ATR values, so the band tightens in calm markets and widens in wild ones. It needs about 100 bars before it starts adapting. Green runs mean price is above the band, red below, and a colour change marks a trend shift.</Term>
          <Term name="Spread % (own pane)">(sell − buy) / buy × 100 for each bar: how fat the raw flipping margin is before tax.</Term>
          <Term name="Net margin (own pane)">sell − buy − 2% tax, per item, per bar. Green when positive, red when the spread does not even cover the tax.</Term>
        </Terms>
        <Note>
          Indicator panes (volume, RSI, spread, net margin) each get their own space under the price chart, and the divider
          between panes can be dragged to give one more room.
        </Note>
      </Section>

      <Section id="scan" title="The Scan button (trade ideas)">
        <p>
          <strong className="text-rytext">Scan</strong> reads the chart you are looking at and suggests buy ideas with an entry,
          a stop and a target. It was adapted from a charting-pattern assistant and reworked for Grand Exchange data. Three
          differences from a stock scanner matter:
        </p>
        <Terms>
          <Term name="Bars are built from buy and sell averages">high = sell, low = buy, close = mid, as in the chart section above.</Term>
          <Term name="Spread is noise, not a move">the sensitivity cannot go below 1.25 × the item&apos;s own median spread, otherwise every bar would count as a swing.</Term>
          <Term name="No shorting">you can only profit by buying then selling, so only buy ideas exist. A bearish pattern is a warning for someone already holding, never a trade. All profit is quoted after the 2% tax.</Term>
        </Terms>

        <h3 className="pt-2 text-sm font-semibold text-rytext">Step by step</h3>
        <ol className="list-decimal space-y-2 pl-5">
          <li>
            <strong className="text-rytext">Sensitivity.</strong> The swing size that counts as a real move. Each timeframe has its own
            default (for example 1% on 5-minute, 2.5% on hourly, 5% on daily, 8% on weekly) and the presets scale it: Scalp ×0.5,
            Intraday ×0.75, Swing ×1, Position ×2. You can also type your own.
          </li>
          <li>
            <strong className="text-rytext">Pivots.</strong> A zig-zag walks the bars and records a swing high or low every time price
            reverses by at least the sensitivity.
          </li>
          <li>
            <strong className="text-rytext">Levels.</strong> Prices that might matter are collected from six sources (each can be switched off):
            support/resistance zones (two or more pivots at nearly the same price, with how many times price actually tapped it),
            EMAs 20 / 50 / 200, Fibonacci retracements 23.6 / 38.2 / 50 / 61.8 / 78.6% of the biggest recent swing,
            round numbers (offers cluster on round figures of the price&apos;s own size, such as 700K and 750K for a 717K item),
            daily pivot points from the previous UTC day&apos;s high, low and close, and today&apos;s VWAP.
          </li>
          <li>
            <strong className="text-rytext">Confluence.</strong> For every level, the scan counts how many <em>different kinds</em> of
            level sit at the same price (within half the sensitivity). Two EMAs landing together count once. Each extra kind is
            one more &quot;reason&quot; the price might react there.
          </li>
          <li>
            <strong className="text-rytext">Shapes.</strong> Trend lines are fitted through pivots, and the scan classifies structures such
            as rising and falling wedges, ascending, descending, converging and diverging triangles, and ascending, descending,
            ranging, converging and expanding channels, with a bullish, bearish or neutral lean and projected targets. It also looks
            for double tops and bottoms (two pivots within 1.5% of each other) and head-and-shoulders and inverse
            head-and-shoulders (shoulders within 3%, head beyond both; target = neckline ± the head&apos;s height).
          </li>
          <li>
            <strong className="text-rytext">Trend bias.</strong> Up when the 20-EMA is above the 50-EMA by at least 0.02%, down when below;
            if they are too close, the direction of the latest major swing decides. In a down bias there are no buy ideas, and the
            scan points to the nearest well-supported level (two or more reasons) to watch instead.
          </li>
          <li>
            <strong className="text-rytext">Ideas.</strong> Only levels near the price are actionable (within about 2.5 × the sensitivity,
            never less than 0.35% or more than 4%). A level below price becomes a <em>pullback buy</em> with the entry at the level; a
            level just above becomes a <em>breakout buy</em> with the entry a small buffer over it. The stop sits a buffer under the level
            (buffer = a quarter of the sensitivity, at least 0.03%). The target is the next level above the entry; if there is none, the
            size of the last major swing is projected from the entry; if there is no swing either, it is 2 × the stop distance and clearly
            labelled as a placeholder.
          </li>
          <li>
            <strong className="text-rytext">Tax check.</strong> Reward is counted after the sell tax:
            <span className="font-mono text-xs"> target − tax(target) − entry</span>. An idea whose target does not clear the tax is not
            a trade on the Grand Exchange and is dropped.
          </li>
          <li>
            <strong className="text-rytext">Score and ranking.</strong>
          </li>
        </ol>
        <Formula>
          <p>reward : risk = (target − tax − entry) / (entry − stop)</p>
          <p>score = reward:risk × (1 + 0.3 × reasons) × regime weight × accuracy weight × profit boost</p>
          <p>regime weight: trending 1.15, mixed 1.0, choppy 0.7</p>
          <p>profit boost: 1 + min(max(ROI %, 0), 15) / 30   (so a fatter after-tax return ranks first)</p>
        </Formula>
        <p>
          Ideas closer together than half the sensitivity are merged and the best few are kept (five by default). If nothing
          is close enough to enter on, the scan shows the nearest level to wait for, and a <em>market buy</em> at the current buy
          price with a stop 1.5 × ATR below, labelled as the weakest kind of idea because no level backs it.
        </p>

        <h3 className="pt-2 text-sm font-semibold text-rytext">The extra reads shown beside each idea</h3>
        <Terms>
          <Term name="Regime (trending / mixed / choppy)">the efficiency ratio over the last 10 bars: the net move divided by the total distance travelled. 0.35 or more is trending, 0.15 or less is choppy. Trending markets follow through more, so they raise the score; choppy ones lower it.</Term>
          <Term name="Multi-timeframe agreement">the bars are merged into 4-hour, daily and weekly candles (only those at least three times coarser than the current chart, and only if they have 8 or more candles) and the same trend bias is read on each. When two or more agree with the current trend, every idea gets one extra reason.</Term>
          <Term name="Safety">the stop distance divided by the ATR (14 bars). Under 0.5 the stop is tight, so ordinary noise could take you out; over 3 it is wide and you may want to size down.</Term>
          <Term name="Stretch sell">the best sell price reached recently (highest of the last six swing highs), shown when it is above the target: where to sell if you can wait for the best price.</Term>
        </Terms>
        <p>
          The scan can draw its best idea, the strongest nearby levels, the trend line and the structure straight onto the chart, with
          a minimum reward:risk and a maximum number of ideas you can set.
        </p>
      </Section>

      <Section id="scan-tracking" title="Scan self-tracking and alerts">
        <p>
          The scan keeps a record of the buy ideas and bullish patterns it showed (the latest 300, and the same kind of idea at nearly the same entry is logged
          only once a day) and later checks each against the candles that actually printed. First the entry has to fill: a pullback
          idea when price trades down to it, a breakout idea when price trades up to it. After that, whichever of the stop or the target trades first decides it:
          a <strong className="text-rytext">win</strong> if it is the target, a <strong className="text-rytext">loss</strong> if it is the stop. A single candle that
          touches both counts as a loss, because a resting stop is the side that is certain to trigger. An idea that has not resolved after 30 days is marked{" "}
          <strong className="text-rytext">unverified</strong>; an outcome that cannot be seen is never guessed, and bearish patterns are never tracked because they are not trades.
        </p>
        <p>
          Once a kind of idea (for example Fibonacci or double bottom) has at least 8 resolved outcomes, its score is multiplied by its realised win rate divided
          by 50%, limited to ×0.6 to ×1.6 (so a 50% record changes nothing, a 75% record gives ×1.5). Before 8 outcomes the weight stays at 1, so a few lucky trades cannot
          reorder the list. This history lives in your browser only.
        </p>
        <p>
          <strong className="text-rytext">Price alerts</strong> can be armed from any level. An alert for a level above the price fires when a
          candle&apos;s sell high reaches it; for a level below, when a candle&apos;s buy low reaches it. Because it checks the candles that
          printed since you armed it, a level that price jumped through between two refreshes still fires.
        </p>
      </Section>

      <Section id="quality" title="Trade quality grade (S, A, B, C, D)">
        <p>
          The grade on Live Prices rows and the item page is a 0 to 100 score from four things. It rewards trades that are liquid,
          profitable after tax, large enough to matter, and based on a recent quote.
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-border bg-panel2 p-4 text-xs">
            <p className="mb-1 font-semibold text-rytext">Volume (up to 30)</p>
            <p>24h volume ≥ 200,000 → 30 · ≥ 50,000 → 25 · ≥ 5,000 → 18 · ≥ 500 → 8 · below → 0</p>
          </div>
          <div className="rounded-xl border border-border bg-panel2 p-4 text-xs">
            <p className="mb-1 font-semibold text-rytext">Return on investment (up to 25)</p>
            <p>ROI after tax ≥ 10% → 25 · ≥ 5% → 20 · ≥ 2% → 14 · ≥ 0.5% → 8 · below → 0</p>
          </div>
          <div className="rounded-xl border border-border bg-panel2 p-4 text-xs">
            <p className="mb-1 font-semibold text-rytext">Potential profit (up to 25)</p>
            <p>≥ 1M → 25 · ≥ 200K → 18 · ≥ 50K → 12 · ≥ 5K → 6 · below → 0</p>
          </div>
          <div className="rounded-xl border border-border bg-panel2 p-4 text-xs">
            <p className="mb-1 font-semibold text-rytext">Freshness (up to 20)</p>
            <p>last trade ≤ 30 min → 20 · ≤ 1 h → 16 · ≤ 3 h → 10 · ≤ 6 h → 4 · older → 0</p>
          </div>
        </div>
        <Formula>
          <p>S ≥ 80 · A ≥ 65 · B ≥ 45 · C ≥ 25 · D below</p>
        </Formula>
        <p>
          &quot;Potential profit&quot; is the after-tax profit per item times the buy limit. The reasons behind each grade are listed
          on the item page (for example &quot;Moderate volume, Low ROI, Aging data&quot;), so a grade is never a black box.
        </p>
      </Section>

      <Section id="trend-label" title="Bull / Bear / Side">
        <p>The trend tag on a live row compares the current quotes with the last 24 hours:</p>
        <Terms>
          <Term name="Bull (BUY side)">the instant-buy price is at least 1% above the 24h average high <em>and</em> the instant-sell price is at least 1% above the 24h average low. Both sides of the market have moved up.</Term>
          <Term name="Bear (SELL side / caution)">both are at least 1% below their 24h averages.</Term>
          <Term name="Side (HOLD / neutral)">anything in between.</Term>
          <Term name="No Trend">there is no 24h average to compare with.</Term>
        </Terms>
      </Section>

      <Section id="ticker" title="Ticker strips and the dip finder">
        <p>The two strips under the toolbar are filters over the live feed, not predictions.</p>
        <h3 className="text-sm font-semibold text-rytext">Left strip: good flips</h3>
        <p>
          An item appears only if its grade is S, A or B, it traded at least 1,000 units in 24 hours, its quote is no older than 30 minutes, the
          sell price is above the buy price, the after-tax return is between 0.5% and 25% (a bigger &quot;margin&quot; on a thin item is
          usually a stale quote), and a full buy limit would net at least 100,000 gp. The best 40 by{" "}
          <span className="font-mono text-xs">potential × (0.6 + score / 100)</span> form a pool; 14 are shown, reshuffled every
          10 minutes in the same way for every visitor.
        </p>
        <h3 className="text-sm font-semibold text-rytext">Right strip: items dropping in price</h3>
        <p>
          The current mid is 3% to 30% under its 24-hour average mid (more than 30% is more often a glitch than a dip), at least 2,000 units
          traded, the quote is fresh, the spread is believable (not crossed and under 25% of the price), the average price is at least 200 gp,
          buying a full limit at today&apos;s price would be worth at least 150,000 gp more at the 24h average, and selling at today&apos;s
          quotes still clears the tax. Ranked by the size of the drop, how well the volume supports it, the item&apos;s grade, and the size of the
          possible recovery. A cheap price is only a reason to look closer: it can also be the start of a real decline.
        </p>
      </Section>

      <Section id="market-watch" title="Market Watch indexes">
        <p>
          Each index is a basket of items (raids, consumables, runes and so on). The index value is the{" "}
          <strong className="text-rytext">sum of the mid prices</strong> of its items, so expensive items weigh more. An item counts once even if it sits
          in several baskets when the overall total is made.
        </p>
        <Terms>
          <Term name="30 days">compares only the items that have a price from 30 days ago: the sum of their mids now against the sum then. Like for like, so a newly added item cannot fake a rise.</Term>
          <Term name="30d equal-weight">the average of each item&apos;s own % change, so a Twisted bow counts the same as a rune.</Term>
          <Term name="Since last check">the change since your previous visit, kept in this browser.</Term>
          <Term name="Low / High chart">two lines over the last 60 days: the sum of every item&apos;s daily average low (buy side) and average high (sell side). Only items that have both on the first day are used, a day an item did not trade carries the previous value, and the last point uses the live prices.</Term>
        </Terms>
        <p>
          <strong className="text-rytext">Price validation</strong> flags an item whose name is not in the item list or that has no buy or sell price (both are
          left out of the totals), and warns about a crossed quote, no trade in 24 hours, a mid more than 15% away from its 24-hour average, or a spread over
          25% of the price (all still counted).
        </p>
      </Section>

      <Section id="analytics" title="Analytics scan (expected profit per 24 hours)">
        <p>
          The Analytics page ranks items by how much a flipper could expect to make in 24 hours with a given amount of capital (50M by default). It is
          computed by the engine, not in your browser, and the result is cached for about two minutes because the scan reads hundreds of price series.
        </p>
        <ol className="list-decimal space-y-2 pl-5">
          <li>
            <strong className="text-rytext">Pre-filter.</strong> Members items that are not on your blocklist, with a price on both sides, are ranked by a fast score:
            <span className="font-mono text-xs"> after-tax margin × min(volume, buy limit) ÷ buy price</span>. The top 500 are kept and 400 get a full history check.
          </li>
          <li>
            <strong className="text-rytext">Regime.</strong> Each item&apos;s hourly history is classified. If a stationarity test (augmented Dickey-Fuller, p below 0.05) says the
            price oscillates around a mean, it is <em>mean-reverting</em>. Otherwise, if a straight line explains at least 25% of the movement (R²), it is <em>trending</em>.
            Otherwise it is <em>flip</em>: no strong structure, so the bid/ask spread is the opportunity. At least 30 valid bars are needed.
          </li>
          <li>
            <strong className="text-rytext">Mean-reversion strategy</strong> (only for mean-reverting items whose variation, standard deviation ÷ mean, is between 0.15 and 0.60,
            so neither dead-flat nor wild). It replays the last history: a rolling 48-hour average and standard deviation give a z-score; buy when the z-score drops to −1 or lower
            (and the hour traded at least 1M gp), sell when it returns to 0, stop out at −3, or give up after 24 hours. Position size is the smallest of your capital, the buy limit
            and 60% of the buy-side volume, and each exit pays the 2% tax. Expected profit is the average trade times the number of trades per day (at most 6).
          </li>
          <li>
            <strong className="text-rytext">Flip strategy</strong> for everything else: the after-tax margin must be positive in at least half the hours, and its median is used. Units are
            the smallest of the buy limit, capital ÷ price, and 60% of the median buy-side volume. A cycle takes the hours to fill the limit, 30 minutes of slack, and the hours to sell
            it, so trades per day is 24 ÷ cycle (at most 6).
          </li>
          <li>
            <strong className="text-rytext">Choice.</strong> The strategy with the higher expected profit is used, items with no positive expectation are dropped, and the list is sorted by expected
            profit per 24 hours. The table also shows win rate, a Sharpe-style consistency number, the regime and the current z-score.
          </li>
        </ol>
        <Note>
          These figures are a simulation on past hours with fills limited to what the market could absorb. They show which items have recently paid well for this approach, not what
          you will make: your own offers can sit unfilled or be undercut.
        </Note>
      </Section>

      <Section id="slot-advisor" title="GE slot advisor">
        <p>
          The advisor reads your open Grand Exchange offers from the Ryurexflipper RuneLite plugin, which sends your current slots (item, listed price, quantity
          filled) to your account whenever they change, and compares each with the live market. It reads no other plugin&apos;s data:
        </p>
        <Terms>
          <Term name="Raise bid">your buy offer is more than 1% below the market low, so it is unlikely to fill. Suggests the market low + 1.</Term>
          <Term name="Lower ask">your sell offer is more than 1% above the market high. Suggests the market high − 1, with the after-tax difference in gp.</Term>
          <Term name="Lower bid">your buy offer is more than 1% above the market high: you offer more than you need to. Suggests the market high.</Term>
          <Term name="Raise ask">your sell offer is more than 1% below the market low: you ask less than you could. Suggests the market low.</Term>
          <Term name="Abort">the offer is over 2 hours old and the market has moved more than 5% away: cancel and re-enter rather than keep adjusting.</Term>
          <Term name="Sell now">items bought: suggests listing at the market high − 1 and shows the margin after the 2% tax when your buy price is known.</Term>
          <Term name="Hold (loss)">items bought that would sell at a loss now: shows the price at which you break even after tax. Waiting or selling is your choice.</Term>
          <Term name="Collect cancelled">a cancelled offer that still takes up a slot until you collect it.</Term>
          <Term name="Complete / OK">a finished sale to collect, or an offer still close to the market.</Term>
        </Terms>
        <p>Without a recorded offer price the advisor says so instead of guessing.</p>
      </Section>

      <Section id="limits" title="What none of this can do">
        <ul className="space-y-2">
          <Term name="No prediction">every number above describes what already happened or where price sits now. Levels and patterns are places where traders have reacted before, not promises.</Term>
          <Term name="Averages, not fills">the feed gives bucket averages and the latest trade on each side. Your offer can fill at a different price, partially, or not at all.</Term>
          <Term name="Thin items mislead">with only a handful of trades, a single odd trade moves an average. Volume and freshness are shown so you can judge that.</Term>
          <Term name="History is limited">a 5-minute chart holds about 30 hours. A pattern on it is a short-term read, and the multi-timeframe check works from the same limited data.</Term>
        </ul>
      </Section>
    </>
  );
}
