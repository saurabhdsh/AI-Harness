import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  EmptyState,
  ErrorState,
  Field,
  MetricCard,
  PageHeader,
  Skeleton,
  StatusBadge,
  inputClass,
} from "../components/ui";
import { api } from "../lib/api";
import type {
  Approval,
  AuditEvent,
  CustomGuardrailRule,
  EstateConformanceSummary,
  GuardrailsConfig,
  InvariantControlDef,
  InvariantPolicy,
} from "../lib/types";

type Tab = "invariants" | "approvals" | "audit";

export function GovernancePage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>("invariants");
  const [editing, setEditing] = useState(false);
  const [controls, setControls] = useState<InvariantControlDef[]>([]);
  const [guardrails, setGuardrails] = useState<GuardrailsConfig | null>(null);
  const [evalEnvsText, setEvalEnvsText] = useState("");
  const [saveMsg, setSaveMsg] = useState("");
  const [saveError, setSaveError] = useState("");

  const approvals = useQuery({
    queryKey: ["approvals"],
    queryFn: () => api<Approval[]>("/api/v1/approvals"),
  });
  const audit = useQuery({
    queryKey: ["audit-events"],
    queryFn: () => api<AuditEvent[]>("/api/v1/audit-events?limit=50"),
  });
  const policy = useQuery({
    queryKey: ["governance-invariants"],
    queryFn: () => api<InvariantPolicy>("/api/v1/governance/invariants"),
  });
  const conformance = useQuery({
    queryKey: ["architecture-conformance"],
    queryFn: () => api<EstateConformanceSummary>("/api/v1/architecture/conformance"),
  });

  useEffect(() => {
    if (!policy.data || editing) return;
    setControls(policy.data.controls.map((c) => ({ ...c })));
    setGuardrails({ ...policy.data.guardrails, custom_rules: [...policy.data.guardrails.custom_rules] });
    setEvalEnvsText(policy.data.guardrails.require_eval_environments.join(", "));
  }, [policy.data, editing]);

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

  const savePolicy = useMutation({
    mutationFn: async () => {
      if (!guardrails) throw new Error("Guardrails not loaded");
      const envs = evalEnvsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      return api<InvariantPolicy>("/api/v1/governance/invariants", {
        method: "PUT",
        body: JSON.stringify({
          controls: controls.map((c) => ({
            id: c.id,
            enabled: c.enabled !== false,
            severity: c.severity,
            statement: c.statement,
            label: c.label,
          })),
          guardrails: {
            ...guardrails,
            require_eval_environments: envs,
          },
          custom_rules: guardrails.custom_rules,
        }),
      });
    },
    onSuccess: () => {
      setEditing(false);
      setSaveError("");
      setSaveMsg("Controls and guardrails saved — scoring and promote gates updated.");
      void qc.invalidateQueries({ queryKey: ["governance-invariants"] });
      void qc.invalidateQueries({ queryKey: ["architecture-invariants"] });
      void qc.invalidateQueries({ queryKey: ["architecture-conformance"] });
      void qc.invalidateQueries({ queryKey: ["agent-conformance"] });
    },
    onError: (err) => {
      setSaveError(err instanceof Error ? err.message : "Save failed");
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

  const updateControl = (id: string, patch: Partial<InvariantControlDef>) => {
    setControls((prev) => prev.map((c) => (c.id === id ? { ...c, ...patch } : c)));
  };

  const addCustomRule = () => {
    if (!guardrails) return;
    const id = `rule-${Date.now().toString(36)}`;
    const rule: CustomGuardrailRule = {
      id,
      label: "New guardrail",
      severity: "should",
      statement: "Describe the rule operators must follow.",
      enabled: true,
      check_type: "process",
      metadata_key: null,
    };
    setGuardrails({ ...guardrails, custom_rules: [...guardrails.custom_rules, rule] });
  };

  const updateCustomRule = (id: string, patch: Partial<CustomGuardrailRule>) => {
    if (!guardrails) return;
    setGuardrails({
      ...guardrails,
      custom_rules: guardrails.custom_rules.map((r) => (r.id === id ? { ...r, ...patch } : r)),
    });
  };

  const removeCustomRule = (id: string) => {
    if (!guardrails) return;
    setGuardrails({
      ...guardrails,
      custom_rules: guardrails.custom_rules.filter((r) => r.id !== id),
    });
  };

  return (
    <div>
      <PageHeader
        eyebrow="Control"
        title="Governance Center"
        subtitle="Dictate invariant controls and guardrails for every agent, plus approvals and audit."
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
          <div className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-[var(--line)] bg-[var(--bg-muted)] px-5 py-4">
            <div className="min-w-0 flex-1 text-[13px] text-[var(--ink)]">
              <div className="font-semibold">{policy.data?.name ?? "Invariant Governance Model"}</div>
              <p className="mt-1 text-[var(--ink-muted)]">
                {policy.data?.summary ??
                  "One common set of controls every agent must meet. Edit rules and guardrails below."}
              </p>
              <p className="mt-2 text-[12px] text-[var(--ink-muted)]">
                Package checks in{" "}
                <Link to="/architecture" className="text-[var(--accent)] hover:underline">
                  Applied Architecture
                </Link>{" "}
                stay additive. Disable a control or change severity here to retune the floor.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {!editing ? (
                <Button
                  onClick={() => {
                    setEditing(true);
                    setSaveMsg("");
                    setSaveError("");
                  }}
                >
                  Edit controls
                </Button>
              ) : (
                <>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setEditing(false);
                      setSaveError("");
                      if (policy.data) {
                        setControls(policy.data.controls.map((c) => ({ ...c })));
                        setGuardrails({
                          ...policy.data.guardrails,
                          custom_rules: [...policy.data.guardrails.custom_rules],
                        });
                        setEvalEnvsText(policy.data.guardrails.require_eval_environments.join(", "));
                      }
                    }}
                  >
                    Cancel
                  </Button>
                  <Button disabled={savePolicy.isPending} onClick={() => savePolicy.mutate()}>
                    {savePolicy.isPending ? "Saving…" : "Save rules"}
                  </Button>
                </>
              )}
            </div>
          </div>

          {saveError && <p className="text-[13px] text-red-600">{saveError}</p>}
          {saveMsg && !editing && <p className="text-[13px] text-[var(--ink-muted)]">{saveMsg}</p>}

          {(conformance.isLoading || policy.isLoading) && <Skeleton className="h-32" />}
          {conformance.isError && <ErrorState error={conformance.error} />}
          {policy.isError && <ErrorState error={policy.error} />}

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
            <h2 className="mb-3 text-[15px] font-semibold">Controls</h2>
            <div className="space-y-3">
              {controls.map((c) => (
                <div
                  key={c.id}
                  className={`rounded-2xl border bg-white px-4 py-3 shadow-[var(--shadow-sm)] ${
                    c.enabled === false ? "border-dashed border-[var(--line)] opacity-70" : "border-[var(--line)]"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      {editing ? (
                        <div className="grid gap-3 sm:grid-cols-2">
                          <Field label="Label">
                            <input
                              className={inputClass}
                              value={c.label}
                              onChange={(e) => updateControl(c.id, { label: e.target.value })}
                            />
                          </Field>
                          <Field label="Severity">
                            <select
                              className={inputClass}
                              value={c.severity}
                              onChange={(e) =>
                                updateControl(c.id, {
                                  severity: e.target.value as InvariantControlDef["severity"],
                                })
                              }
                            >
                              <option value="must">must</option>
                              <option value="should">should</option>
                              <option value="may">may</option>
                            </select>
                          </Field>
                          <div className="sm:col-span-2">
                            <Field label="Rule / statement">
                              <textarea
                                className={`${inputClass} min-h-[64px]`}
                                value={c.statement}
                                onChange={(e) => updateControl(c.id, { statement: e.target.value })}
                              />
                            </Field>
                          </div>
                          <label className="flex items-center gap-2 text-[13px]">
                            <input
                              type="checkbox"
                              checked={c.enabled !== false}
                              onChange={(e) => updateControl(c.id, { enabled: e.target.checked })}
                            />
                            Enabled (include in scoring)
                          </label>
                        </div>
                      ) : (
                        <>
                          <div className="font-medium text-[13px]">{c.label}</div>
                          <div className="font-mono text-[11px] text-[var(--ink-muted)]">{c.id}</div>
                          <p className="mt-1 text-[12px] text-[var(--ink-muted)]">{c.statement}</p>
                        </>
                      )}
                    </div>
                    {!editing && (
                      <div className="flex flex-wrap gap-2">
                        <StatusBadge status={c.severity} />
                        <StatusBadge status={c.enabled === false ? "skipped" : "pass"} />
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {guardrails && (
            <div>
              <h2 className="mb-3 text-[15px] font-semibold">Guardrails</h2>
              <div className="space-y-3 rounded-2xl border border-[var(--line)] bg-white p-4 shadow-[var(--shadow-sm)]">
                <label className="flex items-start gap-2 text-[13px]">
                  <input
                    type="checkbox"
                    className="mt-0.5"
                    disabled={!editing}
                    checked={guardrails.block_promote_on_invariant_fail}
                    onChange={(e) =>
                      setGuardrails({
                        ...guardrails,
                        block_promote_on_invariant_fail: e.target.checked,
                      })
                    }
                  />
                  <span>
                    <span className="font-medium">Block promote on invariant fail</span>
                    <span className="block text-[12px] text-[var(--ink-muted)]">
                      Release Command cannot promote agents that fail must-controls.
                    </span>
                  </span>
                </label>
                <label className="flex items-start gap-2 text-[13px]">
                  <input
                    type="checkbox"
                    className="mt-0.5"
                    disabled={!editing}
                    checked={guardrails.block_promote_on_invariant_warn}
                    onChange={(e) =>
                      setGuardrails({
                        ...guardrails,
                        block_promote_on_invariant_warn: e.target.checked,
                      })
                    }
                  />
                  <span>
                    <span className="font-medium">Block promote on invariant warn</span>
                    <span className="block text-[12px] text-[var(--ink-muted)]">
                      Stricter — should-gaps also block promotion.
                    </span>
                  </span>
                </label>
                <label className="flex items-start gap-2 text-[13px]">
                  <input
                    type="checkbox"
                    className="mt-0.5"
                    disabled={!editing}
                    checked={guardrails.require_domain}
                    onChange={(e) =>
                      setGuardrails({ ...guardrails, require_domain: e.target.checked })
                    }
                  />
                  <span>
                    <span className="font-medium">Require domain on every agent</span>
                    <span className="block text-[12px] text-[var(--ink-muted)]">
                      Turns the domain boundary control on or softens it when off.
                    </span>
                  </span>
                </label>
                <Field label="Environments that require eval (comma-separated)">
                  <input
                    className={inputClass}
                    disabled={!editing}
                    value={evalEnvsText}
                    onChange={(e) => setEvalEnvsText(e.target.value)}
                    placeholder="staging, prod, production"
                  />
                </Field>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-[14px] font-semibold">Custom rules</h3>
                {editing && (
                  <Button variant="ghost" onClick={addCustomRule}>
                    Add rule
                  </Button>
                )}
              </div>
              {guardrails.custom_rules.length === 0 && (
                <p className="mt-2 text-[12px] text-[var(--ink-muted)]">
                  No custom rules yet. Add process reminders or metadata-key checks.
                </p>
              )}
              <div className="mt-2 space-y-2">
                {guardrails.custom_rules.map((r) => (
                  <div
                    key={r.id}
                    className="rounded-xl border border-[var(--line)] bg-white px-4 py-3"
                  >
                    {editing ? (
                      <div className="grid gap-3 sm:grid-cols-2">
                        <Field label="Label">
                          <input
                            className={inputClass}
                            value={r.label}
                            onChange={(e) => updateCustomRule(r.id, { label: e.target.value })}
                          />
                        </Field>
                        <Field label="Severity">
                          <select
                            className={inputClass}
                            value={r.severity}
                            onChange={(e) =>
                              updateCustomRule(r.id, {
                                severity: e.target.value as CustomGuardrailRule["severity"],
                              })
                            }
                          >
                            <option value="must">must</option>
                            <option value="should">should</option>
                            <option value="may">may</option>
                          </select>
                        </Field>
                        <Field label="Check type">
                          <select
                            className={inputClass}
                            value={r.check_type}
                            onChange={(e) =>
                              updateCustomRule(r.id, {
                                check_type: e.target.value as CustomGuardrailRule["check_type"],
                              })
                            }
                          >
                            <option value="process">Process reminder (always documented)</option>
                            <option value="metadata">Require agent metadata key</option>
                          </select>
                        </Field>
                        {r.check_type === "metadata" && (
                          <Field label="Metadata key">
                            <input
                              className={inputClass}
                              value={r.metadata_key ?? ""}
                              onChange={(e) =>
                                updateCustomRule(r.id, { metadata_key: e.target.value })
                              }
                              placeholder="e.g. data_classification"
                            />
                          </Field>
                        )}
                        <div className="sm:col-span-2">
                          <Field label="Statement">
                            <textarea
                              className={`${inputClass} min-h-[56px]`}
                              value={r.statement}
                              onChange={(e) => updateCustomRule(r.id, { statement: e.target.value })}
                            />
                          </Field>
                        </div>
                        <label className="flex items-center gap-2 text-[13px]">
                          <input
                            type="checkbox"
                            checked={r.enabled}
                            onChange={(e) => updateCustomRule(r.id, { enabled: e.target.checked })}
                          />
                          Enabled
                        </label>
                        <button
                          type="button"
                          className="justify-self-end text-[12px] text-red-600 hover:underline"
                          onClick={() => removeCustomRule(r.id)}
                        >
                          Remove
                        </button>
                      </div>
                    ) : (
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="text-[13px] font-medium">{r.label}</div>
                          <p className="mt-1 text-[12px] text-[var(--ink-muted)]">{r.statement}</p>
                          <p className="mt-1 font-mono text-[11px] text-[var(--ink-muted)]">
                            {r.check_type}
                            {r.metadata_key ? ` · ${r.metadata_key}` : ""}
                          </p>
                        </div>
                        <div className="flex gap-2">
                          <StatusBadge status={r.severity} />
                          <StatusBadge status={r.enabled ? "pass" : "skipped"} />
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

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
          </div>
        </section>
      )}

      {tab === "approvals" && (
        <section>
          <h2 className="mb-3 text-[15px] font-semibold">Approvals</h2>
          <p className="mb-4 text-[12px] text-[var(--ink-muted)]">
            Destructive lifecycle is gated here — invariant{" "}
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
