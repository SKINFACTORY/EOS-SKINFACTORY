"""eos-scaler (Fase 5): lee métricas de Prometheus y pide propuestas a eos-core.

No tiene acceso a Docker ni aprueba nada: solo lee métricas y envía propuestas.
Las consultas PromQL son plantillas aún sin validar contra un cAdvisor real.
"""

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from eos_core.scaling import MetricSnapshot, ScalingPolicy, load_policies


class MetricsUnavailableError(RuntimeError):
    """Prometheus no devolvió datos para el objetivo."""


# cAdvisor lleva --store_container_labels=false, así que no hay etiquetas de Compose;
# se filtra por el nombre del contenedor, que sí se exporta.
_SELECTOR = 'name=~".*{target}.*"'


@dataclass(frozen=True)
class MetricQueries:
    cpu: str = (
        "sum(rate(container_cpu_usage_seconds_total{" + _SELECTOR + "}[5m])) * 100"
    )
    memory: str = (
        "sum(container_memory_working_set_bytes{" + _SELECTOR + "}) / "
        "sum(container_spec_memory_limit_bytes{" + _SELECTOR + "}) * 100"
    )
    replicas: str = "count(container_last_seen{" + _SELECTOR + "})"


class PrometheusMetricsSource:
    def __init__(
        self,
        client: httpx.Client,
        base_url: str,
        queries: MetricQueries | None = None,
    ) -> None:
        self._client = client
        self._base_url = base_url.rstrip("/")
        self._queries = queries or MetricQueries()

    def _scalar(self, query: str) -> float:
        response = self._client.get(
            f"{self._base_url}/api/v1/query", params={"query": query}
        )
        response.raise_for_status()
        result: list[dict[str, Any]] = response.json()["data"]["result"]
        if not result:
            raise MetricsUnavailableError("sin datos")
        return float(result[0]["value"][1])

    def snapshot(self, target: str) -> MetricSnapshot:
        cpu = self._scalar(self._queries.cpu.replace("{target}", target))
        memory = self._scalar(self._queries.memory.replace("{target}", target))
        replicas = self._scalar(self._queries.replicas.replace("{target}", target))
        return MetricSnapshot(
            replicas=int(replicas), cpu_percent=cpu, mem_percent=memory
        )


def run_cycle(
    policies: list[ScalingPolicy],
    source: PrometheusMetricsSource,
    core: httpx.Client,
) -> dict[str, str]:
    """Envía una métrica por política. Devuelve el código de respuesta de eos-core."""
    outcomes: dict[str, str] = {}
    for policy in policies:
        try:
            snapshot = source.snapshot(policy.target)
        except (MetricsUnavailableError, httpx.HTTPError, KeyError, ValueError):
            outcomes[policy.target] = "no_metrics"
            continue
        response = core.post(
            "/api/scaling/proposals",
            json={
                "target": policy.target,
                "replicas": snapshot.replicas,
                "cpu_percent": snapshot.cpu_percent,
                "mem_percent": snapshot.mem_percent,
            },
        )
        outcomes[policy.target] = str(response.status_code)
    return outcomes


def serve(
    policies: list[ScalingPolicy],
    source: PrometheusMetricsSource,
    core: httpx.Client,
    *,
    interval_seconds: float,
    max_cycles: int | None = None,
) -> list[dict[str, str]]:
    """Repite ciclos cada ``interval_seconds``. ``max_cycles`` existe para pruebas."""
    results: list[dict[str, str]] = []
    cycles = 0
    while max_cycles is None or cycles < max_cycles:
        results.append(run_cycle(policies, source, core))
        cycles += 1
        if max_cycles is None or cycles < max_cycles:
            time.sleep(interval_seconds)
    return results


def main() -> None:
    policies = load_policies(Path(os.environ["EOS_SCALING_POLICIES"]))
    source = PrometheusMetricsSource(
        httpx.Client(timeout=10), os.environ["EOS_PROMETHEUS_URL"]
    )
    core = httpx.Client(base_url=os.environ["EOS_CORE_URL"], timeout=10)
    serve(
        policies,
        source,
        core,
        interval_seconds=float(os.environ.get("EOS_SCALER_INTERVAL_SECONDS", "60")),
    )


if __name__ == "__main__":
    main()
