from typing import NamedTuple

FULL_SHARE_MINUTES = 500


class Impact(NamedTuple):
    offense: float
    defense: float


class ImpactTable(NamedTuple):
    date: str
    players: dict[str, list[float]]
    minutes: dict[str, float] = {}


def get_share(minutes: float) -> float:
    return min(1.0, max(1.0, minutes) / FULL_SHARE_MINUTES)


def blend_impact(metrics: list[dict[int, Impact]], shares: list[dict[int, float]], minutes: dict[int, float]) -> dict[int, Impact]:
    first = metrics[0]
    alike = [first, *(match_spread(metric, first, minutes) if metric.keys() & first.keys() else {} for metric in metrics[1:])]
    blended = {}
    for player_id in sorted(set().union(*alike)):
        ratings = [(metric[player_id], share.get(player_id, 1.0)) for metric, share in zip(alike, shares) if player_id in metric]
        total = sum(share for _, share in ratings)
        blended[player_id] = Impact(*(sum(impact[side] * share for impact, share in ratings) / total for side in range(len(Impact._fields))))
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
