from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, computed_field, model_validator

from app.core.geo import distance_m, point_in_polygon

Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
LatLon = tuple[Latitude, Longitude]


class MissionStatus(StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    ACTIVE = "active"
    COMPLETED = "completed"
    ABORTED = "aborted"


class MissionAction(StrEnum):
    SUBMIT = "submit"
    APPROVE = "approve"
    REJECT = "reject"
    ACTIVATE = "activate"
    COMPLETE = "complete"
    ABORT = "abort"


class MissionIn(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    description: str = Field(default="", max_length=500)
    asset_track_id: str | None = Field(default=None, max_length=64)
    route: list[LatLon] = Field(min_length=2, max_length=50)
    zone: list[LatLon] | None = Field(default=None, min_length=3, max_length=50)

    @model_validator(mode="after")
    def route_inside_zone(self) -> "MissionIn":
        if self.zone is not None:
            outside = [i for i, p in enumerate(self.route) if not point_in_polygon(p, self.zone)]
            if outside:
                raise ValueError(f"Waypoints {[i + 1 for i in outside]} are outside the zone")
        return self


class ActionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class Mission(BaseModel):
    id: str
    name: str
    description: str
    status: MissionStatus
    asset_track_id: str | None
    route: list[tuple[float, float]]
    zone: list[tuple[float, float]] | None
    created_by: str
    reviewed_by: str | None
    review_note: str | None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def route_length_m(self) -> float:
        legs = zip(self.route, self.route[1:], strict=False)
        return round(sum(distance_m(*a, *b) for a, b in legs), 1)


class MissionChange(BaseModel):
    """Published on the bus whenever a mission is created, changed or deleted."""

    type: Literal["mission"] = "mission"
    change: Literal["upsert", "delete"]
    mission: Mission
