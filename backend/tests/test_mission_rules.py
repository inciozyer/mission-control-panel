from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.schemas.auth import Principal, Role
from app.schemas.mission import Mission, MissionAction, MissionIn, MissionStatus
from app.services.mission_rules import (
    MissionRuleError,
    allowed_actions,
    check_action,
    check_delete,
    check_edit,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)
A = MissionAction
S = MissionStatus


def user(name: str, role: Role) -> Principal:
    return Principal(user_id=name, username=name, display_name=name, role=role)


OPERATOR = user("operator", Role.OPERATOR)
OTHER_OPERATOR = user("operator2", Role.OPERATOR)
COMMANDER = user("commander", Role.COMMANDER)
ADMIN = user("admin", Role.ADMIN)


def mission(status: S = S.DRAFT, author: str = "operator") -> Mission:
    return Mission(
        id="m1",
        name="Recon north",
        description="",
        status=status,
        asset_track_id="uav-01",
        route=[(39.90, 32.80), (39.95, 32.85)],
        zone=None,
        created_by=author,
        reviewed_by=None,
        review_note=None,
        created_at=NOW,
        updated_at=NOW,
    )


def test_happy_path_through_the_workflow() -> None:
    m = mission()
    for action, actor, expected in [
        (A.SUBMIT, OPERATOR, S.PENDING_APPROVAL),
        (A.APPROVE, COMMANDER, S.APPROVED),
        (A.ACTIVATE, COMMANDER, S.ACTIVE),
        (A.COMPLETE, COMMANDER, S.COMPLETED),
    ]:
        rule = check_action(m, action, actor, note=None)
        assert rule.target == expected
        m = m.model_copy(update={"status": rule.target})


@pytest.mark.parametrize(
    ("status", "action", "actor", "code"),
    [
        (S.PENDING_APPROVAL, A.APPROVE, OPERATOR, 403),  # role too low
        (S.DRAFT, A.SUBMIT, OTHER_OPERATOR, 403),  # not the author
        (S.APPROVED, A.SUBMIT, OPERATOR, 409),  # wrong state
        (S.DRAFT, A.ACTIVATE, COMMANDER, 409),  # must be approved first
        (S.COMPLETED, A.ABORT, COMMANDER, 409),
    ],
)
def test_forbidden_actions(status: S, action: A, actor: Principal, code: int) -> None:
    with pytest.raises(MissionRuleError) as error:
        check_action(mission(status), action, actor, note="x")
    assert error.value.status_code == code


def test_four_eyes_principle_blocks_self_approval() -> None:
    own = mission(S.PENDING_APPROVAL, author="commander")

    with pytest.raises(MissionRuleError, match="someone other than its author"):
        check_action(own, A.APPROVE, COMMANDER, note=None)
    assert check_action(own, A.APPROVE, ADMIN, note=None).target == S.APPROVED


def test_rejection_needs_a_reason() -> None:
    with pytest.raises(MissionRuleError) as error:
        check_action(mission(S.PENDING_APPROVAL), A.REJECT, COMMANDER, note="  ")
    assert error.value.status_code == 422


def test_edit_and_delete_rules() -> None:
    check_edit(mission(S.REJECTED), OPERATOR)
    check_edit(mission(S.DRAFT), COMMANDER)
    with pytest.raises(MissionRuleError):
        check_edit(mission(S.APPROVED), COMMANDER)
    with pytest.raises(MissionRuleError):
        check_delete(mission(S.DRAFT), COMMANDER)  # only author or admin
    check_delete(mission(S.DRAFT), ADMIN)


def test_allowed_actions_match_the_rules() -> None:
    pending = mission(S.PENDING_APPROVAL)

    assert allowed_actions(pending, OPERATOR) == []
    assert allowed_actions(pending, COMMANDER) == [A.APPROVE, A.REJECT]
    assert allowed_actions(mission(S.ACTIVE), COMMANDER) == [A.COMPLETE, A.ABORT]


def test_route_must_stay_inside_the_zone() -> None:
    zone = [(39.90, 32.80), (39.90, 32.90), (39.96, 32.90), (39.96, 32.80)]

    MissionIn(name="Inside", route=[(39.91, 32.81), (39.95, 32.89)], zone=zone)
    with pytest.raises(ValidationError, match=r"Waypoints \[2\] are outside the zone"):
        MissionIn(name="Outside", route=[(39.91, 32.81), (39.99, 32.85)], zone=zone)


def test_route_length_is_computed() -> None:
    assert mission().route_length_m == pytest.approx(6_970, rel=0.01)
