from itertools import combinations

from .team_game import PlayerGame, TeamGame

FOUL_LIMIT = 6
STINT_SECONDS = 270
CLOSING_SECONDS = 330
CLOSE_GAME = 15
SAFE_LEAD = 15
STAY_ON = 40


def choose_lineup(team: TeamGame, period: int, clock: float, elapsed: float, margin: int, period_start: bool) -> tuple[PlayerGame, ...]:
    available = get_available(team, period)
    if period_start and period in (1, 3) and all(player in available for player in team.starters):
        return team.in_roster_order(team.starters)
    closing = period >= 4 and clock <= CLOSING_SECONDS and abs(margin) <= CLOSE_GAME
    if closing and all(player in available for player in team.starters):
        return team.in_roster_order(team.starters)
    if period == 4 and abs(margin) >= SAFE_LEAD + clock / 60:
        bench = [player for player in available if player not in team.starters]
        available = bench if len(bench) >= 5 else available

    game_played = min(2880.0, elapsed + STINT_SECONDS) / 2880 if elapsed < 2880 else 1.1
    seconds_owed = {player: player.planned_minutes * 60 * game_played - player.box.sec + (STAY_ON if player in team.lineup else 0)
                    for player in available}
    candidates = sorted(available, key=lambda player: -seconds_owed[player])[:9]
    best = max(combinations(candidates, 5), key=lambda five: sum(seconds_owed[player] for player in five) - get_size_penalty(five))
    return team.in_roster_order(best)


def get_available(team: TeamGame, period: int) -> list[PlayerGame]:
    available = [player for player in team.players if player.box.pf < FOUL_LIMIT]
    if len(available) < 5:
        available = sorted(team.players, key=lambda player: player.box.pf)[:5]
    out_of_trouble = [player for player in available if period >= 4 or player.box.pf < period + 2]
    return out_of_trouble if len(out_of_trouble) >= 5 else available


def get_size_penalty(five: tuple[PlayerGame, ...]) -> float:
    groups = [player.card.position_group for player in five]
    bigs, guards = groups.count("B"), groups.count("G")
    return 400 * max(0, bigs - 3) + 300 * (bigs == 0) + 300 * max(0, guards - 4) + 200 * (guards == 0)
