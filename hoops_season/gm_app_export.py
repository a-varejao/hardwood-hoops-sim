import json
import os
import sqlite3
from pathlib import Path

from hoops_sim.google_sheet import GoogleSheetService
from hoops_sim.league_data import LEAGUE_FILE, TEAMS_FILE

from .enums import Source, Stage
from .history_service import HISTORY_FILE, PAST_SEASONS_FILE
from .league_games import PlayedDay, PlayedGame
from .past_season import PastSeason
from .season_summary import SeasonSummarizer, SeasonSummary

GM_DATABASE = Path(os.environ.get("HOOPS_GM_DB", r"C:\AI-Apps\Hardwood Hoops GM\data\hh_data.sqlite"))
DATA_FOLDER = Path(__file__).resolve().parents[1] / "data"
STAGES = {"WR1": Stage.FIRST_ROUND, "ER1": Stage.FIRST_ROUND, "WCSF": Stage.SECOND_ROUND, "ECSF": Stage.SECOND_ROUND, "WR2": Stage.SECOND_ROUND,
          "ER2": Stage.SECOND_ROUND, "WCF": Stage.CONFERENCE_FINALS, "ECF": Stage.CONFERENCE_FINALS, "HH Finals": Stage.FINALS, "Finals": Stage.FINALS,
          "West Play-In": Stage.PLAY_IN, "East Play-In": Stage.PLAY_IN}
OLD_ABBREVIATIONS = {"Los Angeles Clippers": "LAC", "Brooklyn Nets": "BKN", "San Antonio Spurs": "SAS"}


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
    lines = get_box_scores(boxes)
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


def get_box_scores(rows: list[dict]) -> dict[tuple, list[dict]]:
    boxes = {}
    for row in rows:
        line = {"id": row["player_id"], "name": row["player_name"]}
        line |= {stat: row[stat] or 0 for stat in ("min", "pts", "reb", "ast", "stl", "blk", "tov", "fgm", "fga", "tpm", "tpa", "ftm", "fta")}
        boxes.setdefault((row["game_id"], row["team_side"]), []).append(line)
    return boxes


def export_history(data_folder: Path = DATA_FOLDER) -> Path:
    connection = sqlite3.connect(f"file:{GM_DATABASE.as_posix()}?mode=ro", uri=True, timeout=30)
    connection.row_factory = sqlite3.Row
    abbreviations = {row["name"]: row["abbrev"] for row in connection.execute("SELECT name, abbrev FROM teams")} | OLD_ABBREVIATIONS
    seasons = [row["season"] for row in connection.execute("SELECT DISTINCT season FROM games WHERE round IN ('Finals', 'HH Finals') ORDER BY season")]
    games = {season: get_season_games(connection, season) for season in seasons}
    team_names = {season: get_team_names(connection, season, abbreviations) for season in seasons}
    connection.close()
    summaries = [summarize_season(season, team_names[season], games[season]) for season in seasons]
    save_past_seasons(Path(data_folder), team_names, games)

    file = Path(data_folder) / HISTORY_FILE
    awards = json.loads(file.read_text(encoding="utf-8"))["awards"] if file.exists() else []
    file.write_text(json.dumps({"awards": awards, "seasons": [summary.to_json() for summary in summaries]}, ensure_ascii=False), encoding="utf-8")
    return file


def get_team_names(connection: sqlite3.Connection, season: str, abbreviations: dict[str, str]) -> dict[int, list[str]]:
    rows = connection.execute("SELECT DISTINCT home_team_id, home_team_name FROM games WHERE season = ? AND competition = 'regular' ORDER BY played_at, game_id", (season,))
    return {team_id: [name, abbreviations[name]] for team_id, name in rows}


def get_season_games(connection: sqlite3.Connection, season: str) -> list[PlayedGame]:
    rows = [dict(row) for row in connection.execute("""SELECT * FROM games WHERE season = ? AND competition IN ('regular', 'play_in', 'playoffs')
                                                       ORDER BY played_at, game_id""", (season,))]
    get_series_game = lambda row: (row["round"], *sorted((row["home_team_id"], row["away_team_id"])), row["game_number"] or row["game_id"], row["home_pts"], row["away_pts"])
    rows = list({get_series_game(row): row for row in reversed(rows)}.values())[::-1]
    boxes = get_box_scores([dict(row) for row in connection.execute("SELECT * FROM box_scores WHERE game_id IN (SELECT game_id FROM games WHERE season = ?) ORDER BY game_id, line_idx", (season,))])
    return [PlayedGame(row["played_at"], row["home_team_id"], row["away_team_id"], STAGES.get(row["round"], Stage.REGULAR), str(row["game_id"]), home_pts=row["home_pts"],
                        away_pts=row["away_pts"], home_box=boxes[row["game_id"], "home"], away_box=boxes[row["game_id"], "away"]) for row in rows]


def save_past_seasons(data_folder: Path, team_names: dict[str, dict], games: dict[str, list[PlayedGame]]) -> None:
    teams = {team["team_id"]: team for team in json.loads((data_folder / TEAMS_FILE).read_text(encoding="utf-8"))}
    past_seasons = {}
    for season, names in team_names.items():
        renamed = {team_id: team | dict(zip(("name", "abbrev"), names[team_id])) for team_id, team in teams.items()}
        past_seasons[season] = PastSeason.from_games(renamed, {}, games[season]).to_json()
    (data_folder / PAST_SEASONS_FILE).write_text(json.dumps(past_seasons, ensure_ascii=False), encoding="utf-8")


def summarize_season(season: str, teams: dict[int, list[str]], games: list[PlayedGame]) -> SeasonSummary:
    return SeasonSummarizer(season, teams, [PlayedDay(game.date, Source.NBA_LIVE, [game]) for game in games]).summarize()


if __name__ == "__main__":
    print(f"Wrote {export_league()} and {export_history()}")
