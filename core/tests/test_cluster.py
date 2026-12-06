"""Interfaz de clúster de la Fase 4: política, aprobación y simulador."""

from typing import Any

import pytest
from pydantic import ValidationError

from eos_core.cluster import (
    ClusterBackend,
    ClusterError,
    ClusterJob,
    DryRunBackend,
    JobState,
)

BASE: dict[str, Any] = {
    "job_id": "embed-docs-01",
    "kind": "embed_documents",
    "input_path": "inbox/docs",
    "output_path": "results/docs",
    "resources": {"cpus": 4, "memory_gb": 8, "gpus": 0, "walltime_min": 30},
}


def job(**change: Any) -> ClusterJob:
    return ClusterJob.model_validate({**BASE, **change})


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "bash"},
        {"input_path": "../etc/passwd"},
        {"input_path": "/abs/path"},
        {"output_path": "a/../b"},
        {"output_path": "inbox/docs"},
        {"job_id": "X"},
        {"job_id": "a;b"},
        {"resources": {"cpus": 0, "memory_gb": 8, "walltime_min": 30}},
        {"resources": {"cpus": 4, "memory_gb": 8, "gpus": 99, "walltime_min": 30}},
        {"resources": {"cpus": 4, "memory_gb": 8, "walltime_min": 99999}},
        {"command": "rm -rf /"},
    ],
)
def test_job_rejects_unsafe_or_unbounded_input(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        job(**change)


def test_hash_is_stable_and_changes_with_content() -> None:
    assert job().job_hash() == job().job_hash()
    assert job().job_hash().startswith("sha256:")
    assert job(output_path="results/other").job_hash() != job().job_hash()


def test_dry_run_backend_satisfies_contract_and_runs_to_success() -> None:
    backend: ClusterBackend = DryRunBackend()
    target = job()
    assert (
        backend.submit(target, approved_hash=target.job_hash()).state is JobState.QUEUED
    )
    assert backend.status(target.job_id).state is JobState.RUNNING
    final = backend.status(target.job_id)
    assert final.state is JobState.SUCCEEDED and final.is_final


def test_submit_requires_the_approved_hash_and_unique_ids() -> None:
    backend = DryRunBackend()
    target = job()
    with pytest.raises(ClusterError, match="approval_mismatch"):
        backend.submit(target, approved_hash="sha256:" + "0" * 64)
    backend.submit(target, approved_hash=target.job_hash())
    with pytest.raises(ClusterError, match="duplicate_job"):
        backend.submit(target, approved_hash=target.job_hash())


def test_resources_beyond_the_node_fail_closed() -> None:
    backend = DryRunBackend(max_gpus=0)
    gpu = job(
        job_id="bench-gpu",
        kind="benchmark",
        resources={"cpus": 2, "memory_gb": 4, "gpus": 1, "walltime_min": 5},
    )
    status = backend.submit(gpu, approved_hash=gpu.job_hash())
    assert status.state is JobState.FAILED and status.detail == "resources_unavailable"


def test_cancel_and_unknown_job() -> None:
    backend = DryRunBackend()
    target = job()
    backend.submit(target, approved_hash=target.job_hash())
    assert backend.cancel(target.job_id).state is JobState.CANCELLED
    assert backend.cancel(target.job_id).state is JobState.CANCELLED
    assert backend.status(target.job_id).state is JobState.CANCELLED
    with pytest.raises(ClusterError, match="unknown_job"):
        backend.status("nope-00")
