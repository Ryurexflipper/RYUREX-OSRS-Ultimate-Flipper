import Image from "next/image";

const BASE_PATH = (process.env.NEXT_PUBLIC_BASE_PATH || "").replace(/\/$/, "");
const withBasePath = (path: string) => `${BASE_PATH}${path}`;

export function HeroBanner({ topSlot }: { topSlot?: React.ReactNode }) {
  return (
    <div
      className="relative mb-3 overflow-hidden rounded-2xl border border-border px-3 py-2.5 sm:mb-5 sm:px-5 sm:py-4"
      style={{
        backgroundImage: "var(--dashboard-hero-surface)",
        backgroundColor: "var(--panel)",
        boxShadow: "var(--dashboard-hero-shadow)",
      }}
    >
      <div
        className="absolute inset-0 opacity-15"
        style={{ backgroundImage: "var(--dashboard-hero-accent)" }}
      />
      <div
        className="absolute inset-0"
        style={{
          opacity: "var(--dashboard-hero-image-opacity, 0.1)",
          backgroundImage: `url(${withBasePath("/assets/1920x1080.jpg")})`,
          backgroundPosition: "center",
          backgroundSize: "cover",
        }}
      />
      <div
        className="absolute inset-0"
        style={{
          backgroundColor: "var(--dashboard-hero-image-tint, var(--panel-2))",
          opacity: "var(--dashboard-hero-image-tint-opacity, 0.32)",
        }}
      />
      {topSlot ? <div className="relative z-10 mb-3">{topSlot}</div> : null}

      <div className="relative z-10 flex items-center gap-3 sm:gap-4">
        <Image
          src={withBasePath("/assets/ryurex_mascot.png")}
          alt="Ryurexflipper mascot"
          width={72}
          height={72}
          // Fixed box: the source image is large, and width/height "auto" made it fill half a phone screen.
          className="h-11 w-11 shrink-0 rounded-xl border border-border bg-panel/75 p-0.5 shadow-[0_10px_28px_rgba(0,0,0,0.2)] sm:h-[72px] sm:w-[72px] sm:rounded-2xl sm:p-1"
          priority
        />
        <div className="min-w-0">
          <h1 className="truncate text-lg font-extrabold sm:text-2xl tracking-tight text-rytext">Ryurexflipper</h1>
          <p className="mt-0.5 text-xs text-muted sm:text-sm">OSRS Grand Exchange live trade signals and analytics</p>
        </div>
        <Image
          // 230 KB animated WebP at 2x of the 132x52 display size; the old GIF was 5.6 MB and loaded on every visit.
          src={withBasePath("/assets/ryurex_dragon_banner_v3.webp")}
          alt=""
          aria-hidden
          width={132}
          height={52}
          style={{ width: "auto", height: "auto" }}
          className="ml-auto hidden rounded-xl opacity-80 md:block"
          loading="lazy"
          unoptimized
        />
      </div>
    </div>
  );
}
