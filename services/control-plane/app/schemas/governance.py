"""Governance Center — editable invariant controls and guardrails."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class InvariantControlConfig(BaseModel):
    id: str
    label: str
    severity: Literal["must", "should", "may"] = "must"
    principle_slug: str
    statement: str
    enabled: bool = True
    builtin: bool = True
    applies_to: str = "Every registered agent, regardless of build tool or platform"


class CustomGuardrailRule(BaseModel):
    id: str
    label: str
    severity: Literal["must", "should", "may"] = "should"
    statement: str
    enabled: bool = True
    """metadata = require agent.metadata[key]; process = always-pass policy reminder."""
    check_type: Literal["metadata", "process"] = "process"
    metadata_key: str | None = None


class GuardrailsConfig(BaseModel):
    block_promote_on_invariant_fail: bool = True
    block_promote_on_invariant_warn: bool = False
    require_eval_environments: list[str] = Field(
        default_factory=lambda: ["staging", "stage", "prod", "production"]
    )
    require_domain: bool = True
    custom_rules: list[CustomGuardrailRule] = Field(default_factory=list)


class InvariantPolicyOut(BaseModel):
    name: str = "Invariant Governance Model"
    summary: str = (
        "One common set of controls every agent must meet, "
        "whichever tool or method it was built with. Edit controls and guardrails here."
    )
    policy_id: UUID | None = None
    controls: list[InvariantControlConfig] = Field(default_factory=list)
    guardrails: GuardrailsConfig = Field(default_factory=GuardrailsConfig)
    updated_at: datetime | None = None


class InvariantControlPatch(BaseModel):
    id: str
    enabled: bool | None = None
    severity: Literal["must", "should", "may"] | None = None
    statement: str | None = None
    label: str | None = None


class InvariantPolicyUpdate(BaseModel):
    controls: list[InvariantControlPatch] | None = None
    guardrails: GuardrailsConfig | None = None
    """Replace custom rules list when provided (full replace)."""
    custom_rules: list[CustomGuardrailRule] | None = None


class InvariantCatalog(BaseModel):
    """Backward-compatible catalog view used by Architecture Studio."""

    name: str
    summary: str
    controls: list[dict[str, Any]] = Field(default_factory=list)
