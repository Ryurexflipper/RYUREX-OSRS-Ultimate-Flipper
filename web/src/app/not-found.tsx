import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-[70vh] flex-col items-center justify-center gap-6 text-center">
      <p className="text-6xl font-bold text-accent">404</p>
      <p className="text-xl font-semibold">Page not found</p>
      <p className="max-w-sm text-sm text-muted">
        The page you&apos;re looking for doesn&apos;t exist or has been moved.
      </p>
      <Link
        href="/"
        className="rounded-md border border-border bg-card px-5 py-2 text-sm hover:bg-accent/10"
      >
        Go home
      </Link>
    </div>
  );
}
