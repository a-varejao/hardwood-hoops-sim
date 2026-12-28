import math
from dataclasses import astuple, dataclass, field

from .enums import ChanceStart, ShotType
from .league_averages import LeagueAverages
from .matchup import OWN_SHOT_SHARE, BallUser, Matchup
from .player_card import PlayerCard

SHOT_CLOCK, SECOND_CHANCE_SHOT_CLOCK = 24.0, 14.0
POINTS = {ShotType.RIM: 2, ShotType.MID_RANGE: 2, ShotType.THREE: 3}
AND_ONE_ON_THREE = 0.007
HOME_EDGE = 1.72
CHANCES_PER_POSSESSION = 1.165
CLOSE_GAME_BOOST = 1.22

FAST_BREAK_SECONDS = 7.0
FAST_BREAK_QUALITY = 0.20
FAST_BREAK_STARTS = (ChanceStart.STEAL, ChanceStart.DEFENSIVE_REBOUND)


@dataclass
class ChanceValue:
    points: float = 0.0
    endings: dict = field(default_factory=lambda: dict.fromkeys(ChanceStart, 0.0))

    def add_miss(self, matchup: Matchup, share: float, shot_type: ShotType) -> None:
        offensive_rebound = matchup.offensive_rebound_pct[shot_type]
        self.endings[ChanceStart.OFFENSIVE_REBOUND] += share * offensive_rebound
        self.endings[ChanceStart.DEFENSIVE_REBOUND] += share * (1 - offensive_rebound)

    def add_free_throws(self, matchup: Matchup, user: BallUser, share: float, count: int) -> None:
        self.points += share * count * user.free_throw_pct
        self.endings[ChanceStart.MADE_FREE_THROW] += share * user.free_throw_pct
        self.add_miss(matchup, share * (1 - user.free_throw_pct), ShotType.FREE_THROW)


