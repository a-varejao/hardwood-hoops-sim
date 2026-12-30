import re
from enum import StrEnum, auto
from typing import NamedTuple

from hoops_sim.enums import ShotStyle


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
    style: str = ""
    fast_break: bool = False
    made: int = 0
    tried: int = 0


OLD_RIM_SHOT = "shot at the rim"
RIM_STYLES = (OLD_RIM_SHOT, ShotStyle.DUNK, ShotStyle.ALLEY_OOP, ShotStyle.PUTBACK_DUNK, ShotStyle.PUTBACK, ShotStyle.LAYUP,
              ShotStyle.DRIVING_LAYUP, ShotStyle.CLOSE_RANGE)
STYLES = (OLD_RIM_SHOT, *ShotStyle)
SHOT = rf"an? (?P<fast>fast-break )?(?P<style>{'|'.join(STYLES)})"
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
            style = found.get("style") or ""
            shot = get_shot_area(style) if style else "three" if found.get("shot") == "three" else ""
            return Facts(kind, found.get("player") or "", found.get("other") or "", shot, style, bool(found.get("fast")), made, tried)
    return Facts(Kind.OTHER)


def get_shot_area(style: str) -> str:
    if style in RIM_STYLES:
        return "rim"
    return "three" if style.endswith("three") else "mid-range"
