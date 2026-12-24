import {
  getGuiSnapshotSyncStatus,
  getLocalBlocklist,
  getRemoteBlocklist,
  pushSyncedWebConfig,
  saveRemoteBlocklist,
  syncGuiSnapshots,
  triggerTrackerSync,
} from "@/lib/api/dashboard";

export type SyncStatus = "ok" | "fail" | "skip";

export interface MasterSyncInput {
  /** Running on ryurexflipper.bond (no desktop backend in reach) rather than the local dashboard. */
  live: boolean;
  /** A VPS API key is stored, so there is somewhere to sync to. */
  remoteConfigured: boolean;
  accountSettings: Record<string, unknown>;
  theme: Record<string, unknown>;
  /** Where the sync goes: the VPS, the local website (Localhost mode) or a custom server. Defaults to "vps". */
  target?: SyncTarget;
}

export type SyncTarget = "vps" | "local" | "custom";

/** The words a sync message uses for its target. */
export function syncTargetLabel(target: SyncTarget | undefined): string {
  if (target === "local") return "the local website";
  if (target === "custom") return "the custom server";
  return "the VPS";
}

export interface MasterSyncResult {
  results: Record<string, SyncStatus>;
  /** Why a step failed or was skipped, in words the user can act on. */
  details: Record<string, string>;
}

function reasonOf(error: unknown, where = "the VPS"): string {
  const text = error instanceof Error ? error.message : String(error || "");
  if (/invalid api key|\b40[13]\b/i.test(text)) {
    return `${where.charAt(0).toUpperCase()}${where.slice(1)} rejected this API key. Use the key from the Discord bot (!apikey).`;
  }
  if (/failed to fetch|networkerror|load failed/i.test(text)) {
    return "Could not reach the local backend. Is the desktop app running?";
  }
  return text.replace(/\s+/g, " ").slice(0, 160) || "unknown error";
}

function normalizeRows(rows: unknown): Array<{ id: number; name: string }> {
  if (!Array.isArray(rows)) return [];
  return rows
    .map((row) => {
      const data = (row && typeof row === "object" ? row : {}) as Record<string, unknown>;
      return { id: Number(data.id || 0), name: String(data.name || "").trim() };
    })
    .filter((row) => row.id > 0 && row.name);
}

/**
 * Push everything this device owns to the user's VPS profile, or confirm it is reachable on the live site.
 * Used by the Master Sync button and by the silent timer. Local -> VPS only: the desktop client is the source of
 * truth, and an empty local list never overwrites the one on the VPS.
 */
export interface MasterSyncOptions {
  /** How often to ask whether the background snapshot job has finished. */
  pollMs?: number;
  /** Give up waiting for it after this long (the job keeps running; the next sync reports its outcome). */
  maxWaitMs?: number;
}

/** Start the snapshot job and wait for its outcome: it runs in the background because the scan is slow. */
async function syncSnapshots(pollMs: number, maxWaitMs: number): Promise<{ status: SyncStatus; detail: string }> {
  const started = (await syncGuiSnapshots()) as Record<string, unknown>;
  let job: Record<string, unknown> = started;
  const deadline = Date.now() + maxWaitMs;
  while (job.running || job.status === "started" || job.status === "running") {
    if (Date.now() >= deadline) return { status: "skip", detail: "Still running in the background; check again in a minute." };
    await new Promise((resolve) => setTimeout(resolve, pollMs));
    job = (await getGuiSnapshotSyncStatus()) as Record<string, unknown>;
  }
  const results = (job.results && typeof job.results === "object" ? job.results : {}) as Record<string, string>;
  const pushed = Number(job.pushed || 0);
  const errors = Object.entries(results).filter(([, value]) => String(value).startsWith("error"));
  if (errors.length) return { status: "fail", detail: errors.map(([kind, value]) => `${kind}: ${String(value).replace(/^error:\s*/, "")}`).join("; ").slice(0, 240) };
  if (pushed > 0) return { status: "ok", detail: `${pushed} snapshot${pushed === 1 ? "" : "s"}` };
  const why = Object.values(results).find((value) => String(value).startsWith("skipped"));
  return { status: "skip", detail: why ? String(why).replace(/^skipped:\s*/, "").slice(0, 200) : "Nothing to share yet." };
}

export async function runMasterSync(input: MasterSyncInput, options: MasterSyncOptions = {}): Promise<MasterSyncResult> {
  const results: Record<string, SyncStatus> = {};
  const details: Record<string, string> = {};
  const where = syncTargetLabel(input.live ? "vps" : input.target);
  const fail = (key: string, error: unknown) => {
    results[key] = "fail";
    details[key] = reasonOf(error, where);
  };
  const skip = (key: string, why: string) => {
    results[key] = "skip";
    details[key] = why;
  };

  if (!input.remoteConfigured) {
    for (const key of ["account", "blocklist", "tracker", "tools", "theme"]) skip(key, input.target === "local" ? "Save an API key in Settings first." : "Connect a VPS API key first.");
    return { results, details };
  }

  // 1 - account settings
  try {
    await pushSyncedWebConfig({ account_settings: input.accountSettings });
    results.account = "ok";
  } catch (error) {
    fail("account", error);
  }

  // 2 - blocklist. Always read from the real source, never from a panel that may not have been opened.
  try {
    if (input.live) {
      await getRemoteBlocklist();
      results.blocklist = "ok";
    } else {
      const rows = normalizeRows((await getLocalBlocklist()).rows);
      if (rows.length === 0) {
        skip("blocklist", `Local blocklist is empty; the list on ${where} was left untouched.`);
      } else {
        await saveRemoteBlocklist(rows);
        results.blocklist = "ok";
        details.blocklist = `${rows.length.toLocaleString()} items added to ${where}`;
      }
    }
  } catch (error) {
    fail("blocklist", error);
  }

  // 3 + 4 - tracker flips and GUI tools: these live on the desktop client, so only the local dashboard can push them
  if (input.live) {
    skip("tracker", "Pushed by your desktop client.");
    skip("tools", "Pushed by your desktop client.");
  } else {
    try {
      await triggerTrackerSync();
      results.tracker = "ok";
    } catch (error) {
      fail("tracker", error);
    }
    try {
      const outcome = await syncSnapshots(options.pollMs ?? 2000, options.maxWaitMs ?? 150_000);
      results.tools = outcome.status;
      details.tools = outcome.detail;
    } catch (error) {
      fail("tools", error);
    }
  }

  // 5 - theme
  try {
    await pushSyncedWebConfig({ theme_settings: input.theme });
    results.theme = "ok";
  } catch (error) {
    fail("theme", error);
  }

  return { results, details };
}
