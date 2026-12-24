import type { ReactNode } from "react";
import { GuiToolGate } from "@/components/layout/GuiToolGate";

export default function Layout({ children }: { children: ReactNode }) {
  return <GuiToolGate title="Favorites & Blocklist">{children}</GuiToolGate>;
}
