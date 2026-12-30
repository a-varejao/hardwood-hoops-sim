import random

from .enums import ShotStyle, ShotType
from .player_card import PlayerCard

CREATOR = 0.13
ALLEY_OOPS = {"G": 0.1, "W": 0.2, "B": 0.35}
FLOATERS = {"G": 0.75, "W": 0.4, "B": 0.2}
HOOKS = 0.6
STRETCH_BIG = 0.5


class ShotStyler:
    def __init__(self, seed):
        self.random = random.Random(seed and f"{seed} shots").random

    def get_style(self, card: PlayerCard, shot_type: ShotType, made: bool, assisted: bool, fast_break: bool, is_putback: bool) -> ShotStyle:
        if not made:
            assisted = self.random() < (card.assisted_on_three if shot_type == ShotType.THREE else card.assisted_on_two)
        if shot_type == ShotType.RIM:
            return self._get_rim_style(card, made, assisted, fast_break, is_putback)
        if shot_type == ShotType.THREE:
            return self._get_three_style(card, assisted, fast_break)
        return self._get_mid_range_style(card, assisted, fast_break)

    def _get_rim_style(self, card: PlayerCard, made: bool, assisted: bool, fast_break: bool, is_putback: bool) -> ShotStyle:
        is_dunk = made and self.random() < card.dunk_share
        if is_putback:
            return ShotStyle.PUTBACK_DUNK if is_dunk else ShotStyle.PUTBACK
        if is_dunk:
            return ShotStyle.ALLEY_OOP if assisted and self.random() < ALLEY_OOPS[card.position_group] else ShotStyle.DUNK
        if assisted or fast_break:
            return ShotStyle.LAYUP
        return ShotStyle.CLOSE_RANGE if plays_inside(card) else ShotStyle.DRIVING_LAYUP

    def _get_mid_range_style(self, card: PlayerCard, assisted: bool, fast_break: bool) -> ShotStyle:
        if fast_break:
            return ShotStyle.MID_RANGE if assisted else ShotStyle.PULL_UP
        is_big = plays_inside(card)
        if self.random() < card.short_share:
            if is_big:
                return ShotStyle.HOOK if self.random() < HOOKS else ShotStyle.SHORT_JUMPER
            return ShotStyle.FLOATER if self.random() < FLOATERS[card.position_group] else ShotStyle.SHORT_JUMPER
        if assisted:
            return ShotStyle.MID_RANGE
        roll = self.random()
        if is_big:
            return ShotStyle.TURNAROUND if roll < 0.6 else ShotStyle.FADEAWAY
        if card.on_ball >= CREATOR and roll < 0.5:
            return ShotStyle.STEP_BACK if roll < 0.25 else ShotStyle.FADEAWAY
        return ShotStyle.PULL_UP

    def _get_three_style(self, card: PlayerCard, assisted: bool, fast_break: bool) -> ShotStyle:
        if assisted:
            return ShotStyle.CORNER_THREE if self.random() < card.corner_share / max(card.assisted_on_three, 0.3) else ShotStyle.THREE
        if plays_inside(card):
            return ShotStyle.THREE
        is_step_back = card.on_ball >= CREATOR and not fast_break and self.random() < 0.5
        return ShotStyle.STEP_BACK_THREE if is_step_back else ShotStyle.PULL_UP_THREE


def plays_inside(card: PlayerCard) -> bool:
    return card.position_group == "B" and card.three_share < STRETCH_BIG
