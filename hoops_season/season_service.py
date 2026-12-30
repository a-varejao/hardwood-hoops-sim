from pathlib import Path

from hoops_sim.game import Play
from hoops_sim.league_data import LeagueData

from .enums import Source
from .league_games import PlayedDay, PlayedGame
from .season import Season
from .season_store import DayAlreadyPlayedError, SeasonStore
from .sim_service import SimService

CURRENT_SEASON = "official"
SEED = "seed-official-2"
SIMS_EVERY_GAME = "sims-every-game.txt"


class SeasonOverError(Exception):
    pass


class SeasonService:
    def __init__(self, store: SeasonStore, sim: SimService, data_folder: Path):
        self.store, self.sim, self.data_folder = store, sim, data_folder
        self.load_data()

    def load_data(self) -> None:
        self.data = LeagueData(self.data_folder)
        self.sim.forget()
        self._add_nba_live_days()

    @property
    def sims_every_game(self) -> bool:
        return self.store.get_text(SIMS_EVERY_GAME) == "yes"

    def restart(self, sims_every_game: bool) -> None:
        self.store.save_file(SIMS_EVERY_GAME, b"yes" if sims_every_game else b"no")
        self.store.delete_days(CURRENT_SEASON, "")
        self._add_nba_live_days()

    def _add_nba_live_days(self) -> None:
        if self.sims_every_game:
            return
        last_date = self.get_season().last_date or ""
        try:
            self.store.add_days(CURRENT_SEASON, [PlayedDay.from_json(day) for day in self.data.nba_live_days if day["date"] > last_date])
        except DayAlreadyPlayedError:
            pass

    def can_start_new_season(self) -> bool:
        season = self.get_season()
        return not season.next_games or all(day.source == Source.NBA_LIVE for day in season.days.values())

    def put_away_season(self) -> None:
        self.store.archive_season(CURRENT_SEASON, self.data.season)

    def get_plays(self, game: PlayedGame) -> list[Play]:
        return self.store.get_plays(CURRENT_SEASON, game.date, game.key)

    def get_season(self) -> Season:
        return Season(self.data, self.store.get_days(CURRENT_SEASON))

    def sim_next_day(self) -> PlayedDay:
        season = self.get_season()
        if not season.next_games:
            raise SeasonOverError("The season is over")
        seed = self.store.get_secret(SEED)
        games = [self.sim.play(game, f"{seed}|{game.key}") for game in season.next_games]
        lineups = {team_id: self.sim.lineups[team_id] for game in games for team_id in game.team_ids}
        changes = {self.data.teams[team_id]["name"]: lineup.changes for team_id, lineup in lineups.items() if lineup.changes}
        day = PlayedDay(season.next_date, Source.SIM, games, changes)
        self.store.add_days(CURRENT_SEASON, [day])
        return day

    def undo_from(self, date: str) -> None:
        simmed = [day.date for day in self.store.get_days(CURRENT_SEASON) if day.source == Source.SIM and day.date >= date]
        if simmed:
            self.store.delete_days(CURRENT_SEASON, min(simmed))
            self._add_nba_live_days()
