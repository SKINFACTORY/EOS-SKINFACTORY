"""Backends de clúster: contrato común y simulador sin hardware real."""

import enum
from dataclasses import dataclass
from typing import Protocol

from eos_core.cluster.job import ClusterJob


class JobState(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


_FINAL = frozenset({JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED})


@dataclass(frozen=True)
class JobStatus:
    job_id: str
    state: JobState
    detail: str = ""

    @property
    def is_final(self) -> bool:
        return self.state in _FINAL


class ClusterError(Exception):
    """Fallo de política o de transporte del backend."""


class ClusterBackend(Protocol):
    """SSH, Slurm o API implementan este contrato; ninguno recibe texto libre."""

    def submit(self, job: ClusterJob, *, approved_hash: str) -> JobStatus: ...
    def status(self, job_id: str) -> JobStatus: ...
    def cancel(self, job_id: str) -> JobStatus: ...


class DryRunBackend:
    """Simulador determinista: valida política y avanza el estado en cada consulta."""

    def __init__(self, *, max_gpus: int = 0, max_cpus: int = 8) -> None:
        self._max_gpus = max_gpus
        self._max_cpus = max_cpus
        self._jobs: dict[str, JobStatus] = {}

    def submit(self, job: ClusterJob, *, approved_hash: str) -> JobStatus:
        if approved_hash != job.job_hash():
            raise ClusterError("approval_mismatch")
        if job.job_id in self._jobs:
            raise ClusterError("duplicate_job")
        if job.resources.gpus > self._max_gpus or job.resources.cpus > self._max_cpus:
            status = JobStatus(job.job_id, JobState.FAILED, "resources_unavailable")
        else:
            status = JobStatus(job.job_id, JobState.QUEUED)
        self._jobs[job.job_id] = status
        return status

    def status(self, job_id: str) -> JobStatus:
        current = self._get(job_id)
        if current.state is JobState.QUEUED:
            current = JobStatus(job_id, JobState.RUNNING)
        elif current.state is JobState.RUNNING:
            current = JobStatus(job_id, JobState.SUCCEEDED)
        self._jobs[job_id] = current
        return current

    def cancel(self, job_id: str) -> JobStatus:
        current = self._get(job_id)
        if current.is_final:
            return current
        cancelled = JobStatus(job_id, JobState.CANCELLED)
        self._jobs[job_id] = cancelled
        return cancelled

    def _get(self, job_id: str) -> JobStatus:
        try:
            return self._jobs[job_id]
        except KeyError:
            raise ClusterError("unknown_job") from None
