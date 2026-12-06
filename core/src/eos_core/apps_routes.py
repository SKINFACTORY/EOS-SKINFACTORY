"""API de apps generadas (Fase 3): propuesta, aprobación por hash, despliegue, rollback.

El humano aprueba un manifiesto concreto (su hash). eos-core nunca toca Docker:
delega en eos-deployer, que vuelve a comprobar el hash.
"""

from collections.abc import Mapping
from hmac import compare_digest
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Request,
    status,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from eos_api.dependencies import get_session
from eos_api.models import AppEvent, AppRelease, ReleaseStatus
from eos_core.apps.manifest import (
    MAX_EXTRA_REQUIREMENTS,
    DeploymentManifest,
    ExtraRequirement,
)
from eos_core.apps.templates import load_template, manifest_from_template, source_hash
from eos_core.settings import CoreSettings

router = APIRouter(prefix="/api/apps")


class CreateAppRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template: str = Field(pattern=r"^[a-z][a-z0-9-]{1,38}$")
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]{1,38}[a-z0-9]$")
    params: dict[str, str] = Field(default_factory=dict, max_length=8)
    extra_requirements: list[ExtraRequirement] = Field(
        default_factory=list, max_length=MAX_EXTRA_REQUIREMENTS
    )
    database: Literal["none", "postgres"] = "none"


class ApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class ReleaseResponse(BaseModel):
    id: UUID
    slug: str
    version: int
    template: str
    status: ReleaseStatus
    manifest_hash: str
    error_code: str | None = None
    manifest: dict[str, Any] | None = None


def _response(release: AppRelease, *, manifest: bool = False) -> ReleaseResponse:
    return ReleaseResponse(
        id=release.id,
        slug=release.slug,
        version=release.version,
        template=release.template,
        status=ReleaseStatus(release.status),
        manifest_hash=release.manifest_hash,
        error_code=release.error_code,
        manifest=dict(release.manifest) if manifest else None,
    )


def _event(
    session: AsyncSession,
    release: AppRelease,
    event_type: str,
    actor: str,
    **details: object,
) -> None:
    # Solo slug, versión, estados, hash y códigos: nunca el contenido de la app.
    session.add(
        AppEvent(
            id=uuid4(),
            release_id=release.id,
            event_type=event_type,
            actor=actor,
            details={
                "slug": release.slug,
                "version": release.version,
                "hash": release.manifest_hash,
                **details,
            },
        )
    )


def _require_human(
    request: Request,
    token: Annotated[str | None, Header(alias="X-EOS-Approval-Token")] = None,
) -> None:
    settings: CoreSettings = request.app.state.settings
    if token is None or not compare_digest(
        token, settings.approval_token.get_secret_value()
    ):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Human approval credentials are required"
        )


def _require_deployer(settings: CoreSettings) -> None:
    if not settings.deployer_url or not settings.deployer_token.get_secret_value():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Deployer is not configured"
        )


@router.post("", response_model=ReleaseResponse, status_code=status.HTTP_201_CREATED)
async def propose_app(
    payload: CreateAppRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ReleaseResponse:
    settings: CoreSettings = request.app.state.settings
    source = Path(settings.templates_dir) / payload.template
    try:
        spec = load_template(source)
        version = (
            await session.scalar(
                select(func.max(AppRelease.version)).where(
                    AppRelease.slug == payload.slug
                )
            )
            or 0
        ) + 1
        manifest = manifest_from_template(
            spec,
            slug=payload.slug,
            version=version,
            domain=settings.apps_domain,
            source=source_hash(source),
            params=payload.params,
            extra_requirements=payload.extra_requirements,
            database=payload.database,
        )
    except (OSError, FileNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown template") from None
    except (ValueError, ValidationError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid app parameters"
        ) from None

    release = AppRelease(
        id=uuid4(),
        slug=manifest.slug,
        version=manifest.version,
        template=manifest.template,
        manifest=manifest.model_dump(mode="json"),
        manifest_hash=manifest.manifest_hash(),
        status=ReleaseStatus.PENDING_APPROVAL.value,
    )
    session.add(release)
    await session.flush()
    _event(session, release, "release.proposed", "eos-core")
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Another release was proposed first"
        ) from None
    return _response(release, manifest=True)


@router.get("", response_model=list[ReleaseResponse])
async def list_releases(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[ReleaseResponse]:
    rows = await session.scalars(
        select(AppRelease).order_by(AppRelease.created_at.desc()).limit(100)
    )
    return [_response(row) for row in rows]


@router.get("/releases/{release_id}", response_model=ReleaseResponse)
async def get_release(
    release_id: UUID, session: Annotated[AsyncSession, Depends(get_session)]
) -> ReleaseResponse:
    release = await session.get(AppRelease, release_id)
    if release is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Release not found")
    return _response(release, manifest=True)


@router.post(
    "/releases/{release_id}/approve",
    response_model=ReleaseResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_require_human)],
)
async def approve_release(
    release_id: UUID,
    payload: ApproveRequest,
    request: Request,
    background: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ReleaseResponse:
    settings: CoreSettings = request.app.state.settings
    _require_deployer(settings)
    release = await session.get(AppRelease, release_id, with_for_update=True)
    if release is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Release not found")
    if release.status != ReleaseStatus.PENDING_APPROVAL:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Release is not awaiting approval"
        )
    # La aprobación está ligada al hash que vio el humano.
    if not compare_digest(payload.manifest_hash, release.manifest_hash):
        raise HTTPException(status.HTTP_409_CONFLICT, "manifest_hash_mismatch")
    release.status = ReleaseStatus.DEPLOYING.value
    release.approved_by = "human-approval-token"
    _event(session, release, "release.approved", "human", status="DEPLOYING")
    await session.commit()
    background.add_task(_deploy, request.app, release.id, None)
    return _response(release)


