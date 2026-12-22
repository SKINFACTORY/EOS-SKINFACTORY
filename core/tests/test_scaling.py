"""Fase 5: evaluación pura de políticas de escalado (sin Docker ni red)."""

from pathlib import Path

import pytest

from eos_core.scaling import (
    MetricSnapshot,
    ScalingAction,
    ScalingError,
    ScalingMode,
    ScalingPolicy,
    evaluate,
    load_policies,
)


def _policy(**overrides: object) -> ScalingPolicy:
    values: dict[str, object] = {
        "target": "web-login",
        "min_replicas": 1,
        "max_replicas": 3,
        "cpu_threshold": 80.0,
        "mem_threshold": 85.0,
        "cooldown_seconds": 300,
        "mode": ScalingMode.DRY_RUN,
    }
    values.update(overrides)
    return ScalingPolicy(**values)  # type: ignore[arg-type]


def test_carga_alta_genera_propuesta_scale_up() -> None:
    proposal = evaluate(
        _policy(), MetricSnapshot(replicas=1, cpu_percent=92.0, mem_percent=40.0)
    )

    assert proposal is not None
    assert proposal.action is ScalingAction.SCALE_UP
    assert proposal.from_replicas == 1
    assert proposal.to_replicas == 2
    assert proposal.mode is ScalingMode.DRY_RUN


def test_memoria_alta_tambien_propone() -> None:
    proposal = evaluate(
        _policy(), MetricSnapshot(replicas=1, cpu_percent=10.0, mem_percent=90.0)
    )

    assert proposal is not None
    assert proposal.to_replicas == 2


def test_carga_normal_no_propone_nada() -> None:
    assert (
        evaluate(
            _policy(), MetricSnapshot(replicas=1, cpu_percent=30.0, mem_percent=30.0)
        )
        is None
    )


def test_supera_max_replicas_se_rechaza() -> None:
    snapshot = MetricSnapshot(replicas=3, cpu_percent=99.0, mem_percent=10.0)

    with pytest.raises(ScalingError, match="max_replicas"):
        evaluate(_policy(), snapshot)


def test_cooldown_activo_bloquea_la_propuesta() -> None:
    snapshot = MetricSnapshot(replicas=1, cpu_percent=99.0, mem_percent=10.0)

    assert evaluate(_policy(), snapshot, seconds_since_last_change=120.0) is None


def test_cooldown_cumplido_permite_la_propuesta() -> None:
    snapshot = MetricSnapshot(replicas=1, cpu_percent=99.0, mem_percent=10.0)

    assert evaluate(_policy(), snapshot, seconds_since_last_change=300.0) is not None


@pytest.mark.parametrize(
    "overrides",
    [
        {"target": ""},
        {"min_replicas": 0},
        {"min_replicas": 4, "max_replicas": 3},
        {"cpu_threshold": 0.0},
        {"mem_threshold": 101.0},
        {"cooldown_seconds": -1},
    ],
)
def test_politica_invalida_falla_al_crearla(overrides: dict[str, object]) -> None:
    with pytest.raises(ScalingError):
        _policy(**overrides)


def test_carga_politicas_desde_yaml(tmp_path: Path) -> None:
    path = tmp_path / "scaling.yaml"
    path.write_text(
        "policies:\n"
        "  - target: web-login\n"
        "    min_replicas: 1\n"
        "    max_replicas: 2\n"
        "    cpu_threshold: 80\n"
        "    mem_threshold: 85\n"
        "    cooldown_seconds: 300\n"
        "    mode: dry_run\n",
        encoding="utf-8",
    )

    policies = load_policies(path)

    assert [p.target for p in policies] == ["web-login"]
    assert policies[0].mode is ScalingMode.DRY_RUN


def test_yaml_con_modo_desconocido_falla(tmp_path: Path) -> None:
    path = tmp_path / "scaling.yaml"
    path.write_text(
        "policies:\n"
        "  - target: web-login\n"
        "    min_replicas: 1\n"
        "    max_replicas: 2\n"
        "    cpu_threshold: 80\n"
        "    mem_threshold: 85\n"
        "    cooldown_seconds: 300\n"
        "    mode: yolo\n",
        encoding="utf-8",
    )

    with pytest.raises(ScalingError):
        load_policies(path)


def test_politicas_del_repositorio_son_validas() -> None:
    policies = load_policies(
        Path(__file__).parents[2] / "deploy" / "policies" / "scaling.yaml"
    )

    assert policies
    assert all(p.mode is ScalingMode.DRY_RUN for p in policies)
