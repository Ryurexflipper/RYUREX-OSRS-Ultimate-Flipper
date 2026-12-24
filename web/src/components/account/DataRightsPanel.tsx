"use client";

import Link from "next/link";
import { useState } from "react";

import { collectMyData, downloadJson, eraseMyData, ERASE_CONFIRM_PHRASE } from "@/lib/api/privacy";

const button =
  "inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent disabled:cursor-not-allowed disabled:opacity-60";

/** Download or erase the signed-in person's data (GDPR access, portability and erasure). */
export function DataRightsPanel() {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [phrase, setPhrase] = useState("");

  async function handleDownload() {
    setBusy(true);
    setMessage("");
    try {
      downloadJson("ryurex-my-data.json", await collectMyData());
      setMessage("Downloaded ryurex-my-data.json.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Download failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleErase() {
    setBusy(true);
    setMessage("");
    try {
      await eraseMyData();
      // A full page load on purpose: every in-memory copy of the account (query caches, open panels) must be dropped.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Erase failed. Nothing else was deleted.");
      setBusy(false);
    }
  }

  return (
    <div className="mt-3 rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted" data-testid="data-rights">
      <p className="text-sm font-semibold text-rytext">Your data</p>
      <p className="mt-1">
        Get a copy of everything we hold about you, or delete it. See the{" "}
        <Link href="/privacy#rights" className="text-accent hover:underline">
          privacy policy
        </Link>
        .
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <button type="button" className={button} disabled={busy} onClick={() => void handleDownload()}>
          Download my data
        </button>
        {!confirming ? (
          <button type="button" className={button} disabled={busy} onClick={() => setConfirming(true)}>
            Delete my data
          </button>
        ) : null}
      </div>
      {confirming ? (
        <div className="mt-2 space-y-2">
          <p>
            This deletes your synced data, settings and API key and logs you out everywhere. It cannot be undone. Type{" "}
            <strong className="text-rytext">{ERASE_CONFIRM_PHRASE}</strong> to confirm.
          </p>
          <input
            value={phrase}
            onChange={(event) => setPhrase(event.target.value)}
            aria-label="Type the confirmation phrase"
            className="w-full rounded-lg border border-border bg-panel2 px-3 py-2 text-xs text-rytext outline-none"
          />
          <div className="flex gap-2">
            <button
              type="button"
              className={button}
              disabled={busy || phrase.trim() !== ERASE_CONFIRM_PHRASE}
              onClick={() => void handleErase()}
            >
              Erase everything
            </button>
            <button
              type="button"
              className={button}
              disabled={busy}
              onClick={() => {
                setConfirming(false);
                setPhrase("");
              }}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}
      {message ? <p className="mt-2 text-rytext">{message}</p> : null}
      <p className="mt-2">Discord bot records (verification requests): type !deletedata in the Discord server, or email us.</p>
    </div>
  );
}
