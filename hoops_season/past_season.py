from dataclasses import dataclass

from .enums import Stage
from .league_games import PlayedGame
from .standings import Standings
from .statistics import Statistics


@dataclass
class PastSeason:
    teams: dict[int, dict]
    standings: Standings
    regular_season: Statistics
    playoffs: Statistics

    def get_standings(self) -> Standings:
        return self.standings

    def get_statistics(self, playoffs: bool = False) -> Statistics:
        return self.playoffs if playoffs else self.regular_season

    def to_json(self) -> dict:
        return {"teams": {team_id: [team["name"], team["abbrev"]] for team_id, team in self.teams.items()}, "standings": self.standings.to_json(),
                "regular_season": self.regular_season.to_json(), "playoffs": self.playoffs.to_json()}

    @classmethod
    def from_json(cls, saved: dict, current_teams: dict[int, dict], players: dict[int, dict]) -> "PastSeason":
        teams = {}
        for team_id, team in current_teams.items():
            name, abbrev = saved["teams"][str(team_id)]
            teams[team_id] = team | {"name": name, "abbrev": abbrev, "has_moved": name != team["name"]}
        return cls(teams, Standings.from_json(teams, saved["standings"]),
                   *(Statistics.from_json(teams, players, saved[part]) for part in ("regular_season", "playoffs")))

    @classmethod
    def from_games(cls, teams: dict[int, dict], players: dict[int, dict], games: list[PlayedGame]) -> "PastSeason":
        parts = [[game for game in games if (game.stage != Stage.REGULAR) == playoffs] for playoffs in (False, True)]
        return cls(teams, Standings(teams, games), *(Statistics(teams, players, part) for part in parts))
