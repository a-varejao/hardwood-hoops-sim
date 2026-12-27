from dataclasses import asdict, dataclass, field

from .player_card import PlayerCard
from .team import Team


@dataclass
class BoxScore:
    sec: float = 0.0
    pts: int = 0
    fgm: int = 0
    fga: int = 0
    tpm: int = 0
    tpa: int = 0
    ftm: int = 0
    fta: int = 0
    orb: int = 0
    drb: int = 0
    ast: int = 0
    stl: int = 0
    blk: int = 0
    tov: int = 0
    pf: int = 0
    plus_minus: int = 0


class PlayerGame:
    def __init__(self, card: PlayerCard, planned_minutes: float):
        self.card = card
        self.name = card.name
        self.planned_minutes = planned_minutes
        self.box = BoxScore()


@dataclass
class Tally:
    count: int = 0
    points: int = 0


@dataclass
class TeamStats:
    possessions: int = 0
    shot_clock_violations: int = 0
    team_offensive_rebounds: int = 0
    team_defensive_rebounds: int = 0
    after_steals: Tally = field(default_factory=Tally)
    second_chances: Tally = field(default_factory=Tally)
    fast_breaks: Tally = field(default_factory=Tally)


class TeamGame:
    def __init__(self, team: Team):
        self.name = team.name
        self.players = [PlayerGame(card, minutes) for card, minutes in zip(team.players, team.minutes)]
        self.starters = [self.players[i] for i in team.starters]
        self.closers = [self.players[i] for i in team.closers]
        self.lineup = self.in_roster_order(self.starters)
        self.stats = TeamStats()
        self.points = 0
        self.points_by_period = []
        self.start_period()

    def start_period(self) -> None:
        self.fouls = 0
        self.late_fouls = 0

    def end_period(self) -> None:
        self.points_by_period.append(self.points - sum(self.points_by_period))

    @property
    def in_penalty(self) -> bool:
        return self.fouls >= 5 or self.late_fouls >= 2

    def in_roster_order(self, players) -> tuple[PlayerGame, ...]:
        return tuple(player for player in self.players if player in players)

    def get_box_score(self) -> list[dict]:
        return [{"name": player.name, "id": player.card.player_id, **asdict(player.box)} for player in self.players]

    def get_totals(self) -> dict:
        totals = {stat: sum(getattr(player.box, stat) for player in self.players) for stat in asdict(BoxScore()) if stat not in ("sec", "plus_minus")}
        return {**asdict(self.stats), **totals, "by_period": self.points_by_period}


def get_four_factors(team: dict, opponent: dict) -> dict[str, float]:
    offensive_rebounds = team["orb"] + team["team_offensive_rebounds"]
    defensive_rebounds = opponent["drb"] + opponent["team_defensive_rebounds"]
    return {"eFG%": 100 * (team["fgm"] + 0.5 * team["tpm"]) / max(1, team["fga"]),
            "TOV%": 100 * (team["tov"] + team["shot_clock_violations"]) / max(1, team["possessions"]),
            "OREB%": 100 * offensive_rebounds / max(1, offensive_rebounds + defensive_rebounds),
            "FT rate": 100 * team["ftm"] / max(1, team["fga"])}
