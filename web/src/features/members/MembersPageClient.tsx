"use client";

import { useQuery } from "@tanstack/react-query";
import { Shell } from "@/components/layout/Shell";
import { Skeleton } from "@/components/ui/skeleton";
import { getActiveMembers } from "@/lib/api/dashboard";
import { roleColour, sortMembers } from "@/features/members/roleStyle";

export function MembersPageClient() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["active-members"],
    queryFn: getActiveMembers,
    staleTime: 5 * 60_000,
    refetchInterval: 5 * 60_000,
    retry: 1,
  });

  const members = sortMembers(Array.isArray(data?.members) ? data.members : []);

  return (
    <Shell>
      <div className="mx-auto w-full max-w-2xl py-6">
        <h1 className="mb-1 text-3xl font-extrabold tracking-tight text-rytext">Active Members</h1>
        <p className="mb-6 text-xs text-muted">
          Members who chose to be listed here. You can switch this on or off in your account settings.
        </p>

        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 3 }).map((_, i) => (
              <Skeleton key={i} className="h-12 rounded-xl bg-panel" />
            ))}
          </div>
        ) : isError || members.length === 0 ? (
          <div className="rounded-[1.25rem] border border-border bg-panel p-8 text-center">
            <div className="mb-3 inline-flex h-12 w-12 items-center justify-center rounded-2xl border border-border bg-panel2 text-2xl">
              👤
            </div>
            <p className="mb-1 font-semibold text-rytext">No members yet</p>
            <p className="text-xs text-muted">
              {isError
                ? "Could not reach the members endpoint."
                : "Nobody is listed yet. Switch on \"Show my display name on the public Members list\" in your account settings, then run Master Sync."}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto rounded-2xl border border-border bg-panel shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="bg-panel2 text-[11px] font-semibold uppercase tracking-wide text-muted">
                  <th className="w-12 px-4 py-3 text-center">#</th>
                  <th className="px-4 py-3 text-left">Display Name</th>
                  <th className="px-4 py-3 text-left">Role</th>
                </tr>
              </thead>
              <tbody>
                {members.map((m, index) => (
                  <tr
                    key={`${index}-${m.displayName}`}
                    className="border-t border-border transition-colors hover:bg-panel2"
                  >
                    <td className="px-4 py-3 text-center font-bold text-muted">{index + 1}</td>
                    <td
                      className="px-4 py-3 font-medium text-rytext"
                      style={roleColour(m.role) ? { color: roleColour(m.role) } : undefined}
                    >
                      {m.displayName}
                    </td>
                    <td className="px-4 py-3">
                      {m.role?.name ? (
                        <span
                          data-testid="role-badge"
                          className="inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold text-rytext"
                          style={
                            roleColour(m.role)
                              ? { color: roleColour(m.role), borderColor: roleColour(m.role) }
                              : undefined
                          }
                        >
                          {m.role.name}
                        </span>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Shell>
  );
}
