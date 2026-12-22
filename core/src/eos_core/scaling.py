"""Fase 5: evaluación pura de políticas de escalado.

No toca Docker ni red: recibe métricas y devuelve una propuesta o nada.
Quien aplica el cambio es eos-api, tras validar la aprobación.
"""

import enum
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import yaml


class ScalingError(ValueError):
    """Política o propuesta inválida."""


class ScalingMode(enum.StrEnum):
    DRY_RUN = "dry_run"
    APPROVAL_REQUIRED = "approval_required"
    AUTO = "auto"


class ScalingAction(enum.StrEnum):
    SCALE_UP = "scale_up"


@dataclass(frozen=True)
class ScalingPolicy:
    target: str
    min_replicas: int
    max_replicas: int
    cpu_threshold: float
    mem_threshold: float
    cooldown_seconds: int
    mode: ScalingMode

    def __post_init__(self) -> None:
        if not self.target:
            raise ScalingError("target vacío")
        if not 1 <= self.min_replicas <= self.max_replicas:
            raise ScalingError("se requiere 1 <= min_replicas <= max_replicas")
        for name, value in (
            ("cpu_threshold", self.cpu_threshold),
            ("mem_threshold", self.mem_threshold),
        ):
            if not 0 < value <= 100:
                raise ScalingError(f"{name} fuera de (0, 100]")
        if self.cooldown_seconds < 0:
            raise ScalingError("cooldown_seconds negativo")


@dataclass(frozen=True)
class MetricSnapshot:
    replicas: int
    cpu_percent: float
    mem_percent: float


@dataclass(frozen=True)
class ScalingProposal:
    target: str
    action: ScalingAction
    from_replicas: int
    to_replicas: int
    mode: ScalingMode


def evaluate(
    policy: ScalingPolicy,
    snapshot: MetricSnapshot,
    *,
    seconds_since_last_change: float | None = None,
) -> ScalingProposal | None:
    """Devuelve una propuesta, o None si no hace falta o el cooldown sigue activo.

    Lanza ScalingError si la propuesta superaría max_replicas: se rechaza siempre.
    """
    if (
        seconds_since_last_change is not None
        and seconds_since_last_change < policy.cooldown_seconds
    ):
        return None
    if (
        snapshot.cpu_percent < policy.cpu_threshold
        and snapshot.mem_percent < policy.mem_threshold
    ):
        return None

    to_replicas = snapshot.replicas + 1
    if to_replicas > policy.max_replicas:
        raise ScalingError(f"la propuesta supera max_replicas={policy.max_replicas}")

    return ScalingProposal(
        target=policy.target,
        action=ScalingAction.SCALE_UP,
        from_replicas=snapshot.replicas,
        to_replicas=to_replicas,
        mode=policy.mode,
    )


def load_policies(path: Path) -> list[ScalingPolicy]:
    """Lee ``policies:`` de un YAML y valida cada política."""
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ScalingError("no se pudo leer el fichero de políticas") from exc
    if not isinstance(document, dict) or not isinstance(document.get("policies"), list):
        raise ScalingError("se esperaba una lista 'policies'")
    policies: list[ScalingPolicy] = []
    for entry in document["policies"]:
        if not isinstance(entry, dict):
            raise ScalingError("cada política debe ser un mapa")
        try:
            mode = ScalingMode(str(entry.get("mode", "")))
        except ValueError as exc:
            raise ScalingError("modo de escalado desconocido") from exc
        policies.append(
            ScalingPolicy(
                target=str(entry.get("target", "")),
                min_replicas=int(entry.get("min_replicas", 0)),
                max_replicas=int(entry.get("max_replicas", 0)),
                cpu_threshold=float(entry.get("cpu_threshold", 0)),
                mem_threshold=float(entry.get("mem_threshold", 0)),
                cooldown_seconds=int(entry.get("cooldown_seconds", -1)),
                mode=mode,
            )
        )
    return policies


class ScalingApplier(Protocol):
    """Aplica una propuesta ya aprobada. Devuelve False si no se pudo."""

    def apply(self, proposal: ScalingProposal) -> bool: ...


class SimulatedScalingApplier:
    """Actuador de simulación: no toca Docker ni servicios reales."""

    def apply(self, proposal: ScalingProposal) -> bool:
        return True
