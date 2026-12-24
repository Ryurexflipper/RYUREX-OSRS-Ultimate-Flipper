"use client";

import { useState } from "react";

const LINES = [
  "Happy holidays from Ryurexflipper! The Grand Exchange is open all Christmas.",
  "Buy low, sell high, and don't forget the 2% Grand Exchange tax.",
  "A Christmas cracker takes two players to pull. Its price only takes one flipper to check.",
];

// Fixed spread instead of Math.random(): the server and the browser must draw the same flakes.
const FLAKES = Array.from({ length: 27 }, (_, i) => {
  const duration = 7 + ((i * 37) % 70) / 10;
  return {
    coin: i % 6 === 0,
    left: `${(i * 61.8 + 3) % 98}%`,
    size: i % 3 === 0 ? 6 : 3,
    rest: (i * 97) % 340,
    duration: `${duration}s`,
    delay: `-${((i * 53) % 100) / 100 * duration}s`,
  };
});

/** The dashboard banner of the Christmas theme: pixel-art Grand Exchange with the dragon as a chat-box character. */
export function ChristmasHero() {
  const [line, setLine] = useState(0);
  return (
    <section aria-label="Christmas banner" className="christmas-only christmas-hero relative mb-3 sm:mb-5">
      <div className="christmas-scene">
        <div aria-hidden="true" className="christmas-snow">
          {FLAKES.map((flake, i) => (
            <span
              key={i}
              className={flake.coin ? "christmas-coin" : "christmas-flake"}
              style={{
                left: flake.left,
                transform: `translateY(${flake.rest}px)`,
                animationDuration: flake.duration,
                animationDelay: flake.delay,
                ...(flake.coin ? {} : { width: flake.size, height: flake.size }),
              }}
            />
          ))}
        </div>
        <p className="christmas-title">Merry Flipmas!</p>
      </div>
      <div className="christmas-dialog">
        <span aria-hidden="true" className="christmas-portrait" />
        <div className="min-w-0 flex-1 text-center">
          <p className="text-[#7d0d14]">Ryurex</p>
          <p aria-live="polite" className="christmas-line">{LINES[line]}</p>
          <button type="button" className="christmas-continue" onClick={() => setLine((line + 1) % LINES.length)}>
            Click here to continue
          </button>
        </div>
      </div>
    </section>
  );
}
