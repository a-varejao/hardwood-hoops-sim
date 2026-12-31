from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from .enums import Stage
from .league_games import PlayedGame

CONFERENCES = ("Eastern", "Western")
SEASON_GAMES = 82
PLAYOFF_SPOTS, PLAY_IN_SPOTS = 6, 10


@dataclass
class TeamRecord:
    team_id: int
    conference: str
    division: str
    total: list[int] = field(default_factory=lambda: [0, 0])
    home: list[int] = field(default_factory=lambda: [0, 0])
    away: list[int] = field(default_factory=lambda: [0, 0])
    in_division: list[int] = field(default_factory=lambda: [0, 0])
    in_conference: list[int] = field(default_factory=lambda: [0, 0])
    against: dict[int, list[int]] = field(default_factory=dict)
    streak: int = 0
    point_difference: int = 0

    @property
    def wins(self) -> int:
        return self.total[0]

    @property
    def losses(self) -> int:
        return self.total[1]

    @property
    def pct(self) -> float:
        return get_pct(self.total)

    def get_record_against(self, team_ids: list[int]) -> list[int]:
        return [sum(self.against.get(team_id, (0, 0))[result] for team_id in team_ids if team_id != self.team_id) for result in (0, 1)]

    def add_game(self, game: PlayedGame, opponent: "TeamRecord") -> None:
        won = game.winner_id == self.team_id
        splits = [self.total, self.home if game.home_team_id == self.team_id else self.away, self.against.setdefault(opponent.team_id, [0, 0])]
        if opponent.division == self.division:
            splits.append(self.in_division)
        if opponent.conference == self.conference:
            splits.append(self.in_conference)
        for split in splits:
            split[0 if won else 1] += 1
        self.streak = max(self.streak, 0) + 1 if won else min(self.streak, 0) - 1
        self.point_difference += game.get_points(self.team_id) - game.get_points(opponent.team_id)


class Standings:
    def __init__(self, teams: dict[int, dict], games: list[PlayedGame]):
        self.teams = teams
        self.records = {team_id: TeamRecord(team_id, team["conference"], team["division"]) for team_id, team in teams.items()}
        for game in games:
            if game.stage == Stage.REGULAR:
                home, away = self.records[game.home_team_id], self.records[game.away_team_id]
                home.add_game(game, away)
                away.add_game(game, home)

    def to_json(self) -> list[dict]:
        return [asdict(record) for record in self.records.values()]

    @classmethod
    def from_json(cls, teams: dict[int, dict], saved: list[dict]) -> "Standings":
        standings = cls(teams, [])
        for record in saved:
            against = {int(team_id): split for team_id, split in record["against"].items()}
            standings.records[record["team_id"]] = TeamRecord(**record | {"against": against})
        return standings

    @property
    def is_final(self) -> bool:
        return all(sum(record.total) == SEASON_GAMES for record in self.records.values())

    def get_table(self, conference: str | None = None) -> list[TeamRecord]:
        records = [record for record in self.records.values() if conference in (None, record.conference)]
        table = sorted(records, key=lambda record: (-record.pct, record.conference, self._get_order_when_level(record)))
        return self.break_ties(table) if conference and self.is_final else table

    def _get_order_when_level(self, record: TeamRecord) -> float:
        # NBA Live's order, where Oklahoma City is still listed as Seattle
        return self.teams[record.team_id].get("order_when_level", record.team_id)

    def get_games_behind(self, record: TeamRecord, leader: TeamRecord) -> float:
        return ((leader.wins - record.wins) + (record.losses - leader.losses)) / 2

    def get_tied_groups(self, table: list[TeamRecord]) -> list[list[TeamRecord]]:
        groups = []
        for record in table:
            if groups and groups[-1][0].pct == record.pct:
                groups[-1].append(record)
            else:
                groups.append([record])
        return groups

    def break_ties(self, table: list[TeamRecord]) -> list[TeamRecord]:
        return [record for group in self.get_tied_groups(table) for record in self.rank_tied(group)]

    def rank_tied(self, tied: list[TeamRecord], can_lead_division: bool = True) -> list[TeamRecord]:
        if len(tied) == 1:
            return tied
        for _, get_value in self.get_tiebreakers(tied, can_lead_division):
            values = {record.team_id: get_value(record) for record in tied}
            if len(set(values.values())) > 1:
                parts = [[record for record in tied if values[record.team_id] == value] for value in sorted(set(values.values()), reverse=True)]
                return [record for part in parts for record in self.rank_tied(part, can_lead_division)]
        return sorted(tied, key=lambda record: record.team_id)

    def get_tiebreakers(self, tied: list[TeamRecord], can_lead_division: bool) -> list[tuple[str, Callable]]:
        tied_ids = [record.team_id for record in tied]
        own, other = (self.get_postseason_teams(conference) for conference in sorted(CONFERENCES, key=lambda name: name != tied[0].conference))
        tiebreakers = [("season series", lambda record: get_pct(record.get_record_against(tied_ids))),
                       ("conference record", lambda record: get_pct(record.in_conference)),
                       ("record against their conference's top ten", lambda record: get_pct(record.get_record_against(own))),
                       ("record against the other conference's top ten", lambda record: get_pct(record.get_record_against(other))),
                       ("point difference", lambda record: record.point_difference)]
        if len({record.division for record in tied}) == 1:
            tiebreakers.insert(1, ("division record", lambda record: get_pct(record.in_division)))
        if len(tied) > 2 and can_lead_division:
            leaders = self.get_division_leaders()
            tiebreakers.insert(0, ("division title", lambda record: record.team_id in leaders))
        return tiebreakers

    def get_deciding_tiebreaker(self, tied: list[TeamRecord]) -> str:
        return next((name for name, get_value in self.get_tiebreakers(tied, True) if len({get_value(record) for record in tied}) > 1), "coin toss")

    def get_division_leaders(self) -> set[int]:
        leaders = set()
        for division in {record.division for record in self.records.values()}:
            table = sorted((record for record in self.records.values() if record.division == division), key=lambda record: -record.pct)
            leaders.add(self.rank_tied(self.get_tied_groups(table)[0], can_lead_division=False)[0].team_id)
        return leaders

    def get_postseason_teams(self, conference: str) -> list[int]:
        records = sorted((record for record in self.records.values() if record.conference == conference), key=lambda record: -record.pct)
        return [record.team_id for record in records if record.pct >= records[PLAY_IN_SPOTS - 1].pct]

    def get_clinch(self, record: TeamRecord) -> str:
        table = self.get_table(record.conference)
        if self.is_final:
            seed = table.index(record) + 1
            return "*" if seed <= PLAYOFF_SPOTS else "-" if seed <= PLAY_IN_SPOTS else "x"
        rivals = [rival for rival in table if rival is not record]
        most_wins = SEASON_GAMES - record.losses
        can_catch = sum(SEASON_GAMES - rival.losses >= record.wins for rival in rivals)
        out_of_reach = sum(rival.wins > most_wins for rival in rivals)
        if can_catch < PLAYOFF_SPOTS:
            return "*"
        if can_catch < PLAY_IN_SPOTS:
            return "-"
        return "x" if out_of_reach >= PLAY_IN_SPOTS else ""


def get_pct(record: list[int]) -> float:
    return record[0] / sum(record) if sum(record) else 0.0
