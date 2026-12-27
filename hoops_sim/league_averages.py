from dataclasses import dataclass

from .enums import ChanceStart, ShotType


@dataclass
class StartAverages:
    points: float
    seconds: float


@dataclass
class LeagueAverages:
    points: float
    effective_fg_pct: float
    starts: dict[ChanceStart, StartAverages]
    offensive_rebound_pct: dict[ShotType, float]
    first_chance_seconds: float
    second_chance_points: float
    second_chance_seconds: float
    offensive_rebounds: float
    shots: float
    floor_fouls: float
    technical_fouls: float
    shot_clock_violations: float
    bonus_share: float
    per_100: dict[str, float]
