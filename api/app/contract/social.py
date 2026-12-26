"""Friends, online status, room invites and the leaderboard."""

from typing import Annotated, Literal

from pydantic import Field, StrictBool

from app.contract.auth import Username
from app.contract.common import (
    ContractModel,
    Count,
    Difficulty,
    Id,
    JoinCode,
    RoomMode,
    UtcDatetime,
)
from app.contract.xp import PlayerLevel

type InviteCode = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^[A-HJKMNP-Z2-9]{10}$",
        description="10 upper-case letters and digits, without I, L, O, 0 and 1.",
    ),
]

type PresenceState = Literal["offline", "online", "solo", "race", "coop", "waiting"]
type RelationState = Literal["requested", "friends"]
type LeaderboardPeriod = Literal["week", "all"]
type LeaderboardScope = Literal["everyone", "friends"]


class PlayerCard(ContractModel):
    """What other players see of an account. Never an email, never the internal user id."""

    public_id: Id
    username: str
    display_name: str
    level: PlayerLevel


class Status(ContractModel):
    state: PresenceState
    """waiting: alone in a room, waiting for a second player. race and coop also cover the
    moments before the start. offline also stands for a player who hides their status."""
    difficulty: Difficulty | None
    """Of what is being played or waited for. Null when offline or merely online."""


class Friend(ContractModel):
    player: PlayerCard
    status: Status


class FriendRequest(ContractModel):
    player: PlayerCard
    """The other side: who sent an incoming request, who an outgoing one is for."""
    sent_at: UtcDatetime


class RoomInvite(ContractModel):
    invite_id: Id
    player: PlayerCard
    """Who invites."""
    mode: RoomMode
    difficulty: Difficulty
    sent_at: UtcDatetime


class SocialOverview(ContractModel):
    """Everything to poll, in one answer."""

    friends: list[Friend]
    """By username."""
    incoming: list[FriendRequest]
    """Newest first, like outgoing and invites. The newest 100."""
    outgoing: list[FriendRequest]
    invites: list[RoomInvite]


class BlockList(ContractModel):
    items: list[PlayerCard]


class SocialSettings(ContractModel):
    status_hidden: StrictBool
    invite_code: InviteCode
    """For the personal invite link. Whoever has it can send a friend request."""


class ChangeSocialSettingsRequest(ContractModel):
    status_hidden: StrictBool


class SendFriendRequest(ContractModel):
    username: Username
    """The whole name; upper and lower case do not matter."""


class SendFriendRequestByCode(ContractModel):
    invite_code: InviteCode


class FriendRequestResult(ContractModel):
    state: RelationState
    """friends: they had asked already."""
    player: PlayerCard


class SendRoomInviteRequest(ContractModel):
    public_id: Id
    """The friend."""
    game_id: Id
    """A waiting room of the sender."""


class RoomInviteTarget(ContractModel):
    """Where an accepted invite leads: join it as a room joined by code."""

    game_id: Id
    join_code: JoinCode
    mode: RoomMode
    difficulty: Difficulty


class LeaderboardQuery(ContractModel):
    period: LeaderboardPeriod = "week"
    scope: LeaderboardScope = "everyone"
    limit: int = Field(50, ge=1, le=100)


class LeaderboardEntry(ContractModel):
    rank: int = Field(strict=True, ge=1)
    """Equal XP, equal rank; the next rank counts everybody before it."""
    player: PlayerCard
    xp: Count
    is_you: StrictBool


class OwnRank(ContractModel):
    rank: int | None = Field(strict=True, ge=1)
    """Null without XP in the period. For a guest: the place they would have."""
    xp: Count
    listed: StrictBool
    """False for guests and for a caller without XP: they appear in nobody's list."""


class Leaderboard(ContractModel):
    period: LeaderboardPeriod
    scope: LeaderboardScope
    week_starts_at: UtcDatetime | None
    """Monday 00:00 UTC of the current week. Null for the all-time list."""
    items: list[LeaderboardEntry]
    """The top of the list, at most `limit` entries."""
    you: OwnRank
