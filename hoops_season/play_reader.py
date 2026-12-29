import re
from enum import StrEnum, auto
from typing import NamedTuple


class Kind(StrEnum):
    MAKE = auto()
    MISS = auto()
    AND_ONE = auto()
    FREE_THROWS = auto()
    TECHNICAL = auto()
    SHOOTING_FOUL = auto()
    FLOOR_FOUL = auto()
    BONUS_FOUL = auto()
    STEAL = auto()
    OFFENSIVE_FOUL = auto()
    TURNOVER = auto()
    REBOUND = auto()
    OFFENSIVE_REBOUND = auto()
    TEAM_REBOUND = auto()
    TEAM_OFFENSIVE_REBOUND = auto()
    SUBSTITUTION = auto()
    SHOT_CLOCK = auto()
    TIME_EXPIRED = auto()
    RAN_OUT_CLOCK = auto()
    OTHER = auto()


class Facts(NamedTuple):
    kind: Kind
    player: str = ""
    other: str = ""
    shot: str = ""
    fast_break: bool = False
    made: int = 0
    tried: int = 0


SHOTS = {"shot at the rim": "rim", "layup": "rim", "mid-range jumper": "mid-range", "three": "three", "shot": ""}
SHOT = r"a (?P<fast>fast-break )?(?P<shot>shot at the rim|layup|mid-range jumper|three)"
PATTERNS = {kind: re.compile(pattern) for kind, pattern in {
    Kind.MAKE: rf"(?P<player>.+) makes {SHOT}(?: \((?P<other>.+) assists\))?",
    Kind.MISS: rf"(?P<player>.+) misses {SHOT}(?:, blocked by (?P<other>.+))?",
    Kind.AND_ONE: r"And one, foul on (?P<other>.+)",
    Kind.FREE_THROWS: r"(?P<player>.+) makes (?P<made>\d) of (?P<tried>\d) at the line",
    Kind.TECHNICAL: r"Technical foul on .+: (?P<player>.+) (?P<result>makes|misses) the free throw",
    Kind.SHOOTING_FOUL: r"(?P<player>.+) fouled by (?P<other>.+) on a (?P<shot>three|shot)",
    Kind.BONUS_FOUL: r"Floor foul on (?P<other>.+), bonus free throws for (?P<player>.+)",
    Kind.FLOOR_FOUL: r"Floor foul on (?P<other>.+), .+ ball",
    Kind.STEAL: r"(?P<player>.+) turnover, stolen by (?P<other>.+)",
    Kind.OFFENSIVE_FOUL: r"(?P<player>.+) turnover, offensive foul",
    Kind.TURNOVER: r"(?P<player>.+) turnover, out of play",
    Kind.OFFENSIVE_REBOUND: r"Offensive rebound by (?P<player>.+)",
    Kind.TEAM_OFFENSIVE_REBOUND: r"Offensive rebound, .+ keep it",
    Kind.REBOUND: r"Rebound by (?P<player>.+)",
    Kind.TEAM_REBOUND: r"Rebound, .+ ball",
    Kind.SUBSTITUTION: r"Subs in: (?P<player>.+)",
    Kind.SHOT_CLOCK: r"Shot clock violation",
    Kind.TIME_EXPIRED: r"Time expires before a shot",
    Kind.RAN_OUT_CLOCK: r"Time runs out with the lead"}.items()}


def read_play(text: str) -> Facts:
    for kind, pattern in PATTERNS.items():
        if match := pattern.fullmatch(text):
            found = match.groupdict()
            made = int(found.get("made") or found.get("result") == "makes")
            tried = int(found.get("tried") or kind == Kind.TECHNICAL)
            return Facts(kind, found.get("player") or "", found.get("other") or "", SHOTS.get(found.get("shot"), ""), bool(found.get("fast")), made, tried)
    return Facts(Kind.OTHER)
