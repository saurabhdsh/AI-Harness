import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  EmptyState,
  ErrorState,
  Field,
  inputClass,
  PageHeader,
  Skeleton,
  StatusBadge,
} from "../components/ui";
import { api } from "../lib/api";
import type {
  ArchitecturePackage,
  ArchitecturePattern,
  ArchitecturePrinciple,
  EstateConformanceSummary,
} from "../lib/types";

type Tab = "principles" | "patterns" | "packages" | "conformance";

type PackageDraft = {
  name: string;
  description: string;
  version: string;
  domain: string;
  principle_slugs: string[];
  pattern_slugs: string[];
  checklist: string;
  connector_type: string;
  base_url_hint: string;
  connect_steps: string;
  secret_ref_hint: string;
  run_profile_json: string;
  required_metadata_keys: string;
  is_active: boolean;
};

function draftFromPackage(pkg: ArchitecturePackage): PackageDraft {
  return {
    name: pkg.name,
    description: pkg.description ?? "",
    version: pkg.version,
    domain: pkg.domain ?? "",
    principle_slugs: [...pkg.principle_slugs],
    pattern_slugs: [...pkg.pattern_slugs],
    checklist: (pkg.build_guide.checklist ?? []).join("\n"),
    connector_type: String(pkg.connect_plan.connector_type ?? ""),
    base_url_hint: String(pkg.connect_plan.base_url_hint ?? ""),
    connect_steps: (pkg.connect_plan.steps ?? []).join("\n"),
    secret_ref_hint: String(pkg.connect_plan.secret_ref_hint ?? ""),
    run_profile_json: JSON.stringify(pkg.run_profile ?? {}, null, 2),
    required_metadata_keys: (pkg.required_metadata_keys ?? []).join(", "),
    is_active: pkg.is_active,
  };
}

