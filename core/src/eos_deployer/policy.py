"""Reglas que se comprueban antes de tocar Docker."""

from enum import StrEnum

from eos_core.apps.manifest import DeploymentManifest


class DeploymentState(StrEnum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    BUILDING = "BUILDING"
    STARTING = "STARTING"
    LIVE = "LIVE"
    FAILED = "FAILED"
    ROLLED_BACK = "ROLLED_BACK"
    STOPPED = "STOPPED"


_TRANSITIONS: dict[DeploymentState, frozenset[DeploymentState]] = {
    DeploymentState.PENDING_APPROVAL: frozenset(
        {DeploymentState.APPROVED, DeploymentState.STOPPED}
    ),
    DeploymentState.APPROVED: frozenset(
        {DeploymentState.BUILDING, DeploymentState.FAILED, DeploymentState.STOPPED}
    ),
    DeploymentState.BUILDING: frozenset(
        {DeploymentState.STARTING, DeploymentState.FAILED}
    ),
    DeploymentState.STARTING: frozenset({DeploymentState.LIVE, DeploymentState.FAILED}),
    DeploymentState.LIVE: frozenset(
        {DeploymentState.ROLLED_BACK, DeploymentState.STOPPED}
    ),
    DeploymentState.FAILED: frozenset(),
    DeploymentState.ROLLED_BACK: frozenset(),
    DeploymentState.STOPPED: frozenset(),
}


class PolicyError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def check_transition(current: DeploymentState, new: DeploymentState) -> None:
    if new not in _TRANSITIONS[current]:
        raise PolicyError("invalid_transition")


def check_approval(manifest: DeploymentManifest, approved_hash: str | None) -> None:
    """El hash actual del manifiesto debe ser el que aprobó el humano."""
    if approved_hash is None:
        raise PolicyError("not_approved")
    if manifest.manifest_hash() != approved_hash:
        raise PolicyError("manifest_changed_after_approval")


def check_memory_budget(
    manifest: DeploymentManifest, running_mb: int, max_total_mb: int
) -> None:
    if running_mb + manifest.resources.memory_mb > max_total_mb:
        raise PolicyError("memory_budget_exceeded")
