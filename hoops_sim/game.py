import math
import random
from bisect import bisect_left
from typing import NamedTuple

from .enums import ChanceStart, LatePlan, ShotStyle, ShotType
from .late_game import choose_late_plan
from .matchup import BallUser, Matchup, clamp, get_creation_change
from .possession_model import (AND_ONE_ON_THREE, FAST_BREAK_QUALITY, FAST_BREAK_SECONDS, FAST_BREAK_STARTS, POINTS,
                               SECOND_CHANCE_SHOT_CLOCK, SHOT_CLOCK, PossessionModel)
from .shot_styler import ShotStyler
from .substitutions import CLOSING_SECONDS, FOUL_LIMIT, choose_lineup
from .team import Team
from .team_game import PlayerGame, TeamGame

TEMPO, TEMPO_SPREAD = 1.025, 0.045
LEAD_DRAG = 0.0024
OFFENSIVE_FOUL_SHARE = 0.24
TEAM_OFFENSIVE_REBOUND, TEAM_DEFENSIVE_REBOUND = 0.21, 0.075

PLAYOFF_TEMPO = 1.037
PLAYOFF_DEFENSE = 0.026

RUSHED_QUALITY = -0.35
BUZZER_SHOT = 0.6
BUZZER_SECONDS = 3
SUBSTITUTION_SECONDS = 200
PLANNED_SHOT_QUALITY = -0.35

NEED_THREE_SHARES = (0.2, 0.15, 0.65)
HURRY_TEMPO, ONE_SCORE_TEMPO = 0.4, 0.65
FOUL_SECONDS = 4
GIVE_UP_FROM, GIVE_UP_TO = 5.5, 10.5
CHASING_SHOT_QUALITY = -0.15
LAST_SHOT_SECONDS, BEHIND_SHOT_SECONDS = 2.5, 8

PUTBACK_SECONDS = 5


class Play(NamedTuple):
    period: int
    clock: str
    is_home: bool
    text: str
    home_pts: int
    away_pts: int


