"""Editable Invariant Governance Model — controls + guardrails per tenant."""

from __future__ import annotations

from copy import deepcopy
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.policy import Policy
from app.schemas.governance import (
    CustomGuardrailRule,
    GuardrailsConfig,
    InvariantControlConfig,
    InvariantControlPatch,
    InvariantPolicyOut,
    InvariantPolicyUpdate,
)
from app.services.audit import record_audit

POLICY_TYPE = "invariant_governance"
POLICY_NAME = "Invariant Governance Model"

# Builtin floor — scoring + Governance UI. Users can disable / retune severity & statement.
BUILTIN_INVARIANT_CONTROLS: list[dict[str, str]] = [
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


def _default_controls() -> list[InvariantControlConfig]:
    return [
        InvariantControlConfig(
            id=c["id"],
            label=c["label"],
            severity=c["severity"],  # type: ignore[arg-type]
            principle_slug=c["principle_slug"],
            statement=c["statement"],
            enabled=True,
            builtin=True,
        )
        for c in BUILTIN_INVARIANT_CONTROLS
    ]


def _default_rules() -> dict[str, Any]:
    return {
        "controls": {c.id: c.model_dump() for c in _default_controls()},
        "guardrails": GuardrailsConfig().model_dump(),
    }


async def _get_or_create_policy(db: AsyncSession, *, tenant_id: UUID) -> Policy:
    row = await db.scalar(
        select(Policy).where(
            Policy.tenant_id == tenant_id,
            Policy.policy_type == POLICY_TYPE,
        )
    )
    if row is not None:
        # Merge any new builtin controls that appeared after seed
        rules = dict(row.rules or {})
        controls = dict(rules.get("controls") or {})
        changed = False
        for c in _default_controls():
            if c.id not in controls:
                controls[c.id] = c.model_dump()
                changed = True
            else:
                # Keep user edits; refresh label/principle if missing
                existing = controls[c.id]
                if not existing.get("principle_slug"):
                    existing["principle_slug"] = c.principle_slug
                    changed = True
                existing["builtin"] = True
                controls[c.id] = existing
        if "guardrails" not in rules:
            rules["guardrails"] = GuardrailsConfig().model_dump()
            changed = True
        if changed:
            rules["controls"] = controls
            row.rules = rules
            await db.flush()
        return row

    row = Policy(
        tenant_id=tenant_id,
        name=POLICY_NAME,
        policy_type=POLICY_TYPE,
        description=(
            "Editable tool-agnostic controls and guardrails applied to every agent."
        ),
        rules=_default_rules(),
        is_active=True,
        severity="high",
    )
    db.add(row)
    await db.flush()
    return row


def _policy_to_out(row: Policy) -> InvariantPolicyOut:
    rules = row.rules or {}
    defaults = {c.id: c for c in _default_controls()}
    stored = rules.get("controls") or {}
    controls: list[InvariantControlConfig] = []
    # Stable order from builtin catalog, then any extras
    seen: set[str] = set()
    for c in BUILTIN_INVARIANT_CONTROLS:
        cid = c["id"]
        seen.add(cid)
        raw = stored.get(cid) or defaults[cid].model_dump()
        controls.append(
            InvariantControlConfig(
                id=cid,
                label=str(raw.get("label") or c["label"]),
                severity=raw.get("severity") or c["severity"],  # type: ignore[arg-type]
                principle_slug=str(raw.get("principle_slug") or c["principle_slug"]),
                statement=str(raw.get("statement") or c["statement"]),
                enabled=bool(raw.get("enabled", True)),
                builtin=True,
            )
        )
    for cid, raw in stored.items():
        if cid in seen:
            continue
        controls.append(
            InvariantControlConfig(
                id=cid,
                label=str(raw.get("label") or cid),
                severity=raw.get("severity") or "should",  # type: ignore[arg-type]
                principle_slug=str(raw.get("principle_slug") or "identity-first"),
                statement=str(raw.get("statement") or ""),
                enabled=bool(raw.get("enabled", True)),
                builtin=bool(raw.get("builtin", False)),
            )
        )

    g_raw = rules.get("guardrails") or {}
    custom = [
        CustomGuardrailRule.model_validate(r) for r in (g_raw.get("custom_rules") or [])
    ]
    guardrails = GuardrailsConfig(
        block_promote_on_invariant_fail=bool(
            g_raw.get("block_promote_on_invariant_fail", True)
        ),
        block_promote_on_invariant_warn=bool(
            g_raw.get("block_promote_on_invariant_warn", False)
        ),
        require_eval_environments=list(
            g_raw.get("require_eval_environments")
            or ["staging", "stage", "prod", "production"]
        ),
        require_domain=bool(g_raw.get("require_domain", True)),
        custom_rules=custom,
    )
    return InvariantPolicyOut(
        policy_id=row.id,
        controls=controls,
        guardrails=guardrails,
        updated_at=row.updated_at,
    )


async def get_invariant_policy(
    db: AsyncSession, *, tenant_id: UUID
) -> InvariantPolicyOut:
    row = await _get_or_create_policy(db, tenant_id=tenant_id)
    return _policy_to_out(row)


async def update_invariant_policy(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    body: InvariantPolicyUpdate,
    actor_id: UUID | None = None,
    actor_email: str | None = None,
) -> InvariantPolicyOut:
    row = await _get_or_create_policy(db, tenant_id=tenant_id)
    rules = deepcopy(row.rules or _default_rules())
    controls = dict(rules.get("controls") or {})

    if body.controls is not None:
        for patch in body.controls:
            base = controls.get(patch.id) or next(
                (c.model_dump() for c in _default_controls() if c.id == patch.id),
                {
                    "id": patch.id,
                    "label": patch.id,
                    "severity": "should",
                    "principle_slug": "identity-first",
                    "statement": "",
                    "enabled": True,
                    "builtin": False,
                },
            )
            if patch.enabled is not None:
                base["enabled"] = patch.enabled
            if patch.severity is not None:
                base["severity"] = patch.severity
            if patch.statement is not None:
                base["statement"] = patch.statement
            if patch.label is not None:
                base["label"] = patch.label
            controls[patch.id] = base
        rules["controls"] = controls

    g = dict(rules.get("guardrails") or GuardrailsConfig().model_dump())
    if body.guardrails is not None:
        dumped = body.guardrails.model_dump()
        if body.custom_rules is not None:
            dumped.pop("custom_rules", None)
        g.update(dumped)
    if body.custom_rules is not None:
        g["custom_rules"] = [r.model_dump() for r in body.custom_rules]
    rules["guardrails"] = g

    row.rules = rules
    row.is_active = True
    await db.flush()
    await db.refresh(row)
    await record_audit(
        db,
        tenant_id=tenant_id,
        action="governance.invariants.updated",
        resource_type="policy",
        resource_id=str(row.id),
        actor_id=actor_id,
        actor_email=actor_email,
        detail={
            "controls_patched": len(body.controls or []),
            "guardrails": bool(body.guardrails is not None or body.custom_rules is not None),
        },
    )
    return _policy_to_out(row)


async def effective_control_map(
    db: AsyncSession, *, tenant_id: UUID
) -> dict[str, InvariantControlConfig]:
    policy = await get_invariant_policy(db, tenant_id=tenant_id)
    return {c.id: c for c in policy.controls if c.enabled}


async def get_guardrails(db: AsyncSession, *, tenant_id: UUID) -> GuardrailsConfig:
    policy = await get_invariant_policy(db, tenant_id=tenant_id)
    return policy.guardrails
