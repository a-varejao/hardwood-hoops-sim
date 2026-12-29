from dataclasses import dataclass

from hoops_sim.impact import Impact
from hoops_sim.league import League
from hoops_sim.lineups import Lineup
from hoops_sim.minutes_penalty import get_minutes_penalty
from hoops_sim.player_card import PlayerCard
from hoops_sim.rating import RATING_PER_IMPACT

STYLE_RATES = {
    "Uses": {"USG": "usage", "TO": "turnovers", "Live TO": "live_ball_share", "Fouled 2": "fouled_on_two", "Fouled 3": "fouled_on_three"},
    "Shot Mix": {"Rim": "rim_share", "Mid": "mid_range_share", "3PT": "three_share"},
    "Accuracy": {"Rim": "rim_pct", "Mid": "mid_range_pct", "3PT": "three_pct", "FT": "free_throw_pct", "And-1": "and_one"},
    "Assisted": {"2PT": "assisted_on_two", "3PT": "assisted_on_three"},
    "Rebounds": {"Off": "offensive_rebounding", "Def": "defensive_rebounding"},
    "Per 100": {"Ast": "assists", "Stl": "steals", "Blk": "blocks", "Shot fouls": "shooting_fouls", "Other fouls": "floor_fouls", "Charges": "offensive_fouls_drawn"}}


@dataclass
class PlayerInputs:
    card: PlayerCard
    position: str
    team_id: int | None
    blend: Impact
    sim_minutes: float | None
    minutes_adjustment: float


def get_player_inputs(league: League, lineups: dict[int, Lineup]) -> list[PlayerInputs]:
    team_ids = {player_id: team_id for team_id, lineup in lineups.items() for player_id in lineup.roster}
    planned = {card.player_id: (card, minutes) for lineup in lineups.values() for card, minutes in lineup.get_planned_minutes()}
    players = []
    for player_id, own_card in league.cards.items():
        card, minutes = planned.get(player_id, (own_card, None))
        penalty = get_minutes_penalty(card, minutes) if minutes else 0
        players.append(PlayerInputs(card, league.players[player_id]["position"], team_ids.get(player_id), league.raw_ratings[player_id].to_impact(),
                                    minutes, -penalty / RATING_PER_IMPACT))
    return sorted(players, key=lambda player: -sum(player.blend))
