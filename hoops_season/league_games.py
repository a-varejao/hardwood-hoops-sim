from dataclasses import asdict, dataclass, field

from hoops_sim.game import Play
from hoops_sim.substitutions import FOUL_LIMIT

from .enums import Stage


@dataclass
class ScheduledGame:
    date: str
    home_team_id: int
    away_team_id: int
    stage: Stage = Stage.REGULAR
    key: str = ""
    game_number: int | None = None

    @property
    def team_ids(self) -> tuple[int, int]:
        return self.home_team_id, self.away_team_id

    def get_opponent(self, team_id: int) -> int:
        return self.away_team_id if team_id == self.home_team_id else self.home_team_id


@dataclass
class PlayedGame(ScheduledGame):
    home_pts: int = 0
    away_pts: int = 0
    home_box: list[dict] = field(default_factory=list)
    away_box: list[dict] = field(default_factory=list)
    periods: int = 4
    by_period: dict | None = None
    four_factors: dict | None = None
    plays: list[Play] = field(default_factory=list)

    @property
    def winner_id(self) -> int:
        return self.home_team_id if self.home_pts > self.away_pts else self.away_team_id

    @property
    def loser_id(self) -> int:
        return self.get_opponent(self.winner_id)

    def get_points(self, team_id: int) -> int:
        return self.home_pts if team_id == self.home_team_id else self.away_pts

    def get_box(self, team_id: int) -> list[dict]:
        return self.home_box if team_id == self.home_team_id else self.away_box


@dataclass
class PlayedDay:
    date: str
    source: str
    games: list[PlayedGame]
    lineup_changes: dict[str, list[str]] = field(default_factory=dict)

    def to_json(self) -> dict:
        day = asdict(self)
        for game in day["games"]:
            del game["plays"]
        return day

    def get_plays(self) -> dict[str, list[Play]]:
        return {game.key: game.plays for game in self.games if game.plays}

    @classmethod
    def from_json(cls, day: dict) -> "PlayedDay":
        games = [PlayedGame(**{**game, "stage": Stage(game["stage"])}) for game in day["games"]]
        for line in (line for game in games for line in game.home_box + game.away_box if line.get("pf")):
            line["pf"] = min(FOUL_LIMIT, line["pf"])
        return cls(day["date"], day["source"], games, day["lineup_changes"])
