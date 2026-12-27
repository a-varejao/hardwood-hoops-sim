from typing import NamedTuple


class Impact(NamedTuple):
    offense: float
    defense: float


class ImpactTable(NamedTuple):
    date: str
    players: dict[str, list[float]]


def blend_impact(metrics: list[dict[int, Impact]], minutes: dict[int, float]) -> dict[int, Impact]:
    first, *others = metrics
    alike = [first, *(match_spread(metric, first, minutes) for metric in others if metric.keys() & first.keys())]
    blended = {}
    for player_id in sorted(set().union(*alike)):
        ratings = [metric[player_id] for metric in alike if player_id in metric]
        blended[player_id] = Impact(*(sum(side) / len(ratings) for side in zip(*ratings)))
    return blended


def match_spread(metric: dict[int, Impact], target: dict[int, Impact], minutes: dict[int, float]) -> dict[int, Impact]:
    both = {player_id: minutes[player_id] for player_id in metric.keys() & target.keys()}
    sides = range(len(Impact._fields))
    before, after = ([measure(ratings, side, both) for side in sides] for ratings in (metric, target))
    return {player_id: Impact(*(after[side][0] + (impact[side] - before[side][0]) * after[side][1] / before[side][1] for side in sides))
            for player_id, impact in metric.items()}


def measure(ratings: dict[int, Impact], side: int, minutes: dict[int, float]) -> tuple[float, float]:
    total = sum(minutes.values())
    average = sum(ratings[player_id][side] * played for player_id, played in minutes.items()) / total
    return average, (sum((ratings[player_id][side] - average) ** 2 * played for player_id, played in minutes.items()) / total) ** 0.5
