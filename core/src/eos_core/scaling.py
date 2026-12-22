"""Fase 5: evaluación pura de políticas de escalado.

No toca Docker ni red: recibe métricas y devuelve una propuesta o nada.
Quien aplica el cambio es eos-api, tras validar la aprobación.
"""

import enum
from dataclasses import dataclass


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
