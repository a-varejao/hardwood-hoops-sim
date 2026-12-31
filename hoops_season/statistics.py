from dataclasses import dataclass, field

from .enums import Per
from .league_games import PlayedGame

COUNTED = ("fgm", "fga", "tpm", "tpa", "ftm", "fta", "tov", "blk", "stl", "reb", "ast", "pts")
DETAILED = ("orb", "drb", "pf")
SAVED_FOR_PLAYERS = ("player_id", "name", "team_id", "starts", "games", "minutes", *COUNTED)
SAVED_FOR_TEAMS = ("team_id", "points_against", "games", "minutes", *COUNTED)
FREE_THROW_CHANCES = 0.44
USUAL_OFFENSIVE_REBOUNDS = 0.26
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

    @property
    def true_shooting(self) -> float:
        chances = self.fga + FREE_THROW_CHANCES * self.fta
        return 100 * self.pts / (2 * chances) if chances else 0.0


@dataclass
class PlayingTime:
    games: int = 0
    minutes: float = 0.0
    possessions: float = 0.0

    def add(self, minutes: float, possessions: float) -> None:
        self.games += minutes > 0
        self.minutes += minutes
        self.possessions += possessions

    def count(self, per: Per) -> float:
        return {Per.GAME: self.games, Per.MINUTES: self.minutes / 36, Per.POSSESSIONS: self.possessions / 100}[per]


@dataclass
class PlayerTotals(StatTotals):
    player_id: int = 0
    name: str = ""
    team_id: int = 0
    starts: int = 0
    orb: int = 0
    drb: int = 0
    pf: int = 0
    time: PlayingTime = field(default_factory=PlayingTime)
    detailed_time: PlayingTime = field(default_factory=PlayingTime)

    def add_game(self, line: dict, possessions: float) -> None:
        self.add_line(line)
        self.time.add(line["min"], possessions)
        if "orb" in line:
            self.orb += line["orb"]
            self.drb += line["reb"] - line["orb"]
            self.pf += line["pf"]
            self.detailed_time.add(line["min"], possessions)

    def get_rate(self, stat: str, per: Per) -> float | None:
        count = (self.detailed_time if stat in DETAILED else self.time).count(per)
        return getattr(self, stat) / count if count else None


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
            possessions = (estimate_possessions(game.home_box) + estimate_possessions(game.away_box)) / 2
            for team_id in game.team_ids:
                self._add_game(game, team_id, possessions)

    def to_json(self) -> dict:
        return {"players": [[getattr(player, name) for name in SAVED_FOR_PLAYERS] for player in self.players.values()],
                "teams": [[getattr(team, name) for name in SAVED_FOR_TEAMS] for team in self.teams.values()]}

    @classmethod
    def from_json(cls, teams: dict[int, dict], league_players: dict[int, dict], saved: dict) -> "Statistics":
        statistics = cls(teams, league_players, [])
        for row in saved["players"]:
            player = PlayerTotals(**dict(zip(SAVED_FOR_PLAYERS, row)))
            statistics.players[player.player_id] = player
        for row in saved["teams"]:
            team = TeamTotals(**dict(zip(SAVED_FOR_TEAMS, row)))
            statistics.teams[team.team_id] = team
        return statistics

    def _add_game(self, game: PlayedGame, team_id: int, possessions: float) -> None:
        box, team = game.get_box(team_id), self.teams[team_id]
        team.games += 1
        team.points_against += game.get_points(game.get_opponent(team_id))
        self.latest_lineups[team_id] = [line["id"] for line in box]
        minutes = sum(line["min"] for line in box) / 5
        for spot, line in enumerate(box):
            player = self.players.setdefault(line["id"], PlayerTotals(player_id=line["id"]))
            player.name, player.team_id = line["name"], team_id
            player.games += line["min"] > 0
            player.starts += spot < 5
            player.add_game(line, possessions * line["min"] / minutes)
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


def estimate_possessions(box: list[dict]) -> float:
    shots, makes, free_throws, turnovers = (sum(line[stat] for line in box) for stat in ("fga", "fgm", "fta", "tov"))
    if all("orb" in line for line in box):
        offensive_rebounds = sum(line["orb"] for line in box)
    else:
        offensive_rebounds = USUAL_OFFENSIVE_REBOUNDS * (shots - makes)
    return shots + FREE_THROW_CHANCES * free_throws + turnovers - offensive_rebounds
