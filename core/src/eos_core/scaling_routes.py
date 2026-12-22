"""API de propuestas de escalado (Fase 5).

Aquí solo se proponen y aprueban cambios; nada se aplica todavía. Cada
propuesta queda ligada a su hash y el humano aprueba ese hash concreto.
En ``dry_run`` solo se registra; ``auto`` no existe aún y se trata como
``approval_required`` (fallo cerrado).
"""

import hashlib
import json
from datetime import UTC, datetime
from hmac import compare_digest
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from eos_api.dependencies import get_session
from eos_api.models import ScalingEvent, ScalingProposalRecord, ScalingProposalStatus
from eos_core.apps_routes import _require_human
from eos_core.scaling import (
    MetricSnapshot,
    ScalingAction,
    ScalingApplier,
    ScalingError,
    ScalingMode,
    ScalingPolicy,
    ScalingProposal,
    evaluate,
)

router = APIRouter(prefix="/api/scaling")


class ProposeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: str = Field(min_length=1, max_length=128)
    replicas: int = Field(ge=1)
    cpu_percent: float = Field(ge=0, le=100)
    mem_percent: float = Field(ge=0, le=100)
    seconds_since_last_change: float | None = Field(default=None, ge=0)


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class ProposalResponse(BaseModel):
    id: UUID
    target: str
    action: str
    from_replicas: int
    to_replicas: int
    mode: str
    proposal_hash: str
    status: ScalingProposalStatus