@router.post(
    "/{slug}/rollback",
    response_model=ReleaseResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_require_human)],
)
async def rollback_app(
    slug: str,
    request: Request,
    background: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ReleaseResponse:
    settings: CoreSettings = request.app.state.settings
    _require_deployer(settings)
    live = await session.scalar(
        select(AppRelease)
        .where(AppRelease.slug == slug, AppRelease.status == ReleaseStatus.LIVE.value)
        .with_for_update()
    )
    if live is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "App has no live release")
    target = await session.scalar(
        select(AppRelease)
        .where(
            AppRelease.slug == slug,
            AppRelease.status == ReleaseStatus.SUPERSEDED.value,
            AppRelease.version < live.version,
        )
        .order_by(AppRelease.version.desc())
        .limit(1)
        .with_for_update()
    )
    if target is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "No previous release to restore")
    target.status = ReleaseStatus.DEPLOYING.value
    _event(
        session,
        target,
        "release.rollback_requested",
        "human",
        replaces_version=live.version,
    )
    await session.commit()
    background.add_task(_deploy, request.app, target.id, live.id)
    return _response(target)


@router.post(
    "/{slug}/retire",
    response_model=ReleaseResponse,
    dependencies=[Depends(_require_human)],
)
async def retire_app(
    slug: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ReleaseResponse:
    """Retira la app: quita contenedores y ruta; los volúmenes se conservan."""
    settings: CoreSettings = request.app.state.settings
    _require_deployer(settings)
    client: httpx.AsyncClient = request.app.state.deployer_client
    live = await session.scalar(
        select(AppRelease)
        .where(AppRelease.slug == slug, AppRelease.status == ReleaseStatus.LIVE.value)
        .with_for_update()
    )
    if live is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "App has no live release")
    try:
        response = await client.delete(
            f"{settings.deployer_url.rstrip('/')}/deployments/{slug}",
            headers={
                "X-EOS-Deployer-Token": settings.deployer_token.get_secret_value()
            },
        )
        response.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Deployer request failed"
        ) from None
    live.status = ReleaseStatus.RETIRED.value
    _event(session, live, "release.retired_by_human", "human", status="RETIRED")
    await session.commit()
    return _response(live)


async def _deploy(app: Any, release_id: UUID, replaces: UUID | None) -> None:
    """Llama a eos-deployer y registra el resultado; nunca guarda errores en claro."""
    settings: CoreSettings = app.state.settings
    client: httpx.AsyncClient = app.state.deployer_client
    factory: async_sessionmaker[AsyncSession] = app.state.session_factory
    async with factory() as session:
        release = await session.get(AppRelease, release_id, with_for_update=True)
        if release is None:
            return
        manifest = DeploymentManifest.model_validate(release.manifest, strict=False)
        outcome = await _call_deployer(
            client, settings, manifest, release.manifest_hash
        )
        if outcome.get("state") == "LIVE":
            await _promote(session, release, replaces)
        else:
            release.status = (
                ReleaseStatus.SUPERSEDED.value
                if replaces
                else ReleaseStatus.FAILED.value
            )
            release.error_code = str(outcome.get("error_code") or "deployer_error")
            _event(
                session,
                release,
                "release.failed",
                "eos-deployer",
                error=release.error_code,
            )
        await session.commit()


async def _promote(
    session: AsyncSession,
    release: AppRelease,
    replaces: UUID | None,
) -> None:
    others = await session.scalars(
        select(AppRelease).where(
            AppRelease.slug == release.slug,
            AppRelease.status == ReleaseStatus.LIVE.value,
            AppRelease.id != release.id,
        )
    )
    for other in others:
        other.status = (
            ReleaseStatus.ROLLED_BACK.value
            if replaces and other.id == replaces
            else ReleaseStatus.SUPERSEDED.value
        )
        _event(session, other, "release.retired", "eos-core", status=other.status)
    release.status = ReleaseStatus.LIVE.value
    release.error_code = None
    _event(session, release, "release.live", "eos-deployer", status="LIVE")


async def _call_deployer(
    client: httpx.AsyncClient,
    settings: CoreSettings,
    manifest: DeploymentManifest,
    approved_hash: str,
) -> Mapping[str, object]:
    try:
        response = await client.post(
            f"{settings.deployer_url.rstrip('/')}/deployments",
            json={
                "manifest": manifest.model_dump(mode="json"),
                "approved_hash": approved_hash,
            },
            headers={
                "X-EOS-Deployer-Token": settings.deployer_token.get_secret_value()
            },
            timeout=settings.deployer_timeout_seconds,
        )
    except httpx.HTTPError:
        return {"state": "FAILED", "error_code": "deployer_unreachable"}
    if response.status_code == status.HTTP_409_CONFLICT:
        return {"state": "FAILED", "error_code": "source_changed"}
    if response.status_code != status.HTTP_200_OK:
        return {
            "state": "FAILED",
            "error_code": f"deployer_http_{response.status_code}",
        }
    body = response.json()
    return body if isinstance(body, dict) else {"state": "FAILED"}
