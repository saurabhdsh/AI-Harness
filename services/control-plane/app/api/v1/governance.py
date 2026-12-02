"""Governance Center API — editable invariants and guardrails."""

from fastapi import APIRouter

from app.core.deps import AuthUser, DbSession
from app.schemas.governance import InvariantPolicyOut, InvariantPolicyUpdate
from app.services import governance as governance_service

router = APIRouter()


@router.get(
    "/invariants",
    response_model=InvariantPolicyOut,
    summary="Get editable Invariant Governance Model (controls + guardrails)",
)
async def get_invariants(db: DbSession, user: AuthUser) -> InvariantPolicyOut:
    return await governance_service.get_invariant_policy(db, tenant_id=user.tenant_id)


@router.put(
    "/invariants",
    response_model=InvariantPolicyOut,
    summary="Update invariant controls and guardrails",
)
async def put_invariants(
    body: InvariantPolicyUpdate, db: DbSession, user: AuthUser
) -> InvariantPolicyOut:
    return await governance_service.update_invariant_policy(
        db,
        tenant_id=user.tenant_id,
        body=body,
        actor_id=user.user_id,
        actor_email=user.email,
    )
