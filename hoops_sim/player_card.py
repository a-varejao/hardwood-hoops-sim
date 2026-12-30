import re
import unicodedata
from dataclasses import dataclass

from .enums import CreationTier, SpacingTier

LINEUP_RATES = ("usage", "offensive_rebounding", "defensive_rebounding", "assists", "steals", "blocks", "shooting_fouls",
                "floor_fouls", "offensive_fouls_drawn", "pace")

SHOOTER_THREES = 3.0
SOME_SPACING_THREES = 2.0
IGNORED_THREES = 1.0

FEWEST_CREATED = 0.14
CLOSE_TO_CREATOR = 0.10

NBA_NAMES = {"shai g alexander": "shai gilgeous alexander", "nahshon hyland": "bones hyland", "dom barlow": "dominick barlow",
             "scottie pippen": "scotty pippen", "mohamed bamba": "mo bamba"}


@dataclass
class PlayerCard:
    name: str
    position_group: str
    player_id: int | None = None
    nba_id: str | None = None
    nba_team: str | None = None
    possessions: float = 0.0
    minutes: float = 0.0
    real_minutes: float | None = None

    usage: float = 0.0
    turnovers: float = 0.0
    live_ball_share: float = 0.0
    fouled_on_two: float = 0.0
    fouled_on_three: float = 0.0
    rim_share: float = 0.0
    mid_range_share: float = 0.0
    three_share: float = 0.0
    rim_pct: float = 0.0
    mid_range_pct: float = 0.0
    three_pct: float = 0.0
    and_one: float = 0.0
    free_throw_pct: float = 0.0
    assisted_on_two: float = 0.0
    assisted_on_three: float = 0.0

    dunk_share: float = 0.0
    short_share: float = 0.0
    corner_share: float = 0.0

    offensive_rebounding: float = 0.0
    defensive_rebounding: float = 0.0
    assists: float = 0.0
    steals: float = 0.0
    blocks: float = 0.0
    shooting_fouls: float = 0.0
    floor_fouls: float = 0.0
    offensive_fouls_drawn: float = 0.0
    pace: float = 0.0

    impact_off: float = 0.0
    impact_def: float = 0.0
    shot_quality_off: float = 0.0
    shot_quality_def: float = 0.0

    @property
    def impact(self) -> float:
        return self.impact_off + self.impact_def

    @property
    def on_ball(self) -> float:
        assisted = (1 - self.three_share) * self.assisted_on_two + self.three_share * self.assisted_on_three
        return self.usage * (1 - assisted)

    @property
    def creation(self) -> float:
        return self.on_ball + self.assists

    @property
    def creation_tier(self) -> CreationTier:
        if self.creation >= FEWEST_CREATED:
            return CreationTier.ENOUGH
        return CreationTier.CLOSE if self.creation >= CLOSE_TO_CREATOR else CreationTier.LOW

    @property
    def threes_made(self) -> float:
        return 100 * self.usage * self.three_share * self.three_pct

    @property
    def spacing(self) -> float:
        return min(1.0, max(0.0, self.threes_made - IGNORED_THREES) / (SHOOTER_THREES - IGNORED_THREES))

    @property
    def spacing_tier(self) -> SpacingTier:
        if self.threes_made >= SHOOTER_THREES:
            return SpacingTier.YES
        return SpacingTier.SOME if self.threes_made >= SOME_SPACING_THREES else SpacingTier.NO


def normalize_name(name: str) -> str:
    name = "".join(c for c in unicodedata.normalize("NFKD", name or "") if not unicodedata.combining(c)).lower()
    name = re.sub(r"[.'’]", "", name).replace("-", " ").strip()
    name = re.sub(r"\s+(jr|sr|ii|iii|iv)$", "", name)
    return re.sub(r"\s+", " ", name)
