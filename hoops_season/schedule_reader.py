import re
from collections import Counter

LINE = re.compile(r"\s*(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s*-\s*(.+?)\s+vs\.?\s+(.+?)\s*$")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
SEASON = re.compile(r"(\d{4})/(\d{2})")
GAMES_PER_TEAM = 82


def read_schedule(season: str, text: str, teams: dict[int, dict]) -> list[dict]:
    match = SEASON.fullmatch(season)
    if not match or (int(match[1]) + 1) % 100 != int(match[2]):
        raise ValueError("Write the season like 2027/28")
    first_year, games = int(match[1]), []
    for line in filter(LINE.match, text.splitlines()):
        day, month_name, away, home = LINE.match(line).groups()
        if month_name.lower() not in MONTHS:
            raise ValueError(f"Couldn't read the month: {line.strip()}")
        month = MONTHS.index(month_name.lower()) + 1
        year = first_year if month >= 8 else first_year + 1
        games.append({"seq": len(games), "game_date": f"{year}-{month:02}-{int(day):02}",
                      "away_team_id": find_team(away, teams), "home_team_id": find_team(home, teams)})

    counts = Counter(game[side] for game in games for side in ("away_team_id", "home_team_id"))
    wrong = [f"{team['name']} {counts[team_id]}" for team_id, team in teams.items() if counts[team_id] != GAMES_PER_TEAM]
    if wrong:
        raise ValueError(f"Every team needs {GAMES_PER_TEAM} games. Paste every month. Found: {', '.join(wrong[:5])}")
    return games


def find_team(name: str, teams: dict[int, dict]) -> int:
    letters = get_letters(name)
    nicknames = {get_letters(nickname): team_id for team_id, team in teams.items()
                 for nickname in (team["nickname"], *team.get("old_nicknames", ()))}
    found = [nickname for nickname in nicknames if letters.endswith(nickname)]
    if not found:
        raise ValueError(f"No team in the league is called {name}")
    return nicknames[max(found, key=len)]


def get_letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())
