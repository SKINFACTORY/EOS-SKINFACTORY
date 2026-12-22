"""API de propuestas de escalado (Fase 5): modos, aprobación por hash y límites."""

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from eos_api.models import Base, ScalingEvent
from eos_core.main import create_app
from eos_core.scaling import ScalingMode, ScalingPolicy
from eos_core.settings import CoreSettings

APPROVE = {"X-EOS-Approval-Token": "test-approval-secret"}
LOAD = {"replicas": 1, "cpu_percent": 95.0, "mem_percent": 10.0}


def _policy(target: str, mode: ScalingMode, max_replicas: int = 2) -> ScalingPolicy:
    return ScalingPolicy(
        target=target,
        min_replicas=1,
        max_replicas=max_replicas,
        cpu_threshold=80.0,
        mem_threshold=85.0,
        cooldown_seconds=300,
        mode=mode,
    )


class FakeQueue:
    async def ping(self) -> None:
        return None


class Env:
    def __init__(self, client: TestClient, factory: Any) -> None:
        self.client = client
        self.factory = factory

    def propose(self, target: str, **load: Any) -> Any:
        return self.client.post(
            "/api/scaling/proposals", json={"target": target, **LOAD, **load}
        )

    def events(self) -> list[ScalingEvent]:
        async def read() -> list[ScalingEvent]:
            async with self.factory() as session:
                return list(await session.scalars(select(ScalingEvent)))

        return asyncio.run(read())


@pytest.fixture
def env() -> Iterator[Env]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def create_tables() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(create_tables())
    application = create_app(
        settings=CoreSettings(
            database_url="sqlite+aiosqlite://", approval_token="test-approval-secret"
        ),
        session_factory=factory,
        queue=FakeQueue(),  # type: ignore[arg-type]
        scaling_policies=[
            _policy("dry", ScalingMode.DRY_RUN),
            _policy("manual", ScalingMode.APPROVAL_REQUIRED),
            _policy("tope", ScalingMode.APPROVAL_REQUIRED, max_replicas=1),
            _policy("auto", ScalingMode.AUTO),
        ],
    )
    with TestClient(application) as client:
        yield Env(client, factory)
    asyncio.run(engine.dispose())


def test_dry_run_registra_propuesta_sin_permitir_aprobarla(env: Env) -> None:
    created = env.propose("dry")
    assert created.status_code == 201
    data = created.json()
    assert data["status"] == "DRY_RUN" and data["to_replicas"] == 2
    url = f"/api/scaling/proposals/{data['id']}/approve"
    assert (
        env.client.post(
            url, json={"proposal_hash": data["proposal_hash"]}, headers=APPROVE
        ).status_code
        == 409
    )


def test_approval_needs_human_token_and_exact_hash(env: Env) -> None:
    data = env.propose("manual").json()
    assert data["status"] == "PENDING_APPROVAL"
    url = f"/api/scaling/proposals/{data['id']}/approve"
    body = {"proposal_hash": data["proposal_hash"]}
    assert env.client.post(url, json=body).status_code == 401
    wrong = {"proposal_hash": "sha256:" + "0" * 64}
    assert env.client.post(url, json=wrong, headers=APPROVE).status_code == 409
    ok = env.client.post(url, json=body, headers=APPROVE)
    assert ok.status_code == 200 and ok.json()["status"] == "APPLIED"
    assert env.client.post(url, json=body, headers=APPROVE).status_code == 409


def test_reject_closes_a_pending_proposal(env: Env) -> None:
    data = env.propose("manual").json()
    url = f"/api/scaling/proposals/{data['id']}/reject"
    assert env.client.post(url).status_code == 401
    rejected = env.client.post(url, headers=APPROVE)
    assert rejected.status_code == 200 and rejected.json()["status"] == "REJECTED"


def test_propuesta_sobre_max_replicas_se_rechaza(env: Env) -> None:
    response = env.propose("tope", replicas=1)
    assert response.status_code == 422 and "max_replicas" in response.text


def test_carga_normal_no_crea_propuesta(env: Env) -> None:
    response = env.propose("manual", cpu_percent=10.0, mem_percent=10.0)
    assert response.status_code == 204


def test_objetivo_sin_politica_devuelve_404(env: Env) -> None:
    assert env.propose("desconocido").status_code == 404


def test_eventos_de_auditoria_sin_texto_libre(env: Env) -> None:
    data = env.propose("manual").json()
    env.client.post(
        f"/api/scaling/proposals/{data['id']}/approve",
        json={"proposal_hash": data["proposal_hash"]},
        headers=APPROVE,
    )
    kinds = [e.event_type for e in env.events()]
    assert kinds == ["scaling.proposed", "scaling.approved", "scaling.applied"]
    assert all(set(e.details) == {"hash", "status"} for e in env.events())


def test_auto_aplica_dentro_de_politica_sin_aprobacion(env: Env) -> None:
    response = env.propose("auto")
    assert response.status_code == 201
    assert response.json()["status"] == "APPLIED"
    kinds = [e.event_type for e in env.events()]
    assert kinds == ["scaling.proposed", "scaling.auto_applied"]


class FailingApplier:
    def apply(self, proposal: Any) -> bool:
        return False


def test_fallo_del_actuador_deja_la_propuesta_aprobada_sin_aplicar(env: Env) -> None:
    env.client.app.state.scaling_applier = FailingApplier()  # type: ignore[attr-defined]
    data = env.propose("manual").json()
    ok = env.client.post(
        f"/api/scaling/proposals/{data['id']}/approve",
        json={"proposal_hash": data["proposal_hash"]},
        headers=APPROVE,
    )
    assert ok.status_code == 200 and ok.json()["status"] == "APPROVED"
    kinds = [e.event_type for e in env.events()]
    assert kinds[-1] == "scaling.apply_failed"


def test_cooldown_lo_calcula_el_servidor_desde_la_ultima_aplicacion(env: Env) -> None:
    first = env.propose("auto")
    assert first.status_code == 201 and first.json()["status"] == "APPLIED"
    # Dentro del cooldown de 300 s desde la última aplicación: no hay propuesta.
    second = env.propose("auto")
    assert second.status_code == 204
