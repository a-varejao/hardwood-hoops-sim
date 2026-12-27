import csv
import io
import re
import urllib.parse
import urllib.request

from .pbp_stats import HEADERS
from .player_card import normalize_name

SHEET_ID = "1bX-a3NMeM8zJvq7dPeSj2eI1vFmbD2d9i9-1c56mc5A"
POSITIONS = ("C", "PF", "SF", "SG", "PG")


class GoogleSheetService:
    def get_tab(self, name: str) -> list[list[str]]:
        query = urllib.parse.urlencode({"tqx": "out:csv", "sheet": name})
        request = urllib.request.Request(f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?{query}", headers=HEADERS)
        with urllib.request.urlopen(request, timeout=60) as response:
            return list(csv.reader(io.StringIO(response.read().decode("utf-8"))))

    def get_players(self) -> list[dict]:
        header, *rows = self.get_tab("players.dbf")
        needed = ("NAME", "FNAME", "PLAYERID", "POSITION", "POSITION2", "OVERALLRTG", "FATIGUE")
        missing = [column for column in needed if column not in header]
        if missing:
            raise ValueError(f"The sheet's players.dbf tab changed: missing {', '.join(missing)}")

        players = []
        for row in rows:
            values = dict(zip(header[:header.index("FATIGUE") + 1], row))
            player_id = to_int(values["PLAYERID"])
            if player_id is None or values["NAME"] in ("", "NAME"):
                continue
            players.append({"player_id": player_id, "name": " ".join(f"{values['FNAME']} {values['NAME']}".split()),
                            "first_name": values["FNAME"].strip(), "overall": to_int(values["OVERALLRTG"]), "stamina": to_int(values["FATIGUE"]),
                            "sheet_position": to_position(values["POSITION"]), "sheet_position2": to_position(values["POSITION2"])})
        if len(players) < 400:
            raise ValueError(f"Only {len(players)} players read from the sheet's players.dbf tab")
        return players

    def get_lineups(self, teams: dict[int, dict]) -> dict[int, list[dict]]:
        team_ids = {normalize_name(team["name"]): team_id for team_id, team in teams.items()}
        lineups, team_id = {}, None
        for row in self.get_tab("Sim Changes"):
            row = row + [""] * (13 - len(row))
            name, slot, position, team_name, primary, secondary = (row[i].strip() for i in (1, 2, 4, 7, 9, 10))
            if normalize_name(team_name) in team_ids and not name:
                team_id = team_ids[normalize_name(team_name)]
                lineups[team_id] = []
            elif team_id is not None and position != "POSITION" and slot:
                lineups[team_id].append({"name": name, "primary": primary, "secondary": secondary})
        if len(lineups) != len(teams):
            raise ValueError(f"The sheet's Sim Changes tab changed: read {len(lineups)} lineups for {len(teams)} teams")
        return lineups

    def get_rosters(self, teams: dict[int, dict]) -> dict[int, dict[str, bool]]:
        team_ids = {normalize_name(team["name"]): team_id for team_id, team in teams.items()}
        rosters = {team_id: {} for team_id in teams}
        for row in self.get_tab("Reference Tab"):
            spot = re.match(r"\s*(\d+|IR)\s+(.+)", row[0]) if len(row) > 3 else None
            if spot and row[3].strip() and normalize_name(spot[2]) in team_ids:
                rosters[team_ids[normalize_name(spot[2])]][normalize_name(row[3])] = spot[1] == "IR"
        if min(len(roster) for roster in rosters.values()) < 5:
            raise ValueError("The sheet's Reference Tab changed: a team has fewer than five players")
        return rosters


def to_int(value: str) -> int | None:
    try:
        return int(float(value))
    except ValueError:
        return None


def to_position(value: str) -> str | None:
    number = to_int(value)
    return POSITIONS[number] if number is not None and 0 <= number < 5 else None
