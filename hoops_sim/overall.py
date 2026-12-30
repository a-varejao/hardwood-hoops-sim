from .impact import Impact

AVERAGE_OVERALL = 77.4
IMPACT_PER_POINT = 0.36
STAR_OVERALL = 95  # points above this count double
STAR_IMPACT = IMPACT_PER_POINT * (STAR_OVERALL - AVERAGE_OVERALL)
HIGHEST_OVERALL = 99

LEAGUE_SHARE = 0.5


def get_overall_impact(overall: float) -> float:
    return IMPACT_PER_POINT * (overall - AVERAGE_OVERALL + max(0, overall - STAR_OVERALL))


def get_exact_overall(impact: float) -> float:
    over_star = max(0.0, impact - STAR_IMPACT)
    return AVERAGE_OVERALL + (impact - over_star / 2) / IMPACT_PER_POINT


def get_shown_overall(impact: float) -> int:
    return min(HIGHEST_OVERALL, round(get_exact_overall(impact)))


def add_league_overall(blend: Impact, overall: float) -> Impact:
    total = LEAGUE_SHARE * get_overall_impact(overall) + (1 - LEAGUE_SHARE) * sum(blend)
    change = (total - sum(blend)) / 2
    return Impact(blend.offense + change, blend.defense + change)