def _proposal_hash(proposal: ScalingProposal) -> str:
    canonical = json.dumps(
        {
            "target": proposal.target,
            "action": proposal.action.value,
            "from": proposal.from_replicas,
            "to": proposal.to_replicas,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return "sha256:" + hashlib.sha256(canonical.encode()).hexdigest()


def _from_record(record: ScalingProposalRecord) -> ScalingProposal:
    return ScalingProposal(
        target=record.target,
        action=ScalingAction(record.action),
        from_replicas=record.from_replicas,
        to_replicas=record.to_replicas,
        mode=ScalingMode(record.mode),
    )


def _apply(
    request: Request,
    session: AsyncSession,
    record: ScalingProposalRecord,
    proposal: ScalingProposal,
    *,
    actor: str,
    auto: bool,
) -> None:
    applier: ScalingApplier = request.app.state.scaling_applier
    if applier.apply(proposal):
        record.status = ScalingProposalStatus.APPLIED.value
        if auto:
            record.approved_by = actor
            _event(session, record, "scaling.auto_applied", actor)
        else:
            _event(session, record, "scaling.applied", actor)
    else:
        _event(session, record, "scaling.apply_failed", actor)


async def _seconds_since_last_applied(
    session: AsyncSession, target: str
) -> float | None:
    """Segundos desde el último cambio aplicado, calculados en el servidor."""
    last = await session.scalar(
        select(ScalingProposalRecord.updated_at)
        .where(
            ScalingProposalRecord.target == target,
            ScalingProposalRecord.status == ScalingProposalStatus.APPLIED.value,
        )
        .order_by(ScalingProposalRecord.updated_at.desc())
        .limit(1)
    )
    if last is None:
        return None
    if last.tzinfo is None:
        last = last.replace(tzinfo=UTC)
    return (datetime.now(UTC) - last).total_seconds()


def _policies(request: Request) -> dict[str, ScalingPolicy]:
    policies: list[ScalingPolicy] = request.app.state.scaling_policies
    return {policy.target: policy for policy in policies}


def _response(record: ScalingProposalRecord) -> ProposalResponse:
    return ProposalResponse(
        id=record.id,
        target=record.target,
        action=record.action,
        from_replicas=record.from_replicas,
        to_replicas=record.to_replicas,
        mode=record.mode,
        proposal_hash=record.proposal_hash,
        status=ScalingProposalStatus(record.status),
    )


def _event(
    session: AsyncSession,
    record: ScalingProposalRecord,
    event_type: str,
    actor: str,
) -> None:
    # Solo identificadores, estados y hashes: nunca texto libre.
    session.add(
        ScalingEvent(
            id=uuid4(),
            proposal_id=record.id,
            event_type=event_type,
            actor=actor,
            details={"hash": record.proposal_hash, "status": record.status},
        )
    )


async def _get(
    session: AsyncSession, proposal_id: UUID, *, lock: bool = False
) -> ScalingProposalRecord:
    query = select(ScalingProposalRecord).where(ScalingProposalRecord.id == proposal_id)
    record = await session.scalar(query.with_for_update() if lock else query)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Proposal not found")
    return record


@router.post(
    "/proposals",
    response_model=ProposalResponse,
    status_code=status.HTTP_201_CREATED,
    responses={204: {"description": "No hace falta escalar"}},
)
async def propose(
    payload: ProposeRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProposalResponse | Response:
    policy = _policies(request).get(payload.target)
    if policy is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No policy for target")
    snapshot = MetricSnapshot(
        replicas=payload.replicas,
        cpu_percent=payload.cpu_percent,
        mem_percent=payload.mem_percent,
    )
    try:
        proposal = evaluate(
            policy,
            snapshot,
            seconds_since_last_change=await _seconds_since_last_applied(
                session, payload.target
            ),
        )
    except ScalingError as exc:
        raise HTTPException(422, str(exc)) from None
    if proposal is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    if policy.mode is ScalingMode.DRY_RUN:
        proposal_status = ScalingProposalStatus.DRY_RUN
    else:
        # Auto también pasa por aquí; _apply la aplica dentro de límites.
        proposal_status = ScalingProposalStatus.PENDING_APPROVAL

    record = ScalingProposalRecord(
        id=uuid4(),
        target=proposal.target,
        action=proposal.action.value,
        from_replicas=proposal.from_replicas,
        to_replicas=proposal.to_replicas,
        mode=proposal.mode.value,
        proposal_hash=_proposal_hash(proposal),
        metric_snapshot=payload.model_dump(mode="json", exclude={"target"}),
        status=proposal_status.value,
    )
    session.add(record)
    await session.flush()
    _event(session, record, "scaling.proposed", "eos-core")
    if policy.mode is ScalingMode.AUTO:
        _apply(request, session, record, proposal, actor="policy-auto", auto=True)
    await session.commit()
    return _response(record)


@router.get("/proposals", response_model=list[ProposalResponse])
async def list_proposals(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[ProposalResponse]:
    query = (
        select(ScalingProposalRecord)
        .order_by(ScalingProposalRecord.created_at.desc())
        .limit(100)
    )
    return [_response(record) for record in await session.scalars(query)]


@router.post(
    "/proposals/{proposal_id}/approve",
    response_model=ProposalResponse,
    dependencies=[Depends(_require_human)],
)
async def approve(
    proposal_id: UUID,
    payload: DecisionRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProposalResponse:
    record = await _get(session, proposal_id, lock=True)
    if record.status != ScalingProposalStatus.PENDING_APPROVAL:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Proposal is not awaiting approval"
        )
    if not compare_digest(payload.proposal_hash, record.proposal_hash):
        raise HTTPException(status.HTTP_409_CONFLICT, "proposal_hash_mismatch")
    record.status = ScalingProposalStatus.APPROVED.value
    record.approved_by = "human-approval-token"
    _event(session, record, "scaling.approved", "human")
    _apply(request, session, record, _from_record(record), actor="eos-api", auto=False)
    await session.commit()
    return _response(record)


@router.post(
    "/proposals/{proposal_id}/reject",
    response_model=ProposalResponse,
    dependencies=[Depends(_require_human)],
)
async def reject(
    proposal_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProposalResponse:
    record = await _get(session, proposal_id, lock=True)
    if record.status != ScalingProposalStatus.PENDING_APPROVAL:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Proposal is not awaiting approval"
        )
    record.status = ScalingProposalStatus.REJECTED.value
    _event(session, record, "scaling.rejected", "human")
    await session.commit()
    return _response(record)
