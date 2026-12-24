"use client";

export default function DashboardError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 text-center">
      <p className="text-lg font-semibold text-red-400">Dashboard failed to load</p>
      <p className="max-w-sm text-sm text-muted">{error.message || "An unexpected error occurred."}</p>
      <button
        onClick={reset}
        className="rounded-md border border-border bg-card px-4 py-2 text-sm hover:bg-accent/10"
      >
        Try again
      </button>
    </div>
  );
}
