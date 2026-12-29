import csv
import io
import re
from dataclasses import dataclass

from hoops_sim.player_card import normalize_name


@dataclass
class DraftPick:
    year: int
    round: int
    team_id: int
    owner_id: int
    protection: int | None = None
    note: str = ""

    @property
    def is_traded(self) -> bool:
        return self.owner_id != self.team_id


def read_draft_picks(text: str, teams: dict[int, dict]) -> list[DraftPick]:
    header, *rows = csv.reader(io.StringIO(text))
    columns, year = {}, None
    for column, title in enumerate(header):
        first_round = re.fullmatch(r"(\d{4}) 1st", title.strip())
        if first_round:
            year = int(first_round[1])
        if first_round or title.strip() == "2nd":
            columns[column] = (year, 1 if first_round else 2)

    team_ids = {normalize_name(team["name"]): team_id for team_id, team in teams.items()}
    owners = {team["abbrev"]: team_id for team_id, team in teams.items()}
    picks = []
    for row in rows:
        team_id = team_ids.get(normalize_name(row[0])) if row else None
        if team_id is None:
            continue
        for column, (year, draft_round) in columns.items():
            cell = row[column].strip() if column < len(row) else ""
            owner = re.fullmatch(r"([A-Z]{3})\s*(?:\((\d+)\))?", cell)
            if owner and owner[1] in owners:
                picks.append(DraftPick(year, draft_round, team_id, owners[owner[1]], int(owner[2]) if owner[2] else None))
            else:
                picks.append(DraftPick(year, draft_round, team_id, team_id, note=cell))
    if not columns or len(picks) != len(teams) * len(columns):
        raise ValueError(f"The Draft Rights sheet changed: read {len(picks)} picks")
    return picks
