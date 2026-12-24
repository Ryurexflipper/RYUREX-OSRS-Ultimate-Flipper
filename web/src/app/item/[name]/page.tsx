import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { ItemDetailShell } from "@/features/items/ItemDetailShell";
import { OG_IMAGE, SITE_NAME } from "@/lib/siteMeta";

interface ItemPageProps {
  params: Promise<{ name: string }>;
  searchParams?: Promise<{ tf?: string | string[] }>;
}

// Members tag is display-only: "Admiral pie (Members)" -> "Admiral pie".
const MEMBERS_SUFFIX = /\s*\(members\)\s*$/i;

export async function generateMetadata({ params }: ItemPageProps): Promise<Metadata> {
  const { name } = await params;
  const itemName = decodeURIComponent(name);
  const encodedName = encodeURIComponent(itemName);
  return {
    title: itemName,
    description: `Live GE price chart, market data, and flip analysis for ${itemName} on Ryurexflipper.`,
    alternates: {
      canonical: `/item/${encodedName}`,
    },
    openGraph: {
      title: `${itemName} | Ryurexflipper`,
      description: `Live GE price chart, market data, and flip analysis for ${itemName}.`,
      url: `/item/${encodedName}`,
      siteName: SITE_NAME,
      images: [OG_IMAGE],
    },
    twitter: {
      card: "summary_large_image",
      images: [OG_IMAGE],
      title: `${itemName} | Ryurexflipper`,
      description: `Live GE price chart, market data, and flip analysis for ${itemName}.`,
    },
  };
}

export default async function ItemPage({ params, searchParams }: ItemPageProps) {
  const { name } = await params;
  const tfParam = (await searchParams)?.tf;
  const initialTf = Array.isArray(tfParam) ? tfParam[0] : tfParam;
  const itemName = decodeURIComponent(name);
  const cleanName = itemName.replace(MEMBERS_SUFFIX, "").trim();

  if (cleanName && cleanName !== itemName) {
    redirect(`/item/${encodeURIComponent(cleanName)}${initialTf ? `?tf=${encodeURIComponent(initialTf)}` : ""}`);
  }

  return <ItemDetailShell key={itemName} initialName={itemName} initialTf={initialTf} />;
}