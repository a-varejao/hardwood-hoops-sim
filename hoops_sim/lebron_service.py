import csv
import io
import urllib.request
from datetime import date

from .impact import ImpactTable
from .pbp_stats import get_nba_season

LEBRON_URL = "https://raw.githubusercontent.com/gabriel1200/site_Data/HEAD/bbi_lebron/lebron_{year}.csv"
HEADERS = {"User-Agent": "hoops-sim/1.0 (personal stats tool)"}
FEWEST_PLAYERS = 200


class LebronService:
    def get_table(self) -> ImpactTable:
        year = int(get_nba_season(date.today())[:4]) + 1  # 2026-27 is lebron_2027.csv
        request = urllib.request.Request(LEBRON_URL.format(year=year), headers=HEADERS)
        with urllib.request.urlopen(request, timeout=60) as response:
            table = read_table(response.read().decode("utf-8-sig"))
        if len(table.players) < FEWEST_PLAYERS:
            raise ValueError(f"Only {len(table.players)} players found in the LEBRON file")
        return table


def read_table(text: str) -> ImpactTable:
    rows = [row for row in csv.DictReader(io.StringIO(text)) if row["nba_id"] and row["o_lebron"] and row["d_lebron"]]
    players = {row["nba_id"]: [float(row["o_lebron"]), float(row["d_lebron"])] for row in rows}
    return ImpactTable(max((row["scraped_at"][:10] for row in rows), default=""), players, {row["nba_id"]: float(row["min"]) for row in rows})
