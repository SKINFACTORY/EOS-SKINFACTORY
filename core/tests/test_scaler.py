"""eos-scaler (Fase 5): lee métricas de Prometheus y propone; nunca aplica."""

import json
from typing import Any

import httpx
import pytest

from eos_core.scaler import (
    MetricQueries,
    MetricsUnavailableError,
    PrometheusMetricsSource,
    run_cycle,
    serve,
)
from eos_core.scaling import ScalingMode, ScalingPolicy


def _policy() -> ScalingPolicy:
    return ScalingPolicy(
        target="web-login",
        min_replicas=1,
        max_replicas=2,
        cpu_threshold=80.0,
        mem_threshold=85.0,
        cooldown_seconds=300,
        mode=ScalingMode.APPROVAL_REQUIRED,
    )


def _prom(value: str) -> dict[str, Any]:
    return {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [{"metric": {}, "value": [1, value]}],
        },
    }


def _source(values: dict[str, str]) -> PrometheusMetricsSource:
    def handler(request: httpx.Request) -> httpx.Response:
        query = request.url.params["query"]
        for key, value in values.items():
            if key in query:
                return httpx.Response(200, json=_prom(value))
        return httpx.Response(200, json={"status": "success", "data": {"result": []}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return PrometheusMetricsSource(client, "http://prometheus:9090")


def test_lee_cpu_memoria_y_replicas_de_prometheus() -> None:
    source = _source({"cpu_usage": "92.5", "working_set": "40", "last_seen": "1"})

    snapshot = source.snapshot("web-login")

    assert snapshot.cpu_percent == pytest.approx(92.5)
    assert snapshot.mem_percent == pytest.approx(40.0)
    assert snapshot.replicas == 1


def test_sin_datos_falla_cerrado() -> None:
    with pytest.raises(MetricsUnavailableError):
        _source({}).snapshot("web-login")


def test_ciclo_envia_propuesta_al_core_y_devuelve_el_resultado() -> None:
    sent: list[dict[str, Any]] = []

    def core(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(201, json={"status": "PENDING_APPROVAL"})

    core_client = httpx.Client(
        transport=httpx.MockTransport(core), base_url="http://core"
    )
    source = _source({"cpu_usage": "95", "working_set": "10", "last_seen": "1"})

    outcomes = run_cycle([_policy()], source, core_client)

    assert outcomes == {"web-login": "201"}
    assert sent == [
        {
            "target": "web-login",
            "replicas": 1,
            "cpu_percent": 95.0,
            "mem_percent": 10.0,
        }
    ]


def test_el_core_decide_y_la_respuesta_204_significa_no_hace_falta() -> None:
    def core(request: httpx.Request) -> httpx.Response:
        return httpx.Response(204)

    core_client = httpx.Client(
        transport=httpx.MockTransport(core), base_url="http://core"
    )
    source = _source({"cpu_usage": "10", "working_set": "10", "last_seen": "1"})

    assert run_cycle([_policy()], source, core_client) == {"web-login": "204"}


def test_sin_metricas_no_envia_nada_y_lo_registra() -> None:
    def core(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no debería llamar al core sin métricas")

    core_client = httpx.Client(
        transport=httpx.MockTransport(core), base_url="http://core"
    )

    assert run_cycle([_policy()], _source({}), core_client) == {
        "web-login": "no_metrics"
    }


def test_serve_repite_ciclos_sin_esperar_en_pruebas() -> None:
    def core(request: httpx.Request) -> httpx.Response:
        return httpx.Response(204)

    core_client = httpx.Client(
        transport=httpx.MockTransport(core), base_url="http://core"
    )
    source = _source({"cpu_usage": "10", "working_set": "10", "last_seen": "1"})

    results = serve([_policy()], source, core_client, interval_seconds=0, max_cycles=2)

    assert results == [{"web-login": "204"}, {"web-login": "204"}]


def test_consultas_no_dependen_de_etiquetas_de_compose() -> None:
    queries = MetricQueries()
    for template in (queries.cpu, queries.memory, queries.replicas):
        assert "container_label_" not in template
        assert "{target}" in template
