from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import groupby
from zlib import crc32

from hoops_sim.game import Play
from hoops_sim.substitutions import FOUL_LIMIT

from .play_reader import Facts, Kind, read_play
from .wording import get_options

STATS = ("points", "rebounds", "assists", "steals", "blocks")
BIG_RUN, NEXT_RUN = 8, 4
CLOSING_RUN = 6
MOST_NOTES = 2


@dataclass
class Line:
    play: Play
    text: str
    is_home: bool
    notes: list[str] = field(default_factory=list)
    scored: bool = False


@dataclass
class PeriodStory:
    number: int
    lines: list[Line]
    recap: str


@dataclass
class PlayerTally:
    totals: Counter = field(default_factory=Counter)
    threes: Counter = field(default_factory=Counter)
    makes_in_a_row: int = 0

    def count_double_figures(self) -> int:
        return sum(self.totals[stat] >= 10 for stat in STATS)


class Commentary:
    def __init__(self, home_name: str, away_name: str, plays: list[Play]):
        self.nicknames = {True: home_name.split()[-1], False: away_name.split()[-1]}
        self.plays = plays
        self.tallies: dict[tuple[bool, str], PlayerTally] = defaultdict(PlayerTally)
        self.score = {True: 0, False: 0}
        self.last_led: dict[bool, int] = {}
        self.run_side, self.run_points, self.run_told = None, 0, 0
        self.last_shot = None

    def tell(self) -> list[PeriodStory]:
        stories = []
        for number, plays in groupby(self.plays, key=lambda play: play.period):
            plays = list(plays)
            start = dict(self.score)
            lines = [self._tell_play(play) for play in plays]
            is_last = plays[-1] is self.plays[-1]
            stories.append(PeriodStory(number, lines, self._get_recap(number, plays, start, is_last)))
        return stories

    def _tell_play(self, play: Play) -> Line:
        facts = read_play(play.text)
        before, self.score = self.score, {True: play.home_pts, False: play.away_pts}
        if before[True] != before[False]:
            self.last_led[before[True] > before[False]] = play.period
        is_defense = facts.kind == Kind.STEAL or facts.kind == Kind.MISS and facts.other != ""
        line = Line(play, self._word(play, facts), play.is_home != is_defense, scored=self.score != before)
        notes = self._count(play, facts)
        if line.scored:
            notes = [*self._get_score_notes(play, facts, before), *notes]
        line.notes = [note for note in notes if note][:MOST_NOTES]
        if facts.kind != Kind.AND_ONE:
            self.last_shot = facts.shot if facts.kind == Kind.MAKE else None
        return line

    def _word(self, play: Play, facts: Facts) -> str:
        options = get_options(facts)
        if facts.kind == Kind.FREE_THROWS and facts.made == facts.tried == 1 and self.last_shot:
            options = (f"{{player}} completes the {'four' if self.last_shot == 'three' else 'three'}-point play",)
        if not options:
            return play.text
        pick = crc32(f"{play.period}|{play.clock}|{play.text}|{play.home_pts}|{play.away_pts}".encode())
        return options[pick % len(options)].format(player=facts.player, other=facts.other, shot=facts.style, team=self.nicknames[play.is_home],
                                                   opponent=self.nicknames[not play.is_home])

    def _count(self, play: Play, facts: Facts) -> list[str]:
        side, player, other = play.is_home, facts.player, facts.other
        match facts.kind:
            case Kind.MAKE:
                notes = [self._add(side, player, "points", 3 if facts.shot == "three" else 2), self._count_make(play, facts)]
                return notes + ([self._add(side, other, "assists")] if other else [])
            case Kind.MISS:
                self.tallies[side, player].makes_in_a_row = 0
                return [self._add(not side, other, "blocks")] if other else []
            case Kind.FREE_THROWS | Kind.TECHNICAL:
                return [self._add(side, player, "points", facts.made)]
            case Kind.REBOUND | Kind.OFFENSIVE_REBOUND:
                return [self._add(side, player, "rebounds")]
            case Kind.STEAL:
                return [self._add(not side, other, "steals")]
            case Kind.OFFENSIVE_FOUL:
                return [self._add_foul(side, player, play.period)]
            case Kind.FLOOR_FOUL:
                return [self._add_foul(side, other, play.period)]
            case Kind.BONUS_FOUL | Kind.SHOOTING_FOUL | Kind.AND_ONE:
                return [self._add_foul(not side, other, play.period)]
        return []

    def _add(self, side: bool, name: str, stat: str, amount: int = 1) -> str:
        tally = self.tallies[side, name]
        doubles, before = tally.count_double_figures(), tally.totals[stat]
        tally.totals[stat] += amount
        now = tally.totals[stat]
        if tally.count_double_figures() > doubles >= 1:
            kind = {2: "Double-double", 3: "Triple-double"}.get(doubles + 1, "Quadruple-double")
            line = ", ".join(f"{tally.totals[item]} {item}" for item in STATS if tally.totals[item] >= 10)
            return f"{kind} for {name}: {line}."
        if stat == "points" and now >= 20 and now // 10 > before // 10:
            return f"{name} is up to {now} points."
        return ""

    def _count_make(self, play: Play, facts: Facts) -> str:
        tally = self.tallies[play.is_home, facts.player]
        tally.makes_in_a_row += 1
        if facts.shot == "three":
            tally.threes[play.period] += 1
            if tally.threes[play.period] >= 3:
                return f"That's {tally.threes[play.period]} threes in {get_period_name(play.period)} for {facts.player}."
        return f"{tally.makes_in_a_row} straight made shots for {facts.player}." if tally.makes_in_a_row in (5, 8, 10) else ""

    def _add_foul(self, side: bool, name: str, period: int) -> str:
        totals = self.tallies[side, name].totals
        totals["fouls"] += 1
        return f"That's {name}'s {get_ordinal(totals['fouls'])} foul." if (4 if period <= 3 else 5) <= totals["fouls"] <= FOUL_LIMIT else ""

    def _get_score_notes(self, play: Play, facts: Facts, before: dict[bool, int]) -> list[str]:
        side = play.is_home
        self._follow_run(side, self.score[side] - before[side])
        notes = []
        if play.clock == "0:00" and facts.kind == Kind.MAKE:
            notes.append(f"With under a second left in {get_period_name(play.period)}!")
        notes.append(self._get_lead_note(play, before))
        if self.run_points >= max(BIG_RUN, self.run_told + NEXT_RUN):
            self.run_told = self.run_points
            notes.append(f"That's {self.run_points} straight points for the {self.nicknames[side]}.")
        return notes

    def _get_lead_note(self, play: Play, before: dict[bool, int]) -> str:
        side = play.is_home
        margin, margin_before = (score[side] - score[not side] for score in (self.score, before))
        if play.period == 1 or margin < 0 or margin_before > 0 or (margin_before == 0 and self.last_led.get(side) == play.period and not is_late(play)):
            return ""
        left = f" with {play.clock} left" if is_late(play) and play.clock != "0:00" else ""
        if margin == 0:
            return f"Tied at {self.score[side]}{left}."
        team = self.nicknames[side]
        if left:
            return f"The {team} lead by {margin}{left}."
        if side not in self.last_led:
            return f"First lead of the game for the {team}."
        if self.last_led[side] < play.period:
            return f"First lead for the {team} since {get_period_name(self.last_led[side])}."
        return f"The {team} are back in front."

    def _follow_run(self, side: bool, points: int) -> None:
        if side != self.run_side:
            self.run_side, self.run_points, self.run_told = side, 0, 0
        self.run_points += points

    def _get_recap(self, number: int, plays: list[Play], start: dict[bool, int], is_last: bool) -> str:
        ahead = self.score[True] >= self.score[False]
        score = f"{self.nicknames[ahead]} {self.score[ahead]}, {self.nicknames[not ahead]} {self.score[not ahead]}"
        parts = [f"{'Final' if is_last else 'End of ' + get_period_name(number)}: {score}."]
        if not is_last and number >= 4:
            parts.append("Overtime is next.")
        run_side, run = get_closing_run(plays, start)
        if run >= CLOSING_RUN:
            parts.append(f"The {self.nicknames[run_side]} scored the last {run} points.")
        most = max((tally.totals["points"] for tally in self.tallies.values()), default=0)
        leaders = [name for (_, name), tally in self.tallies.items() if tally.totals["points"] == most]
        if most and len(leaders) <= 2:
            parts.append(f"{' and '.join(leaders)} {'led' if is_last else 'lead' if len(leaders) == 2 else 'leads'} all scorers with {most}.")
        return " ".join(parts)


def get_closing_run(plays: list[Play], start: dict[bool, int]) -> tuple[bool | None, int]:
    side, run = None, 0
    home, away = start[True], start[False]
    for play in plays:
        for scorer, points in ((True, play.home_pts - home), (False, play.away_pts - away)):
            if points:
                run = run + points if scorer == side else points
                side = scorer
        home, away = play.home_pts, play.away_pts
    return side, run


def is_late(play: Play) -> bool:
    return play.period >= 4 and (play.clock.startswith("0:") or play.clock == "1:00")


def get_ordinal(number: int) -> str:
    return f"{number}{'th' if 10 <= number % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th')}"


def get_period_name(period: int) -> str:
    if period <= 4:
        return f"the {get_ordinal(period)} quarter"
    return "overtime" if period == 5 else f"the {get_ordinal(period - 4)} overtime"
