from dataclasses import replace
from pathlib import Path

from .impact import Impact, blend_impact, get_share
from .league_data import LeagueData
from .minutes_penalty import apply_minutes_penalty
from .overall import add_league_overall
from .pbp_stats import PbpStatsService
from .player_card import NBA_NAMES, PlayerCard, normalize_name
from .possession_model import PossessionModel
from .rating import Rating
from .team import Team

POSITION_GROUPS = {"PG": "G", "SG": "G", "SF": "W", "PF": "B", "C": "B"}
NO_IMPACT_PENALTY = 1.5


class League:
    def __init__(self, data_folder: Path, players: list[dict] | None = None, ratings: dict[int, Rating] | None = None,
                 counts_overalls: bool = True, last_model: PossessionModel | None = None):
        data = LeagueData(data_folder, players)
        self.teams, self.players, epm = data.teams, data.players, data.epm

        stats = PbpStatsService(Path(data_folder) / "pbpstats")
        nba_cards = stats.get_player_cards()
        nba_ids = self._match_players(nba_cards, epm)
        for player_id, nba_id in nba_ids.items():
            nba_cards[nba_id].position_group = self._get_position_group(player_id) or nba_cards[nba_id].position_group
        group_averages = stats.add_rates(nba_cards)
        stats.add_pace(nba_cards)

        self.cards = {}
        for player_id, player in self.players.items():
            if player_id in nba_ids:
                card = replace(nba_cards[nba_ids[player_id]], player_id=player_id, name=player["name"])
            else:
                group = self._get_position_group(player_id) or "W"
                card = PlayerCard(player["name"], group, player_id, **group_averages[group])
            self.cards[player_id] = card
        metrics = [{player_id: Impact(row["epm_off"], row["epm_def"]) for player_id, row in epm.items()}]
        shares = [{}]
        for table in data.impact_tables.values():
            metrics.append({player_id: Impact(*table.players[nba_id]) for player_id, nba_id in nba_ids.items() if nba_id in table.players})
            shares.append({player_id: get_share(table.minutes[nba_id]) for player_id, nba_id in nba_ids.items() if nba_id in table.minutes})
        self._add_impact(blend_impact(metrics, shares, {player_id: card.minutes for player_id, card in self.cards.items()}))
        self.measured = set().union(*metrics)
        self.raw_ratings = {player_id: Rating.from_impact(Impact(card.impact_off, card.impact_def)) for player_id, card in self.cards.items()}
        for player_id, card in self.cards.items():
            card.impact_off, card.impact_def = self._get_impact(player_id, ratings or {}, counts_overalls)

        averages = stats.get_league_averages(), stats.get_average_player(list(nba_cards.values()))
        self.model = last_model if last_model and last_model.is_made_from(*averages) else PossessionModel(*averages)
        for card in self.cards.values():
            self.model.fit_shot_quality(card)

    def get_card(self, player_id: int, planned_minutes: float) -> PlayerCard:
        card = apply_minutes_penalty(self.cards[player_id], planned_minutes)
        if card is not self.cards[player_id]:
            self.model.fit_shot_quality(card)
        return card

    def _get_impact(self, player_id: int, ratings: dict[int, Rating], counts_overalls: bool) -> Impact:
        if player_id in ratings:
            return ratings[player_id].to_impact()
        blend, overall = self.raw_ratings[player_id].to_impact(), self.players[player_id]["overall"]
        return add_league_overall(blend, overall) if overall and counts_overalls else blend

    def _get_position_group(self, player_id: int) -> str | None:
        return POSITION_GROUPS.get(self.players[player_id]["position"])

    def _match_players(self, nba_cards: dict[str, PlayerCard], epm: dict[int, dict]) -> dict[int, str]:
        nba_id_by_name = {normalize_name(card.name): nba_id
                          for nba_id, card in sorted(nba_cards.items(), key=lambda item: item[1].possessions)}
        matches = {}
        for player_id, player in self.players.items():
            name = normalize_name(player["name"])
            nba_name = normalize_name(epm[player_id]["nba_name"]) if player_id in epm else ""
            for option in (nba_name, name, NBA_NAMES.get(name)):
                if option in nba_id_by_name:
                    matches[player_id] = nba_id_by_name[option]
                    break
        return matches

    def _add_impact(self, impact: dict[int, Impact]) -> None:
        rated = [player_id for player_id in impact if self.players[player_id]["overall"]]
        average_overall = sum(self.players[player_id]["overall"] for player_id in rated) / len(rated)
        over_average = {player_id: self.players[player_id]["overall"] - average_overall for player_id in rated}
        total_minutes = sum(self.cards[player_id].minutes for player_id in impact)

        for side, field in enumerate(("impact_off", "impact_def")):
            average_minute = sum(impact[player_id][side] * self.cards[player_id].minutes for player_id in impact) / total_minutes
            average_player = sum(impact[player_id][side] for player_id in rated) / len(rated)
            per_overall = (sum(over_average[player_id] * impact[player_id][side] for player_id in rated)
                           / sum(over ** 2 for over in over_average.values()))
            for player_id, card in self.cards.items():
                overall = self.players[player_id]["overall"]
                if player_id in impact:
                    setattr(card, field, impact[player_id][side] - average_minute)
                elif overall:
                    estimate = average_player + per_overall * (overall - average_overall)
                    setattr(card, field, estimate - average_minute - NO_IMPACT_PENALTY / 2)
        self.cards = {player_id: card for player_id, card in self.cards.items() if player_id in impact or self.players[player_id]["overall"]}

    def get_nba_teams(self) -> dict[str, Team]:
        rosters = {}
        for card in {card.nba_id: card for card in self.cards.values() if card.nba_team and card.minutes}.values():
            rosters.setdefault(card.nba_team, []).append(card)
        teams = {}
        for name, roster in sorted(rosters.items()):
            top_ten = sorted(roster, key=lambda card: -card.minutes)[:10]
            if len(top_ten) >= 8:
                teams[name] = Team(name, top_ten, [card.minutes for card in top_ten])
        return teams
