from enum import StrEnum


class ChanceStart(StrEnum):
    STEAL = "steal"
    DEFENSIVE_REBOUND = "defensive rebound"
    MADE_SHOT = "made shot"
    MADE_FREE_THROW = "made free throw"
    DEAD_BALL = "dead ball"
    OFFENSIVE_REBOUND = "offensive rebound"


class ShotType(StrEnum):
    RIM = "rim"
    MID_RANGE = "mid-range"
    THREE = "three"
    FREE_THROW = "free throw"