export function ArchitectureStudioPage() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const tab = (params.get("tab") as Tab) || "packages";
  const selectedSlug = params.get("package") || "";
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<PackageDraft | null>(null);
  const [editError, setEditError] = useState("");
  const [editMsg, setEditMsg] = useState("");

  const setTab = (next: Tab) => {
    const p = new URLSearchParams(params);
    p.set("tab", next);
    if (next !== "packages") p.delete("package");
    setParams(p);
    setEditing(false);
  };

  const principles = useQuery({
    queryKey: ["architecture-principles"],
    queryFn: () => api<ArchitecturePrinciple[]>("/api/v1/architecture/principles"),
  });
  const patterns = useQuery({
    queryKey: ["architecture-patterns"],
    queryFn: () => api<ArchitecturePattern[]>("/api/v1/architecture/patterns"),
  });
  const packages = useQuery({
    queryKey: ["architecture-packages"],
    queryFn: () => api<ArchitecturePackage[]>("/api/v1/architecture/packages"),
  });
  const conformance = useQuery({
    queryKey: ["architecture-conformance"],
    queryFn: () => api<EstateConformanceSummary>("/api/v1/architecture/conformance"),
  });

  const selectedPackage = useMemo(() => {
    const list = packages.data ?? [];
    if (selectedId) return list.find((p) => p.id === selectedId) ?? null;
    if (selectedSlug) return list.find((p) => p.slug === selectedSlug) ?? null;
    return list[0] ?? null;
  }, [packages.data, selectedId, selectedSlug]);

  useEffect(() => {
    if (selectedPackage && !editing) {
      setDraft(draftFromPackage(selectedPackage));
    }
  }, [selectedPackage, editing]);

  useEffect(() => {
    setEditing(false);
    setEditError("");
    setEditMsg("");
  }, [selectedPackage?.id]);

  const savePackage = useMutation({
    mutationFn: async () => {
      if (!selectedPackage || !draft) throw new Error("Nothing to save");
      let runProfile: Record<string, unknown> = {};
      try {
        runProfile = JSON.parse(draft.run_profile_json || "{}") as Record<string, unknown>;
      } catch {
        throw new Error("Run profile must be valid JSON");
      }
      const checklist = draft.checklist
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      const steps = draft.connect_steps
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      const metaKeys = draft.required_metadata_keys
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      return api<ArchitecturePackage>(`/api/v1/architecture/packages/${selectedPackage.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: draft.name,
          description: draft.description || null,
          version: draft.version,
          domain: draft.domain || null,
          principle_slugs: draft.principle_slugs,
          pattern_slugs: draft.pattern_slugs,
          build_guide: { checklist },
          connect_plan: {
            connector_type: draft.connector_type || undefined,
            base_url_hint: draft.base_url_hint || undefined,
            steps,
            secret_ref_hint: draft.secret_ref_hint || undefined,
          },
          run_profile: runProfile,
          required_metadata_keys: metaKeys,
          is_active: draft.is_active,
        }),
      });
    },
    onSuccess: (pkg) => {
      setEditMsg("Package saved — conformance will use the updated practices.");
      setEditing(false);
      setSelectedId(pkg.id);
      void qc.invalidateQueries({ queryKey: ["architecture-packages"] });
      void qc.invalidateQueries({ queryKey: ["architecture-conformance"] });
      void qc.invalidateQueries({ queryKey: ["mission-overview"] });
    },
    onError: (err) => {
      setEditError(err instanceof Error ? err.message : "Save failed");
    },
  });

  const tabs: Array<{ id: Tab; label: string }> = [
    { id: "packages", label: "Packages" },
    { id: "principles", label: "Principles" },
    { id: "patterns", label: "Patterns" },
    { id: "conformance", label: "Conformance" },
  ];

  return (
    <div>
      <PageHeader
        eyebrow="Design · build · connect · run"
        title="Applied Architecture"
        subtitle="Start here for every agent — pick a package, then onboard an existing runtime or build/register a new one. Conformance keeps the estate consistent."
      />

      <div className="mb-6 rounded-2xl border border-[var(--line)] bg-[var(--bg-muted)] px-5 py-4 text-[13px] text-[var(--ink)]">
        <div className="font-semibold">How principles get applied to an agent</div>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-[var(--ink-muted)]">
          <li>
            Choose a <button type="button" className="text-[var(--accent)] hover:underline" onClick={() => setTab("packages")}>package</button> that includes the principles you want (not one-by-one toggles).
          </li>
          <li>
            Edit the package anytime to update practices, build checklist, connect plan, or run profile — seed reloads will not overwrite your changes.
          </li>
          <li>
            <span className="font-medium text-[var(--ink)]">Onboard</span> an existing agent or{" "}
            <span className="font-medium text-[var(--ink)]">build/register</span> a new one from that package.
          </li>
          <li>
            KEEL <button type="button" className="text-[var(--accent)] hover:underline" onClick={() => setTab("conformance")}>conformance</button> scores the agent against those principles (owner, identity, observability, eval, …) and shows how to fix gaps.
          </li>
        </ol>
      </div>

      <div className="mb-6 flex flex-wrap gap-2">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-full border px-3 py-1.5 text-[13px] ${
              tab === t.id
                ? "border-[var(--ink)] bg-[var(--ink)] text-white"
                : "border-[var(--line)] bg-white text-[var(--ink-muted)] hover:border-[var(--ink)]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "principles" && (
        <section>
          {principles.isLoading && <Skeleton className="h-40" />}
          {principles.isError && <ErrorState error={principles.error} />}
          {principles.data && (
            <div className="space-y-3">
              {principles.data.map((p) => {
                const usedBy = (packages.data ?? []).filter((pkg) =>
                  pkg.principle_slugs.includes(p.slug),
                );
                return (
                  <article
                    key={p.id}
                    className="rounded-2xl border border-[var(--line)] bg-white p-5 shadow-[var(--shadow-sm)]"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-[15px] font-semibold">{p.name}</h3>
                      <StatusBadge status={p.severity} />
                      <span className="text-[11px] uppercase tracking-wide text-[var(--ink-muted)]">
                        {p.stage} · {p.category}
                      </span>
                    </div>
                    <p className="mt-2 text-[13px] text-[var(--ink)]">{p.statement}</p>
                    {p.guidance && (
                      <p className="mt-2 text-[12px] text-[var(--ink-muted)]">
                        <span className="font-medium text-[var(--ink)]">How to apply: </span>
                        {p.guidance}
                      </p>
                    )}
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-[12px]">
                      <span className="text-[var(--ink-muted)]">Apply via package:</span>
                      {usedBy.length === 0 && (
                        <span className="text-[var(--ink-muted)]">—</span>
                      )}
                      {usedBy.map((pkg) => (
                        <button
                          key={pkg.id}
                          type="button"
                          onClick={() => {
                            setSelectedId(pkg.id);
                            const next = new URLSearchParams(params);
                            next.set("tab", "packages");
                            next.set("package", pkg.slug);
                            setParams(next);
                          }}
                          className="rounded-full border border-[var(--line)] px-2.5 py-0.5 text-[var(--accent)] hover:bg-[var(--bg-muted)]"
                        >
                          {pkg.name}
                        </button>
                      ))}
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      )}

      {tab === "patterns" && (
        <section>
          {patterns.isLoading && <Skeleton className="h-40" />}
          {patterns.isError && <ErrorState error={patterns.error} />}
          {patterns.data && (
            <div className="grid gap-4 lg:grid-cols-2">
              {patterns.data.map((pat) => (
                <article
                  key={pat.id}
                  className="rounded-2xl border border-[var(--line)] bg-white p-5 shadow-[var(--shadow-sm)]"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-[15px] font-semibold">{pat.name}</h3>
                    <span className="text-[11px] uppercase tracking-wide text-[var(--ink-muted)]">
                      {pat.stage_focus}
                    </span>
                  </div>
                  <p className="mt-2 text-[13px]">{pat.summary}</p>
                  {pat.detail && (
                    <p className="mt-2 text-[12px] text-[var(--ink-muted)]">{pat.detail}</p>
                  )}
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {pat.recommended_connectors.map((c) => (
                      <span
                        key={c}
                        className="rounded-full border border-[var(--line)] px-2 py-0.5 font-mono text-[11px] text-[var(--ink-muted)]"
                      >
                        {c}
                      </span>
                    ))}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "packages" && (
        <section className="grid gap-6 lg:grid-cols-[280px_1fr]">
          <div className="space-y-2">
            {packages.isLoading && <Skeleton className="h-40" />}
            {packages.isError && <ErrorState error={packages.error} />}
            {(packages.data ?? []).map((pkg) => (
              <button
                key={pkg.id}
                type="button"
                onClick={() => {
                  setSelectedId(pkg.id);
                  setEditing(false);
                  const p = new URLSearchParams(params);
                  p.set("tab", "packages");
                  p.set("package", pkg.slug);
                  setParams(p);
                }}
                className={`w-full rounded-xl border px-3 py-3 text-left ${
                  selectedPackage?.id === pkg.id
                    ? "border-[var(--accent)] bg-[var(--bg-muted)]"
                    : "border-[var(--line)] bg-white hover:bg-[var(--bg-muted)]"
                }`}
              >
                <div className="text-[13px] font-semibold">{pkg.name}</div>
                <div className="mt-0.5 font-mono text-[11px] text-[var(--ink-muted)]">
                  {pkg.slug} · v{pkg.version}
                </div>
              </button>
            ))}
            {packages.data && packages.data.length === 0 && (
              <EmptyState title="No packages" body="Seed catalog via API /architecture/seed." />
            )}
          </div>

          {selectedPackage && draft && (
            <div className="rounded-2xl border border-[var(--line)] bg-white p-6 shadow-[var(--shadow-sm)]">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  {editing ? (
                    <div className="grid gap-3 sm:grid-cols-2">
                      <Field label="Name">
                        <input
                          className={inputClass}
                          value={draft.name}
                          onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                        />
                      </Field>
                      <Field label="Version">
                        <input
                          className={inputClass}
                          value={draft.version}
                          onChange={(e) => setDraft({ ...draft, version: e.target.value })}
                        />
                      </Field>
                      <Field label="Domain">
                        <input
                          className={inputClass}
                          value={draft.domain}
                          onChange={(e) => setDraft({ ...draft, domain: e.target.value })}
                          placeholder="AD / AMS / QE / platform"
                        />
                      </Field>
                      <label className="flex items-end gap-2 pb-2 text-[13px]">
                        <input
                          type="checkbox"
                          checked={draft.is_active}
                          onChange={(e) => setDraft({ ...draft, is_active: e.target.checked })}
                        />
                        Active package
                      </label>
                      <div className="sm:col-span-2">
                        <Field label="Description">
                          <textarea
                            className={`${inputClass} min-h-[72px]`}
                            value={draft.description}
                            onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                          />
                        </Field>
                      </div>
                    </div>
                  ) : (
                    <>
                      <h2 className="text-[18px] font-semibold">{selectedPackage.name}</h2>
                      <p className="mt-1 text-[13px] text-[var(--ink-muted)]">
                        {selectedPackage.description}
                      </p>
                      <p className="mt-1 font-mono text-[11px] text-[var(--ink-muted)]">
                        {selectedPackage.slug} · v{selectedPackage.version}
                      </p>
                    </>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={selectedPackage.domain ?? "package"} />
                  {!editing ? (
                    <Button
                      variant="ghost"
                      onClick={() => {
                        setDraft(draftFromPackage(selectedPackage));
                        setEditing(true);
                        setEditError("");
                        setEditMsg("");
                      }}
                    >
                      Edit package
                    </Button>
                  ) : (
                    <>
                      <Button
                        variant="ghost"
                        onClick={() => {
                          setEditing(false);
                          setDraft(draftFromPackage(selectedPackage));
                          setEditError("");
                        }}
                      >
                        Cancel
                      </Button>
                      <Button
                        disabled={savePackage.isPending || !draft.name.trim()}
                        onClick={() => {
                          setEditError("");
                          savePackage.mutate();
                        }}
                      >
                        {savePackage.isPending ? "Saving…" : "Save changes"}
                      </Button>
                    </>
                  )}
                </div>
              </div>

              {editError && <p className="mt-3 text-[13px] text-red-600">{editError}</p>}
              {editMsg && !editing && (
                <p className="mt-3 text-[13px] text-[var(--ink-muted)]">{editMsg}</p>
              )}

              {!editing && (
                <>
                  <div className="mt-5 flex flex-wrap gap-2">
                    <Link
                      to={`/platforms?from_package=${encodeURIComponent(selectedPackage.slug)}`}
                      className="inline-flex items-center rounded-full bg-[#1d1d1f] px-4 py-2 text-[13px] font-medium text-white hover:opacity-90"
                    >
                      Onboard existing (platform sync)
                    </Link>
                    <Link
                      to={`/onboarding?from_package=${encodeURIComponent(selectedPackage.slug)}`}
                      className="inline-flex items-center rounded-full border border-[var(--line)] bg-white px-4 py-2 text-[13px] font-medium text-[var(--ink)] hover:bg-[var(--bg-muted)]"
                    >
                      Build / register new agent
                    </Link>
                  </div>
                  <p className="mt-2 text-[12px] text-[var(--ink-muted)]">
                    Onboard = sync AgentCore / cloud agents already running. Build = CI register or
                    catalog for a new deploy, with this package attached automatically.
                  </p>
                </>
              )}

              <div className="mt-6 grid gap-6 md:grid-cols-2">
                <div>
                  <h3 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                    Build guide
                  </h3>
                  {editing ? (
                    <Field label="Checklist (one step per line)">
                      <textarea
                        className={`${inputClass} mt-1 min-h-[120px] font-mono text-[12px]`}
                        value={draft.checklist}
                        onChange={(e) => setDraft({ ...draft, checklist: e.target.value })}
                      />
                    </Field>
                  ) : (
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px]">
                      {(selectedPackage.build_guide.checklist ?? []).map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  )}
                </div>
                <div>
                  <h3 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                    Connect plan
                  </h3>
                  {editing ? (
                    <div className="mt-2 space-y-3">
                      <Field label="Connector type">
                        <input
                          className={inputClass}
                          value={draft.connector_type}
                          onChange={(e) => setDraft({ ...draft, connector_type: e.target.value })}
                          placeholder="aws_bedrock_agentcore"
                        />
                      </Field>
                      <Field label="Base URL hint">
                        <input
                          className={inputClass}
                          value={draft.base_url_hint}
                          onChange={(e) => setDraft({ ...draft, base_url_hint: e.target.value })}
                        />
                      </Field>
                      <Field label="Secret hint">
                        <input
                          className={inputClass}
                          value={draft.secret_ref_hint}
                          onChange={(e) => setDraft({ ...draft, secret_ref_hint: e.target.value })}
                        />
                      </Field>
                      <Field label="Steps (one per line)">
                        <textarea
                          className={`${inputClass} min-h-[88px] font-mono text-[12px]`}
                          value={draft.connect_steps}
                          onChange={(e) => setDraft({ ...draft, connect_steps: e.target.value })}
                        />
                      </Field>
                    </div>
                  ) : (
                    <>
                      <p className="mt-2 font-mono text-[12px] text-[var(--ink-muted)]">
                        {selectedPackage.connect_plan.connector_type}
                        {selectedPackage.connect_plan.base_url_hint
                          ? ` · ${selectedPackage.connect_plan.base_url_hint}`
                          : ""}
                      </p>
                      <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px]">
                        {(selectedPackage.connect_plan.steps ?? []).map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    </>
                  )}
                </div>
              </div>

              <div className="mt-6">
                <h3 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                  Principles in this package
                </h3>
                {editing ? (
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    {(principles.data ?? []).map((p) => {
                      const on = draft.principle_slugs.includes(p.slug);
                      return (
                        <label
                          key={p.id}
                          className="flex cursor-pointer items-start gap-2 rounded-xl border border-[var(--line-soft)] px-3 py-2 text-[12px]"
                        >
                          <input
                            type="checkbox"
                            className="mt-0.5"
                            checked={on}
                            onChange={(e) => {
                              const next = e.target.checked
                                ? [...draft.principle_slugs, p.slug]
                                : draft.principle_slugs.filter((s) => s !== p.slug);
                              setDraft({ ...draft, principle_slugs: next });
                            }}
                          />
                          <span>
                            <span className="font-medium">{p.name}</span>
                            <span className="block text-[var(--ink-muted)]">{p.severity}</span>
                          </span>
                        </label>
                      );
                    })}
                  </div>
                ) : (
                  <p className="mt-2 text-[12px] text-[var(--ink-muted)]">
                    {selectedPackage.principle_slugs.join(", ") || "—"}
                  </p>
                )}
              </div>

              <div className="mt-6">
                <h3 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                  Patterns
                </h3>
                {editing ? (
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    {(patterns.data ?? []).map((pat) => {
                      const on = draft.pattern_slugs.includes(pat.slug);
                      return (
                        <label
                          key={pat.id}
                          className="flex cursor-pointer items-start gap-2 rounded-xl border border-[var(--line-soft)] px-3 py-2 text-[12px]"
                        >
                          <input
                            type="checkbox"
                            className="mt-0.5"
                            checked={on}
                            onChange={(e) => {
                              const next = e.target.checked
                                ? [...draft.pattern_slugs, pat.slug]
                                : draft.pattern_slugs.filter((s) => s !== pat.slug);
                              setDraft({ ...draft, pattern_slugs: next });
                            }}
                          />
                          <span className="font-medium">{pat.name}</span>
                        </label>
                      );
                    })}
                  </div>
                ) : (
                  <p className="mt-2 text-[12px] text-[var(--ink-muted)]">
                    {selectedPackage.pattern_slugs.join(", ") || "—"}
                  </p>
                )}
              </div>

              <div className="mt-6">
                <h3 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                  Run profile
                </h3>
                {editing ? (
                  <div className="mt-2 space-y-3">
                    <Field label="Required metadata keys (comma-separated)">
                      <input
                        className={inputClass}
                        value={draft.required_metadata_keys}
                        onChange={(e) =>
                          setDraft({ ...draft, required_metadata_keys: e.target.value })
                        }
                        placeholder="arn, region"
                      />
                    </Field>
                    <Field label="Run profile JSON">
                      <textarea
                        className={`${inputClass} min-h-[140px] font-mono text-[11px]`}
                        value={draft.run_profile_json}
                        onChange={(e) => setDraft({ ...draft, run_profile_json: e.target.value })}
                      />
                    </Field>
                  </div>
                ) : (
                  <pre className="mt-2 max-h-40 overflow-auto rounded-xl bg-[var(--bg-muted)] p-3 font-mono text-[11px]">
                    {JSON.stringify(selectedPackage.run_profile, null, 2)}
                  </pre>
                )}
              </div>
            </div>
          )}
        </section>
      )}

      {tab === "conformance" && (
        <section>
          {conformance.isLoading && <Skeleton className="h-40" />}
          {conformance.isError && <ErrorState error={conformance.error} />}
          {conformance.data && (
            <>
              <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <div className="rounded-2xl border border-[var(--line)] bg-white p-4">
                  <div className="text-[11px] uppercase text-[var(--ink-muted)]">Average score</div>
                  <div className="mt-1 text-2xl font-semibold">
                    {conformance.data.average_score}
                  </div>
                </div>
                <div className="rounded-2xl border border-[var(--line)] bg-white p-4">
                  <div className="text-[11px] uppercase text-[var(--ink-muted)]">Passing</div>
                  <div className="mt-1 text-2xl font-semibold">{conformance.data.passing}</div>
                </div>
                <div className="rounded-2xl border border-[var(--line)] bg-white p-4">
                  <div className="text-[11px] uppercase text-[var(--ink-muted)]">Warning</div>
                  <div className="mt-1 text-2xl font-semibold">{conformance.data.warning}</div>
                </div>
                <div className="rounded-2xl border border-[var(--line)] bg-white p-4">
                  <div className="text-[11px] uppercase text-[var(--ink-muted)]">Failing / unscored</div>
                  <div className="mt-1 text-2xl font-semibold">
                    {conformance.data.failing} / {conformance.data.unscored}
                  </div>
                </div>
              </div>
              <div className="space-y-2">
                {conformance.data.agents.map((a) => (
                  <Link
                    key={a.agent_id}
                    to={`/agents/${a.agent_id}`}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--line)] bg-white px-4 py-3 hover:bg-[var(--bg-muted)]"
                  >
                    <div>
                      <div className="text-[13px] font-medium">{a.agent_name}</div>
                      <div className="text-[11px] text-[var(--ink-muted)]">
                        {a.package_slug ?? "no package"} · score {a.score}
                      </div>
                    </div>
                    <StatusBadge status={a.status} />
                  </Link>
                ))}
                {conformance.data.agents.length === 0 && (
                  <EmptyState
                    title="No agents yet"
                    body="Register or sync agents, then attach an architecture package."
                  />
                )}
              </div>
            </>
          )}
        </section>
      )}
    </div>
  );
}
