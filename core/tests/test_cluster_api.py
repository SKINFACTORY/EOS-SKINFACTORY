import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from eos_api.models import Base, ClusterEvent
from eos_core.cluster import DryRunBackend
from eos_core.main import create_app
from eos_core.settings import CoreSettings

APPROVE = {"X-EOS-Approval-Token": "test-approval-secret"}
SPEC: dict[str, Any] = {
    "job_id": "embed-docs-01",
    "kind": "embed_documents",
    "input_path": "inbox/docs",
    "output_path": "results/docs",
    "resources": {"cpus": 4, "memory_gb": 8, "gpus": 0, "walltime_min": 30},
}


class FakeQueue:
    async def ping(self) -> None:
        return None


class Env:
    def __init__(self, client: TestClient, factory: Any) -> None:
        self.client = client
        self.factory = factory

    def propose(self, **change: Any) -> dict[str, Any]:
        response = self.client.post("/api/cluster/jobs", json={**SPEC, **change})
        assert response.status_code == 201, response.text
        return response.json()  # type: ignore[no-any-return]

    def approve(self, job: dict[str, Any], hash_: str | None = None) -> Any:
        return self.client.post(
            f"/api/cluster/jobs/{job['job_id']}/approve",
            json={"job_hash": hash_ or job["job_hash"]},
            headers=APPROVE,
        )

    def events(self) -> list[ClusterEvent]:
        async def read() -> list[ClusterEvent]:
            async with self.factory() as session:
                return list(await session.scalars(select(ClusterEvent)))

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
        cluster_backend=DryRunBackend(),
    )
    with TestClient(application) as client:
        yield Env(client, factory)
    asyncio.run(engine.dispose())


def test_propose_validates_and_rejects_duplicates(env: Env) -> None:
    job = env.propose()
    assert job["status"] == "PENDING_APPROVAL" and job["job_hash"].startswith("sha256:")
    dup = env.client.post("/api/cluster/jobs", json=SPEC)
    assert dup.status_code == 409
    bad = env.client.post("/api/cluster/jobs", json={**SPEC, "kind": "bash"})
    assert bad.status_code == 422
    assert env.client.get("/api/cluster/jobs/nope-00").status_code == 404


def test_approval_needs_human_token_and_exact_hash(env: Env) -> None:
    job = env.propose()
    url = f"/api/cluster/jobs/{job['job_id']}/approve"
    body = {"job_hash": job["job_hash"]}
    assert env.client.post(url, json=body).status_code == 401
    assert env.approve(job, "sha256:" + "0" * 64).status_code == 409
    assert env.client.get(f"/api/cluster/jobs/{job['job_id']}").json()["status"] == (
        "PENDING_APPROVAL"
    )
    ok = env.approve(job)
    assert ok.status_code == 202 and ok.json()["status"] == "QUEUED"
    assert env.approve(job).status_code == 409


def test_sync_runs_job_to_success_and_audits_without_paths(env: Env) -> None:
    job = env.propose()
    env.approve(job)
    url = f"/api/cluster/jobs/{job['job_id']}/sync"
    assert env.client.post(url).json()["status"] == "RUNNING"
    assert env.client.post(url).json()["status"] == "SUCCEEDED"
    assert env.client.post(url).json()["status"] == "SUCCEEDED"
    kinds = [e.event_type for e in env.events()]
    assert kinds == [
        "job.proposed",
        "job.approved",
        "job.submitted",
        "job.status",
        "job.status",
    ]
    assert "inbox" not in repr([e.details for e in env.events()])


def test_resources_beyond_the_backend_fail_closed(env: Env) -> None:
    job = env.propose(
        job_id="bench-gpu",
        kind="benchmark",
        resources={"cpus": 2, "memory_gb": 4, "gpus": 1, "walltime_min": 5},
    )
    data = env.approve(job).json()
    assert data["status"] == "FAILED" and data["detail"] == "resources_unavailable"


def test_cancel_needs_human_and_works_before_and_after_submission(env: Env) -> None:
    pending = env.propose()
    url = f"/api/cluster/jobs/{pending['job_id']}/cancel"
    assert env.client.post(url).status_code == 401
    assert env.client.post(url, headers=APPROVE).json()["status"] == "CANCELLED"
    running = env.propose(job_id="embed-docs-02")
    env.approve(running)
    cancel = f"/api/cluster/jobs/{running['job_id']}/cancel"
    assert env.client.post(cancel, headers=APPROVE).json()["status"] == "CANCELLED"
    assert env.client.post(cancel, headers=APPROVE).json()["status"] == "CANCELLED"


def test_list_returns_proposed_jobs(env: Env) -> None:
    assert env.client.get("/api/cluster/jobs").json() == []
    env.propose(job_id="first-job")
    env.propose(job_id="second-job")
    listed = env.client.get("/api/cluster/jobs").json()
    assert {job["job_id"] for job in listed} == {"first-job", "second-job"}
