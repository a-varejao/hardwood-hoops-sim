import json
import re
import urllib.request
from datetime import datetime

from .impact import ImpactTable

DARKO_URL = "https://www.darko.app/"
HEADERS = {"User-Agent": "hoops-sim/1.0 (personal stats tool)"}
FEWEST_PLAYERS = 200
DATE = re.compile(r"through games of (\w+ \d+, \d{4})")
SCRIPT_VALUE = re.compile(r'"(?:\\.|[^"\\])*"|(?<!\d)\.(?=\d)|void 0')


class DarkoService:
    def get_table(self) -> ImpactTable:
        request = urllib.request.Request(DARKO_URL, headers=HEADERS)
        with urllib.request.urlopen(request, timeout=60) as response:
            table = read_table(response.read().decode("utf-8"))
        if len(table.players) < FEWEST_PLAYERS:
            raise ValueError(f"Only {len(table.players)} players found on the DARKO page")
        return table


def read_table(page: str) -> ImpactTable:
    date, start = DATE.search(page), page.find("players:{keys:")
    if not date or start < 0:
        raise ValueError("The DARKO page has changed")
    names = read_list(page, page.index("[", start))
    columns = dict(zip(names, read_list(page, page.index("values:", start) + len("values:"))))
    players = {str(nba_id): [offense, defense] for nba_id, offense, defense in zip(columns["nba_id"], columns["o_dpm"], columns["d_dpm"])
               if offense is not None and defense is not None}
    return ImpactTable(datetime.strptime(date[1], "%B %d, %Y").date().isoformat(), players)


def read_list(page: str, start: int) -> list:
    end = page.index("</script>", start)
    as_json = SCRIPT_VALUE.sub(lambda match: {".": "0.", "void 0": "null"}.get(match[0], match[0]), page[start:end])
    return json.JSONDecoder().raw_decode(as_json)[0]
