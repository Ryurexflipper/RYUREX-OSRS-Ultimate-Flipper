import type { Metadata } from "next";
import { redirect } from "next/navigation";

export const metadata: Metadata = {
  title: "Ryurexflipper — OSRS Grand Exchange Dashboard",
  description: "Free, open-source Grand Exchange flipping tools for Old School RuneScape.",
  alternates: {
    canonical: "/dashboard",
  },
};

export default function HomePage() {
  redirect("/dashboard");
}
