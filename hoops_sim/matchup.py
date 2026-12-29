from itertools import accumulate
from typing import NamedTuple

from .enums import ShotType
from .player_card import PlayerCard

STEALS_POWER = 1.24
FOULS_POWER = 0.62
OFFENSIVE_REBOUNDING_POWER = 1.10
DEFENSIVE_REBOUNDING_POWER = 0.70
SPACING_TWO_PCT = 0.013

OWN_SHOT_SHARE = 0.25
PASSING_POWER = 2.0

CROWDED_TWO_PCT = 0.03
MOST_NON_SHOOTERS = 2
PLAYOFF_CROWDING = 1.5
FEWEST_CREATED = 0.12
NO_CREATOR = 1.4
RIM_PCT_PER_BLOCK, MID_RANGE_PCT_PER_BLOCK = 1.3, 0.6
MAX_SHOT_QUALITY = 0.45
FAST_BREAK_RIM_BOOST = 1.5

BLOCKED_SHARE = {ShotType.RIM: 0.29, ShotType.MID_RANGE: 0.14, ShotType.THREE: 0.013}


class ShotOption(NamedTuple):
    shot_type: ShotType
    share: float
    make_pct: float


class BallUser(NamedTuple):
    usage_share: float
    live_turnover: float
    dead_turnover: float
    fouled_on_two: float
    fouled_on_three: float
    shot_quality: float
    shot_shares: tuple
    make_pcts: tuple
    and_one: float
    free_throw_pct: float
    assisted_on_two: float
    assisted_on_three: float

    @property
    def shot(self) -> float:
        return 1 - self.live_turnover - self.dead_turnover - self.fouled_on_two - self.fouled_on_three


class Matchup:
    def __init__(self, model, offense: list[PlayerCard], defense: list[PlayerCard], home_edge: float = 0.0, playoffs: bool = False):
        average = model.average_player

        def compare(players, rate):
            return sum(getattr(player, rate) for player in players) / (5 * getattr(average, rate))

        team_quality = sum(p.shot_quality_off for p in offense)
        shot_quality = home_edge - sum(p.shot_quality_def for p in defense) + get_creation_change(offense)
        passing = sum(p.assists for p in offense)

        steals = compare(defense, "steals") ** STEALS_POWER
        charges = 0.8 + 0.2 * compare(defense, "offensive_fouls_drawn")
        fouls = compare(defense, "shooting_fouls") ** FOULS_POWER
        blocks = compare(defense, "blocks")
        extra_blocks = sum(p.blocks for p in defense) - 5 * average.blocks

        spacing = get_spacing_change(5 * average.spacing - sum(p.spacing for p in offense), playoffs)

        total_usage = sum(p.usage for p in offense)
        self.ball_users = []
        for p in offense:
            helped = ((passing - p.assists) / (4 * average.assists)) ** PASSING_POWER
            self.ball_users.append(BallUser(
                usage_share=p.usage / total_usage,
                live_turnover=clamp(p.turnovers * p.live_ball_share * steals, 0.005, 0.4),
                dead_turnover=clamp(p.turnovers * (1 - p.live_ball_share) * charges, 0.005, 0.3),
                fouled_on_two=clamp(p.fouled_on_two * fouls, 0.002, 0.4),
                fouled_on_three=clamp(p.fouled_on_three * fouls, 0.0002, 0.1),
                shot_quality=shot_quality + team_quality - (1 - OWN_SHOT_SHARE) * p.shot_quality_off,
                shot_shares=(p.rim_share, p.mid_range_share, p.three_share),
                make_pcts=(p.rim_pct + spacing - RIM_PCT_PER_BLOCK * extra_blocks, p.mid_range_pct + spacing - MID_RANGE_PCT_PER_BLOCK * extra_blocks, p.three_pct),
                and_one=p.and_one * fouls,
                free_throw_pct=p.free_throw_pct,
                assisted_on_two=scale_odds(p.assisted_on_two, helped),
                assisted_on_three=scale_odds(p.assisted_on_three, helped)))
        self.usage_cutoffs = list(accumulate(user.usage_share for user in self.ball_users))

        rebounding = (compare(offense, "offensive_rebounding") ** OFFENSIVE_REBOUNDING_POWER
                      * compare(defense, "defensive_rebounding") ** -DEFENSIVE_REBOUNDING_POWER)
        self.offensive_rebound_pct = {shot: scale_odds(pct, rebounding) for shot, pct in model.league.offensive_rebound_pct.items()}
        self.blocked_share = {shot: clamp(share * blocks, 0, 0.8) for shot, share in BLOCKED_SHARE.items()}
        self.tempo = 1 + sum(p.pace - average.pace for p in offense) / model.league.first_chance_seconds
        self.floor_foul = model.floor_foul * compare(defense, "floor_fouls")

        self.assists = [p.assists for p in offense]
        self.offensive_rebounding = [p.offensive_rebounding for p in offense]
        self.defensive_rebounding = [p.defensive_rebounding for p in defense]
        self.steals = [p.steals for p in defense]
        self.blocks = [p.blocks for p in defense]
        self.shooting_fouls = [p.shooting_fouls for p in defense]
        self.floor_fouls = [p.floor_fouls for p in defense]

    def get_shot_options(self, user: BallUser, extra_quality: float, fast_break: bool) -> tuple[ShotOption, ShotOption, ShotOption]:
        rim, mid_range, three = user.shot_shares
        if fast_break:
            rim *= FAST_BREAK_RIM_BOOST
            total = rim + mid_range + three
            rim, mid_range, three = rim / total, mid_range / total, three / total
        rim_pct, mid_range_pct, three_pct = user.make_pcts
        quality = clamp(extra_quality + user.shot_quality, -MAX_SHOT_QUALITY, MAX_SHOT_QUALITY)
        return (ShotOption(ShotType.RIM, rim, clamp(rim_pct + quality / 2, 0.05, 0.95)),
                ShotOption(ShotType.MID_RANGE, mid_range, clamp(mid_range_pct + quality / 2, 0.05, 0.9)),
                ShotOption(ShotType.THREE, three, clamp(three_pct + quality / 3, 0.03, 0.8)))


def clamp(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


def get_creation_change(offense: list[PlayerCard]) -> float:
    missing = max(0.0, FEWEST_CREATED - max(player.creation for player in offense))
    return -NO_CREATOR * missing


def get_spacing_change(non_shooters: float, playoffs: bool = False) -> float:
    crowding = CROWDED_TWO_PCT * (PLAYOFF_CROWDING if playoffs else 1)
    return -SPACING_TWO_PCT * non_shooters - crowding * max(0.0, non_shooters - MOST_NON_SHOOTERS)


def scale_odds(pct: float, factor: float) -> float:
    return pct * factor / (1 - pct + pct * factor)
