from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from eos_api.models import ActionRisk, ActionStatus


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    intent: str = Field(min_length=1, max_length=4000)


class PlannedCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    command: str = Field(min_length=1, max_length=32)
    args: list[str] = Field(min_length=1, max_length=1)


class ActionResponse(BaseModel):
    id: UUID
    command: str
    risk_class: ActionRisk
    status: ActionStatus
    approval_required: bool


class ActionStatusResponse(ActionResponse):
    pass
