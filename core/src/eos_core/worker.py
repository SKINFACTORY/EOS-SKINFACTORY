from __future__ import annotations

from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from eos_api.models import ActionRequestRecord, ActionStatus, AuditLog
from eos_core.llm import review_execution
from eos_core.settings import CoreSettings, get_core_settings
from eos_core.state import transition
from eos_worker.commands import (
    CommandRejected,
    CommandRequest,
    RiskClass,
    resolve_command,
)


class ActionPipelineFailed(RuntimeError):
    """A sanitized worker failure whose detail is available in audit_logs."""


async def startup(context: dict[str, Any]) -> None:
    settings = get_core_settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    context["settings"] = settings
    context["engine"] = engine
    context["session_factory"] = async_sessionmaker(engine, expire_on_commit=False)


async def shutdown(context: dict[str, Any]) -> None:
    engine = context.get("engine")
    if engine is not None:
        await engine.dispose()


def _append_event(
    session: AsyncSession,
    action: ActionRequestRecord,
    *,
    event_type: str,
    details: dict[str, object],
) -> None:
    session.add(
        AuditLog(
            id=uuid4(),
            action_id=action.id,
            event_type=event_type,
            actor="eos-worker",
            details=details,
        )
    )


async def process_action(context: dict[str, Any], action_id: str) -> None:
    session_factory: async_sessionmaker[AsyncSession] = context["session_factory"]
    settings: CoreSettings = (
        context["settings"] if "settings" in context else get_core_settings()
    )
    action_uuid = UUID(action_id)

    async with session_factory() as session:
        action = await session.scalar(
            select(ActionRequestRecord)
            .where(ActionRequestRecord.id == action_uuid)
            .with_for_update()
        )
        if action is None or action.status != ActionStatus.APPROVED:
            return
        try:
            command = CommandRequest(command=action.command, args=action.arguments)
            risk, _ = resolve_command(command)
            if risk is RiskClass.READ:
                if action.approved_by is not None:
                    raise ActionPipelineFailed(
                        "Safe read action has an invalid approver"
                    )
            elif risk is not RiskClass.WRITE or action.approved_by != "human":
                raise ActionPipelineFailed(
                    "Write action has no recorded human approval"
                )
        except (CommandRejected, ValidationError, ActionPipelineFailed):
            transition(action.status, ActionStatus.FAILED)
            action.status = ActionStatus.FAILED
            _append_event(
                session,
                action,
                event_type="execution.failed",
                details={"stage": "validation_or_approval"},
            )
            await session.commit()
            raise ActionPipelineFailed(
                "Action failed worker validation or approval checks"
            ) from None
        _append_event(
            session,
            action,
            event_type="execution.started",
            details={"command": command.command, "risk_class": risk.value},
        )
        await session.commit()

        try:
            from eos_worker.worker import execute_command

            result = await execute_command(context, command.model_dump())
            output = result.get("output")
            exit_code = result.get("exit_code")
            if not isinstance(output, str) or type(exit_code) is not int:
                raise ActionPipelineFailed(
                    "Sandbox returned invalid execution metadata"
                )
            output_bytes = output.encode()
            output_digest = sha256(output_bytes).hexdigest()
            accepted = await review_execution(
                settings,
                command=command.command,
                risk_class=risk.value,
                exit_code=exit_code,
                output_bytes=len(output_bytes),
                output_sha256=output_digest,
            )
        except Exception:
            transition(action.status, ActionStatus.FAILED)
            action.status = ActionStatus.FAILED
            _append_event(
                session,
                action,
                event_type="execution.failed",
                details={"stage": "worker_or_review"},
            )
            await session.commit()
            raise ActionPipelineFailed("Action execution or review failed") from None

        transition(action.status, ActionStatus.EXECUTED)
        action.status = ActionStatus.EXECUTED
        _append_event(
            session,
            action,
            event_type="execution.reviewed",
            details={
                "review_accepted": accepted,
                "exit_code": exit_code,
                "output_bytes": len(output_bytes),
                "output_sha256": output_digest,
            },
        )
        await session.commit()
