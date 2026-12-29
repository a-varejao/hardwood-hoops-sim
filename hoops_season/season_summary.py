from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from .enums import Source, Stage
from .league_games import PlayedDay, PlayedGame
from .standings import SEASON_GAMES

PLAYER_STATS = ("pts", "reb", "ast", "stl", "blk", "tpm")
LONGEST_LIST = 10
SERIES_WINS = 4


@dataclass
class Mark:
    value: float
    team_id: int
    season: str
    is_live: bool
    name: str = ""
    date: str = ""
    opponent_id: int | None = None
    losses: int | None = None


@dataclass
class PlayerSeason:
    player_id: int
    name: str
    team_id: int
    is_playoffs: bool
    is_live: bool
    games: int = 0
    pts: int = 0
    reb: int = 0
    ast: int = 0
    stl: int = 0
    blk: int = 0
    tpm: int = 0

    def add_line(self, line: dict) -> None:
        self.games += line["min"] > 0
        for stat in PLAYER_STATS:
            setattr(self, stat, getattr(self, stat) + line[stat])


@dataclass
class SeasonSummary:
    season: str
    teams: dict[int, list[str]]
    is_live: bool
    finals: dict | None = None
    team_seasons: list[Mark] = field(default_factory=list)
    win_streaks: list[Mark] = field(default_factory=list)
    losing_streaks: list[Mark] = field(default_factory=list)
    regular_marks: dict[str, list[Mark]] = field(default_factory=dict)
    playoff_marks: dict[str, list[Mark]] = field(default_factory=dict)
    players: list[PlayerSeason] = field(default_factory=list)

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, saved: dict) -> "SeasonSummary":
        read_marks = lambda marks: [Mark(**mark) for mark in marks]
        return cls(**saved | {"teams": {int(team_id): names for team_id, names in saved["teams"].items()},
                              "players": [PlayerSeason(**player) for player in saved["players"]]}
                   | {name: read_marks(saved[name]) for name in ("team_seasons", "win_streaks", "losing_streaks")}
                   | {name: {stat: read_marks(marks) for stat, marks in saved[name].items()} for name in ("regular_marks", "playoff_marks")})


class SeasonSummarizer:
    def __init__(self, season: str, teams: dict[int, list[str]], days: list[PlayedDay]):
        self.season, self.teams = season, teams
        self.games = [(game, day.source == Source.NBA_LIVE) for day in days for game in day.games]

    def summarize(self) -> SeasonSummary:
        return SeasonSummary(self.season, self.teams, any(is_live for _, is_live in self.games), self._get_finals(), self._get_team_seasons(),
                             self._get_streaks(won=True), self._get_streaks(won=False), self._get_game_marks(False), self._get_game_marks(True), self._get_players())

    def _get_finals(self) -> dict | None:
        games = [game for game, _ in self.games if game.stage == Stage.FINALS]
        for winner_id in {game.winner_id for game in games}:
            wins = sum(game.winner_id == winner_id for game in games)
            if wins == SERIES_WINS:
                return {"winner_id": winner_id, "loser_id": games[0].get_opponent(winner_id), "wins": wins, "losses": len(games) - wins}
        return None

    def _get_results(self) -> dict[int, list[PlayedGame]]:
        results = {team_id: [] for team_id in self.teams}
        for game, _ in self.games:
            if game.stage == Stage.REGULAR:
                for team_id in game.team_ids:
                    results[team_id].append(game)
        return results

    def _get_team_seasons(self) -> list[Mark]:
        results = self._get_results()
        if any(len(games) != SEASON_GAMES for games in results.values()):
            return []
        wins = {team_id: sum(game.winner_id == team_id for game in games) for team_id, games in results.items()}
        is_live = any(is_live for _, is_live in self.games)
        return [Mark(won, team_id, self.season, is_live, losses=SEASON_GAMES - won) for team_id, won in sorted(wins.items(), key=lambda item: -item[1])]

    def _get_streaks(self, won: bool) -> list[Mark]:
        is_live = any(is_live for _, is_live in self.games)
        streaks = []
        for team_id, games in self._get_results().items():
            longest = Mark(0, team_id, self.season, is_live)
            length = 0
            for game in games:
                length = length + 1 if (game.winner_id == team_id) == won else 0
                if length > longest.value:
                    longest = Mark(length, team_id, self.season, is_live, date=game.date)
            streaks.append(longest)
        return pick_highest(streaks)

    def _get_game_marks(self, is_playoffs: bool) -> dict[str, list[Mark]]:
        games = [(game, is_live) for game, is_live in self.games if (game.stage != Stage.REGULAR) == is_playoffs]
        team_stats: dict[str, Callable] = {"team_pts": lambda game, team_id: game.get_points(team_id),
                                           "margin": lambda game, team_id: game.get_points(team_id) - game.get_points(game.get_opponent(team_id))}
        marks = {stat: [Mark(line[stat], team_id, self.season, is_live, line["name"], game.date, game.get_opponent(team_id))
                        for game, is_live in games for team_id in game.team_ids for line in game.get_box(team_id)] for stat in PLAYER_STATS}
        marks |= {stat: [Mark(get_value(game, team_id), team_id, self.season, is_live, "", game.date, game.get_opponent(team_id))
                         for game, is_live in games for team_id in game.team_ids] for stat, get_value in team_stats.items()}
        return {stat: [mark for source in (True, False) for mark in pick_highest([mark for mark in found if mark.is_live == source])] for stat, found in marks.items()}

    def _get_players(self) -> list[PlayerSeason]:
        players = {}
        for game, is_live in self.games:
            is_playoffs = game.stage != Stage.REGULAR
            for team_id in game.team_ids:
                for line in game.get_box(team_id):
                    player = players.setdefault((line["id"], is_playoffs, is_live), PlayerSeason(line["id"], line["name"], team_id, is_playoffs, is_live))
                    player.name, player.team_id = line["name"], team_id
                    player.add_line(line)
        return [player for player in players.values() if player.games]


def pick_highest(marks: list[Mark]) -> list[Mark]:
    return sorted(marks, key=lambda mark: (-mark.value, mark.date or mark.season))[:LONGEST_LIST]
