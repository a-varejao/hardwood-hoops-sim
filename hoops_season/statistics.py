from dataclasses import dataclass

from .league_games import PlayedGame

COUNTED = ("fgm", "fga", "tpm", "tpa", "ftm", "fta", "tov", "blk", "stl", "reb", "ast", "pts")
LEADER_CATEGORIES = {"pts": ("Points", 30), "reb": ("Rebounds", 10), "ast": ("Assists", 10), "blk": ("Blocks", 10), "stl": ("Steals", 10)}
LEADER_DECIMALS = {"blk": 2, "stl": 2}
LEADER_SHARE_OF_GAMES = 0.7


@dataclass
class StatTotals:
    games: int = 0
    minutes: float = 0.0
    fgm: int = 0
    fga: int = 0
    tpm: int = 0
    tpa: int = 0
    ftm: int = 0
    fta: int = 0
    tov: int = 0
    blk: int = 0
    stl: int = 0
    reb: int = 0
    ast: int = 0
    pts: int = 0

    def add_line(self, line: dict) -> None:
        self.minutes += line["min"]
        for stat in COUNTED:
            setattr(self, stat, getattr(self, stat) + line[stat])

    def get_average(self, stat: str) -> float:
        return getattr(self, stat) / self.games if self.games else 0.0

    def get_shooting(self, kind: str) -> float:
        attempts = getattr(self, f"{kind}a")
        return 100 * getattr(self, f"{kind}m") / attempts if attempts else 0.0


@dataclass
class PlayerTotals(StatTotals):
    player_id: int = 0
    name: str = ""
    team_id: int = 0
    starts: int = 0


@dataclass
class TeamTotals(StatTotals):
    team_id: int = 0
    points_against: int = 0

    @property
    def average_margin(self) -> float:
        return (self.pts - self.points_against) / self.games if self.games else 0.0


class Statistics:
    def __init__(self, teams: dict[int, dict], league_players: dict[int, dict], games: list[PlayedGame]):
        self.league_players = league_players
        self.players: dict[int, PlayerTotals] = {}
        self.teams = {team_id: TeamTotals(team_id=team_id) for team_id in teams}
        self.latest_lineups = {team_id: [] for team_id in teams}
        for game in games:
            for team_id in game.team_ids:
                self._add_game(game, team_id)

    def _add_game(self, game: PlayedGame, team_id: int) -> None:
        box, team = game.get_box(team_id), self.teams[team_id]
        team.games += 1
        team.points_against += game.get_points(game.get_opponent(team_id))
        self.latest_lineups[team_id] = [line["id"] for line in box]
        for spot, line in enumerate(box):
            player = self.players.setdefault(line["id"], PlayerTotals(player_id=line["id"]))
            player.name, player.team_id = line["name"], team_id
            player.games += line["min"] > 0
            player.starts += spot < 5
            player.add_line(line)
            team.add_line(line)

    def get_team_players(self, team_id: int) -> list[PlayerTotals]:
        players = [self.players[player_id] for player_id in self.latest_lineups[team_id]]
        return [player for player in players if player.team_id == team_id]

    def _get_last_name(self, player: PlayerTotals) -> str:
        first_name = self.league_players.get(player.player_id, {}).get("first_name") or player.name.split()[0]
        return player.name.removeprefix(first_name).strip()

    def get_leaders(self, stat: str, count: int, everyone: bool = False) -> list[PlayerTotals]:
        share = 0 if everyone else LEADER_SHARE_OF_GAMES
        eligible = [player for player in self.players.values() if player.games and player.games >= share * self.teams[player.team_id].games]
        by_name = sorted(eligible, key=self._get_last_name, reverse=True)
        return sorted(by_name, key=lambda player: -round(player.get_average(stat), LEADER_DECIMALS.get(stat, 1)))[:count]
