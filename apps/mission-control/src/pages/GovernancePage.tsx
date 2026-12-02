import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  EmptyState,
  ErrorState,
  MetricCard,
  PageHeader,
  Skeleton,
  StatusBadge,
} from "../components/ui";
import { api } from "../lib/api";
import type {
  Approval,
  AuditEvent,
  EstateConformanceSummary,
  InvariantCatalog,
} from "../lib/types";

type Tab = "invariants" | "approvals" | "audit";

export function GovernancePage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>("invariants");

  const approvals = useQuery({
    queryKey: ["approvals"],
    queryFn: () => api<Approval[]>("/api/v1/approvals"),
  });
  const audit = useQuery({
    queryKey: ["audit-events"],
    queryFn: () => api<AuditEvent[]>("/api/v1/audit-events?limit=50"),
  });
  const invariants = useQuery({
    queryKey: ["architecture-invariants"],
    queryFn: () => api<InvariantCatalog>("/api/v1/architecture/invariants"),
  });
  const conformance = useQuery({
    queryKey: ["architecture-conformance"],
    queryFn: () => api<EstateConformanceSummary>("/api/v1/architecture/conformance"),
  });

  const decide = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "approved" | "rejected" }) =>
      api(`/api/v1/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["approvals"] });
      void qc.invalidateQueries({ queryKey: ["mission-overview"] });
      void qc.invalidateQueries({ queryKey: ["release-board"] });
      void qc.invalidateQueries({ queryKey: ["release-promotions"] });
      void qc.invalidateQueries({ queryKey: ["agents"] });
    },
  });

  const failingAgents = useMemo(() => {
    const rows = conformance.data?.agents ?? [];
    return rows
      .filter((a) => a.invariant_status === "fail" || a.invariant_status === "warn")
      .sort((a, b) => (a.invariant_score ?? 0) - (b.invariant_score ?? 0));
  }, [conformance.data]);

  const tabs: Array<{ id: Tab; label: string }> = [
    { id: "invariants", label: "Invariant model" },
    { id: "approvals", label: "Approvals" },
    { id: "audit", label: "Audit" },
  ];

  return (
    <div>
      <PageHeader
        eyebrow="Control"
        title="Governance Center"
        subtitle="Invariant Governance Model — one common control floor for every agent, plus approvals and audit."
      />

      <div className="mb-6 flex flex-wrap gap-2">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-full px-3 py-1.5 text-[12px] font-medium ${
              tab === t.id
                ? "bg-[#1d1d1f] text-white"
                : "bg-[var(--bg-muted)] text-[var(--ink-muted)] hover:bg-white"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "invariants" && (
        <section className="space-y-8">
          <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg-muted)] px-5 py-4 text-[13px] text-[var(--ink)]">
            <div className="font-semibold">
              {invariants.data?.name ?? "Invariant Governance Model"}
            </div>
            <p className="mt-1 text-[var(--ink-muted)]">
              {invariants.data?.summary ??
                "One common set of controls every agent must meet, whichever tool or method it was built with."}
            </p>
            <p className="mt-2 text-[12px] text-[var(--ink-muted)]">
              Package / pattern checks in{" "}
              <Link to="/architecture" className="text-[var(--accent)] hover:underline">
                Applied Architecture
              </Link>{" "}
              are additive on top of this floor — LangGraph, AgentCore, Copilot, and REST all share the same invariants.
            </p>
          </div>

          {(conformance.isLoading || invariants.isLoading) && <Skeleton className="h-32" />}
          {conformance.isError && <ErrorState error={conformance.error} />}
          {invariants.isError && <ErrorState error={invariants.error} />}

          {conformance.data && (
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                label="Invariant avg score"
                value={`${conformance.data.invariant_average_score ?? 0}`}
                hint="Across all registered agents"
              />
              <MetricCard
                label="Passing invariants"
                value={conformance.data.invariant_passing ?? 0}
                hint="Must + should controls clear"
              />
              <MetricCard
                label="Warning"
                value={conformance.data.invariant_warning ?? 0}
                hint="Should-gap — fix before promote"
              />
              <MetricCard
                label="Failing"
                value={conformance.data.invariant_failing ?? 0}
                hint="Must-control breach"
              />
            </div>
          )}

          <div>
            <h2 className="mb-3 text-[15px] font-semibold">Common control catalog</h2>
            {invariants.data && (
              <div className="overflow-hidden rounded-2xl border border-[var(--line)] bg-white">
                <table className="w-full text-left text-[13px]">
                  <thead className="border-b border-[var(--line)] bg-[var(--bg-muted)] text-[11px] uppercase tracking-[0.12em] text-[var(--ink-muted)]">
                    <tr>
                      <th className="px-4 py-3">Control</th>
                      <th className="px-4 py-3">Severity</th>
                      <th className="px-4 py-3">Principle</th>
                      <th className="px-4 py-3">Statement</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invariants.data.controls.map((c) => (
                      <tr key={c.id} className="border-b border-[var(--line-soft)] last:border-0">
                        <td className="px-4 py-3">
                          <div className="font-medium">{c.label}</div>
                          <div className="font-mono text-[11px] text-[var(--ink-muted)]">{c.id}</div>
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge status={c.severity} />
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-[var(--ink-muted)]">
                          {c.principle_slug}
                        </td>
                        <td className="px-4 py-3 text-[var(--ink-muted)]">{c.statement}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div>
            <h2 className="mb-3 text-[15px] font-semibold">Agents vs invariants</h2>
            {conformance.data && failingAgents.length === 0 && (
              <EmptyState
                title="All agents clear invariant floor"
                body="No warn/fail invariant gaps. Package-specific checks may still apply in Applied Architecture."
              />
            )}
            {failingAgents.length > 0 && (
              <div className="space-y-2">
                {failingAgents.map((a) => {
                  const gaps = (a.checks ?? []).filter(
                    (c) => c.layer === "invariant" && c.status !== "pass",
                  );
                  return (
                    <div
                      key={a.agent_id}
                      className="rounded-2xl border border-[var(--line)] bg-white px-4 py-3 shadow-[var(--shadow-sm)]"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <Link
                            to={`/agents/${a.agent_id}`}
                            className="text-[13px] font-semibold text-[var(--accent)] hover:underline"
                          >
                            {a.agent_name}
                          </Link>
                          <div className="text-[11px] text-[var(--ink-muted)]">
                            Invariant score {a.invariant_score ?? "—"}
                            {a.package_slug ? ` · package ${a.package_slug}` : " · no package"}
                          </div>
                        </div>
                        <StatusBadge status={a.invariant_status ?? a.status} />
                      </div>
                      {gaps.length > 0 && (
                        <ul className="mt-2 list-disc space-y-1 pl-5 text-[12px] text-[var(--ink-muted)]">
                          {gaps.map((g) => (
                            <li key={g.id}>
                              <span className="font-medium text-[var(--ink)]">{g.label}</span>
                              {" — "}
                              {g.detail}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
            {conformance.data && conformance.data.agents.length > 0 && failingAgents.length > 0 && (
              <p className="mt-3 text-[12px] text-[var(--ink-muted)]">
                Showing {failingAgents.length} of {conformance.data.total_agents} agents with
                invariant gaps. Full estate view:{" "}
                <Link to="/architecture?tab=conformance" className="text-[var(--accent)] hover:underline">
                  Applied Architecture → Conformance
                </Link>
              </p>
            )}
          </div>
        </section>
      )}

      {tab === "approvals" && (
        <section>
          <h2 className="mb-3 text-[15px] font-semibold">Approvals</h2>
          <p className="mb-4 text-[12px] text-[var(--ink-muted)]">
            Destructive lifecycle (delete-from-source, production promote) is gated here — invariant{" "}
            <span className="font-mono">inv-destructive-governance</span>.
          </p>
          {approvals.isLoading && <Skeleton className="h-32" />}
          {approvals.isError && <ErrorState error={approvals.error} />}
          {approvals.data && approvals.data.length === 0 && (
            <EmptyState
              title="No approval requests"
              body="Pending and historical approvals appear here."
            />
          )}
          {approvals.data && approvals.data.length > 0 && (
            <div className="space-y-2">
              {approvals.data.map((a) => (
                <div
                  key={a.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--line)] bg-white px-4 py-3 shadow-[var(--shadow-sm)]"
                >
                  <div>
                    <div className="font-medium text-[13px]">{a.action}</div>
                    <div className="text-[11px] text-[var(--ink-muted)]">
                      {a.justification ?? "No justification"} ·{" "}
                      {new Date(a.created_at).toLocaleString()}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={a.status} />
                    {a.status === "pending" && (
                      <>
                        <Button
                          variant="soft"
                          disabled={decide.isPending}
                          onClick={() => decide.mutate({ id: a.id, status: "approved" })}
                        >
                          Approve
                        </Button>
                        <Button
                          variant="ghost"
                          disabled={decide.isPending}
                          onClick={() => decide.mutate({ id: a.id, status: "rejected" })}
                        >
                          Reject
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "audit" && (
        <section>
          <h2 className="mb-3 text-[15px] font-semibold">Audit events</h2>
          {audit.isLoading && <Skeleton className="h-32" />}
          {audit.isError && <ErrorState error={audit.error} />}
          {audit.data && audit.data.length === 0 && (
            <EmptyState
              title="No audit events"
              body="Control-plane actions will stream into this log."
            />
          )}
          {audit.data && audit.data.length > 0 && (
            <div className="overflow-hidden rounded-2xl border border-[var(--line)] bg-white">
              <table className="w-full text-left text-[13px]">
                <thead className="border-b border-[var(--line)] bg-[var(--bg-muted)] text-[11px] uppercase tracking-[0.12em] text-[var(--ink-muted)]">
                  <tr>
                    <th className="px-4 py-3">When</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Resource</th>
                  </tr>
                </thead>
                <tbody>
                  {audit.data.map((e) => (
                    <tr key={e.id} className="border-b border-[var(--line-soft)] last:border-0">
                      <td className="px-4 py-3 text-[var(--ink-muted)]">
                        {new Date(e.created_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-3 font-mono text-[12px]">{e.action}</td>
                      <td className="px-4 py-3 text-[var(--ink-muted)]">
                        {e.resource_type ?? "—"}{" "}
                        {e.resource_id ? `· ${e.resource_id.slice(0, 8)}…` : ""}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
