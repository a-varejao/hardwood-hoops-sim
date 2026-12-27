import re
import urllib.request
from typing import NamedTuple

from .player_card import NBA_NAMES, normalize_name

EPM_URL = "https://dunksandthrees.com/epm"
HEADERS = {"User-Agent": "hoops-sim/1.0 (personal stats tool)"}
FEWEST_PLAYERS = 200
NUMBER = r"-?\d*\.?\d+(?:e-?\d+)?"
ROW = re.compile(r'\{season:\d+,game_dt:"([\d-]+)",player_id:\d+,player_name:"([^"]*)",team_id:\d+,'
                 rf'team_alias:"\w*".*?[,{{]off:({NUMBER}),def:({NUMBER}),tot:')


class EpmRow(NamedTuple):
    date: str
    name: str
    epm_off: float
    epm_def: float


class EpmService:
    def get_rows(self) -> list[EpmRow]:
        request = urllib.request.Request(EPM_URL, headers=HEADERS)
        with urllib.request.urlopen(request, timeout=60) as response:
            rows = read_rows(response.read().decode("utf-8"))
        if len(rows) < FEWEST_PLAYERS:
            raise ValueError(f"Only {len(rows)} players found on the EPM page")
        return rows


def read_rows(page: str) -> list[EpmRow]:
    return [EpmRow(date, name, float(off), float(defense)) for date, name, off, defense in ROW.findall(page)]


def match_epm(rows: list[EpmRow], players: list[dict], saved_epm: list[dict]) -> list[dict]:
    ids = {normalize_name(player["name"]): player["player_id"] for player in players}
    ids |= {nba_name: ids[name] for name, nba_name in NBA_NAMES.items() if name in ids}
    ids |= {normalize_name(row["nba_name"]): row["player_id"] for row in saved_epm}
    matched = {}
    for row in rows:
        player_id = ids.get(normalize_name(row.name))
        if player_id is not None:
            matched.setdefault(player_id, {"player_id": player_id, "nba_name": row.name, "epm_off": row.epm_off, "epm_def": row.epm_def})
    return [matched[player_id] for player_id in sorted(matched)]
