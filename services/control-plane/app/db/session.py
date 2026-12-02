"""Async SQLAlchemy engine and session factory."""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def _ensure_sqlite_columns(sync_conn) -> None:
    """Add columns create_all skips on existing SQLite tables (local demo DBs)."""
    from sqlalchemy import text

    dialect = sync_conn.dialect.name
    if dialect != "sqlite":
        return

    def cols(table: str) -> set[str]:
        rows = sync_conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
        return {r[1] for r in rows}

    alters: list[tuple[str, str, str]] = [
        ("platform_connections", "last_synced_at", "DATETIME"),
        ("platform_connections", "last_sync_status", "VARCHAR(64)"),
        ("platform_connections", "last_sync_error", "TEXT"),
        ("platform_connections", "synced_agent_count", "INTEGER NOT NULL DEFAULT 0"),
        ("agents", "blueprint_id", "CHAR(32)"),
        ("agents", "architecture_package_id", "CHAR(32)"),
        ("platform_connections", "collect_observability", "BOOLEAN NOT NULL DEFAULT 1"),
    ]
    for table, col, decl in alters:
        existing = cols(table)
        if not existing or col in existing:
            continue
        sync_conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {decl}"))

    # Collapse duplicate (tenant_id, external_id) rows so Sync upsert can work,
    # then enforce the unique identity key. Keep the newest row; CASCADE FKs
    # remove dependent executions/skills/etc. for deleted agents when enabled.
    try:
        sync_conn.execute(text("PRAGMA foreign_keys=ON"))
        sync_conn.execute(
            text(
                """
                DELETE FROM agents
                WHERE external_id IS NOT NULL
                  AND id NOT IN (
                    SELECT id FROM (
                      SELECT id,
                             ROW_NUMBER() OVER (
                               PARTITION BY tenant_id, external_id
                               ORDER BY datetime(updated_at) DESC,
                                        datetime(created_at) DESC,
                                        id DESC
                             ) AS rn
                      FROM agents
                      WHERE external_id IS NOT NULL
                    ) ranked
                    WHERE rn = 1
                  )
                """
            )
        )
    except Exception:  # noqa: BLE001
        # Older SQLite without window functions — best-effort pairwise delete
        try:
            sync_conn.execute(
                text(
                    """
                    DELETE FROM agents
                    WHERE id IN (
                      SELECT a.id FROM agents a
                      INNER JOIN agents b
                        ON a.tenant_id = b.tenant_id
                       AND a.external_id = b.external_id
                       AND a.external_id IS NOT NULL
                       AND (
                         datetime(a.updated_at) < datetime(b.updated_at)
                         OR (
                           datetime(a.updated_at) = datetime(b.updated_at)
                           AND a.id < b.id
                         )
                       )
                    )
                    """
                )
            )
        except Exception:  # noqa: BLE001
            pass
    try:
        sync_conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_agents_tenant_external_id "
                "ON agents (tenant_id, external_id) "
                "WHERE external_id IS NOT NULL"
            )
        )
    except Exception:  # noqa: BLE001
        pass
    try:
        sync_conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_agents_blueprint_id ON agents (blueprint_id)")
        )
    except Exception:  # noqa: BLE001
        pass
    try:
        sync_conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_agents_architecture_package_id "
                "ON agents (architecture_package_id)"
            )
        )
    except Exception:  # noqa: BLE001
        pass


async def init_db() -> None:
    """Fallback create_all for demo environments when migrations are not applied."""
    from app.db.base import Base
    import app.models  # noqa: F401 — register models

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_ensure_sqlite_columns)
