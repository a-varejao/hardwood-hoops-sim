from functools import cached_property

from hoops_sim.league_data import LeagueData

from .enums import Source, Stage
from .four_factors import FourFactors
from .league_games import PlayedDay, PlayedGame, ScheduledGame
from .playoffs import Playoffs
from .standings import Standings
from .statistics import Statistics


class Season:
    def __init__(self, data: LeagueData, days: list[PlayedDay]):
        self.teams, self.players = data.teams, data.players
        self.days = {day.date: day for day in days}
        self.schedule: dict[str, list[ScheduledGame]] = {}
        for game in data.schedule:
            scheduled = ScheduledGame(game["game_date"], game["home_team_id"], game["away_team_id"], key=str(game["seq"]))
            self.schedule.setdefault(scheduled.date, []).append(scheduled)

    @cached_property
    def games(self) -> list[PlayedGame]:
        return [game for day in self.days.values() for game in day.games]

    @cached_property
    def playoffs(self) -> Playoffs:
        return Playoffs(self.get_standings(), self.games, max(self.schedule))

    @property
    def last_date(self) -> str | None:
        return max(self.days, default=None)

    def get_simmed_dates(self) -> list[str]:
        return sorted(date for date, day in self.days.items() if day.source == Source.SIM)

    @cached_property
    def next_games(self) -> list[ScheduledGame]:
        unplayed = [date for date in self.schedule if date not in self.days]
        return self.schedule[min(unplayed)] if unplayed else self.playoffs.get_next_games()

    @property
    def next_date(self) -> str | None:
        return self.next_games[0].date if self.next_games else None

    def get_dates(self) -> list[str]:
        return sorted({*self.schedule, *self.days, *([self.next_date] if self.next_date else [])})

    def get_games(self, date: str) -> list[ScheduledGame]:
        if date in self.days:
            return self.days[date].games
        return self.next_games if date == self.next_date else self.schedule.get(date, [])

    def get_played(self, team_id: int) -> list[PlayedGame]:
        return [game for game in self.games if team_id in game.team_ids]

    def get_upcoming(self, team_id: int) -> list[ScheduledGame]:
        return [game for date in self.get_dates() if date not in self.days for game in self.get_games(date) if team_id in game.team_ids]

    def get_standings(self, date: str | None = None) -> Standings:
        return Standings(self.teams, self._get_games_through(date))

    def get_statistics(self, date: str | None = None, playoffs: bool = False) -> Statistics:
        return Statistics(self.teams, self.players, [game for game in self._get_games_through(date) if (game.stage != Stage.REGULAR) == playoffs])

    def get_four_factors(self) -> FourFactors:
        return FourFactors([game for game in self.games if game.stage == Stage.REGULAR])

    def _get_games_through(self, date: str | None) -> list[PlayedGame]:
        return [game for game in self.games if date is None or game.date <= date]
