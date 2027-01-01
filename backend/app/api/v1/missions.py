from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bus import EVENTS_TOPIC, MISSIONS_TOPIC
from app.core.auth import CurrentUser
from app.core.deps import get_sessionmaker
from app.models import MissionRecord
from app.schemas.auth import Principal
from app.schemas.event import Event
from app.schemas.mission import (
    ActionRequest,
    Mission,
    MissionAction,
    MissionChange,
    MissionIn,
    MissionStatus,
)
from app.services import missions
from app.services.demo import MAX_MISSIONS, demo_capacity
from app.services.mission_rules import (
    MissionRuleError,
    allowed_actions,
    check_action,
    check_delete,
    check_edit,
)

router = APIRouter(prefix="/missions", tags=["missions"])

PAST_TENSE = {
    MissionAction.SUBMIT: "submitted for approval",
    MissionAction.APPROVE: "approved",
    MissionAction.REJECT: "rejected",
    MissionAction.ACTIVATE: "activated",
    MissionAction.COMPLETE: "completed",
    MissionAction.ABORT: "aborted",
}

Db = Annotated[async_sessionmaker, Depends(get_sessionmaker)]


class MissionView(Mission):
    """A mission plus what the current user may do with it, so the UI can show the right buttons."""

    allowed_actions: list[MissionAction]
    can_edit: bool
    can_delete: bool


def _view(mission: Mission, user: Principal) -> MissionView:
    def ok(check: Callable[[Mission, Principal], None]) -> bool:
        try:
            check(mission, user)
        except MissionRuleError:
            return False
        return True

    return MissionView(
        **mission.model_dump(exclude={"route_length_m"}),
        allowed_actions=allowed_actions(mission, user),
        can_edit=ok(check_edit),
        can_delete=ok(check_delete),
    )


async def _load(db: async_sessionmaker, mission_id: str) -> Mission:
    mission = await missions.get_mission(db, mission_id)
    if mission is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mission not found")
    return mission


def _rule_error(exc: MissionRuleError) -> HTTPException:
    return HTTPException(exc.status_code, str(exc))


async def _announce(request: Request, change: str, mission: Mission) -> None:
    await request.app.state.bus.publish(
        MISSIONS_TOPIC, MissionChange(change=change, mission=mission)
    )


@router.get("", response_model=list[MissionView])
async def list_missions(
    user: CurrentUser,
    db: Db,
    status_: Annotated[MissionStatus | None, Query(alias="status")] = None,
) -> list[MissionView]:
    return [_view(m, user) for m in await missions.list_missions(db, status_)]


@router.post(
    "",
    response_model=MissionView,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(demo_capacity(MissionRecord, MAX_MISSIONS))],
)
async def create_mission(
    request: Request, user: CurrentUser, db: Db, data: MissionIn
) -> MissionView:
    mission = await missions.create_mission(db, data, user)
    await _announce(request, "upsert", mission)
    return _view(mission, user)


@router.get("/{mission_id}", response_model=MissionView)
async def get_mission(user: CurrentUser, db: Db, mission_id: str) -> MissionView:
    return _view(await _load(db, mission_id), user)


@router.put("/{mission_id}", response_model=MissionView)
async def update_mission(
    request: Request, user: CurrentUser, db: Db, mission_id: str, data: MissionIn
) -> MissionView:
    mission = await _load(db, mission_id)
    try:
        check_edit(mission, user)
    except MissionRuleError as exc:
        raise _rule_error(exc) from exc
    mission = await missions.update_mission(db, mission_id, data)
    await _announce(request, "upsert", mission)
    return _view(mission, user)


@router.delete("/{mission_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_mission(request: Request, user: CurrentUser, db: Db, mission_id: str) -> Response:
    mission = await _load(db, mission_id)
    try:
        check_delete(mission, user)
    except MissionRuleError as exc:
        raise _rule_error(exc) from exc
    await missions.delete_mission(db, mission_id)
    await _announce(request, "delete", mission)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{mission_id}/{action}", response_model=MissionView)
async def act_on_mission(
    request: Request,
    user: CurrentUser,
    db: Db,
    mission_id: str,
    action: MissionAction,
    body: ActionRequest | None = None,
) -> MissionView:
    """Move a mission through its workflow: submit, approve, reject, activate, complete, abort."""
    note = body.note if body else None
    mission = await _load(db, mission_id)
    try:
        rule = check_action(mission, action, user, note)
    except MissionRuleError as exc:
        raise _rule_error(exc) from exc

    reviewer = user if action in (MissionAction.APPROVE, MissionAction.REJECT) else None
    mission = await missions.set_status(db, mission_id, rule.target, reviewer, note)
    await _announce(request, "upsert", mission)

    message = f"Mission '{mission.name}' {PAST_TENSE[action]} by {user.display_name}"
    if note:
        message += f": {note}"
    first = mission.route[0]
    await request.app.state.bus.publish(
        EVENTS_TOPIC,
        Event(
            ts=mission.updated_at,
            type=rule.event,
            severity=rule.severity,
            message=message,
            track_id=mission.asset_track_id,
            mission_id=mission.id,
            lat=first[0],
            lon=first[1],
        ),
    )
    return _view(mission, user)
