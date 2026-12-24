import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { MembersPageClient } from "@/features/members/MembersPageClient";
import { isLiveSite } from "@/lib/siteMode";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = {
  ...pageMetadata({
    title: "Members",
    description: "View active members who have synced their profile to the VPS.",
    path: "/members",
  }),
  robots: { index: false, follow: false },
};

export default function MembersPage() {
  // Members and Discord roles exist only on the live site (VPS); a local install has no member list.
  if (!isLiveSite()) notFound();
  return <MembersPageClient />;
}