class PossessionModel:
    def __init__(self, league: LeagueAverages, average_player: PlayerCard):
        self.league = league
        self.average_player = average_player
        self.average_lineup = [average_player] * 5
        self.floor_foul = league.floor_fouls / CHANCES_PER_POSSESSION
        self.shot_clock_violation = league.shot_clock_violations / 1.14
        self.time_tables = {start: self._get_time_table(start) for start in ChanceStart}
        self.start_quality = dict.fromkeys(ChanceStart, 0.0)
        self._fit_start_quality()
        self.average_points = self.get_points_per_possession(self.average_lineup, self.average_lineup)[0]
        self.home_edge = self._fit_home_edge()
        self.fitted_cards = {}

    def is_made_from(self, league: LeagueAverages, average_player: PlayerCard) -> bool:
        return (self.league, self.average_player) == (league, average_player)

    def _get_time_table(self, start: ChanceStart) -> list[float]:
        league = self.league
        if start == ChanceStart.OFFENSIVE_REBOUND:
            return get_time_table(league.second_chance_seconds, 1.1, SECOND_CHANCE_SHOT_CLOCK)
        first_chance_seconds = league.starts[start].seconds - league.offensive_rebounds * league.second_chance_seconds
        return get_time_table(first_chance_seconds, 1.7 if start in FAST_BREAK_STARTS else 7.0, SHOT_CLOCK)

    def _get_fast_break_share(self, start: ChanceStart) -> float:
        if start not in FAST_BREAK_STARTS:
            return 0.0
        times = self.time_tables[start]
        return sum(seconds < FAST_BREAK_SECONDS for seconds in times) / len(times)

    def _fit_start_quality(self) -> None:
        average_matchup = Matchup(self, self.average_lineup, self.average_lineup)
        for _ in range(4):
            for start in (ChanceStart.OFFENSIVE_REBOUND, *self.league.starts):
                if start == ChanceStart.OFFENSIVE_REBOUND:
                    target = self.league.second_chance_points
                else:
                    target = self.league.starts[start].points - 0.85 * self.league.technical_fouls
                low, high = -0.6, 0.6
                for _ in range(22):
                    self.start_quality[start] = (low + high) / 2
                    if self.get_possession_values(average_matchup)[start].points < target:
                        low = self.start_quality[start]
                    else:
                        high = self.start_quality[start]

    def _fit_home_edge(self) -> float:
        edge = 0.01
        for _ in range(4):
            home, away = self.get_points_per_possession(self.average_lineup, self.average_lineup, edge)
            edge *= CLOSE_GAME_BOOST * HOME_EDGE / 100 / (home - away)
        return edge

    def fit_shot_quality(self, card: PlayerCard) -> None:
        card.shot_quality_off = card.shot_quality_def = 0.0
        unfitted = astuple(card)
        if unfitted not in self.fitted_cards:
            self._fit_shot_quality(card)
            self.fitted_cards[unfitted] = card.shot_quality_off, card.shot_quality_def
        card.shot_quality_off, card.shot_quality_def = self.fitted_cards[unfitted]

    def _fit_shot_quality(self, card: PlayerCard) -> None:
        lineup = [card] + [self.average_player] * 4
        own_shots = card.usage / (card.usage + 4 * self.average_player.usage)
        helped = 1 - (1 - OWN_SHOT_SHARE) * own_shots
        for _ in range(5):
            scored, allowed = self.get_points_per_possession(lineup, self.average_lineup)
            card.shot_quality_off += (CLOSE_GAME_BOOST * card.impact_off / 100 - (scored - self.average_points)) / (helped * self.league.shots)
            card.shot_quality_def += (CLOSE_GAME_BOOST * card.impact_def / 100 - (self.average_points - allowed)) / self.league.shots

    def get_points_per_possession(self, home: list[PlayerCard], away: list[PlayerCard], home_edge: float = 0.0) -> tuple[float, float]:
        home_values = self.get_possession_values(Matchup(self, home, away, home_edge))
        away_values = self.get_possession_values(Matchup(self, away, home, -home_edge))
        home_starts = {start: 1 / len(self.league.starts) for start in self.league.starts}
        for _ in range(20):
            away_starts = self._get_next_starts(home_starts, home_values)
            home_starts = self._get_next_starts(away_starts, away_values)
        return (sum(share * home_values[start].points for start, share in home_starts.items()),
                sum(share * away_values[start].points for start, share in away_starts.items()))

    @staticmethod
    def _get_next_starts(starts: dict, values: dict) -> dict:
        shares = {ending: sum(share * values[start].endings[ending] for start, share in starts.items()) for ending in starts}
        total = sum(shares.values())
        return {ending: share / total for ending, share in shares.items()}

    def get_possession_values(self, matchup: Matchup) -> dict[ChanceStart, ChanceValue]:
        values = {start: self._get_chance_value(matchup, start) for start in ChanceStart}
        second_chance = values[ChanceStart.OFFENSIVE_REBOUND]
        second_chances = 1 / (1 - second_chance.endings[ChanceStart.OFFENSIVE_REBOUND])
        full = {}
        for start, value in values.items():
            extra = value.endings[ChanceStart.OFFENSIVE_REBOUND] * second_chances
            full[start] = ChanceValue(value.points + extra * second_chance.points,
                                      {ending: value.endings[ending] + extra * second_chance.endings[ending] for ending in self.league.starts})
        return full

    def _get_chance_value(self, matchup: Matchup, start: ChanceStart) -> ChanceValue:
        value = ChanceValue()
        bonus = self.league.bonus_share
        bonus_foul = matchup.floor_foul * bonus / (1 - matchup.floor_foul * (1 - bonus))
        fast_breaks = self._get_fast_break_share(start)
        value.endings[ChanceStart.DEAD_BALL] += self.shot_clock_violation

        for user in matchup.ball_users:
            uses = user.usage_share * (1 - self.shot_clock_violation)
            value.add_free_throws(matchup, user, uses * bonus_foul, 2)
            uses *= 1 - bonus_foul
            value.endings[ChanceStart.STEAL] += uses * user.live_turnover
            value.endings[ChanceStart.DEAD_BALL] += uses * user.dead_turnover
            value.add_free_throws(matchup, user, uses * user.fouled_on_two, 2)
            value.add_free_throws(matchup, user, uses * user.fouled_on_three, 3)

            for fast_break, share in ((True, fast_breaks), (False, 1 - fast_breaks)):
                quality = self.start_quality[start] + (FAST_BREAK_QUALITY if fast_break else 0)
                for option in matchup.get_shot_options(user, quality, fast_break):
                    attempts = uses * user.shot * share * option.share
                    makes = attempts * option.make_pct
                    and_ones = makes * (AND_ONE_ON_THREE if option.shot_type == ShotType.THREE else user.and_one)
                    value.points += makes * POINTS[option.shot_type]
                    value.endings[ChanceStart.MADE_SHOT] += makes - and_ones
                    value.add_free_throws(matchup, user, and_ones, 1)
                    value.add_miss(matchup, attempts - makes, option.shot_type)
        return value


def get_time_table(average: float, shape: float, shot_clock: float, size: int = 256) -> list[float]:
    grid = [(i + 0.5) * shot_clock / 600 for i in range(600)]
    low, high = 0.05, 60.0
    for _ in range(40):
        scale = (low + high) / 2
        weights = [seconds ** (shape - 1) * math.exp(-seconds / scale) for seconds in grid]
        if sum(seconds * weight for seconds, weight in zip(grid, weights)) / sum(weights) < average:
            low = scale
        else:
            high = scale

    table, position, covered, total = [], 0, 0.0, sum(weights)
    for i in range(size):
        while position < len(weights) - 1 and covered + weights[position] < (i + 0.5) / size * total:
            covered += weights[position]
            position += 1
        table.append(max(0.6, grid[position]))
    return table
