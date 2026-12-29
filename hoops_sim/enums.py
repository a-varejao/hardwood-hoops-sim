from enum import StrEnum


class ChanceStart(StrEnum):
    STEAL = "steal"
    DEFENSIVE_REBOUND = "defensive rebound"
    MADE_SHOT = "made shot"
    MADE_FREE_THROW = "made free throw"
    DEAD_BALL = "dead ball"
    OFFENSIVE_REBOUND = "offensive rebound"


class LatePlan(StrEnum):
    GET_FOULED = "the other team has to foul"
    RUN_CLOCK = "ahead, shoot late in the shot clock"
    RUN_OUT = "ahead, no need to shoot"
    LAST_SHOT = "tied or down 1 or 2, hold for the last shot"
    NEED_THREE = "down 3 or more with the shot clock off"
    HURRY = "behind"


class SpacingTier(StrEnum):
    YES = "Yes"
    SOME = "Some"
    NO = "No"


class ShotType(StrEnum):
    RIM = "rim"
    MID_RANGE = "mid-range"
    THREE = "three"
    FREE_THROW = "free throw"
