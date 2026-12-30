from collections import Counter
from typing import NamedTuple

from .league_games import PlayedGame
from .statistics import estimate_possessions

FACTORS = ("eFG%", "3PT%", "TOV%", "OREB%", "FT rate")
LOW_IS_GOOD = "TOV%"


class RankedValue(NamedTuple):
    value: float
    rank: int


class FourFactors:
    def __init__(self, games: list[PlayedGame]):
        self.own: dict[int, Counter] = {}
        self.allowed: dict[int, Counter] = {}
        for game in games:
            for team_id in game.team_ids:
                opponent_id = game.get_opponent(team_id)
                counts = count_box(game.get_box(team_id), game.get_box(opponent_id))
                self.own.setdefault(team_id, Counter()).update(counts)
                self.allowed.setdefault(opponent_id, Counter()).update(counts)

    def get_rows(self, team_id: int) -> dict[str, dict[str, RankedValue | None]]:
        if team_id not in self.own:
            return {}
        return {name: {factor: rank_value(team_id, {other: get_factor(factor, counts) for other, counts in sides.items()}, is_offense != (factor == LOW_IS_GOOD)) for factor in FACTORS}
                for name, sides, is_offense in (("For", self.own, True), ("Against", self.allowed, False))}

    def get_ratings(self, team_id: int) -> dict[str, RankedValue]:
        if team_id not in self.own:
            return {}
        # estimates for the two teams in a game can differ, so they are averaged
        possessions = {other: (self.own[other]["possessions"] + self.allowed[other]["possessions"]) / 2 for other in self.own}
        offense, defense = ({other: round(100 * counts["pts"] / possessions[other], 1) for other, counts in sides.items()} for sides in (self.own, self.allowed))
        net = {other: round(offense[other] - defense[other], 1) for other in offense}
        return {"Off": rank_value(team_id, offense, True), "Def": rank_value(team_id, defense, False), "Net": rank_value(team_id, net, True)}


def count_box(box: list[dict], opponent_box: list[dict]) -> Counter:
    counts = Counter({stat: sum(line[stat] for line in box) for stat in ("pts", "fgm", "fga", "tpm", "tpa", "ftm", "tov")})
    counts["possessions"] = estimate_possessions(box)
    if all("orb" in line for line in box + opponent_box):
        counts["orb"] = sum(line["orb"] for line in box)
        counts["rebounds"] = counts["orb"] + sum(line["reb"] - line["orb"] for line in opponent_box)
    return counts


def get_factor(factor: str, counts: Counter) -> float | None:
    made, out_of = {"eFG%": (counts["fgm"] + 0.5 * counts["tpm"], counts["fga"]), "3PT%": (counts["tpm"], counts["tpa"]),
                    "TOV%": (counts["tov"], counts["possessions"]), "OREB%": (counts["orb"], counts["rebounds"]),
                    "FT rate": (counts["ftm"], counts["fga"])}[factor]
    return round(100 * made / out_of, 1) if out_of else None


def rank_value(team_id: int, values: dict[int, float | None], high_is_good: bool) -> RankedValue | None:
    value = values[team_id]
    if value is None:
        return None
    return RankedValue(value, 1 + sum(other > value if high_is_good else other < value for other in values.values() if other is not None))
