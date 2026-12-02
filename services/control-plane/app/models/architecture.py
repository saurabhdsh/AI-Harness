"""Applied Architecture — principles, patterns, and packages for consistent agent design."""

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy import JSON
from sqlalchemy.types import Uuid as UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TenantScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ArchitecturePrinciple(Base, UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin):
    __tablename__ = "architecture_principles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug", name="uq_arch_principles_tenant_slug"),
    )

    slug: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    guidance: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="should")  # must|should|may
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="design")  # design|build|connect|run
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)


class ArchitecturePattern(Base, UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin):
    __tablename__ = "architecture_patterns"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug", name="uq_arch_patterns_tenant_slug"),
    )

    slug: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    stage_focus: Mapped[str] = mapped_column(String(64), nullable=False, default="build")
    recommended_connectors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    principle_slugs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)


class ArchitecturePackage(Base, UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin):
    """Versioned Applied Architecture package: design → build → connect → run."""

    __tablename__ = "architecture_packages"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug", name="uq_arch_packages_tenant_slug"),
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    domain: Mapped[str | None] = mapped_column(String(128), nullable=True)
    blueprint_id: Mapped[object | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agent_blueprints.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    principle_slugs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    pattern_slugs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    build_guide: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    connect_plan: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    run_profile: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    required_skills: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    required_metadata_keys: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)

    blueprint = relationship("AgentBlueprint", foreign_keys=[blueprint_id])
    agents = relationship("Agent", back_populates="architecture_package")
