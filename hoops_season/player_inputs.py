from dataclasses import dataclass

from hoops_sim.impact import Impact
from hoops_sim.league import League
from hoops_sim.lineups import Lineup
from hoops_sim.minutes_penalty import get_minutes_penalty
from hoops_sim.overall import get_shown_overall
from hoops_sim.player_card import PlayerCard

STYLE_RATES = {
    "Uses": {"USG": "usage", "TO": "turnovers", "Live TO": "live_ball_share", "Fouled 2": "fouled_on_two", "Fouled 3": "fouled_on_three"},
    "Shot Mix": {"Rim": "rim_share", "Mid": "mid_range_share", "3PT": "three_share"},
    "Accuracy": {"Rim": "rim_pct", "Mid": "mid_range_pct", "3PT": "three_pct", "FT": "free_throw_pct", "And-1": "and_one"},
    "Assisted": {"2PT": "assisted_on_two", "3PT": "assisted_on_three"},
    "Rebounds": {"Off": "offensive_rebounding", "Def": "defensive_rebounding"},
    "Per 100": {"Ast": "assists", "Stl": "steals", "Blk": "blocks", "Shot fouls": "shooting_fouls", "Other fouls": "floor_fouls", "Charges": "offensive_fouls_drawn"}}

MOST_POINTS_APART = 6
FEWEST_MINUTES_TO_REVIEW = 150


@dataclass
class PlayerInputs:
    card: PlayerCard
    position: str
    team_id: int | None
    overall: int
    league_overall: int | None
    blend_overall: int
    impact: Impact
    blend: Impact
    sim_minutes: float | None
    minutes_penalty: int

    @property
    def gap(self) -> int:
        return self.blend_overall - self.league_overall


def get_player_inputs(league: League, lineups: dict[int, Lineup]) -> list[PlayerInputs]:
    team_ids = {player_id: team_id for team_id, lineup in lineups.items() for player_id in lineup.roster}
    planned = {card.player_id: (card, minutes) for lineup in lineups.values() for card, minutes in lineup.get_planned_minutes()}
    players = []
    for player_id, own_card in league.cards.items():
        card, minutes = planned.get(player_id, (own_card, None))
        penalty = get_minutes_penalty(card, minutes) if minutes else 0
        player, blend = league.players[player_id], league.raw_ratings[player_id].to_impact()
        players.append(PlayerInputs(card, player["position"], team_ids.get(player_id), get_shown_overall(own_card.impact), player["overall"], get_shown_overall(sum(blend)),
                                    Impact(own_card.impact_off, own_card.impact_def), blend, minutes, penalty))
    return sorted(players, key=lambda player: -sum(player.impact))


def get_stock_watch(league: League, lineups: dict[int, Lineup]) -> list[PlayerInputs]:
    rated = [player for player in get_player_inputs(league, lineups) if player.team_id is not None and player.league_overall
             and player.card.player_id in league.measured and player.card.minutes >= FEWEST_MINUTES_TO_REVIEW]
    return sorted((player for player in rated if abs(player.gap) > MOST_POINTS_APART), key=lambda player: -abs(player.gap))
