from dataclasses import dataclass, field
from datetime import date, timedelta

from .enums import Stage
from .league_games import PlayedGame, ScheduledGame
from .standings import CONFERENCES, Standings

FIRST_ROUND_SEEDS = ((1, 8), (4, 5), (3, 6), (2, 7))
HIGH_SEED_HOME_GAMES, FINALS_HOME_GAMES = (1, 2, 5, 7), (1, 2, 6, 7)
STAGE_STARTS = {Stage.PLAY_IN: 2, Stage.FIRST_ROUND: 6, Stage.SECOND_ROUND: 13, Stage.CONFERENCE_FINALS: 20, Stage.FINALS: 27}


@dataclass
class Series:
    stage: Stage
    conference: str
    high_seed: int
    high_team_id: int
    low_seed: int
    low_team_id: int
    first_date: str
    games: list[PlayedGame] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.stage.name}-{self.high_team_id}-{self.low_team_id}"

    @property
    def team_ids(self) -> tuple[int, int]:
        return self.high_team_id, self.low_team_id

    @property
    def wins_needed(self) -> int:
        return 1 if self.stage == Stage.PLAY_IN else 4

    @property
    def winner_id(self) -> int | None:
        return next((team_id for team_id in self.team_ids if self.get_wins(team_id) == self.wins_needed), None)

    @property
    def loser_id(self) -> int | None:
        return next(team_id for team_id in self.team_ids if team_id != self.winner_id) if self.winner_id is not None else None

    def get_wins(self, team_id: int) -> int:
        return sum(game.winner_id == team_id for game in self.games)

    def get_seed(self, team_id: int) -> int:
        return self.high_seed if team_id == self.high_team_id else self.low_seed

    def get_next_game(self) -> ScheduledGame:
        number = len(self.games) + 1
        home_games = FINALS_HOME_GAMES if self.stage == Stage.FINALS else HIGH_SEED_HOME_GAMES
        home, away = self.team_ids if number in home_games else reversed(self.team_ids)
        return ScheduledGame(add_days(self.first_date, number - 1), home, away, self.stage, f"{self.key}-{number}", number)


class Playoffs:
    def __init__(self, standings: Standings, games: list[PlayedGame], season_end: str):
        self.standings = standings
        self.season_end = season_end
        self.games_by_series = {}
        for game in games:
            if game.stage != Stage.REGULAR:
                self.games_by_series.setdefault(game.key.rpartition("-")[0], []).append(game)
        self.series: list[Series] = []
        if standings.is_final:
            self.seeds = {conference: [record.team_id for record in standings.get_table(conference)] for conference in CONFERENCES}
            self._play_bracket()

    @property
    def champion_id(self) -> int | None:
        finals = self.get_stage(Stage.FINALS)
        return finals[0].winner_id if finals else None

    def get_stage(self, stage: Stage) -> list[Series]:
        return [series for series in self.series if series.stage == stage]

    def get_next_games(self) -> list[ScheduledGame]:
        upcoming = [series.get_next_game() for series in self.series if series.winner_id is None]
        return [game for game in upcoming if game.date == min(game.date for game in upcoming)]

    def _add_series(self, stage: Stage, conference: str, high: tuple[int, int], low: tuple[int, int], days_later: int = 0) -> Series:
        series = Series(stage, conference, *high, *low, add_days(self.season_end, STAGE_STARTS[stage] + days_later))
        series.games = self.games_by_series.get(series.key, [])
        self.series.append(series)
        return series

    def _is_over(self) -> bool:
        return all(series.winner_id is not None for series in self.series)

    def _play_bracket(self) -> None:
        self._add_play_in()
        if not self._is_over():
            return
        for conference in CONFERENCES:
            for high, low in FIRST_ROUND_SEEDS:
                self._add_series(Stage.FIRST_ROUND, conference, (high, self.seeds[conference][high - 1]), (low, self.seeds[conference][low - 1]))
        for stage in (Stage.SECOND_ROUND, Stage.CONFERENCE_FINALS):
            if not self._is_over():
                return
            for first, second in self._get_pairs(Stage(stage - 1)):
                high, low = sorted([(series.get_seed(series.winner_id), series.winner_id) for series in (first, second)])
                self._add_series(stage, first.conference, high, low)
        if self._is_over():
            self._add_finals()

    def _add_play_in(self) -> None:
        openers = {}
        for conference in CONFERENCES:
            seeds = self.seeds[conference]
            openers[conference] = [self._add_series(Stage.PLAY_IN, conference, (high, seeds[high - 1]), (high + 1, seeds[high])) for high in (7, 9)]
        if not self._is_over():
            return
        for conference, (seven_eight, nine_ten) in openers.items():
            loser, winner = seven_eight.loser_id, nine_ten.winner_id
            last_chance = self._add_series(Stage.PLAY_IN, conference, (seven_eight.get_seed(loser), loser), (nine_ten.get_seed(winner), winner), days_later=1)
            self.seeds[conference][6:8] = [seven_eight.winner_id, last_chance.winner_id]

    def _get_pairs(self, stage: Stage) -> list[tuple[Series, Series]]:
        series = self.get_stage(stage)
        return list(zip(series[::2], series[1::2]))

    def _add_finals(self) -> None:
        champions = [(series.get_seed(series.winner_id), series.winner_id) for series in self.get_stage(Stage.CONFERENCE_FINALS)]
        records = {team_id: self.standings.records[team_id] for _, team_id in champions}

        def get_strength(champion):
            record = records[champion[1]]
            return record.wins, record.get_record_against(list(records))[0], record.point_difference

        self._add_series(Stage.FINALS, "", *sorted(champions, key=get_strength, reverse=True))


def add_days(day: str, count: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=count)).isoformat()
