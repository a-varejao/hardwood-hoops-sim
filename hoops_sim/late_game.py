from .enums import ChanceStart, LatePlan
from .possession_model import SHOT_CLOCK

LATE_SECONDS = 60
MOST_CHASING = 12
SECONDS_PER_SCORE = 10
LEAST_TO_HOLD = 4
SECONDS_TO_SCORE = 4


def choose_late_plan(period: int, clock: float, lead: int, start: ChanceStart, most_fouling: float) -> LatePlan | None:
    if period < 4 or clock > LATE_SECONDS:
        return None
    is_shot_clock_off = clock <= SHOT_CLOCK
    extra_possessions = (abs(lead) + 2) // 3 - 1
    if lead > 0:
        if lead <= most_fouling and SECONDS_TO_SCORE * extra_possessions <= clock <= SHOT_CLOCK + SECONDS_PER_SCORE * extra_possessions:
            return LatePlan.GET_FOULED
        return LatePlan.RUN_OUT if is_shot_clock_off else LatePlan.RUN_CLOCK
    if is_shot_clock_off and lead >= -2:
        return LatePlan.LAST_SHOT if clock > LEAST_TO_HOLD and start != ChanceStart.OFFENSIVE_REBOUND else None
    if lead == 0 or lead < -MOST_CHASING:
        return None
    return LatePlan.NEED_THREE if is_shot_clock_off else LatePlan.HURRY
