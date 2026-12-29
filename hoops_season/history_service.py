import json
from dataclasses import dataclass
from pathlib import Path

from .season_service import CURRENT_SEASON, SeasonService
from .season_store import SeasonStore
from .season_summary import SeasonSummarizer, SeasonSummary

HISTORY_FILE = "history.json"
SUMMARY, AWARDS, COUNTS = "history/", "league-awards", "season-counts"
CHAMPION_AWARD = "Chris Mullin Championship Trophy"


@dataclass
class Award:
    season: str
    name: str
    winner: str


class HistoryService:
    def __init__(self, store: SeasonStore, seasons: SeasonService, data_folder: Path):
        self.store, self.seasons = store, seasons
        self.saved = json.loads((data_folder / HISTORY_FILE).read_text(encoding="utf-8"))
        self.past = [SeasonSummary.from_json(summary) for summary in self.saved["seasons"]]
        self.current = None, None

    @property
    def counts_current_season(self) -> bool:
        return self.store.get_text(COUNTS) == "yes"

    def count_current_season(self, counts: bool) -> None:
        self.store.save_file(COUNTS, b"yes" if counts else b"no")

    def get_summaries(self) -> list[SeasonSummary]:
        names = [name for name in self.store.get_file_times() if name.startswith(SUMMARY)]
        finished = [SeasonSummary.from_json(json.loads(self.store.get_text(name))) for name in names]
        current = [self._summarize_current_season()] if self.counts_current_season else []
        return sorted((summary for summary in self.past + finished + current if summary.players), key=lambda summary: summary.season)

    def put_away_season(self) -> None:
        if self.counts_current_season:
            summary = self._summarize_current_season()
            if summary.players:
                self.store.save_file(SUMMARY + summary.season, json.dumps(summary.to_json(), ensure_ascii=False).encode())

    def _summarize_current_season(self) -> SeasonSummary:
        days, data = self.store.get_days(CURRENT_SEASON), self.seasons.data
        made_from = [data.season, *map(id, days)]
        if self.current[0] != made_from:
            teams = {team_id: [team["name"], team["abbrev"]] for team_id, team in data.teams.items()}
            self.current = made_from, SeasonSummarizer(data.season, teams, days).summarize()
        return self.current[1]

    def get_awards(self) -> list[Award]:
        return [Award(*award) for award in json.loads(self.store.get_text(AWARDS) or "null") or self.saved["awards"]]

    def give_award(self, given: Award) -> None:
        awards = [award for award in self.get_awards() if (award.season, award.name) != (given.season, given.name)]
        awards += [given] if given.winner else []
        self.store.save_file(AWARDS, json.dumps([[award.season, award.name, award.winner] for award in awards], ensure_ascii=False).encode())
