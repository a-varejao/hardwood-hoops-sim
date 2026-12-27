import re
import unicodedata
from dataclasses import dataclass

LINEUP_RATES = ("usage", "offensive_rebounding", "defensive_rebounding", "assists", "steals", "blocks", "shooting_fouls",
                "floor_fouls", "offensive_fouls_drawn", "pace")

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

    offensive_rebounding: float = 0.0
    defensive_rebounding: float = 0.0
    assists: float = 0.0
    steals: float = 0.0
    blocks: float = 0.0
    shooting_fouls: float = 0.0
    floor_fouls: float = 0.0
    offensive_fouls_drawn: float = 0.0
    pace: float = 0.0

    epm_off: float = 0.0
    epm_def: float = 0.0
    shot_quality_off: float = 0.0
    shot_quality_def: float = 0.0

    @property
    def epm(self) -> float:
        return self.epm_off + self.epm_def


def normalize_name(name: str) -> str:
    name = "".join(c for c in unicodedata.normalize("NFKD", name or "") if not unicodedata.combining(c)).lower()
    name = re.sub(r"[.'’]", "", name).replace("-", " ").strip()
    name = re.sub(r"\s+(jr|sr|ii|iii|iv)$", "", name)
    return re.sub(r"\s+", " ", name)
