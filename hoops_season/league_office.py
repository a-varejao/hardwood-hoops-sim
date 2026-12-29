import logging
import time
import urllib.request
from collections.abc import Callable
from threading import Lock

from hoops_sim.pbp_stats import HEADERS

from .cap_sheet import CapSheet, read_cap_sheets
from .draft_pick import DraftPick, read_draft_picks

SHEETS = "https://docs.google.com/spreadsheets/d/e"
ROSTERS_URL = f"{SHEETS}/2PACX-1vTK9p0fKY7Pk9K-Ju4M27DchtXmRECJzJyOw5k88fbpyfVThaKCwdpFxlzqXrq1pLTxeEJt9CgECBOY/pubhtml/sheet?headers=false&gid=2055068142"
DRAFT_RIGHTS_URL = f"{SHEETS}/2PACX-1vTAkCCDVX4vjjwKuvs7_aE39PI1C49YUm1LFI3jkU7nbPSohBQgUq-FN81zfHHWQQAMP0uG-QnvGYSB/pub?gid=0&single=true&output=csv"
SECONDS_BETWEEN_READS, SECONDS_BEFORE_RETRY = 180, 60


class LeagueOffice:
    def __init__(self, get_teams: Callable[[], dict[int, dict]]):
        self.get_teams = get_teams
        self.lock = Lock()
        self.kept = {}

    def get_cap_sheets(self) -> dict[int, CapSheet] | None:
        return self._read(ROSTERS_URL, lambda page: read_cap_sheets(page, self.get_teams()))

    def get_draft_picks(self, first_year: int) -> list[DraftPick] | None:
        picks = self._read(DRAFT_RIGHTS_URL, lambda text: read_draft_picks(text, self.get_teams()))
        return picks and [pick for pick in picks if pick.year >= first_year]

    def _read(self, address: str, read: Callable):
        with self.lock:
            next_read, content = self.kept.get(address, (0, None))
            if time.monotonic() >= next_read:
                seconds = SECONDS_BETWEEN_READS
                try:
                    content = read(download(address))
                except Exception:
                    logging.getLogger(__name__).exception("%s couldn't be read", address)
                    seconds = SECONDS_BEFORE_RETRY
                self.kept[address] = (time.monotonic() + seconds, content)
            return content


def download(address: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(address, headers=HEADERS), timeout=20) as response:
        return response.read().decode("utf-8")
