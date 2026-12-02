"""ORM model registry — import all models for metadata discovery."""

from app.models.activity import AgentActivityDaily
from app.models.agent import Agent, AgentVersion
from app.models.approval import ApprovalRequest
from app.models.architecture import (
    ArchitecturePackage,
    ArchitecturePattern,
    ArchitecturePrinciple,
)
from app.models.audit import AuditEvent
from app.models.blueprint import AgentBlueprint
from app.models.connection import PlatformConnection
from app.models.cost import Budget, CostRecord
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.models.execution import AgentExecution, AgentTrace
from app.models.policy import Policy
from app.models.release import Promotion, ReleaseTrain
from app.models.skill import AgentSkill, Skill
from app.models.tenant import Tenant
from app.models.user import User
from app.models.workflow import WorkflowDefinition, WorkflowRun, WorkflowStep

__all__ = [
    "Tenant",
    "User",
    "Agent",
    "AgentVersion",
    "AgentActivityDaily",
    "AgentBlueprint",
    "ArchitecturePrinciple",
    "ArchitecturePattern",
    "ArchitecturePackage",
    "PlatformConnection",
    "EvaluationRun",
    "EvaluationResult",
    "AgentExecution",
    "AgentTrace",
    "AuditEvent",
    "ApprovalRequest",
    "Policy",
    "CostRecord",
    "Budget",
    "ReleaseTrain",
    "Promotion",
    "Skill",
    "AgentSkill",
    "WorkflowDefinition",
    "WorkflowRun",
    "WorkflowStep",
]
