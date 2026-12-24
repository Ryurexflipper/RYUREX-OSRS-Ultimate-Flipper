"use client";

import Link from "next/link";
import type { MouseEvent, ReactNode } from "react";

import { cn } from "@/lib/utils/cn";

export function itemHref(name: string) {
  return `/item/${encodeURIComponent(name)}`;
}

export function ItemLink({
  name,
  children,
  className,
  stopPropagation = true,
  onClick,
}: {
  name: string;
  children: ReactNode;
  className?: string;
  stopPropagation?: boolean;
  onClick?: (event: MouseEvent<HTMLAnchorElement>) => void;
}) {
  return (
    <Link
      href={itemHref(name)}
      target="_blank"
      rel="noopener noreferrer"
      className={cn("hover:underline", className)}
      onClick={(event) => {
        if (stopPropagation) {
          event.stopPropagation();
        }
        onClick?.(event);
      }}
    >
      {children}
    </Link>
  );
}
