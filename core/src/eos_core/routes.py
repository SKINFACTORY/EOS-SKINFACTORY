from collections.abc import Awaitable, Callable
from hashlib import sha256
from hmac import compare_digest
from typing import Annotated
from uuid import UUID, uuid4

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from eos_api.dependencies import get_session
from eos_api.models import (
    ActionRequestRecord,
    ActionRisk,
    ActionStatus,
    AuditLog,
)
from eos_core.llm import ModelUnavailableError
from eos_core.queue import ACTION_QUEUE_NAME
from eos_core.schemas import ActionResponse, PlannedCommand, PlanRequest
from eos_core.settings import CoreSettings
from eos_core.state import transition
from eos_worker.commands import (
    CommandRejected,
    CommandRequest,
    RiskClass,
    classify_command,
    resolve_command,
)

router = APIRouter(prefix="/api/actions")
Planner = Callable[[CoreSettings, str], Awaitable[PlannedCommand]]


def _response(action: ActionRequestRecord) -> ActionResponse:
    return ActionResponse(
        id=action.id,
        command=action.command,
        risk_class=ActionRisk(action.risk_class),
        status=ActionStatus(action.status),
        approval_required=action.status == ActionStatus.PENDING_APPROVAL,
    )


def _audit(
    session: AsyncSession,
    *,
    action: ActionRequestRecord,
    event_type: str,
    actor: str,
    details: dict[str, object],
) -> None:
    session.add(
        AuditLog(
            id=uuid4(),
            action_id=action.id,
            event_type=event_type,
            actor=actor,
            details=details,
        )
    )


async def _enqueue_action(
    request: Request,
    session: AsyncSession,
    action: ActionRequestRecord,
) -> None:
    queue: ArqRedis = request.app.state.queue
    try:
        await queue.enqueue_job(
            "process_action",
            str(action.id),
            _job_id=f"action-{action.id}",
            _queue_name=ACTION_QUEUE_NAME,
        )
    except Exception:
        transition(action.status, ActionStatus.FAILED)
        action.status = ActionStatus.FAILED
        _audit(
            session,
            action=action,
            event_type="queue.failed",
            actor="eos-core",
            details={"stage": "enqueue"},
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Action could not be queued",
        ) from None


@router.post("", response_model=ActionResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_action(
    payload: PlanRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ActionResponse:
    settings: CoreSettings = request.app.state.settings
    planner: Planner = request.app.state.planner
    try:
        plan = await planner(settings, payload.intent)
        command_request = CommandRequest(command=plan.command, args=plan.args)
    except ModelUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="EOS Core could not produce a valid plan",
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="EOS Core returned an invalid plan",
        ) from error

    try:
        risk = classify_command(command_request.command)
    except CommandRejected as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="EOS Core proposed an unsupported action",
        ) from error
    if risk not in {RiskClass.DESTRUCTIVE, RiskClass.PRIVILEGED}:
        try:
            resolve_command(command_request)
        except CommandRejected as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="EOS Core proposed an invalid workspace action",
            ) from error

    requires_approval = risk is not RiskClass.READ
    status_value = (
        ActionStatus.PENDING_APPROVAL if requires_approval else ActionStatus.APPROVED
    )
    if risk in {RiskClass.DESTRUCTIVE, RiskClass.PRIVILEGED}:
        status_value = ActionStatus.REJECTED

    action = ActionRequestRecord(
        id=uuid4(),
        command=plan.command,
        arguments=plan.args,
        risk_class=risk.value,
        status=status_value.value,
    )
    session.add(action)
    _audit(
        session,
        action=action,
        event_type=(
            "policy.rejected"
            if status_value is ActionStatus.REJECTED
            else (
                "action.auto_approved"
                if status_value is ActionStatus.APPROVED
                else "action.requested"
            )
        ),
        actor=("risk-policy" if status_value is ActionStatus.APPROVED else "eos-core"),
        details={
            "command": action.command,
            "risk_class": action.risk_class,
            "status": action.status,
            "intent_sha256": sha256(payload.intent.encode()).hexdigest(),
            "intent_bytes": len(payload.intent.encode()),
        },
    )
    await session.commit()

    if status_value is ActionStatus.REJECTED:
        return _response(action)
    if status_value is ActionStatus.APPROVED:
        await _enqueue_action(request, session, action)
    return _response(action)


def _verify_approval(settings: CoreSettings, token: str | None) -> None:
    if token is None or not compare_digest(
        token, settings.approval_token.get_secret_value()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Human approval credentials are required",
        )


@router.post("/{action_id}/approve", response_model=ActionResponse)
async def approve_action(
    action_id: UUID,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    approval_token: Annotated[str | None, Header(alias="X-EOS-Approval-Token")] = None,
) -> ActionResponse:
    settings: CoreSettings = request.app.state.settings
    _verify_approval(settings, approval_token)
    action = await session.get(ActionRequestRecord, action_id, with_for_update=True)
    if action is None:
        raise HTTPException(status_code=404, detail="Action not found")
    if action.status != ActionStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=409, detail="Action is not awaiting approval")
    if action.risk_class != ActionRisk.WRITE:
        raise HTTPException(
            status_code=409,
            detail="This action class has no approved execution validator",
        )

    transition(action.status, ActionStatus.APPROVED)
    action.status = ActionStatus.APPROVED
    action.approved_by = "human"
    _audit(
        session,
        action=action,
        event_type="action.approved",
        actor="human",
        details={"risk_class": action.risk_class},
    )
    await session.commit()
    await _enqueue_action(request, session, action)
    return _response(action)


@router.post("/{action_id}/reject", response_model=ActionResponse)
async def reject_action(
    action_id: UUID,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    approval_token: Annotated[str | None, Header(alias="X-EOS-Approval-Token")] = None,
) -> ActionResponse:
    settings: CoreSettings = request.app.state.settings
    _verify_approval(settings, approval_token)
    action = await session.get(ActionRequestRecord, action_id, with_for_update=True)
    if action is None:
        raise HTTPException(status_code=404, detail="Action not found")
    if action.status != ActionStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=409, detail="Action is not awaiting approval")

    transition(action.status, ActionStatus.REJECTED)
    action.status = ActionStatus.REJECTED
    _audit(
        session,
        action=action,
        event_type="action.rejected",
        actor="human",
        details={"risk_class": action.risk_class},
    )
    await session.commit()
    return _response(action)


@router.get("/{action_id}", response_model=ActionResponse)
async def get_action(
    action_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ActionResponse:
    action = await session.get(ActionRequestRecord, action_id)
    if action is None:
        raise HTTPException(status_code=404, detail="Action not found")
    return _response(action)
