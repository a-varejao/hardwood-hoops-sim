import logging
import time
from pathlib import Path
from threading import Lock, Thread

from hoops_sim.game import Game
from hoops_sim.google_sheet import GoogleSheetService
from hoops_sim.league import League
from hoops_sim.lineups import Lineup, get_league_lineups
from hoops_sim.team_game import get_four_factors

from .league_games import PlayedGame, ScheduledGame
from .rating_service import RatingService

SECONDS_BETWEEN_SHEET_READS = 180
KEPT_STATS = ("pts", "ast", "stl", "blk", "tov", "pf", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "plus_minus")


class SimService:
    def __init__(self, data_folder: Path, ratings: RatingService):
        self.data_folder, self.ratings = data_folder, ratings
        self.lock = Lock()
        self.league = self.last_loaded = None
        self.forget()

    def forget(self) -> None:
        self.read_at = float("-inf")

    @property
    def is_due(self) -> bool:
        return time.monotonic() - self.read_at > SECONDS_BETWEEN_SHEET_READS

    def get_last_loaded(self) -> tuple[League, dict[int, Lineup]]:
        if not self.last_loaded:
            self.get_lineups()
        elif self.is_due and not self.lock.locked():
            Thread(target=self._refresh, daemon=True).start()
        return self.last_loaded

    def _refresh(self) -> None:
        try:
            self.get_lineups()
        except Exception:
            logging.getLogger(__name__).exception("The lineups couldn't be refreshed")

    def get_lineups(self) -> dict[int, Lineup]:
        with self.lock:
            if self.is_due:
                self.read_at = time.monotonic()
                try:
                    self._load()
                except Exception:
                    self.forget()
                    raise
            return self.lineups

    def _load(self) -> None:
        league = League(self.data_folder, GoogleSheetService().get_players(), self.ratings.get_sim_ratings(),
                        last_model=self.league and self.league.model)
        lineups = get_league_lineups(league)
        self.ratings.update(league, lineups)
        self.league, self.lineups = self.last_loaded = league, lineups

    def play(self, scheduled: ScheduledGame) -> PlayedGame:
        lineups, is_playoffs = self.get_lineups(), scheduled.stage.is_playoffs
        home, away = (lineups[team_id].playoff_team if is_playoffs else lineups[team_id].team for team_id in scheduled.team_ids)
        result = Game(self.league.model, home, away, play_by_play=True, playoffs=is_playoffs).play()
        home, away = result["home_team"], result["away_team"]
        return PlayedGame(**vars(scheduled), home_pts=result["home_pts"], away_pts=result["away_pts"], periods=result["periods"],
                          home_box=get_box(result["home_box"]), away_box=get_box(result["away_box"]),
                          by_period={"home": home["by_period"], "away": away["by_period"]},
                          four_factors={"home": get_four_factors(home, away), "away": get_four_factors(away, home)}, plays=result["plays"])


def get_box(engine_box: list[dict]) -> list[dict]:
    return [{"id": line["id"], "name": line["name"], "min": round(line["sec"] / 60, 1), "reb": line["orb"] + line["drb"],
             **{stat: line[stat] for stat in KEPT_STATS}} for line in engine_box]
