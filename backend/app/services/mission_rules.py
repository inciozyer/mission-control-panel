"""Mission workflow: which action is allowed, from which status, for which role.

Pure functions with no I/O, so the whole policy is easy to read and unit test.

    draft --submit--> pending_approval --approve--> approved --activate--> active
      ^                    |                          |                     |
      +--(edit)-- rejected <-- reject                 +------- abort -------+--> aborted
                                                                active --complete--> completed
"""

from dataclasses import dataclass

from app.schemas.auth import Principal, Role
from app.schemas.event import EventType, Severity
from app.schemas.mission import Mission, MissionAction, MissionStatus

S = MissionStatus
A = MissionAction


@dataclass(frozen=True)
class Transition:
    sources: frozenset[MissionStatus]
    target: MissionStatus
    min_role: Role
    event: EventType
    severity: Severity = Severity.INFO
    needs_note: bool = False
    owner_or_commander: bool = False
    four_eyes: bool = False


TRANSITIONS: dict[MissionAction, Transition] = {
    A.SUBMIT: Transition(
        frozenset({S.DRAFT, S.REJECTED}),
        S.PENDING_APPROVAL,
        Role.OPERATOR,
        EventType.MISSION_SUBMITTED,
        owner_or_commander=True,
    ),
    A.APPROVE: Transition(
        frozenset({S.PENDING_APPROVAL}),
        S.APPROVED,
        Role.COMMANDER,
        EventType.MISSION_APPROVED,
        four_eyes=True,
    ),
    A.REJECT: Transition(
        frozenset({S.PENDING_APPROVAL}),
        S.REJECTED,
        Role.COMMANDER,
        EventType.MISSION_REJECTED,
        Severity.WARNING,
        needs_note=True,
    ),
    A.ACTIVATE: Transition(
        frozenset({S.APPROVED}), S.ACTIVE, Role.COMMANDER, EventType.MISSION_ACTIVATED
    ),
    A.COMPLETE: Transition(
        frozenset({S.ACTIVE}), S.COMPLETED, Role.COMMANDER, EventType.MISSION_COMPLETED
    ),
    A.ABORT: Transition(
        frozenset({S.APPROVED, S.ACTIVE}),
        S.ABORTED,
        Role.COMMANDER,
        EventType.MISSION_ABORTED,
        Severity.WARNING,
    ),
}

EDITABLE = frozenset({S.DRAFT, S.REJECTED})


class MissionRuleError(Exception):
    """The action is not allowed; ``status_code`` says why (403 role, 409 state, 422 input)."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


def _is_owner(mission: Mission, user: Principal) -> bool:
    return mission.created_by == user.username


def check_action(
    mission: Mission, action: MissionAction, user: Principal, note: str | None
) -> Transition:
    rule = TRANSITIONS[action]
    if not user.role.at_least(rule.min_role):
        raise MissionRuleError(f"'{action}' requires the {rule.min_role} role", 403)
    if rule.owner_or_commander and not (
        _is_owner(mission, user) or user.role.at_least(Role.COMMANDER)
    ):
        raise MissionRuleError("Only the mission's author or a commander can do this", 403)
    if rule.four_eyes and _is_owner(mission, user):
        raise MissionRuleError("A mission must be approved by someone other than its author", 403)
    if mission.status not in rule.sources:
        raise MissionRuleError(f"Cannot {action} a mission that is {mission.status}", 409)
    if rule.needs_note and not (note and note.strip()):
        raise MissionRuleError(f"A note is required to {action}", 422)
    return rule


def check_edit(mission: Mission, user: Principal) -> None:
    if not (_is_owner(mission, user) or user.role.at_least(Role.COMMANDER)):
        raise MissionRuleError("Only the mission's author or a commander can edit it", 403)
    if mission.status not in EDITABLE:
        raise MissionRuleError(f"A mission that is {mission.status} cannot be edited", 409)


def check_delete(mission: Mission, user: Principal) -> None:
    if not (_is_owner(mission, user) or user.role.at_least(Role.ADMIN)):
        raise MissionRuleError("Only the mission's author or an admin can delete it", 403)
    if mission.status not in EDITABLE:
        raise MissionRuleError(f"A mission that is {mission.status} cannot be deleted", 409)


def allowed_actions(mission: Mission, user: Principal) -> list[MissionAction]:
    """Actions the UI should offer to this user (the API enforces the same rules)."""
    allowed = []
    for action in MissionAction:
        try:
            check_action(mission, action, user, note="-")
        except MissionRuleError:
            continue
        allowed.append(action)
    return allowed
