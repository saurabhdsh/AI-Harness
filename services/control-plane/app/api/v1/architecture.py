"""Applied Architecture Studio API."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.core.deps import AuthUser, DbSession
from app.schemas.architecture import (
    AgentConformanceReport,
    ArchitectureOverview,
    AttachPackageRequest,
    EstateConformanceSummary,
    InvariantCatalog,
    PackageCreate,
    PackageOut,
    PackageUpdate,
    PatternOut,
    PrincipleOut,
    SeedResult,
)
from app.schemas.agent import AgentOut
from app.services import architecture as architecture_service

router = APIRouter()


@router.get("/overview", response_model=ArchitectureOverview)
async def overview(db: DbSession, user: AuthUser) -> ArchitectureOverview:
    return await architecture_service.architecture_overview(db, tenant_id=user.tenant_id)


@router.get(
    "/invariants",
    response_model=InvariantCatalog,
    summary="Invariant Governance Model — common controls for every agent",
)
async def list_invariants(db: DbSession, user: AuthUser) -> InvariantCatalog:
    """Tool-agnostic control floor (enabled controls only). Edit in Governance Center."""
    return await architecture_service.invariant_catalog(db, tenant_id=user.tenant_id)


@router.post("/seed", response_model=SeedResult)
async def seed_catalog(db: DbSession, user: AuthUser) -> SeedResult:
    return await architecture_service.ensure_architecture_catalog(db, user.tenant_id)


@router.get("/principles", response_model=list[PrincipleOut])
async def list_principles(db: DbSession, user: AuthUser) -> list[PrincipleOut]:
    rows = await architecture_service.list_principles(db, tenant_id=user.tenant_id)
    return [PrincipleOut.model_validate(r) for r in rows]


@router.get("/patterns", response_model=list[PatternOut])
async def list_patterns(db: DbSession, user: AuthUser) -> list[PatternOut]:
    rows = await architecture_service.list_patterns(db, tenant_id=user.tenant_id)
    return [PatternOut.model_validate(r) for r in rows]


@router.get("/packages", response_model=list[PackageOut])
async def list_packages(
    db: DbSession, user: AuthUser, active_only: bool = False
) -> list[PackageOut]:
    rows = await architecture_service.list_packages(
        db, tenant_id=user.tenant_id, active_only=active_only
    )
    return [PackageOut.model_validate(r) for r in rows]


@router.post("/packages", response_model=PackageOut, status_code=status.HTTP_201_CREATED)
async def create_package(
    body: PackageCreate, db: DbSession, user: AuthUser
) -> PackageOut:
    try:
        pkg = await architecture_service.create_package(
            db,
            tenant_id=user.tenant_id,
            data=body,
            actor_id=user.user_id,
            actor_email=user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return PackageOut.model_validate(pkg)


@router.get("/packages/{package_id}", response_model=PackageOut)
async def get_package(package_id: UUID, db: DbSession, user: AuthUser) -> PackageOut:
    try:
        pkg = await architecture_service.get_package(
            db, tenant_id=user.tenant_id, package_id=package_id
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return PackageOut.model_validate(pkg)


@router.patch("/packages/{package_id}", response_model=PackageOut)
async def update_package(
    package_id: UUID, body: PackageUpdate, db: DbSession, user: AuthUser
) -> PackageOut:
    try:
        pkg = await architecture_service.update_package(
            db, tenant_id=user.tenant_id, package_id=package_id, data=body
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await db.refresh(pkg)
    return PackageOut.model_validate(pkg)


@router.get("/conformance", response_model=EstateConformanceSummary)
async def estate_conformance(db: DbSession, user: AuthUser) -> EstateConformanceSummary:
    return await architecture_service.estate_conformance(db, tenant_id=user.tenant_id)


@router.get("/conformance/agents/{agent_id}", response_model=AgentConformanceReport)
async def agent_conformance(
    agent_id: UUID, db: DbSession, user: AuthUser
) -> AgentConformanceReport:
    try:
        return await architecture_service.agent_conformance(
            db, tenant_id=user.tenant_id, agent_id=agent_id
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/agents/{agent_id}/attach", response_model=AgentOut)
async def attach_package(
    agent_id: UUID, body: AttachPackageRequest, db: DbSession, user: AuthUser
) -> AgentOut:
    try:
        agent = await architecture_service.attach_package_to_agent(
            db, tenant_id=user.tenant_id, agent_id=agent_id, body=body
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await db.refresh(agent)
    return AgentOut.model_validate(agent)
