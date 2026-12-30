import re
import urllib.request

from .player_card import normalize_name

DUNKS_URL = "https://www.basketball-reference.com/leagues/NBA_{year}_shooting.html"
HEADERS = {"User-Agent": "hoops-sim/1.0 (personal stats tool)"}
FEWEST_PLAYERS = 200
ROW = re.compile(r'data-stat="name_display"[^>]*>\s*<a href="/players/[^>]*>([^<]+)</a>.*?data-stat="fg_dunk"[^>]*>(\d*)<', re.S)
NBA_NAMES = {"ron holland": "ronald holland", "yang hansen": "hansen yang"}


class DunkService:
    def get_dunks(self, season: str) -> dict[str, int]:
        request = urllib.request.Request(DUNKS_URL.format(year=int(season[:4]) + 1), headers=HEADERS)
        with urllib.request.urlopen(request, timeout=60) as response:
            dunks = read_dunks(response.read().decode("utf-8"))
        if len(dunks) < FEWEST_PLAYERS:
            raise ValueError(f"Only {len(dunks)} players found on the dunks page")
        return dunks


def read_dunks(page: str) -> dict[str, int]:
    dunks = {}
    for row in page.split("<tr")[1:]:
        if match := ROW.search(row):
            name = normalize_name(match[1])
            dunks.setdefault(NBA_NAMES.get(name, name), int(match[2] or 0))
    return dunks
