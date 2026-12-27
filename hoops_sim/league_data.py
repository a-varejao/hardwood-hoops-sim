import json
from pathlib import Path

LEAGUE_FILE, TEAMS_FILE = "league.json", "teams.json"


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
