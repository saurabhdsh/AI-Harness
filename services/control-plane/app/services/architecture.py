"""Applied Architecture Studio — principles, patterns, packages, conformance."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.architecture import (
    ArchitecturePackage,
    ArchitecturePattern,
    ArchitecturePrinciple,
)
from app.models.blueprint import AgentBlueprint
from app.models.execution import AgentExecution
from app.schemas.architecture import (
    AgentConformanceReport,
    ArchitectureOverview,
    AttachPackageRequest,
    ConformanceCheck,
    EstateConformanceSummary,
    InvariantCatalog,
    InvariantControlDef,
    PackageCreate,
    PackageUpdate,
    SeedResult,
)
from app.services.audit import record_audit

# ---------------------------------------------------------------------------
# Seed catalog
# ---------------------------------------------------------------------------

_PRINCIPLES: list[dict] = [
    {
        "slug": "identity-first",
        "name": "Identity first",
        "category": "identity",
        "stage": "design",
        "severity": "must",
        "sort_order": 10,
        "statement": "Every agent has a stable external identity, owner, and risk class before production invoke.",
        "guidance": "Register with external_id (or invoke_url), owner, and risk_class in the KEEL registry.",
    },
    {
        "slug": "least-privilege",
        "name": "Least privilege tools",
        "category": "security",
        "stage": "design",
        "severity": "must",
        "sort_order": 20,
        "statement": "Agents only receive the minimum tools and secrets required for their domain job.",
        "guidance": "Declare allowed tools/skills on the architecture package; avoid broad vault grants.",
    },
    {
        "slug": "human-approval-destructive",
        "name": "Human approval for destructive actions",
        "category": "governance",
        "stage": "run",
        "severity": "must",
        "sort_order": 30,
        "statement": "Delete/deploy-to-prod and other destructive lifecycle actions require an approval gate.",
        "guidance": "Use KEEL Governance Center approvals for delete-from-source and production promote.",
    },
    {
        "slug": "observability-by-default",
        "name": "Observability by default",
        "category": "operations",
        "stage": "run",
        "severity": "must",
        "sort_order": 40,
        "statement": "Every production agent emits invoke traces or federated Activity so operators can see sessions and failures.",
        "guidance": "Enable Collect observability on Connected Platforms; prefer OTel ingest for first-party agents.",
    },
    {
        "slug": "eval-before-promote",
        "name": "Evaluate before promote",
        "category": "quality",
        "stage": "build",
        "severity": "should",
        "sort_order": 50,
        "statement": "Agents crossing environments have an evaluation status other than none.",
        "guidance": "Run Evaluation Lab suites before Release Command promote.",
    },
    {
        "slug": "runtime-portability",
        "name": "Runtime portability",
        "category": "architecture",
        "stage": "build",
        "severity": "should",
        "sort_order": 60,
        "statement": "Business logic lives in the agent runtime; KEEL remains the control plane for identity, connect, and govern.",
        "guidance": "Do not embed proprietary runtime code in KEEL; use connectors and invoke contracts.",
    },
    {
        "slug": "federated-connect",
        "name": "Federated connect",
        "category": "integration",
        "stage": "connect",
        "severity": "should",
        "sort_order": 70,
        "statement": "External platform agents are synced via Connected Platforms rather than one-off manual inventory.",
        "guidance": "Prefer AgentCore / Copilot / Generic REST sync paths with Validate → Sync.",
    },
    {
        "slug": "domain-boundaries",
        "name": "Clear domain boundaries",
        "category": "architecture",
        "stage": "design",
        "severity": "should",
        "sort_order": 80,
        "statement": "Each agent declares a domain (AD / AMS / QE / platform) and stays within that scope.",
        "guidance": "Set domain on registration; attach only domain-relevant skills.",
    },
    {
        "slug": "session-continuity",
        "name": "Session continuity",
        "category": "runtime",
        "stage": "run",
        "severity": "may",
        "sort_order": 90,
        "statement": "Conversational agents reuse a runtime session id when multi-turn context is required.",
        "guidance": "Pass session_id in invoke config for AgentCore and similar runtimes.",
    },
    {
        "slug": "cost-visibility",
        "name": "Cost visibility",
        "category": "finops",
        "stage": "run",
        "severity": "should",
        "sort_order": 100,
        "statement": "Token and invoke cost from production agents are attributable in FinOps.",
        "guidance": "Ensure invokes flow through KEEL so CostRecord and Mission heroes stay accurate.",
    },
]

_PATTERNS: list[dict] = [
    {
        "slug": "federated-platform-agent",
        "name": "Federated platform agent",
        "stage_focus": "connect",
        "sort_order": 10,
        "summary": "Discover and operate agents that already run on a cloud platform (AgentCore, Copilot, Bedrock Classic).",
        "detail": "Connect → Validate → Sync into registry; invoke and lifecycle via connector; Activity from platform + KEEL.",
        "recommended_connectors": ["aws_bedrock_agentcore", "aws_bedrock", "copilot_studio"],
        "principle_slugs": ["identity-first", "federated-connect", "observability-by-default"],
    },
    {
        "slug": "tool-using-agent",
        "name": "Tool-using agent",
        "stage_focus": "build",
        "sort_order": 20,
        "summary": "Agent with explicit tool/skill surface and least-privilege access.",
        "detail": "Attach Skill Forge skills; declare required_skills on the architecture package.",
        "recommended_connectors": ["langgraph", "generic_rest", "aws_bedrock_agentcore"],
        "principle_slugs": ["least-privilege", "identity-first", "domain-boundaries"],
    },
    {
        "slug": "rag-knowledge-agent",
        "name": "RAG / knowledge agent",
        "stage_focus": "build",
        "sort_order": 30,
        "summary": "Retrieval-augmented agent with documented knowledge sources in metadata.",
        "detail": "Store knowledge_base / corpus refs in required_metadata_keys; evaluate groundedness.",
        "recommended_connectors": ["langgraph", "generic_rest", "azure_foundry"],
        "principle_slugs": ["eval-before-promote", "observability-by-default"],
    },
    {
        "slug": "multi-agent-workflow",
        "name": "Multi-agent workflow",
        "stage_focus": "run",
        "sort_order": 40,
        "summary": "Orchestrated graph of agents with explicit handoffs and shared governance.",
        "detail": "Model orchestration in Workflow Orchestration; each node is a registered agent.",
        "recommended_connectors": ["langgraph", "crewai", "generic_rest"],
        "principle_slugs": ["human-approval-destructive", "runtime-portability", "cost-visibility"],
    },
    {
        "slug": "domain-ad-code-agent",
        "name": "Domain AD code agent",
        "stage_focus": "build",
        "sort_order": 50,
        "summary": "Application Development agent for code analysis, stories, or design assistance.",
        "detail": "Register via CI/catalog or LangGraph HTTP; attach AD skills; evaluate before promote.",
        "recommended_connectors": ["langgraph", "generic_rest"],
        "principle_slugs": ["domain-boundaries", "eval-before-promote", "identity-first"],
    },
    {
        "slug": "http-invoke-contract",
        "name": "HTTP invoke contract",
        "stage_focus": "connect",
        "sort_order": 60,
        "summary": "Self-hosted agent exposing a stable HTTP invoke endpoint discovered by Generic REST / LangGraph.",
        "detail": "Validate reachability; sync inventory; keep invoke_url current on the registry record.",
        "recommended_connectors": ["generic_rest", "langgraph", "crewai"],
        "principle_slugs": ["federated-connect", "observability-by-default", "runtime-portability"],
    },
]

_PACKAGES: list[dict] = [
    {
        "slug": "federated-platform-agent",
        "name": "Federated Platform Agent",
        "description": "Standard package for agents synced from AgentCore / cloud platforms.",
        "domain": "platform",
        "version": "1.0.0",
        "principle_slugs": [
            "identity-first",
            "federated-connect",
            "observability-by-default",
            "human-approval-destructive",
            "least-privilege",
        ],
        "pattern_slugs": ["federated-platform-agent", "http-invoke-contract"],
        "build_guide": {
            "checklist": [
                "Create or identify harness/agent on the source platform",
                "Document owner and risk class",
                "Confirm IAM allows List + Invoke for the connector",
            ]
        },
        "connect_plan": {
            "connector_type": "aws_bedrock_agentcore",
            "base_url_hint": "https://bedrock-agentcore.<region>.amazonaws.com",
            "steps": ["Connect platform", "Validate", "Sync agents", "Enable collect observability"],
            "secret_ref_hint": "AWS profile or vault:tenant/aws",
        },
        "run_profile": {
            "requires_external_id": True,
            "requires_connection": True,
            "requires_owner": True,
            "requires_activity_or_invoke": True,
            "lifecycle": ["start", "stop", "restart", "deploy", "rollback", "delete_source"],
        },
        "required_skills": [],
        "required_metadata_keys": ["arn", "region"],
        "blueprint": {
            "slug": "federated-platform-agent",
            "name": "Federated Platform Agent",
            "connector_type": "aws_bedrock_agentcore",
            "framework": "bedrock_agentcore",
            "default_domain": "platform",
            "default_risk_class": "medium",
        },
    },
    {
        "slug": "domain-ad-code-agent",
        "name": "Domain AD Code Agent",
        "description": "Package for AD engineering agents (LangGraph / HTTP) with eval gates.",
        "domain": "AD",
        "version": "1.0.0",
        "principle_slugs": [
            "identity-first",
            "domain-boundaries",
            "eval-before-promote",
            "observability-by-default",
            "runtime-portability",
        ],
        "pattern_slugs": ["domain-ad-code-agent", "tool-using-agent", "http-invoke-contract"],
        "build_guide": {
            "checklist": [
                "Implement agent behind HTTP invoke",
                "Attach AD skills from Skill Forge",
                "Run Evaluation Lab before promote",
            ]
        },
        "connect_plan": {
            "connector_type": "langgraph",
            "base_url_hint": "http://127.0.0.1:8090",
            "steps": ["Connect LangGraph/Generic REST", "Validate", "Sync or CI register"],
            "secret_ref_hint": "optional",
        },
        "run_profile": {
            "requires_external_id": False,
            "requires_connection": False,
            "requires_owner": True,
            "requires_invoke_url": True,
            "requires_eval": True,
            "requires_activity_or_invoke": True,
            "lifecycle": [],
        },
        "required_skills": [],
        "required_metadata_keys": [],
        "blueprint": {
            "slug": "domain-ad-code-agent",
            "name": "Domain AD Code Agent",
            "connector_type": "langgraph",
            "framework": "langgraph",
            "default_domain": "AD",
            "default_risk_class": "medium",
        },
    },
    {
        "slug": "tool-using-http-agent",
        "name": "Tool-using HTTP Agent",
        "description": "Generic REST agent with least-privilege skills and observability.",
        "domain": "platform",
        "version": "1.0.0",
        "principle_slugs": [
            "identity-first",
            "least-privilege",
            "observability-by-default",
            "cost-visibility",
        ],
        "pattern_slugs": ["tool-using-agent", "http-invoke-contract"],
        "build_guide": {
            "checklist": [
                "Expose /agents and /invoke",
                "Attach only required skills",
                "Verify traces after invoke",
            ]
        },
        "connect_plan": {
            "connector_type": "generic_rest",
            "base_url_hint": "https://agents.example.com",
            "steps": ["Connect Generic REST", "Validate", "Sync agents"],
            "secret_ref_hint": "vault://… (optional)",
        },
        "run_profile": {
            "requires_external_id": True,
            "requires_connection": True,
            "requires_owner": True,
            "requires_invoke_url": True,
            "requires_activity_or_invoke": True,
            "lifecycle": [],
        },
        "required_skills": [],
        "required_metadata_keys": [],
        "blueprint": {
            "slug": "tool-using-http-agent",
            "name": "Tool-using HTTP Agent",
            "connector_type": "generic_rest",
            "framework": "rest",
            "default_domain": "platform",
            "default_risk_class": "low",
        },
    },
]


async def _upsert_principle(db: AsyncSession, tenant_id: UUID, data: dict) -> ArchitecturePrinciple:
    row = await db.scalar(
        select(ArchitecturePrinciple).where(
            ArchitecturePrinciple.tenant_id == tenant_id,
            ArchitecturePrinciple.slug == data["slug"],
        )
    )
    if row is None:
        row = ArchitecturePrinciple(tenant_id=tenant_id, slug=data["slug"])
        db.add(row)
    row.name = data["name"]
    row.category = data["category"]
    row.statement = data["statement"]
    row.guidance = data.get("guidance")
    row.severity = data["severity"]
    row.stage = data["stage"]
    row.sort_order = data.get("sort_order", 0)
    row.is_builtin = True
    await db.flush()
    return row


async def _upsert_pattern(db: AsyncSession, tenant_id: UUID, data: dict) -> ArchitecturePattern:
    row = await db.scalar(
        select(ArchitecturePattern).where(
            ArchitecturePattern.tenant_id == tenant_id,
            ArchitecturePattern.slug == data["slug"],
        )
    )
    if row is None:
        row = ArchitecturePattern(tenant_id=tenant_id, slug=data["slug"])
        db.add(row)
    row.name = data["name"]
    row.summary = data["summary"]
    row.detail = data.get("detail")
    row.stage_focus = data["stage_focus"]
    row.recommended_connectors = data.get("recommended_connectors") or []
    row.principle_slugs = data.get("principle_slugs") or []
    row.sort_order = data.get("sort_order", 0)
    row.is_builtin = True
    await db.flush()
    return row


async def _upsert_blueprint_for_package(
    db: AsyncSession, tenant_id: UUID, bp_data: dict
) -> AgentBlueprint:
    row = await db.scalar(
        select(AgentBlueprint).where(
            AgentBlueprint.tenant_id == tenant_id,
            AgentBlueprint.slug == bp_data["slug"],
        )
    )
    if row is None:
        row = AgentBlueprint(
            tenant_id=tenant_id,
            slug=bp_data["slug"],
            name=bp_data["name"],
            connector_type=bp_data["connector_type"],
            framework=bp_data["framework"],
            default_domain=bp_data.get("default_domain"),
            default_risk_class=bp_data.get("default_risk_class") or "medium",
            permissions={},
            metadata_={"source": "architecture_studio"},
        )
        db.add(row)
    else:
        row.name = bp_data["name"]
        row.connector_type = bp_data["connector_type"]
        row.framework = bp_data["framework"]
        row.default_domain = bp_data.get("default_domain")
        row.default_risk_class = bp_data.get("default_risk_class") or row.default_risk_class
    await db.flush()
    return row


async def _upsert_package(db: AsyncSession, tenant_id: UUID, data: dict) -> ArchitecturePackage:
    """Create seeded package if missing. Never overwrite existing — users may edit practices."""
    bp = await _upsert_blueprint_for_package(db, tenant_id, data["blueprint"])
    row = await db.scalar(
        select(ArchitecturePackage).where(
            ArchitecturePackage.tenant_id == tenant_id,
            ArchitecturePackage.slug == data["slug"],
        )
    )
    if row is not None:
        # Keep user edits; only ensure blueprint link if empty
        if not row.blueprint_id:
            row.blueprint_id = bp.id
            await db.flush()
        return row
    row = ArchitecturePackage(
        tenant_id=tenant_id,
        slug=data["slug"],
        name=data["name"],
        description=data.get("description"),
        version=data.get("version") or "1.0.0",
        domain=data.get("domain"),
        blueprint_id=bp.id,
        principle_slugs=data.get("principle_slugs") or [],
        pattern_slugs=data.get("pattern_slugs") or [],
        build_guide=data.get("build_guide") or {},
        connect_plan=data.get("connect_plan") or {},
        run_profile=data.get("run_profile") or {},
        required_skills=data.get("required_skills") or [],
        required_metadata_keys=data.get("required_metadata_keys") or [],
        is_builtin=True,
        is_active=True,
        metadata_={"source": "architecture_studio"},
    )
    db.add(row)
    await db.flush()
    return row


async def ensure_architecture_catalog(db: AsyncSession, tenant_id: UUID) -> SeedResult:
    """Idempotent seed of principles, patterns, packages, and linked blueprints."""
    p_n = pat_n = pkg_n = bp_n = 0
    for item in _PRINCIPLES:
        await _upsert_principle(db, tenant_id, item)
        p_n += 1
    for item in _PATTERNS:
        await _upsert_pattern(db, tenant_id, item)
        pat_n += 1
    for item in _PACKAGES:
        await _upsert_package(db, tenant_id, item)
        pkg_n += 1
        bp_n += 1
    return SeedResult(
        principles_upserted=p_n,
        patterns_upserted=pat_n,
        packages_upserted=pkg_n,
        blueprints_upserted=bp_n,
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


async def list_principles(db: AsyncSession, *, tenant_id: UUID) -> list[ArchitecturePrinciple]:
    await ensure_architecture_catalog(db, tenant_id)
    result = await db.execute(
        select(ArchitecturePrinciple)
        .where(ArchitecturePrinciple.tenant_id == tenant_id)
        .order_by(ArchitecturePrinciple.sort_order, ArchitecturePrinciple.name)
    )
    return list(result.scalars().all())


async def list_patterns(db: AsyncSession, *, tenant_id: UUID) -> list[ArchitecturePattern]:
    await ensure_architecture_catalog(db, tenant_id)
    result = await db.execute(
        select(ArchitecturePattern)
        .where(ArchitecturePattern.tenant_id == tenant_id)
        .order_by(ArchitecturePattern.sort_order, ArchitecturePattern.name)
    )
    return list(result.scalars().all())


async def list_packages(
    db: AsyncSession, *, tenant_id: UUID, active_only: bool = False
) -> list[ArchitecturePackage]:
    await ensure_architecture_catalog(db, tenant_id)
    stmt = select(ArchitecturePackage).where(ArchitecturePackage.tenant_id == tenant_id)
    if active_only:
        stmt = stmt.where(ArchitecturePackage.is_active.is_(True))
    stmt = stmt.order_by(ArchitecturePackage.name)
    return list((await db.execute(stmt)).scalars().all())


async def get_package(
    db: AsyncSession, *, tenant_id: UUID, package_id: UUID
) -> ArchitecturePackage:
    pkg = await db.get(ArchitecturePackage, package_id)
    if pkg is None or pkg.tenant_id != tenant_id:
        raise LookupError("Architecture package not found")
    return pkg


async def find_package_by_slug(
    db: AsyncSession, *, tenant_id: UUID, slug: str
) -> ArchitecturePackage | None:
    return await db.scalar(
        select(ArchitecturePackage)
        .where(
            ArchitecturePackage.tenant_id == tenant_id,
            ArchitecturePackage.slug == slug,
        )
        .order_by(ArchitecturePackage.updated_at.desc())
        .limit(1)
    )


async def create_package(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    data: PackageCreate,
    actor_id: UUID | None = None,
    actor_email: str | None = None,
) -> ArchitecturePackage:
    existing = await find_package_by_slug(db, tenant_id=tenant_id, slug=data.slug)
    if existing:
        raise ValueError(f"Package slug already exists: {data.slug}")
    pkg = ArchitecturePackage(
        tenant_id=tenant_id,
        name=data.name,
        slug=data.slug,
        description=data.description,
        version=data.version,
        domain=data.domain,
        blueprint_id=data.blueprint_id,
        principle_slugs=data.principle_slugs,
        pattern_slugs=data.pattern_slugs,
        build_guide=data.build_guide,
        connect_plan=data.connect_plan,
        run_profile=data.run_profile,
        required_skills=data.required_skills,
        required_metadata_keys=data.required_metadata_keys,
        is_builtin=False,
        is_active=data.is_active,
        metadata_=data.metadata or {},
    )
    db.add(pkg)
    await db.flush()
    await record_audit(
        db,
        tenant_id=tenant_id,
        action="architecture.package_created",
        resource_type="architecture_package",
        resource_id=str(pkg.id),
        actor_id=actor_id,
        actor_email=actor_email,
        detail={"slug": pkg.slug},
    )
    return pkg


async def update_package(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    package_id: UUID,
    data: PackageUpdate,
) -> ArchitecturePackage:
    pkg = await get_package(db, tenant_id=tenant_id, package_id=package_id)
    updates = data.model_dump(exclude_unset=True)
    if "metadata" in updates:
        pkg.metadata_ = updates.pop("metadata") or {}
    for key, value in updates.items():
        setattr(pkg, key, value)
    await db.flush()
    return pkg


async def attach_package_to_agent(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    agent_id: UUID,
    body: AttachPackageRequest,
) -> Agent:
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.tenant_id != tenant_id:
        raise LookupError("Agent not found")
    pkg: ArchitecturePackage | None = None
    if body.package_id:
        pkg = await get_package(db, tenant_id=tenant_id, package_id=body.package_id)
    elif body.package_slug:
        pkg = await find_package_by_slug(db, tenant_id=tenant_id, slug=body.package_slug)
        if pkg is None:
            raise LookupError(f"Package slug not found: {body.package_slug}")
    else:
        agent.architecture_package_id = None
        await db.flush()
        return agent

    agent.architecture_package_id = pkg.id
    if pkg.blueprint_id and not agent.blueprint_id:
        agent.blueprint_id = pkg.blueprint_id
    if pkg.domain and not agent.domain:
        agent.domain = pkg.domain
    meta = dict(agent.metadata_ or {})
    meta["architecture_package_slug"] = pkg.slug
    agent.metadata_ = meta
    await db.flush()
    return agent


# ---------------------------------------------------------------------------
# Invariant Governance Model — tool-agnostic floor for every agent
# ---------------------------------------------------------------------------

_INVARIANT_CONTROLS: list[dict] = [
    {
        "id": "inv-owner",
        "label": "Named owner",
        "severity": "must",
        "principle_slug": "identity-first",
        "statement": "Every agent has a responsible owner in the registry.",
    },
    {
        "id": "inv-risk",
        "label": "Risk class declared",
        "severity": "must",
        "principle_slug": "identity-first",
        "statement": "Every agent declares a risk class before it can be governed consistently.",
    },
    {
        "id": "inv-identity",
        "label": "Stable invoke identity",
        "severity": "must",
        "principle_slug": "identity-first",
        "statement": "Every agent has external_id and/or invoke_url — build tool does not matter.",
    },
    {
        "id": "inv-platform",
        "label": "Platform / framework recorded",
        "severity": "must",
        "principle_slug": "runtime-portability",
        "statement": "Origin platform and framework are recorded so KEEL stays tool-agnostic.",
    },
    {
        "id": "inv-domain",
        "label": "Domain boundary",
        "severity": "should",
        "principle_slug": "domain-boundaries",
        "statement": "Domain (AD / AMS / QE / platform) is declared for scope and skill attachment.",
    },
    {
        "id": "inv-observability",
        "label": "Observability path",
        "severity": "should",
        "principle_slug": "observability-by-default",
        "statement": "Agent has invoke evidence or a linked platform connection for Activity.",
    },
    {
        "id": "inv-eval-gate",
        "label": "Eval before promote environments",
        "severity": "must",
        "principle_slug": "eval-before-promote",
        "statement": "Staging/production agents must have an evaluation status other than none.",
    },
    {
        "id": "inv-destructive-governance",
        "label": "Destructive actions under Governance",
        "severity": "must",
        "principle_slug": "human-approval-destructive",
        "statement": "Delete-from-source and production promote are gated by Governance Center approvals.",
    },
]


def invariant_catalog() -> InvariantCatalog:
    return InvariantCatalog(
        controls=[
            InvariantControlDef(
                id=c["id"],
                label=c["label"],
                severity=c["severity"],  # type: ignore[arg-type]
                principle_slug=c["principle_slug"],
                statement=c["statement"],
            )
            for c in _INVARIANT_CONTROLS
        ]
    )


# ---------------------------------------------------------------------------
# Conformance
# ---------------------------------------------------------------------------


async def _agent_has_execution(
    db: AsyncSession, *, tenant_id: UUID, agent_id: UUID
) -> bool:
    n = await db.scalar(
        select(func.count())
        .select_from(AgentExecution)
        .where(
            AgentExecution.tenant_id == tenant_id,
            AgentExecution.agent_id == agent_id,
        )
    )
    return bool(n)


def _check(
    id_: str,
    label: str,
    ok: bool,
    *,
    warn: bool = False,
    detail_pass: str,
    detail_fail: str,
    principle_slug: str | None = None,
    principle_name: str | None = None,
    guidance: str | None = None,
    severity: str = "should",
    layer: str = "package",
) -> ConformanceCheck:
    if ok:
        status = "pass"
        detail = detail_pass
    elif warn or severity == "may":
        status = "warn"
        detail = detail_fail
    elif severity == "should":
        status = "warn"
        detail = detail_fail
    else:
        status = "fail"
        detail = detail_fail
    return ConformanceCheck(
        id=id_,
        label=label,
        status=status,
        detail=detail,
        principle_slug=principle_slug,
        principle_name=principle_name,
        guidance=guidance if status != "pass" else None,
        severity=severity,
        layer=layer,  # type: ignore[arg-type]
    )


def _summarize_checks(checks: list[ConformanceCheck]) -> tuple[float, str, int, int, int]:
    passed = sum(1 for c in checks if c.status == "pass")
    warned = sum(1 for c in checks if c.status == "warn")
    failed = sum(1 for c in checks if c.status == "fail")
    total = len(checks) or 1
    score = round((passed + 0.5 * warned) / total * 100, 1)
    if failed:
        status = "fail"
    elif warned:
        status = "warn"
    else:
        status = "pass"
    return score, status, passed, warned, failed


async def _score_invariant_checks(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    agent: Agent,
    principles: dict[str, ArchitecturePrinciple],
) -> list[ConformanceCheck]:
    def princ(slug: str) -> tuple[str | None, str | None]:
        p = principles.get(slug)
        if not p:
            return None, None
        return p.name, p.guidance

    checks: list[ConformanceCheck] = []
    env = (agent.environment or "").lower()
    promote_envs = {"prod", "production", "staging", "stage"}

    name_, guide = princ("identity-first")
    checks.append(
        _check(
            "inv-owner",
            "Named owner",
            bool(agent.owner),
            detail_pass=f"Owner: {agent.owner}",
            detail_fail="Owner is missing — set an accountable owner on every agent",
            principle_slug="identity-first",
            principle_name=name_,
            guidance=guide,
            severity="must",
            layer="invariant",
        )
    )
    checks.append(
        _check(
            "inv-risk",
            "Risk class declared",
            bool(agent.risk_class),
            detail_pass=f"risk_class={agent.risk_class}",
            detail_fail="risk_class missing — required by Invariant Governance Model",
            principle_slug="identity-first",
            principle_name=name_,
            guidance=guide,
            severity="must",
            layer="invariant",
        )
    )
    has_identity = bool(agent.external_id) or bool(agent.invoke_url)
    checks.append(
        _check(
            "inv-identity",
            "Stable invoke identity",
            has_identity,
            detail_pass=(
                f"external_id={agent.external_id}"
                if agent.external_id
                else f"invoke_url={agent.invoke_url}"
            ),
            detail_fail="Need external_id and/or invoke_url — any build method must register a stable identity",
            principle_slug="identity-first",
            principle_name=name_,
            guidance=guide,
            severity="must",
            layer="invariant",
        )
    )

    name_, guide = princ("runtime-portability")
    checks.append(
        _check(
            "inv-platform",
            "Platform / framework recorded",
            bool(agent.platform) and bool(agent.framework),
            detail_pass=f"{agent.platform} / {agent.framework}",
            detail_fail="platform and framework must be recorded so governance stays tool-agnostic",
            principle_slug="runtime-portability",
            principle_name=name_,
            guidance=guide,
            severity="must",
            layer="invariant",
        )
    )

    name_, guide = princ("domain-boundaries")
    checks.append(
        _check(
            "inv-domain",
            "Domain boundary",
            bool(agent.domain),
            detail_pass=f"domain={agent.domain}",
            detail_fail="Domain missing — declare AD / AMS / QE / platform (or equivalent)",
            principle_slug="domain-boundaries",
            principle_name=name_,
            guidance=guide,
            severity="should",
            layer="invariant",
        )
    )

    name_, guide = princ("observability-by-default")
    has_exec = await _agent_has_execution(db, tenant_id=tenant_id, agent_id=agent.id)
    obs_ok = has_exec or bool(agent.connection_id)
    checks.append(
        _check(
            "inv-observability",
            "Observability path",
            obs_ok,
            detail_pass=(
                "Execution evidence recorded"
                if has_exec
                else "Linked to a platform connection for federated Activity"
            ),
            detail_fail="No invoke evidence and no platform connection — prove a run or sync path",
            principle_slug="observability-by-default",
            principle_name=name_,
            guidance=guide,
            severity="should",
            layer="invariant",
        )
    )

    name_, guide = princ("eval-before-promote")
    in_promote_env = env in promote_envs
    eval_ok = (not in_promote_env) or agent.evaluation_status not in (None, "", "none")
    checks.append(
        _check(
            "inv-eval-gate",
            "Eval before promote environments",
            eval_ok,
            detail_pass=(
                f"evaluation_status={agent.evaluation_status}"
                if in_promote_env
                else f"environment={agent.environment or 'dev'} — eval gate not required yet"
            ),
            detail_fail="Staging/production agent still has evaluation_status=none — run Evaluation Lab",
            principle_slug="eval-before-promote",
            principle_name=name_,
            guidance=guide,
            severity="must" if in_promote_env else "should",
            layer="invariant",
        )
    )

    name_, guide = princ("human-approval-destructive")
    # System-level invariant: destructive lifecycle is always approval-gated in KEEL.
    # Agents pass when they are registered under this control plane (always true here).
    checks.append(
        _check(
            "inv-destructive-governance",
            "Destructive actions under Governance",
            True,
            detail_pass="Delete-from-source and production promote require Governance Center approval",
            detail_fail="Destructive actions are not gated",
            principle_slug="human-approval-destructive",
            principle_name=name_,
            guidance=guide,
            severity="must",
            layer="invariant",
        )
    )
    return checks


async def _principle_lookup(
    db: AsyncSession, *, tenant_id: UUID
) -> dict[str, ArchitecturePrinciple]:
    rows = (
        await db.execute(
            select(ArchitecturePrinciple).where(ArchitecturePrinciple.tenant_id == tenant_id)
        )
    ).scalars().all()
    return {r.slug: r for r in rows}


async def score_agent(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    agent: Agent,
    package: ArchitecturePackage | None = None,
) -> AgentConformanceReport:
    """Score invariants for every agent; package checks are additive when attached."""
    pkg = package
    if pkg is None and agent.architecture_package_id:
        pkg = await db.get(ArchitecturePackage, agent.architecture_package_id)
        if pkg and pkg.tenant_id != tenant_id:
            pkg = None

    principles = await _principle_lookup(db, tenant_id=tenant_id)
    invariant_checks = await _score_invariant_checks(
        db, tenant_id=tenant_id, agent=agent, principles=principles
    )
    inv_score, inv_status, inv_passed, inv_warned, inv_failed = _summarize_checks(
        invariant_checks
    )

    package_checks: list[ConformanceCheck] = []
    package_score: float | None = None
    package_status: str | None = "unscored"

    def princ(slug: str) -> tuple[str | None, str | None]:
        p = principles.get(slug)
        if not p:
            return None, None
        return p.name, p.guidance

    if pkg is None:
        package_checks.append(
            ConformanceCheck(
                id="package",
                label="Architecture package attached",
                status="warn",
                detail="No architecture package attached — package controls are additive on top of invariants.",
                severity="should",
                layer="package",
            )
        )
        package_score, package_status, _, _, _ = _summarize_checks(package_checks)
    else:
        profile = pkg.run_profile or {}
        meta = agent.metadata_ or {}

        name_, guide = princ("identity-first")
        if profile.get("requires_external_id"):
            package_checks.append(
                _check(
                    "external_id",
                    "Has external identity",
                    bool(agent.external_id),
                    detail_pass=f"external_id={agent.external_id}",
                    detail_fail="external_id is required by this package run profile",
                    principle_slug="identity-first",
                    principle_name=name_,
                    guidance=guide,
                    severity="must",
                    layer="package",
                )
            )
        if profile.get("requires_invoke_url"):
            name_, guide = princ("runtime-portability")
            package_checks.append(
                _check(
                    "invoke_url",
                    "Has invoke URL",
                    bool(agent.invoke_url),
                    detail_pass="invoke_url set",
                    detail_fail="invoke_url is required by run profile",
                    principle_slug="runtime-portability",
                    principle_name=name_,
                    guidance=guide,
                    severity="must",
                    layer="package",
                )
            )
        if profile.get("requires_connection"):
            name_, guide = princ("federated-connect")
            package_checks.append(
                _check(
                    "connection",
                    "Linked to connected platform",
                    bool(agent.connection_id),
                    detail_pass="connection_id set",
                    detail_fail="Agent is not linked to a platform connection — sync via Connected Platforms",
                    principle_slug="federated-connect",
                    principle_name=name_,
                    guidance=guide,
                    severity="must",
                    layer="package",
                )
            )
        if profile.get("requires_eval"):
            name_, guide = princ("eval-before-promote")
            package_checks.append(
                _check(
                    "evaluation",
                    "Evaluation status set",
                    agent.evaluation_status not in (None, "", "none"),
                    detail_pass=f"evaluation_status={agent.evaluation_status}",
                    detail_fail="evaluation_status is still none — run Evaluation Lab before promote",
                    principle_slug="eval-before-promote",
                    principle_name=name_,
                    guidance=guide,
                    severity="should",
                    layer="package",
                )
            )
        if profile.get("requires_activity_or_invoke"):
            name_, guide = princ("observability-by-default")
            has_exec = await _agent_has_execution(
                db, tenant_id=tenant_id, agent_id=agent.id
            )
            package_checks.append(
                _check(
                    "activity",
                    "Has invoke/activity evidence",
                    has_exec,
                    detail_pass="At least one execution recorded",
                    detail_fail="No executions yet — invoke once to prove the run path",
                    principle_slug="observability-by-default",
                    principle_name=name_,
                    guidance=guide,
                    severity="should",
                    layer="package",
                )
            )
        name_, guide = princ("identity-first")
        for key in pkg.required_metadata_keys or []:
            package_checks.append(
                _check(
                    f"meta:{key}",
                    f"Metadata key '{key}'",
                    key in meta and meta.get(key) not in (None, ""),
                    detail_pass=f"metadata.{key} present",
                    detail_fail=f"metadata.{key} missing — add required package metadata",
                    principle_slug="identity-first",
                    principle_name=name_,
                    guidance=guide,
                    severity="should",
                    layer="package",
                )
            )
        if pkg.domain:
            name_, guide = princ("domain-boundaries")
            domain_ok = bool(agent.domain) and agent.domain.lower() == pkg.domain.lower()
            package_checks.append(
                _check(
                    "domain",
                    "Domain matches package",
                    domain_ok,
                    detail_pass=f"domain={agent.domain}",
                    detail_fail=(
                        "Domain missing — set agent domain to match the package"
                        if not agent.domain
                        else f"Agent domain '{agent.domain}' differs from package '{pkg.domain}'"
                    ),
                    principle_slug="domain-boundaries",
                    principle_name=name_,
                    guidance=guide,
                    severity="should",
                    layer="package",
                )
            )
        package_score, package_status, _, _, _ = _summarize_checks(package_checks)

    checks = [*invariant_checks, *package_checks]
    score, status, passed, warned, failed = _summarize_checks(checks)

    return AgentConformanceReport(
        agent_id=agent.id,
        agent_name=agent.name,
        package_id=pkg.id if pkg else None,
        package_slug=pkg.slug if pkg else None,
        score=score,
        passed=passed,
        warned=warned,
        failed=failed,
        status=status,  # type: ignore[arg-type]
        checks=checks,
        invariant_score=inv_score,
        invariant_status=inv_status,  # type: ignore[arg-type]
        invariant_passed=inv_passed,
        invariant_warned=inv_warned,
        invariant_failed=inv_failed,
        package_score=package_score,
        package_status=package_status,  # type: ignore[arg-type]
    )


async def agent_conformance(
    db: AsyncSession, *, tenant_id: UUID, agent_id: UUID
) -> AgentConformanceReport:
    await ensure_architecture_catalog(db, tenant_id)
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.tenant_id != tenant_id:
        raise LookupError("Agent not found")
    return await score_agent(db, tenant_id=tenant_id, agent=agent)


async def estate_conformance(
    db: AsyncSession, *, tenant_id: UUID
) -> EstateConformanceSummary:
    await ensure_architecture_catalog(db, tenant_id)
    agents = list(
        (
            await db.execute(select(Agent).where(Agent.tenant_id == tenant_id))
        ).scalars().all()
    )
    reports: list[AgentConformanceReport] = []
    by_package: dict[str, int] = {}
    for agent in agents:
        report = await score_agent(db, tenant_id=tenant_id, agent=agent)
        reports.append(report)
        if report.package_slug:
            by_package[report.package_slug] = by_package.get(report.package_slug, 0) + 1

    scored = [r for r in reports if r.status != "unscored"]
    passing = sum(1 for r in reports if r.status == "pass")
    warning = sum(1 for r in reports if r.status == "warn")
    failing = sum(1 for r in reports if r.status == "fail")
    unscored = sum(1 for r in reports if r.status == "unscored")
    avg = (
        round(sum(r.score for r in scored) / len(scored), 1) if scored else 0.0
    )
    inv_passing = sum(1 for r in reports if r.invariant_status == "pass")
    inv_warning = sum(1 for r in reports if r.invariant_status == "warn")
    inv_failing = sum(1 for r in reports if r.invariant_status == "fail")
    inv_avg = (
        round(sum(r.invariant_score for r in reports) / len(reports), 1)
        if reports
        else 0.0
    )
    return EstateConformanceSummary(
        total_agents=len(agents),
        scored_agents=len(scored),
        passing=passing,
        warning=warning,
        failing=failing,
        unscored=unscored,
        average_score=avg,
        by_package=by_package,
        agents=reports,
        invariant_passing=inv_passing,
        invariant_warning=inv_warning,
        invariant_failing=inv_failing,
        invariant_average_score=inv_avg,
    )


async def architecture_overview(
    db: AsyncSession, *, tenant_id: UUID
) -> ArchitectureOverview:
    await ensure_architecture_catalog(db, tenant_id)
    principles = await db.scalar(
        select(func.count())
        .select_from(ArchitecturePrinciple)
        .where(ArchitecturePrinciple.tenant_id == tenant_id)
    )
    patterns = await db.scalar(
        select(func.count())
        .select_from(ArchitecturePattern)
        .where(ArchitecturePattern.tenant_id == tenant_id)
    )
    packages = await db.scalar(
        select(func.count())
        .select_from(ArchitecturePackage)
        .where(ArchitecturePackage.tenant_id == tenant_id)
    )
    active = await db.scalar(
        select(func.count())
        .select_from(ArchitecturePackage)
        .where(
            ArchitecturePackage.tenant_id == tenant_id,
            ArchitecturePackage.is_active.is_(True),
        )
    )
    conformance = await estate_conformance(db, tenant_id=tenant_id)
    return ArchitectureOverview(
        principles=int(principles or 0),
        patterns=int(patterns or 0),
        packages=int(packages or 0),
        active_packages=int(active or 0),
        conformance=conformance,
    )