class Game:
    def __init__(self, model: PossessionModel, home: Team, away: Team, seed=None, neutral: bool = False, play_by_play: bool = False,
                 playoffs: bool = False):
        self.model = model
        self.home, self.away = TeamGame(home), TeamGame(away)
        self.home_edge = 0.0 if neutral else model.home_edge
        self.play_by_play = play_by_play
        self.playoffs = playoffs
        self.plays = []
        self.matchups = {}
        self.rng = random.Random(seed)
        self.random = self.rng.random
        self.shot_styler = ShotStyler(seed)
        self.offensive_rebounder = None
        self.period = 0
        self.most_fouling = GIVE_UP_FROM + (GIVE_UP_TO - GIVE_UP_FROM) * self.random()
        self.clock = 0.0
        self.elapsed = 0.0

    def play(self) -> dict:
        won_tip, lost_tip = (self.home, self.away) if self.random() < 0.5 else (self.away, self.home)
        self.tempo = TEMPO * math.exp(self.rng.gauss(0, TEMPO_SPREAD)) * (PLAYOFF_TEMPO if self.playoffs else 1)
        for starts_with_ball in (won_tip, lost_tip, lost_tip, won_tip):
            self.play_period(starts_with_ball)
        while self.home.points == self.away.points:
            self.play_period(self.away if self.random() < 0.5 else self.home)
        return self.get_result()

    def play_period(self, starts_with_ball: TeamGame) -> None:
        self.period += 1
        self.clock = 720.0 if self.period <= 4 else 300.0
        self.offense, self.defense = starts_with_ball, self.get_opponent(starts_with_ball)
        for team in (self.home, self.away):
            team.start_period()
        self.substitute(period_start=True)

        start, last_substitution = ChanceStart.DEAD_BALL, self.clock
        while self.clock > 0:
            before = self.clock
            start = self.play_possession(start)
            self.offense, self.defense = self.defense, self.offense

            fouled_out = any(player.box.pf >= FOUL_LIMIT for player in self.home.lineup + self.away.lineup)
            closing_time = self.period >= 4 and before > CLOSING_SECONDS >= self.clock
            if self.clock > 0 and (last_substitution - self.clock >= SUBSTITUTION_SECONDS or fouled_out or closing_time):
                self.substitute()
                last_substitution = self.clock
        for team in (self.home, self.away):
            team.end_period()

    def substitute(self, period_start: bool = False) -> None:
        for team in (self.home, self.away):
            margin = team.points - self.get_opponent(team).points
            lineup = choose_lineup(team, self.period, self.clock, self.elapsed, margin, period_start)
            coming_in = [player.name for player in lineup if player not in team.lineup]
            if coming_in and not period_start:
                self.log(f"Subs in: {', '.join(coming_in)}", team)
            team.lineup = lineup

    def play_possession(self, start: ChanceStart) -> ChanceStart:
        offense = self.offense
        self.matchup = self.get_matchup()
        self.had_fast_break = False
        self.offensive_rebounder = None
        clock_before, points_before = self.clock, offense.points

        self.check_technical_foul()
        next_start = self.play_chances(start)

        seconds, points = clock_before - self.clock, offense.points - points_before
        self.elapsed += seconds
        for player in self.home.lineup + self.away.lineup:
            player.box.sec += seconds
        offense.stats.possessions += 1
        if start == ChanceStart.STEAL:
            offense.stats.after_steals.count += 1
            offense.stats.after_steals.points += points
        if self.had_fast_break:
            offense.stats.fast_breaks.count += 1
            offense.stats.fast_breaks.points += points
        return next_start

    def play_chances(self, start: ChanceStart) -> ChanceStart:
        second_chances = self.offense.stats.second_chances
        restarted = False
        while self.clock > 0:
            points_before = self.offense.points
            ending = self.play_chance(start, restarted)
            if start == ChanceStart.OFFENSIVE_REBOUND:
                second_chances.points += self.offense.points - points_before

            if ending is None:
                restarted = True
                self.offensive_rebounder = None
                start = start if start == ChanceStart.OFFENSIVE_REBOUND else ChanceStart.DEAD_BALL
            elif ending == ChanceStart.OFFENSIVE_REBOUND:
                restarted = False
                start = ending
                second_chances.count += 1
            else:
                return ending
        return ChanceStart.DEAD_BALL

    def play_chance(self, start: ChanceStart, restarted: bool) -> ChanceStart | None:
        lead = self.offense.points - self.defense.points
        plan = choose_late_plan(self.period, self.clock, lead, start, self.most_fouling)
        if plan == LatePlan.GET_FOULED:
            return self.play_late_foul()
        if plan == LatePlan.RUN_OUT:
            self.clock = 0.0
            self.log("Time runs out with the lead")
            return ChanceStart.DEAD_BALL

        times = self.model.time_tables[start]
        usual_seconds = times[int(self.random() * len(times))]
        fast_break = usual_seconds < FAST_BREAK_SECONDS and start in FAST_BREAK_STARTS and plan != LatePlan.RUN_CLOCK
        seconds = min(SHOT_CLOCK, usual_seconds * (0.5 if restarted else 1.0) * self.tempo * self.matchup.tempo)
        if not fast_break:
            seconds = self.get_late_seconds(plan, start, lead, seconds)
        floor_foul = self.random() < self.matchup.floor_foul
        if floor_foul and not restarted:
            seconds *= 0.5

        has_shot_clock = self.clock > SHOT_CLOCK
        rushed = seconds >= self.clock
        if rushed:
            seconds = self.clock
            if self.random() > BUZZER_SHOT * min(1.0, self.clock / BUZZER_SECONDS):
                self.clock = 0.0
                self.log("Time expires before a shot")
                return ChanceStart.DEAD_BALL
        self.clock -= seconds
        if seconds > PUTBACK_SECONDS:
            self.offensive_rebounder = None

        if floor_foul and not rushed:
            return self.play_floor_foul()
        if has_shot_clock and self.random() < self.model.shot_clock_violation:
            self.offense.stats.shot_clock_violations += 1
            self.log("Shot clock violation")
            return ChanceStart.DEAD_BALL

        player, user = self.choose_shooter() if plan == LatePlan.NEED_THREE else self.choose_ball_user()
        roll = self.random()
        if roll < user.live_turnover:
            return self.play_live_turnover(player)
        if roll < user.live_turnover + user.dead_turnover:
            return self.play_dead_turnover(player)
        self.had_fast_break |= fast_break
        if roll < user.live_turnover + user.dead_turnover + user.fouled_on_two:
            return self.play_shooting_foul(player, user, 2)
        if roll < user.live_turnover + user.dead_turnover + user.fouled_on_two + user.fouled_on_three:
            return self.play_shooting_foul(player, user, 3)

        quality = (self.model.start_quality[start] + (FAST_BREAK_QUALITY if fast_break else 0)
                   + (RUSHED_QUALITY if rushed else 0)
                   + self.get_late_quality(plan, lead, fast_break) - (PLAYOFF_DEFENSE if self.playoffs else 0) - LEAD_DRAG * clamp(lead, -25, 25))
        return self.play_shot(player, user, quality, fast_break)

    def get_late_seconds(self, plan: LatePlan | None, start: ChanceStart, lead: int, seconds: float) -> float:
        if plan == LatePlan.RUN_CLOCK:
            shot_clock = SECOND_CHANCE_SHOT_CLOCK if start == ChanceStart.OFFENSIVE_REBOUND else SHOT_CLOCK
            return shot_clock - 1 - 5 * self.random()
        if plan == LatePlan.LAST_SHOT:
            left = self.random() * (LAST_SHOT_SECONDS if lead == 0 else BEHIND_SHOT_SECONDS)
            return max(self.clock - left, 0.5 * self.clock)
        if plan == LatePlan.HURRY and lead >= -3:
            return seconds * ONE_SCORE_TEMPO
        return seconds * HURRY_TEMPO if plan in (LatePlan.HURRY, LatePlan.NEED_THREE) else seconds

    def get_late_quality(self, plan: LatePlan | None, lead: int, fast_break: bool) -> float:
        if plan == LatePlan.NEED_THREE:
            return PLANNED_SHOT_QUALITY if lead == -3 else CHASING_SHOT_QUALITY
        return PLANNED_SHOT_QUALITY if plan == LatePlan.LAST_SHOT and not fast_break else 0.0

    def play_late_foul(self) -> ChanceStart | None:
        self.clock = max(0.0, self.clock - 0.5 - FOUL_SECONDS * self.random())
        if self.clock == 0:
            self.log("Time runs out with the lead")
            return ChanceStart.DEAD_BALL
        return self.play_floor_foul()

    def play_live_turnover(self, player: PlayerGame) -> ChanceStart:
        stealer = self.pick(self.defense.lineup, self.matchup.steals)
        player.box.tov += 1
        stealer.box.stl += 1
        self.log(f"{player.name} turnover, stolen by {stealer.name}")
        return ChanceStart.STEAL

    def play_dead_turnover(self, player: PlayerGame) -> ChanceStart:
        offensive_foul = self.random() < OFFENSIVE_FOUL_SHARE
        player.box.tov += 1
        player.box.pf += offensive_foul
        self.log(f"{player.name} turnover, {'offensive foul' if offensive_foul else 'out of play'}")
        return ChanceStart.DEAD_BALL

    def play_floor_foul(self) -> ChanceStart | None:
        fouler = self.call_foul(self.matchup.floor_fouls)
        if not self.defense.in_penalty:
            self.log(f"Floor foul on {fouler.name}, {self.offense.name} ball", self.defense)
            return None
        player, user = self.choose_ball_user()
        self.log(f"Floor foul on {fouler.name}, bonus free throws for {player.name}")
        return self.play_free_throws(player, user, 2)

    def play_shooting_foul(self, player: PlayerGame, user: BallUser, shots: int) -> ChanceStart:
        fouler = self.call_foul(self.matchup.shooting_fouls)
        self.log(f"{player.name} fouled by {fouler.name} on a {'three' if shots == 3 else 'shot'}")
        return self.play_free_throws(player, user, shots)

    def play_shot(self, player: PlayerGame, user: BallUser, quality: float, fast_break: bool) -> ChanceStart:
        rim, mid_range, three = self.matchup.get_shot_options(user, quality, fast_break)
        roll = self.random()
        shot = rim if roll < rim.share else mid_range if roll < rim.share + mid_range.share else three
        is_three = shot.shot_type == ShotType.THREE

        player.box.fga += 1
        player.box.tpa += is_three
        if self.random() >= shot.make_pct:
            return self.play_miss(player, shot.shot_type, fast_break)

        player.box.fgm += 1
        player.box.tpm += is_three
        self.add_points(player, POINTS[shot.shot_type])
        assist = ""
        if self.random() < (user.assisted_on_three if is_three else user.assisted_on_two):
            passing = [0 if teammate is player else assists for teammate, assists in zip(self.offense.lineup, self.matchup.assists)]
            passer = self.pick(self.offense.lineup, passing)
            passer.box.ast += 1
            assist = f" ({passer.name} assists)"
        self.log(f"{player.name} makes {self.get_shot_name(player, shot.shot_type, True, assist != '', fast_break)}{assist}")

        if self.random() < (AND_ONE_ON_THREE if is_three else user.and_one):
            fouler = self.call_foul(self.matchup.shooting_fouls)
            self.log(f"And one, foul on {fouler.name}")
            return self.play_free_throws(player, user, 1)
        return ChanceStart.MADE_SHOT

    def play_miss(self, player: PlayerGame, shot_type: ShotType, fast_break: bool) -> ChanceStart:
        block = ""
        if self.random() < self.matchup.blocked_share[shot_type]:
            blocker = self.pick(self.defense.lineup, self.matchup.blocks)
            blocker.box.blk += 1
            block = f", blocked by {blocker.name}"
        self.log(f"{player.name} misses {self.get_shot_name(player, shot_type, False, False, fast_break)}{block}")
        return self.play_rebound(shot_type)

    def get_shot_name(self, player: PlayerGame, shot_type: ShotType, made: bool, assisted: bool, fast_break: bool) -> str:
        is_putback = player is self.offensive_rebounder and not assisted
        style = self.shot_styler.get_style(player.card, shot_type, made, assisted, fast_break, is_putback)
        return f"a fast-break {style}" if fast_break else f"{'an' if style == ShotStyle.ALLEY_OOP else 'a'} {style}"

    def play_free_throws(self, player: PlayerGame, user: BallUser, shots: int) -> ChanceStart:
        made = [self.shoot_free_throw(player, user) for _ in range(shots)]
        self.log(f"{player.name} makes {sum(made)} of {shots} at the line")
        return ChanceStart.MADE_FREE_THROW if made[-1] else self.play_rebound(ShotType.FREE_THROW)

    def play_rebound(self, shot_type: ShotType) -> ChanceStart:
        if self.random() < self.matchup.offensive_rebound_pct[shot_type]:
            if self.random() < TEAM_OFFENSIVE_REBOUND:
                self.offensive_rebounder = None
                self.offense.stats.team_offensive_rebounds += 1
                self.log(f"Offensive rebound, {self.offense.name} keep it")
            else:
                rebounder = self.pick(self.offense.lineup, self.matchup.offensive_rebounding)
                rebounder.box.orb += 1
                self.offensive_rebounder = rebounder
                self.log(f"Offensive rebound by {rebounder.name}")
            return ChanceStart.OFFENSIVE_REBOUND

        if self.random() < TEAM_DEFENSIVE_REBOUND:
            self.defense.stats.team_defensive_rebounds += 1
            self.log(f"Rebound, {self.defense.name} ball", self.defense)
            return ChanceStart.DEAD_BALL
        rebounder = self.pick(self.defense.lineup, self.matchup.defensive_rebounding)
        rebounder.box.drb += 1
        self.log(f"Rebound by {rebounder.name}", self.defense)
        return ChanceStart.DEFENSIVE_REBOUND

    def check_technical_foul(self) -> None:
        if self.random() >= self.model.league.technical_fouls:
            return
        player, user = max(zip(self.offense.lineup, self.matchup.ball_users), key=lambda pair: pair[1].free_throw_pct)
        made = self.shoot_free_throw(player, user)
        self.log(f"Technical foul on {self.defense.name}: {player.name} {'makes' if made else 'misses'} the free throw")

    def choose_ball_user(self) -> tuple[PlayerGame, BallUser]:
        i = min(4, bisect_left(self.matchup.usage_cutoffs, self.random()))
        return self.offense.lineup[i], self.matchup.ball_users[i]

    def choose_shooter(self) -> tuple[PlayerGame, BallUser]:
        users = self.matchup.ball_users
        player = self.pick(self.offense.lineup, [user.usage_share * user.shot_shares[2] * user.make_pcts[2] for user in users])
        user = users[self.offense.lineup.index(player)]
        return player, user._replace(shot_shares=NEED_THREE_SHARES, fouled_on_two=user.fouled_on_two * (1 - NEED_THREE_SHARES[2]))

    def pick(self, lineup: tuple[PlayerGame, ...], weights: list[float]) -> PlayerGame:
        roll = self.random() * sum(weights)
        for player, weight in zip(lineup, weights):
            roll -= weight
            if roll <= 0:
                return player
        return lineup[-1]

    def call_foul(self, foul_rates: list[float]) -> PlayerGame:
        rates = [0.0 if player.box.pf >= FOUL_LIMIT else rate for player, rate in zip(self.defense.lineup, foul_rates)]
        fouler = self.pick(self.defense.lineup, rates)
        fouler.box.pf += 1
        self.defense.fouls += 1
        self.defense.late_fouls += self.clock <= 120
        return fouler

    def shoot_free_throw(self, player: PlayerGame, user: BallUser) -> bool:
        made = self.random() < user.free_throw_pct
        player.box.fta += 1
        player.box.ftm += made
        if made:
            self.add_points(player, 1)
        return made

    def add_points(self, scorer: PlayerGame, points: int) -> None:
        scorer.box.pts += points
        self.offense.points += points
        for player in self.offense.lineup:
            player.box.plus_minus += points
        for player in self.defense.lineup:
            player.box.plus_minus -= points

    def get_opponent(self, team: TeamGame) -> TeamGame:
        return self.away if team is self.home else self.home

    def get_matchup(self) -> Matchup:
        lineups = (self.offense.lineup, self.defense.lineup)
        if lineups not in self.matchups:
            home_edge = self.home_edge if self.offense is self.home else -self.home_edge
            offense, defense = ([player.card for player in lineup] for lineup in lineups)
            self.matchups[lineups] = Matchup(self.model, offense, defense, home_edge + get_creation_change(offense), self.playoffs)
        return self.matchups[lineups]

    def log(self, text: str, team: TeamGame | None = None) -> None:
        if self.play_by_play:
            clock = f"{int(self.clock // 60)}:{int(self.clock % 60):02d}"
            self.plays.append(Play(self.period, clock, (team or self.offense) is self.home, text, self.home.points, self.away.points))

    def get_result(self) -> dict:
        home, away = self.home, self.away
        return {"home": home.name, "away": away.name, "home_pts": home.points, "away_pts": away.points, "periods": self.period,
                "home_box": home.get_box_score(), "away_box": away.get_box_score(),
                "home_team": home.get_totals(), "away_team": away.get_totals(), "plays": self.plays}
