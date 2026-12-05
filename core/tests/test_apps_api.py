import asyncio
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from eos_api.models import AppEvent, Base
from eos_core.main import create_app
from eos_core.settings import CoreSettings

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
APPROVE = {"X-EOS-Approval-Token": "test-approval-secret"}


class FakeQueue:
    async def ping(self) -> None:
        return None


class Deployer:
    """Imita eos-deployer: responde según ``outcome`` y guarda lo que recibe."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.outcome: dict[str, Any] = {"state": "LIVE", "error_code": None}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["X-EOS-Deployer-Token"] == "deployer-secret"
        if request.method == "DELETE":
            self.requests.append({"retire": request.url.path})
            return httpx.Response(200, json={"removed": ["eos-app-mi-app-v1"]})
        self.requests.append(json.loads(request.content))
        return httpx.Response(200, json=self.outcome)


class Env:
    def __init__(self, client: TestClient, deployer: Deployer, factory: Any) -> None:
        self.client = client
        self.deployer = deployer
        self.factory = factory

    def propose(self, slug: str = "mi-app", **params: str) -> dict[str, Any]:
        response = self.client.post(
            "/api/apps",
            json={"template": "web-login", "slug": slug, "params": params},
        )
        assert response.status_code == 201, response.text
        return response.json()  # type: ignore[no-any-return]

    def approve(self, release: dict[str, Any]) -> Any:
        return self.client.post(
            f"/api/apps/releases/{release['id']}/approve",
            json={"manifest_hash": release["manifest_hash"]},
            headers=APPROVE,
        )

    def status(self, release: dict[str, Any]) -> str:
        data = self.client.get(f"/api/apps/releases/{release['id']}").json()
        return str(data["status"])

    def events(self) -> list[AppEvent]:
        async def read() -> list[AppEvent]:
            async with self.factory() as session:
                return list(await session.scalars(select(AppEvent)))

        return asyncio.run(read())


def build(*, deployer_url: str = "http://deployer") -> Iterator[Env]:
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
    deployer = Deployer()
    settings = CoreSettings(
        database_url="sqlite+aiosqlite://",
        approval_token="test-approval-secret",
        deployer_url=deployer_url,
        deployer_token="deployer-secret",
        templates_dir=str(TEMPLATES),
    )
    application = create_app(
        settings=settings,
        session_factory=factory,
        queue=FakeQueue(),  # type: ignore[arg-type]
        deployer_client=httpx.AsyncClient(transport=httpx.MockTransport(deployer)),
    )
    with TestClient(application) as client:
        yield Env(client, deployer, factory)
    asyncio.run(engine.dispose())


@pytest.fixture
def env() -> Iterator[Env]:
    yield from build()


@pytest.fixture
def env_without_deployer() -> Iterator[Env]:
    yield from build(deployer_url="")


def test_propose_returns_manifest_and_stable_hash(env: Env) -> None:
    release = env.propose()
    assert release["status"] == "PENDING_APPROVAL"
    assert release["version"] == 1
    assert release["manifest"]["host"] == "mi-app.apps.local"
    assert release["manifest_hash"].startswith("sha256:")
    assert env.propose("otra-app")["manifest_hash"] != release["manifest_hash"]
    assert env.propose()["version"] == 2


def test_propose_rejects_unknown_template_and_parameters(env: Env) -> None:
    unknown = env.client.post("/api/apps", json={"template": "nope", "slug": "mi-app"})
    assert unknown.status_code == 404
    bad = env.client.post(
        "/api/apps",
        json={"template": "web-login", "slug": "mi-app", "params": {"x": "y"}},
    )
    assert bad.status_code == 422


def test_approval_needs_the_human_token_and_the_exact_hash(env: Env) -> None:
    release = env.propose()
    url = f"/api/apps/releases/{release['id']}/approve"
    body = {"manifest_hash": release["manifest_hash"]}
    assert env.client.post(url, json=body).status_code == 401
    wrong = env.client.post(
        url, json={"manifest_hash": "sha256:" + "0" * 64}, headers=APPROVE
    )
    assert wrong.status_code == 409
    assert env.deployer.requests == []
    assert env.status(release) == "PENDING_APPROVAL"


def test_approve_deploys_and_marks_live(env: Env) -> None:
    release = env.propose(app_title="titulo-privado-xyz")
    response = env.approve(release)
    assert response.status_code == 202
    assert env.status(release) == "LIVE"
    sent = env.deployer.requests[0]
    assert sent["approved_hash"] == release["manifest_hash"]
    assert sent["manifest"]["slug"] == "mi-app"
    assert env.approve(release).status_code == 409
    details = json.dumps([event.details for event in env.events()])
    assert "titulo-privado-xyz" not in details
    assert {event.event_type for event in env.events()} >= {
        "release.proposed",
        "release.approved",
        "release.live",
    }


def test_failed_deploy_is_recorded_with_code_only(env: Env) -> None:
    env.deployer.outcome = {"state": "FAILED", "error_code": "healthcheck_failed"}
    release = env.propose()
    env.approve(release)
    data = env.client.get(f"/api/apps/releases/{release['id']}").json()
    assert data["status"] == "FAILED"
    assert data["error_code"] == "healthcheck_failed"


def test_unreachable_deployer_marks_release_failed(env: Env) -> None:
    def refuse(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    env.client.app.state.deployer_client = httpx.AsyncClient(  # type: ignore[attr-defined]
        transport=httpx.MockTransport(refuse)
    )
    release = env.propose()
    env.approve(release)
    data = env.client.get(f"/api/apps/releases/{release['id']}").json()
    assert data["error_code"] == "deployer_unreachable"


def test_approval_without_deployer_configured_changes_nothing(
    env_without_deployer: Env,
) -> None:
    release = env_without_deployer.propose()
    assert env_without_deployer.approve(release).status_code == 503
    assert env_without_deployer.status(release) == "PENDING_APPROVAL"


def test_second_release_supersedes_first_and_rollback_restores_it(env: Env) -> None:
    first = env.propose()
    env.approve(first)
    second = env.propose()
    env.approve(second)
    assert (env.status(first), env.status(second)) == ("SUPERSEDED", "LIVE")

    assert env.client.post("/api/apps/mi-app/rollback").status_code == 401
    response = env.client.post("/api/apps/mi-app/rollback", headers=APPROVE)
    assert response.status_code == 202
    assert (env.status(first), env.status(second)) == ("LIVE", "ROLLED_BACK")
    # Se redespliega el manifiesto ya aprobado de la release anterior.
    assert env.deployer.requests[-1]["approved_hash"] == first["manifest_hash"]


def test_rollback_without_previous_release_is_conflict(env: Env) -> None:
    env.approve(env.propose())
    response = env.client.post("/api/apps/mi-app/rollback", headers=APPROVE)
    assert response.status_code == 409
    assert (
        env.client.post("/api/apps/otra/rollback", headers=APPROVE).status_code == 409
    )


def test_retire_requires_human_and_a_live_release(env: Env) -> None:
    assert env.client.post("/api/apps/mi-app/retire").status_code == 401
    assert (
        env.client.post("/api/apps/mi-app/retire", headers=APPROVE).status_code == 409
    )
    assert env.deployer.requests == []


def test_retire_removes_the_app_and_keeps_an_audit_trail(env: Env) -> None:
    release = env.propose()
    env.approve(release)
    response = env.client.post("/api/apps/mi-app/retire", headers=APPROVE)
    assert response.status_code == 200
    assert response.json()["status"] == "RETIRED"
    assert env.status(release) == "RETIRED"
    assert env.deployer.requests[-1] == {"retire": "/deployments/mi-app"}
    assert "release.retired_by_human" in [e.event_type for e in env.events()]
    # una app retirada ya no tiene release en línea
    assert (
        env.client.post("/api/apps/mi-app/retire", headers=APPROVE).status_code == 409
    )
