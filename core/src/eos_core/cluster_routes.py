"""API de trabajos de clúster (Fase 4): propuesta, aprobación por hash y seguimiento.

El humano aprueba un trabajo concreto (su hash). eos-core solo habla con un
``ClusterBackend``; hoy es el simulador, nunca un clúster real.
"""

from hmac import compare_digest
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from eos_api.dependencies import get_session
from eos_api.models import ClusterEvent, ClusterJobRecord, ClusterJobStatus
from eos_core.apps_routes import _require_human
from eos_core.cluster import ClusterBackend, ClusterError, ClusterJob, JobStatus

router = APIRouter(prefix="/api/cluster/jobs")

_FROM_BACKEND = {
    "queued": ClusterJobStatus.QUEUED,
    "running": ClusterJobStatus.RUNNING,
    "succeeded": ClusterJobStatus.SUCCEEDED,
    "failed": ClusterJobStatus.FAILED,
    "cancelled": ClusterJobStatus.CANCELLED,
}
_FINAL = frozenset(
    {
        ClusterJobStatus.SUCCEEDED,
        ClusterJobStatus.FAILED,
        ClusterJobStatus.CANCELLED,
    }
)


class ApproveJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class JobResponse(BaseModel):
    id: UUID
    job_id: str
    kind: str
    status: ClusterJobStatus
    job_hash: str
    detail: str | None = None


def _response(record: ClusterJobRecord) -> JobResponse:
    return JobResponse(
        id=record.id,
        job_id=record.job_id,
        kind=record.kind,
        status=ClusterJobStatus(record.status),
        job_hash=record.job_hash,
        detail=record.detail,
    )


def _event(
    session: AsyncSession,
    record: ClusterJobRecord,
    event_type: str,
    actor: str,
    **details: object,
) -> None:
    # Solo identificadores, estados, hash y códigos: nunca rutas ni datos del trabajo.
    session.add(
        ClusterEvent(
            id=uuid4(),
            job_record_id=record.id,
            event_type=event_type,
            actor=actor,
            details={"job_id": record.job_id, "hash": record.job_hash, **details},
        )
    )


def _backend(request: Request) -> ClusterBackend:
    backend: ClusterBackend | None = request.app.state.cluster_backend
    if backend is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Cluster backend is not configured"
        )
    return backend


def _apply(record: ClusterJobRecord, backend_status: JobStatus) -> None:
    record.status = _FROM_BACKEND[backend_status.state.value].value
    record.detail = backend_status.detail or None


async def _get(
    session: AsyncSession, job_id: str, *, lock: bool = False
) -> ClusterJobRecord:
    query = select(ClusterJobRecord).where(ClusterJobRecord.job_id == job_id)
    record = await session.scalar(query.with_for_update() if lock else query)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return record


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def propose_job(
    payload: ClusterJob,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> JobResponse:
    record = ClusterJobRecord(
        id=uuid4(),
        job_id=payload.job_id,
        kind=payload.kind,
        spec=payload.model_dump(mode="json"),
        job_hash=payload.job_hash(),
        status=ClusterJobStatus.PENDING_APPROVAL.value,
    )
    session.add(record)
    try:
        await session.flush()
        _event(session, record, "job.proposed", "eos-core")
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Job id already exists") from None
    return _response(record)


@router.get("", response_model=list[JobResponse])
async def list_jobs(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[JobResponse]:
    query = (
        select(ClusterJobRecord).order_by(ClusterJobRecord.created_at.desc()).limit(100)
    )
    return [_response(record) for record in await session.scalars(query)]


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str, session: Annotated[AsyncSession, Depends(get_session)]
) -> JobResponse:
    return _response(await _get(session, job_id))


@router.post(
    "/{job_id}/approve",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_require_human)],
)
async def approve_job(
    job_id: str,
    payload: ApproveJobRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> JobResponse:
    backend = _backend(request)
    record = await _get(session, job_id, lock=True)
    if record.status != ClusterJobStatus.PENDING_APPROVAL:
        raise HTTPException(status.HTTP_409_CONFLICT, "Job is not awaiting approval")
    # La aprobación está ligada al hash que vio el humano.
    if not compare_digest(payload.job_hash, record.job_hash):
        raise HTTPException(status.HTTP_409_CONFLICT, "job_hash_mismatch")
    record.approved_by = "human-approval-token"
    _event(session, record, "job.approved", "human")
    try:
        _apply(
            record,
            backend.submit(
                ClusterJob.model_validate(record.spec), approved_hash=payload.job_hash
            ),
        )
    except ClusterError as exc:
        record.status = ClusterJobStatus.FAILED.value
        record.detail = str(exc)[:64]
    _event(session, record, "job.submitted", "eos-core", status=record.status)
    await session.commit()
    return _response(record)


@router.post("/{job_id}/sync", response_model=JobResponse)
async def sync_job(
    job_id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> JobResponse:
    backend = _backend(request)
    record = await _get(session, job_id, lock=True)
    if ClusterJobStatus(record.status) in _FINAL | {ClusterJobStatus.PENDING_APPROVAL}:
        return _response(record)
    previous = record.status
    try:
        _apply(record, backend.status(job_id))
    except ClusterError as exc:
        record.status = ClusterJobStatus.FAILED.value
        record.detail = str(exc)[:64]
    if record.status != previous:
        _event(session, record, "job.status", "eos-core", status=record.status)
    await session.commit()
    return _response(record)


@router.post(
    "/{job_id}/cancel",
    response_model=JobResponse,
    dependencies=[Depends(_require_human)],
)
async def cancel_job(
    job_id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> JobResponse:
    record = await _get(session, job_id, lock=True)
    current = ClusterJobStatus(record.status)
    if current in _FINAL:
        return _response(record)
    if current is ClusterJobStatus.PENDING_APPROVAL:
        record.status = ClusterJobStatus.CANCELLED.value
    else:
        try:
            _apply(record, _backend(request).cancel(job_id))
        except ClusterError as exc:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY, "Cluster backend error"
            ) from exc
    _event(session, record, "job.cancelled_by_human", "human", status=record.status)
    await session.commit()
    return _response(record)
