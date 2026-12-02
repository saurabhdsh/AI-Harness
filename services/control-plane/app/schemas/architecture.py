"""Applied Architecture schemas."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class PrincipleOut(ORMModel):
    id: UUID
    tenant_id: UUID
    slug: str
    name: str
    category: str
    statement: str
    guidance: str | None = None
    severity: str
    stage: str
    sort_order: int
    is_builtin: bool
    metadata: dict[str, Any] = Field(validation_alias="metadata_")
    created_at: datetime
    updated_at: datetime


class PatternOut(ORMModel):
    id: UUID
    tenant_id: UUID
    slug: str
    name: str
    summary: str
    detail: str | None = None
    stage_focus: str
    recommended_connectors: list[str] = Field(default_factory=list)
    principle_slugs: list[str] = Field(default_factory=list)
    sort_order: int
    is_builtin: bool
    metadata: dict[str, Any] = Field(validation_alias="metadata_")
    created_at: datetime
    updated_at: datetime


class PackageCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=128)
    description: str | None = None
    version: str = "1.0.0"
    domain: str | None = None
    blueprint_id: UUID | None = None
    principle_slugs: list[str] = Field(default_factory=list)
    pattern_slugs: list[str] = Field(default_factory=list)
    build_guide: dict[str, Any] = Field(default_factory=dict)
    connect_plan: dict[str, Any] = Field(default_factory=dict)
    run_profile: dict[str, Any] = Field(default_factory=dict)
    required_skills: list[str] = Field(default_factory=list)
    required_metadata_keys: list[str] = Field(default_factory=list)
    is_active: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class PackageUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    version: str | None = None
    domain: str | None = None
    blueprint_id: UUID | None = None
    principle_slugs: list[str] | None = None
    pattern_slugs: list[str] | None = None
    build_guide: dict[str, Any] | None = None
    connect_plan: dict[str, Any] | None = None
    run_profile: dict[str, Any] | None = None
    required_skills: list[str] | None = None
    required_metadata_keys: list[str] | None = None
    is_active: bool | None = None
    metadata: dict[str, Any] | None = None


class PackageOut(ORMModel):
    id: UUID
    tenant_id: UUID
    name: str
    slug: str
    description: str | None = None
    version: str
    domain: str | None = None
    blueprint_id: UUID | None = None
    principle_slugs: list[str] = Field(default_factory=list)
    pattern_slugs: list[str] = Field(default_factory=list)
    build_guide: dict[str, Any] = Field(default_factory=dict)
    connect_plan: dict[str, Any] = Field(default_factory=dict)
    run_profile: dict[str, Any] = Field(default_factory=dict)
    required_skills: list[str] = Field(default_factory=list)
    required_metadata_keys: list[str] = Field(default_factory=list)
    is_builtin: bool
    is_active: bool
    metadata: dict[str, Any] = Field(validation_alias="metadata_")
    created_at: datetime
    updated_at: datetime


class ConformanceCheck(BaseModel):
    id: str
    label: str
    status: Literal["pass", "warn", "fail"]
    detail: str
    principle_slug: str | None = None
    principle_name: str | None = None
    guidance: str | None = None
    severity: str = "should"
    layer: Literal["invariant", "package"] = "package"


class InvariantControlDef(BaseModel):
    """Catalog entry for the tool-agnostic Invariant Governance Model."""

    id: str
    label: str
    severity: Literal["must", "should", "may"]
    principle_slug: str
    statement: str
    applies_to: str = "Every registered agent, regardless of build tool or platform"


class InvariantCatalog(BaseModel):
    name: str = "Invariant Governance Model"
    summary: str = (
        "One common set of controls every agent must meet, "
        "whichever tool or method it was built with."
    )
    controls: list[InvariantControlDef] = Field(default_factory=list)


class AgentConformanceReport(BaseModel):
    agent_id: UUID
    agent_name: str
    package_id: UUID | None = None
    package_slug: str | None = None
    score: float = 0.0
    passed: int = 0
    warned: int = 0
    failed: int = 0
    status: Literal["pass", "warn", "fail", "unscored"] = "unscored"
    checks: list[ConformanceCheck] = Field(default_factory=list)
    invariant_score: float = 0.0
    invariant_status: Literal["pass", "warn", "fail"] = "pass"
    invariant_passed: int = 0
    invariant_warned: int = 0
    invariant_failed: int = 0
    package_score: float | None = None
    package_status: Literal["pass", "warn", "fail", "unscored"] | None = None


class EstateConformanceSummary(BaseModel):
    total_agents: int = 0
    scored_agents: int = 0
    passing: int = 0
    warning: int = 0
    failing: int = 0
    unscored: int = 0
    average_score: float = 0.0
    by_package: dict[str, int] = Field(default_factory=dict)
    agents: list[AgentConformanceReport] = Field(default_factory=list)
    invariant_passing: int = 0
    invariant_warning: int = 0
    invariant_failing: int = 0
    invariant_average_score: float = 0.0


class ArchitectureOverview(BaseModel):
    principles: int = 0
    patterns: int = 0
    packages: int = 0
    active_packages: int = 0
    conformance: EstateConformanceSummary = Field(default_factory=EstateConformanceSummary)


class AttachPackageRequest(BaseModel):
    package_id: UUID | None = None
    package_slug: str | None = None


class SeedResult(BaseModel):
    principles_upserted: int = 0
    patterns_upserted: int = 0
    packages_upserted: int = 0
    blueprints_upserted: int = 0
