from typing import NamedTuple

from .impact import Impact

AVERAGE_RATING = 75
RATING_PER_IMPACT = 2.25


class Rating(NamedTuple):
    offense: float
    defense: float

    @classmethod
    def from_impact(cls, impact: Impact) -> "Rating":
        return cls(*(round(AVERAGE_RATING + RATING_PER_IMPACT * side, 2) for side in impact))

    def to_impact(self) -> Impact:
        return Impact(*((side - AVERAGE_RATING) / RATING_PER_IMPACT for side in self))

    @property
    def shown(self) -> tuple[int, int]:
        return round(self.offense), round(self.defense)

    @property
    def overall(self) -> int:
        return sum(self.shown) - AVERAGE_RATING
