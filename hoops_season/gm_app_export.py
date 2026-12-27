import json
import os
import sqlite3
from pathlib import Path

from hoops_sim.google_sheet import GoogleSheetService
from hoops_sim.league_data import LEAGUE_FILE

from .enums import Source
from .league_games import PlayedDay, PlayedGame

GM_DATABASE = Path(os.environ.get("HOOPS_GM_DB", r"C:\AI-Apps\Hardwood Hoops GM\data\hh_data.sqlite"))
DATA_FOLDER = Path(__file__).resolve().parents[1] / "data"


def export_league(data_folder: Path = DATA_FOLDER) -> Path:
    connection = sqlite3.connect(f"file:{GM_DATABASE.as_posix()}?mode=ro", uri=True, timeout=30)
    connection.row_factory = sqlite3.Row

    def query(sql, *values):
        return [dict(row) for row in connection.execute(sql, values)]

    epm = query("SELECT player_id, nba_name, epm_off, epm_def, as_of FROM player_epm ORDER BY player_id")
    if len(epm) < 200:
        raise ValueError(f"Only {len(epm)} players with EPM in {GM_DATABASE}, so the old file was kept")
    season = query("SELECT MAX(season) AS season FROM schedule")[0]["season"]
    schedule = query("SELECT seq, game_date, away_team_id, home_team_id FROM schedule WHERE season = ? ORDER BY seq", season)
    games = query("SELECT * FROM games WHERE season = ? AND competition = 'regular' ORDER BY played_at, game_id", season)
    boxes = query("SELECT * FROM box_scores WHERE game_id IN (SELECT game_id FROM games WHERE season = ?) ORDER BY game_id, line_idx", season)
    league = {
        "season": season, "epm_date": max(row.pop("as_of") for row in epm), "epm": epm, "schedule": schedule,
        "positions": {str(row["player_id"]): row["position"] for row in query("SELECT player_id, position FROM player_bio WHERE player_id > 0")},
        "players": GoogleSheetService().get_players(),
        "nba_live_days": [day.to_json() for day in get_played_days(games, boxes, schedule)]}
    connection.close()

    file = Path(data_folder) / LEAGUE_FILE
    if file.exists():
        saved = json.loads(file.read_text(encoding="utf-8"))
        if saved["epm_date"] > league["epm_date"]:
            league |= {"epm_date": saved["epm_date"], "epm": saved["epm"]}
    temporary = file.with_suffix(".tmp")
    temporary.write_text(json.dumps(league, ensure_ascii=False), encoding="utf-8")
    temporary.replace(file)
    return file


def get_played_days(games: list[dict], boxes: list[dict], schedule: list[dict]) -> list[PlayedDay]:
    keys = {(game["game_date"], game["home_team_id"], game["away_team_id"]): str(game["seq"]) for game in schedule}
    lines = {}
    for row in boxes:
        line = {"id": row["player_id"], "name": row["player_name"]}
        line |= {stat: row[stat] or 0 for stat in ("min", "pts", "reb", "ast", "stl", "blk", "tov", "fgm", "fga", "tpm", "tpa", "ftm", "fta")}
        lines.setdefault((row["game_id"], row["team_side"]), []).append(line)

    minutes = {game["game_id"]: sum(line["min"] for line in lines[game["game_id"], "home"]) for game in games}
    days = {}
    for game in games:
        key = keys.get((game["played_at"], game["home_team_id"], game["away_team_id"]))
        if key is None:
            raise ValueError(f"{game['away_team_name']} at {game['home_team_name']} on {game['played_at']} isn't on the schedule")
        day = days.setdefault(game["played_at"], PlayedDay(game["played_at"], Source.NBA_LIVE, []))
        day.games.append(PlayedGame(game["played_at"], game["home_team_id"], game["away_team_id"], key=key,
                                    home_pts=game["home_pts"], away_pts=game["away_pts"],
                                    periods=4 + round((minutes[game["game_id"]] - 240) / 25),
                                    home_box=lines[game["game_id"], "home"], away_box=lines[game["game_id"], "away"]))
    scheduled = [game["game_date"] for game in schedule]
    return [day for date, day in sorted(days.items()) if len(day.games) == scheduled.count(date)]


if __name__ == "__main__":
    print(f"Wrote {export_league()}")
