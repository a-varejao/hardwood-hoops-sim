import json
from dataclasses import dataclass
from threading import Lock

from hoops_sim.league import League
from hoops_sim.lineups import Lineup
from hoops_sim.rating import Rating

from .season_store import SeasonStore

LEAGUE_RATINGS, RAW_RATINGS = "league-ratings", "raw-ratings"
MOST_POINTS_APART = 3
LOWEST_RATING, HIGHEST_RATING = 40, 99


@dataclass
class RatedPlayer:
    player_id: int
    name: str
    position: str
    team_id: int | None
    rating: Rating
    raw: Rating

    @property
    def change(self) -> int:
        return self.raw.overall - self.rating.overall

    @property
    def is_out_of_range(self) -> bool:
        return abs(self.change) > MOST_POINTS_APART


class RatingService:
    def __init__(self, store: SeasonStore):
        self.store = store
        self.lock = Lock()

    def get_ratings(self) -> dict[int, Rating]:
        return {int(player_id): Rating(*rating) for player_id, rating in self._read(LEAGUE_RATINGS).items()}

    def get_players(self) -> list[RatedPlayer]:
        ratings = self.get_ratings()
        players = [RatedPlayer(**{**player, "raw": Rating(*player["raw"])}, rating=ratings[player["player_id"]])
                   for player in self._read(RAW_RATINGS).get("players", [])]
        return sorted(players, key=lambda player: (-player.rating.overall, -player.raw.overall, player.name))

    def update(self, league: League, lineups: dict[int, Lineup]) -> None:
        with self.lock:
            ratings = self.get_ratings()
            if league.raw_ratings.keys() - ratings.keys():
                self._save(LEAGUE_RATINGS, league.raw_ratings | ratings)
        team_ids = {player_id: team_id for team_id, lineup in lineups.items() for player_id in lineup.roster}
        raw = {"players": [{"player_id": player_id, "name": league.players[player_id]["name"], "position": league.players[player_id]["position"],
                            "team_id": team_ids.get(player_id), "raw": rating} for player_id, rating in league.raw_ratings.items()]}
        self._save(RAW_RATINGS, raw)

    def change(self, player_id: int, offense: int, defense: int) -> None:
        if not all(LOWEST_RATING <= side <= HIGHEST_RATING for side in (offense, defense)):
            raise ValueError(f"Offense and defense go from {LOWEST_RATING} to {HIGHEST_RATING}")
        with self.lock:
            ratings = self.get_ratings()
            old = ratings[player_id]
            ratings[player_id] = Rating(*(before if new == shown else new for before, shown, new in zip(old, old.shown, (offense, defense))))
            self._save(LEAGUE_RATINGS, ratings)

    def _read(self, name: str) -> dict:
        return json.loads(self.store.get_text(name) or "{}")

    def _save(self, name: str, content: dict) -> None:
        self.store.save_file(name, json.dumps(content, ensure_ascii=False).encode())
