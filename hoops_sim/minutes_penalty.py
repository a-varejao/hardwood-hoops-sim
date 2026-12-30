from dataclasses import replace

from .overall import get_exact_overall, get_overall_impact
from .player_card import PlayerCard

PENALTIES = {10: 1, 20: 2}

RATES_KEPT = {10: {"steals": 0.967, "blocks": 0.927, "offensive_rebounding": 0.929},
              20: {"steals": 0.934, "blocks": 0.886, "offensive_rebounding": 0.854}}


def get_mark_passed(card: PlayerCard, planned_minutes: float) -> int | None:
    if card.real_minutes is None:
        return None
    minutes_over = round(planned_minutes - card.real_minutes, 1)
    return max((mark for mark in PENALTIES if minutes_over >= mark), default=None)


def get_minutes_penalty(card: PlayerCard, planned_minutes: float) -> int:
    return PENALTIES.get(get_mark_passed(card, planned_minutes), 0)


def apply_minutes_penalty(card: PlayerCard, planned_minutes: float) -> PlayerCard:
    mark = get_mark_passed(card, planned_minutes)
    if mark is None:
        return card
    per_side = (card.impact - get_overall_impact(get_exact_overall(card.impact) - PENALTIES[mark])) / 2
    rates = {rate: getattr(card, rate) * kept for rate, kept in RATES_KEPT[mark].items()}
    return replace(card, impact_off=card.impact_off - per_side, impact_def=card.impact_def - per_side, **rates)
