import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  EmptyState,
  ErrorState,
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

export function ArchitectureStudioPage() {
  const [params, setParams] = useSearchParams();
  const tab = (params.get("tab") as Tab) || "packages";
  const selectedSlug = params.get("package") || "";
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const setTab = (next: Tab) => {
    const p = new URLSearchParams(params);
    p.set("tab", next);
    if (next !== "packages") p.delete("package");
    setParams(p);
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

          {selectedPackage && (
            <div className="rounded-2xl border border-[var(--line)] bg-white p-6 shadow-[var(--shadow-sm)]">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-[18px] font-semibold">{selectedPackage.name}</h2>
                  <p className="mt-1 text-[13px] text-[var(--ink-muted)]">
                    {selectedPackage.description}
                  </p>
                </div>
                <StatusBadge status={selectedPackage.domain ?? "package"} />
              </div>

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
                Onboard = sync AgentCore / cloud agents already running. Build = CI register or catalog for a
                new deploy, with this package attached automatically.
              </p>

              <div className="mt-6 grid gap-6 md:grid-cols-2">
                <div>
                  <h3 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                    Build guide
                  </h3>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px]">
                    {(selectedPackage.build_guide.checklist ?? []).map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <h3 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                    Connect plan
                  </h3>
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
                </div>
              </div>

              <div className="mt-6">
                <h3 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                  Run profile
                </h3>
                <pre className="mt-2 max-h-40 overflow-auto rounded-xl bg-[var(--bg-muted)] p-3 font-mono text-[11px]">
                  {JSON.stringify(selectedPackage.run_profile, null, 2)}
                </pre>
              </div>

              <div className="mt-6 flex flex-wrap gap-4 text-[12px] text-[var(--ink-muted)]">
                <span>Principles: {selectedPackage.principle_slugs.join(", ") || "—"}</span>
                <span>Patterns: {selectedPackage.pattern_slugs.join(", ") || "—"}</span>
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
