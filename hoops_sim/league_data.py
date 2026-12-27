import json
from datetime import date
from pathlib import Path

from .impact import ImpactTable

LEAGUE_FILE, TEAMS_FILE = "league.json", "teams.json"
IMPACT_FILES = {"DARKO": "darko.json", "LEBRON": "lebron.json"}
MOST_DAYS_BEHIND = 30


class LeagueData:
    def __init__(self, data_folder: Path, players: list[dict] | None = None):
        saved = json.loads((Path(data_folder) / LEAGUE_FILE).read_text(encoding="utf-8"))
        teams = json.loads((Path(data_folder) / TEAMS_FILE).read_text(encoding="utf-8"))
        self.season, self.epm_date = saved["season"], saved["epm_date"]
        self.schedule = saved["schedule"]
        self.nba_live_days = saved["nba_live_days"]
        self.teams = {team["team_id"]: team for team in teams}
        self.players = {}
        for player in sorted(players or saved["players"], key=lambda player: player["player_id"]):
            position = saved["positions"].get(str(player["player_id"])) or player["sheet_position"]
            self.players[player["player_id"]] = {**player, "name": " ".join(player["name"].split()), "position": position}
        self.epm = {row["player_id"]: row for row in saved["epm"] if row["player_id"] in self.players}
        tables = {name: ImpactTable(**json.loads((Path(data_folder) / file).read_text(encoding="utf-8"))) for name, file in IMPACT_FILES.items()}
        self.impact_tables = {name: table for name, table in tables.items() if self._is_current(table)}

    def _is_current(self, table: ImpactTable) -> bool:
        return (date.fromisoformat(self.epm_date) - date.fromisoformat(table.date)).days <= MOST_DAYS_BEHIND
