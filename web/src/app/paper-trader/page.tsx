import { redirect } from "next/navigation";

// The fleet simulator now lives in the Market Intel page; keep old links working.
export default function PaperTraderPage() {
  redirect("/market-intel?tab=fleet");
}
