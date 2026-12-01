from eos_api.models import ActionStatus

_ALLOWED_TRANSITIONS = {
    ActionStatus.PENDING_APPROVAL: {
        ActionStatus.APPROVED,
        ActionStatus.REJECTED,
        ActionStatus.FAILED,
    },
    ActionStatus.APPROVED: {ActionStatus.EXECUTED, ActionStatus.FAILED},
    ActionStatus.REJECTED: set(),
    ActionStatus.EXECUTED: set(),
    ActionStatus.FAILED: set(),
}


def transition(current: str, target: ActionStatus) -> None:
    current_status = ActionStatus(current)
    if target not in _ALLOWED_TRANSITIONS[current_status]:
        raise ValueError(f"Invalid action transition: {current_status} -> {target}")
