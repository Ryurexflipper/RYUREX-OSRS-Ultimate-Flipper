// Runs once when the production server starts. Must return quickly: it only schedules the warm-up.
export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs" || process.env.NODE_ENV !== "production") return;
  const { startWarmup } = await import("@/lib/serverWarmup");
  startWarmup(process.env.PORT || "3670");
}
