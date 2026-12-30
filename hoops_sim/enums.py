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


class CreationTier(StrEnum):
    ENOUGH = "enough"
    CLOSE = "close"
    LOW = "low"


class ShotType(StrEnum):
    RIM = "rim"
    MID_RANGE = "mid-range"
    THREE = "three"
    FREE_THROW = "free throw"


class ShotStyle(StrEnum):
    DUNK = "dunk"
    ALLEY_OOP = "alley-oop"
    PUTBACK_DUNK = "putback dunk"
    PUTBACK = "putback"
    LAYUP = "layup"
    DRIVING_LAYUP = "driving layup"
    CLOSE_RANGE = "close-range shot"
    FLOATER = "floater"
    HOOK = "hook shot"
    SHORT_JUMPER = "short jumper"
    MID_RANGE = "mid-range jumper"
    PULL_UP = "pull-up jumper"
    STEP_BACK = "step-back jumper"
    FADEAWAY = "fadeaway jumper"
    TURNAROUND = "turnaround jumper"
    THREE = "three"
    CORNER_THREE = "corner three"
    PULL_UP_THREE = "pull-up three"
    STEP_BACK_THREE = "step-back three"
