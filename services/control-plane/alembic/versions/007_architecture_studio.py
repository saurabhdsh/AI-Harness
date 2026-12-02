"""Applied Architecture Studio tables + agent.architecture_package_id.

Revision ID: 007_architecture_studio
Revises: 006_agent_activity
Create Date: 2026-11-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "007_architecture_studio"
down_revision: Union[str, None] = "006_agent_activity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "architecture_principles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("slug", sa.String(128), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("guidance", sa.Text(), nullable=True),
        sa.Column("severity", sa.String(32), nullable=False),
        sa.Column("stage", sa.String(32), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_arch_principles_tenant_slug"),
    )
    op.create_index("ix_architecture_principles_tenant_id", "architecture_principles", ["tenant_id"])
    op.create_index("ix_architecture_principles_slug", "architecture_principles", ["slug"])

    op.create_table(
        "architecture_patterns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("slug", sa.String(128), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("stage_focus", sa.String(64), nullable=False),
        sa.Column("recommended_connectors", sa.JSON(), nullable=False),
        sa.Column("principle_slugs", sa.JSON(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_arch_patterns_tenant_slug"),
    )
    op.create_index("ix_architecture_patterns_tenant_id", "architecture_patterns", ["tenant_id"])
    op.create_index("ix_architecture_patterns_slug", "architecture_patterns", ["slug"])

    op.create_table(
        "architecture_packages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("domain", sa.String(128), nullable=True),
        sa.Column(
            "blueprint_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("agent_blueprints.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("principle_slugs", sa.JSON(), nullable=False),
        sa.Column("pattern_slugs", sa.JSON(), nullable=False),
        sa.Column("build_guide", sa.JSON(), nullable=False),
        sa.Column("connect_plan", sa.JSON(), nullable=False),
        sa.Column("run_profile", sa.JSON(), nullable=False),
        sa.Column("required_skills", sa.JSON(), nullable=False),
        sa.Column("required_metadata_keys", sa.JSON(), nullable=False),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_arch_packages_tenant_slug"),
    )
    op.create_index("ix_architecture_packages_tenant_id", "architecture_packages", ["tenant_id"])
    op.create_index("ix_architecture_packages_slug", "architecture_packages", ["slug"])
    op.create_index("ix_architecture_packages_blueprint_id", "architecture_packages", ["blueprint_id"])

    op.add_column(
        "agents",
        sa.Column(
            "architecture_package_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("architecture_packages.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_agents_architecture_package_id", "agents", ["architecture_package_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_agents_architecture_package_id", table_name="agents")
    op.drop_column("agents", "architecture_package_id")
    op.drop_table("architecture_packages")
    op.drop_table("architecture_patterns")
    op.drop_table("architecture_principles")
