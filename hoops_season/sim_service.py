import time
from pathlib import Path

from hoops_sim.game import Game
from hoops_sim.google_sheet import GoogleSheetService
from hoops_sim.league import League
from hoops_sim.lineups import Lineup, get_league_lineups
from hoops_sim.team_game import get_four_factors

from .league_games import PlayedGame, ScheduledGame

SECONDS_BETWEEN_SHEET_READS = 180
KEPT_STATS = ("pts", "ast", "stl", "blk", "tov", "pf", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "plus_minus")


class SimService:
    def __init__(self, data_folder: Path):
        self.data_folder = data_folder
        self.forget()

    def forget(self) -> None:
        self.read_at = float("-inf")

    def get_lineups(self) -> dict[int, Lineup]:
        if time.monotonic() - self.read_at > SECONDS_BETWEEN_SHEET_READS:
            self.league = League(self.data_folder, GoogleSheetService().get_players())
            self.lineups = get_league_lineups(self.league)
            self.read_at = time.monotonic()
        return self.lineups

    def play(self, scheduled: ScheduledGame, seed: str | None = None) -> PlayedGame:
        lineups = self.get_lineups()
        result = Game(self.league.model, lineups[scheduled.home_team_id].team, lineups[scheduled.away_team_id].team, seed).play()
        home, away = result["home_team"], result["away_team"]
        return PlayedGame(**vars(scheduled), home_pts=result["home_pts"], away_pts=result["away_pts"], periods=result["periods"],
                          home_box=get_box(result["home_box"]), away_box=get_box(result["away_box"]),
                          by_period={"home": home["by_period"], "away": away["by_period"]},
                          four_factors={"home": get_four_factors(home, away), "away": get_four_factors(away, home)})


def get_box(engine_box: list[dict]) -> list[dict]:
    return [{"id": line["id"], "name": line["name"], "min": round(line["sec"] / 60, 1), "reb": line["orb"] + line["drb"],
             **{stat: line[stat] for stat in KEPT_STATS}} for line in engine_box]
