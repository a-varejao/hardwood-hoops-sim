import json
import shutil
import tempfile
from pathlib import Path

from hoops_season.season_store import SeasonStore
from hoops_sim.darko_service import DarkoService
from hoops_sim.dunk_service import DunkService
from hoops_sim.epm_service import EpmService, match_epm
from hoops_sim.google_sheet import GoogleSheetService
from hoops_sim.league_data import IMPACT_FILES, LEAGUE_FILE
from hoops_sim.lebron_service import LebronService
from hoops_sim.pbp_stats import PbpStatsService

IMPACT_SERVICES = {"DARKO": DarkoService, "LEBRON": LebronService}
FEWEST_EPM_ROWS = 200


class DataFolder:
    def __init__(self, bundled: Path, store: SeasonStore):
        self.store = store
        self.path = self.bundled = bundled
        self.loaded = {}
        if store.is_postgres:
            self.path = Path(tempfile.mkdtemp(prefix="hoops-")) / "data"
            shutil.copytree(bundled, self.path)

    def load_updates(self, with_stats: bool = True) -> bool:
        newer = {name: saved_at for name, saved_at in self.store.get_file_times().items() if name.endswith(".json")
                 and (with_stats or not name.startswith("pbpstats/")) and self.loaded.get(name) != saved_at}
        for name in newer:
            content = self.store.get_file(name)
            (self.path / name).write_bytes(self._add_pushed_days(content) if name == LEAGUE_FILE else content)
        self.loaded |= newer
        return bool(newer)

    def _add_pushed_days(self, content: bytes) -> bytes:
        league, bundled = json.loads(content), json.loads((self.bundled / LEAGUE_FILE).read_text(encoding="utf-8"))
        if league["season"] == bundled["season"] and len(bundled["nba_live_days"]) > len(league["nba_live_days"]):
            league["nba_live_days"] = bundled["nba_live_days"]
        return json.dumps(league, ensure_ascii=False).encode()

    def download_epm(self) -> bool:
        league = json.loads((self.path / LEAGUE_FILE).read_text(encoding="utf-8"))
        rows = EpmService().get_rows()
        epm_date = max(row.date for row in rows)
        if epm_date <= league["epm_date"]:
            return False
        if len(rows) < FEWEST_EPM_ROWS:
            raise ValueError(f"only {len(rows)} players were listed")
        players = GoogleSheetService().get_players()
        league |= {"epm_date": epm_date, "epm": match_epm(rows, players, league["epm"]), "players": players}
        self._save(LEAGUE_FILE, json.dumps(league, ensure_ascii=False).encode())
        return True

    def download_overalls(self) -> bool:
        league = json.loads((self.path / LEAGUE_FILE).read_text(encoding="utf-8"))
        players = GoogleSheetService().get_players()
        if players == league["players"]:
            return False
        self._save(LEAGUE_FILE, json.dumps(league | {"players": players}, ensure_ascii=False).encode())
        return True

    def download_impact(self, name: str) -> bool:
        file = IMPACT_FILES[name]
        saved = json.loads((self.path / file).read_text(encoding="utf-8"))
        table = IMPACT_SERVICES[name]().get_table()
        if table.date < saved["date"] or table._asdict() == saved:
            return False
        self._save(file, json.dumps(table._asdict()).encode())
        return True

    def download_stats(self) -> bool:
        files = PbpStatsService(self.path / "pbpstats").download()
        for file in files:
            self._save(f"pbpstats/{file.name}", file.read_bytes())
        return bool(files)

    def download_dunks(self) -> None:
        season = PbpStatsService(self.path / "pbpstats").seasons[0]
        self._save(f"pbpstats/dunks_{season}.json", json.dumps(DunkService().get_dunks(season)).encode())

    def save_new_season(self, season: str, schedule: list[dict]) -> None:
        league = json.loads((self.path / LEAGUE_FILE).read_text(encoding="utf-8"))
        league |= {"season": season, "schedule": schedule, "nba_live_days": []}
        self._save(LEAGUE_FILE, json.dumps(league, ensure_ascii=False).encode())

    def _save(self, name: str, content: bytes) -> None:
        if self.store.is_postgres:
            self.store.save_file(name, content)
        else:
            (self.path / name).write_bytes(content)
