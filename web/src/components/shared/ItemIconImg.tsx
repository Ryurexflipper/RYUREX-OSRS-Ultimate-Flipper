"use client";

import Image from "next/image";
import { useState, type CSSProperties } from "react";

import { itemIconUrl } from "@/lib/itemIcon";

/**
 * An item's icon: our own copy (the server fetches an item newer than the bundled set once and keeps it), otherwise
 * nothing (an empty space, not a broken-image box). The browser never contacts a CDN, so a visitor's IP address is not
 * passed to a third party. Remounts per item so a changed id starts from the own copy again.
 */
export function ItemIconImg({
  itemId,
  alt = "",
  size = 24,
  className = "image-render-pixel object-contain",
  style,
}: {
  itemId: number;
  alt?: string;
  size?: number;
  className?: string;
  style?: CSSProperties;
}) {
  return <ItemIconStage key={itemId} itemId={itemId} alt={alt} size={size} className={className} style={style} />;
}

function ItemIconStage({ itemId, alt, size, className, style }: { itemId: number; alt: string; size: number; className: string; style?: CSSProperties }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <span aria-hidden className="inline-block shrink-0" style={{ width: size, height: size }} />;
  return (
    <Image
      src={itemIconUrl(itemId)}
      alt={alt}
      width={size}
      height={size}
      unoptimized
      loading="lazy"
      onError={() => setFailed(true)}
      className={className}
      style={style ?? { width: "auto", height: "auto" }}
    />
  );
}
