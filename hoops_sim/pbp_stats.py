import json
import urllib.request
from datetime import date
from pathlib import Path

from .enums import ChanceStart, ShotType
from .league_averages import LeagueAverages, StartAverages
from .player_card import LINEUP_RATES, PlayerCard, normalize_name

API_URL = "https://api.pbpstats.com"
HEADERS = {"User-Agent": "hoops-sim/1.0 (personal stats tool)"}
FILE_KINDS = ("player", "team", "lineup", "pace")
SEASON_WEIGHTS = (1.0, 0.5, 0.25)
GAMES_BEFORE_NEW_SEASON = 10
GAMES_FOR_REAL_MINUTES = 15
PACE_MIXED_IN = 1000

# rate: (made of, out of, average play mixed in)
RATE_SOURCES = {
    "usage": ("Uses", "OffPoss", 300),
    "turnovers": ("Turnovers", "Uses", 150),
    "live_ball_share": ("LiveBallTurnovers", "Turnovers", 60),
    "fouled_on_two": ("FouledOnTwo", "Uses", 200),
    "fouled_on_three": ("FouledOnThree", "Uses", 400),
    "rim_share": ("AtRimFGA", "FGA", 100),
    "mid_range_share": ("MidRangeFGA", "FGA", 100),
    "three_share": ("FG3A", "FGA", 100),
    "rim_pct": ("AtRimFGM", "AtRimFGA", 120),
    "mid_range_pct": ("MidRangeFGM", "MidRangeFGA", 200),
    "three_pct": ("FG3M", "FG3A", 250),
    "and_one": ("AndOnes", "FG2M", 250),
    "free_throw_pct": ("FTM", "FTA", 40),
    "assisted_on_two": ("AssistedTwoPoints", "TwoPoints", 200),
    "assisted_on_three": ("AssistedThreePoints", "ThreePoints", 200),
    "dunk_share": ("Dunks", "DunkChances", 15),
    "short_share": ("ShortMidRangeFGA", "MidRangeFGA", 60),
    "corner_share": ("Corner3FGA", "FG3A", 80),
    "offensive_rebounding": ("OffRebounds", "OffMisses", 200),
    "defensive_rebounding": ("DefRebounds", "DefMisses", 150),
    "assists": ("Assists", "OffPoss", 300),
    "steals": ("Steals", "DefPoss", 700),
    "blocks": ("Blocks", "DefPoss", 500),
    "shooting_fouls": ("ShootingFouls", "DefPoss", 500),
    "floor_fouls": ("FloorFouls", "DefPoss", 600),
    "offensive_fouls_drawn": ("Offensive Fouls Drawn", "DefPoss", 900),
}


def count_stats(row: dict) -> dict[str, float]:
    def get(key):
        return row.get(key) or 0

    counts = {key: get(key) for key in (
        "OffPoss", "DefPoss", "Points", "Turnovers", "LiveBallTurnovers", "AtRimFGA", "AtRimFGM", "FG2A", "FG2M", "FG3A",
        "FG3M", "Corner3FGA", "ShortMidRangeFGA", "FTA", "Assists", "Steals", "Blocks", "ShootingFouls", "Offensive Fouls Drawn")}
    counts["FTM"] = get("FtPoints")
    counts["FGA"] = get("FG2A") + get("FG3A")
    counts["MidRangeFGA"] = get("FG2A") - get("AtRimFGA")
    counts["MidRangeFGM"] = get("FG2M") - get("AtRimFGM")

    counts["AndOnes"] = get("2pt And 1 Free Throw Trips")
    counts["FouledOnTwo"] = max(0, get("TwoPtShootingFoulsDrawn") - get("2pt And 1 Free Throw Trips"))
    counts["FouledOnThree"] = max(0, get("ThreePtShootingFoulsDrawn") - get("3pt And 1 Free Throw Trips"))
    counts["Uses"] = counts["FGA"] + counts["FouledOnTwo"] + counts["FouledOnThree"] + get("Turnovers")

    counts["TwoPoints"], counts["AssistedTwoPoints"] = 2 * get("FG2M"), get("PtsAssisted2s")
    counts["ThreePoints"], counts["AssistedThreePoints"] = 3 * get("FG3M"), get("PtsAssisted3s")

    counts["OffRebounds"] = get("OffRebounds") - get("FTOffRebounds")
    counts["DefRebounds"] = get("DefRebounds") - get("FTDefRebounds")
    counts["OffMisses"] = counts["OffRebounds"] / get("OffFGReboundPct") if get("OffFGReboundPct") else 0.45 * get("OffPoss")
    counts["DefMisses"] = counts["DefRebounds"] / get("DefFGReboundPct") if get("DefFGReboundPct") else 0.45 * get("DefPoss")

    counts["FloorFouls"] = max(0, get("Fouls") - get("ShootingFouls") - get("Offensive Fouls") - get("Charge Fouls"))
    return counts


def read_rows(content: bytes) -> list[dict]:
    content = json.loads(content)
    return content.get("multi_row_table_data") or content.get("results") or []


def has_enough_games(teams: bytes) -> bool:
    rows = read_rows(teams)
    return len(rows) == 30 and min(row["GamesPlayed"] for row in rows) >= GAMES_BEFORE_NEW_SEASON


def get_nba_season(day: date) -> str:
    first_year = day.year if day.month >= 10 else day.year - 1
    return f"{first_year}-{(first_year + 1) % 100:02}"


def add_counts(total: dict, counts: dict, weight: float = 1.0) -> None:
    for key, value in counts.items():
        total[key] = total.get(key, 0) + weight * value


class PbpStatsService:
    def __init__(self, folder: Path):
        self.folder = Path(folder)

    @property
    def seasons(self) -> list[str]:
        saved = {file.stem.partition("_")[2] for file in self.folder.glob("player_*.json")}
        return sorted(filter(self.has_season, saved), reverse=True)[:len(SEASON_WEIGHTS)]

    def download(self, season: str | None = None) -> list[Path]:
        season = season or get_nba_season(date.today())
        contents = {}
        for kind in ("team", "player", "lineup", "pace"):
            contents[kind] = self._download(kind, season)
            if kind == "team" and not has_enough_games(contents[kind]):
                return []
        self.folder.mkdir(parents=True, exist_ok=True)
        files = {self.folder / f"{kind}_{season}.json": content for kind, content in contents.items()}
        for file, content in files.items():  # written last so a failed download can't replace a good file
            file.write_bytes(content)
        return list(files)

    @staticmethod
    def _download(kind: str, season: str) -> bytes:
        page, row_type = ("get-pace-efficiency-summary", "Team") if kind == "pace" else ("get-totals", kind.title())
        address = f"{API_URL}/{page}/nba?Season={season}&SeasonType=Regular%2BSeason&Type={row_type}"
        with urllib.request.urlopen(urllib.request.Request(address, headers=HEADERS), timeout=120) as response:
            content = response.read()
        if not read_rows(content) and kind != "team":
            raise ValueError(f"pbpstats sent no {kind} stats for {season}")
        return content

    def has_season(self, season: str) -> bool:
        return all((self.folder / f"{kind}_{season}.json").exists() for kind in FILE_KINDS)

    def get_rows(self, kind: str, season: str) -> list[dict]:
        file = self.folder / f"{kind}_{season}.json"
        return read_rows(file.read_bytes()) if file.exists() else []

    def get_dunks(self, season: str) -> dict[str, int]:
        file = self.folder / f"dunks_{season}.json"
        return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}

    def get_player_cards(self) -> dict[str, PlayerCard]:
        self.counts = {}
        cards = {}
        seasons = self.seasons
        for season, weight in zip(seasons, SEASON_WEIGHTS):
            dunks = self.get_dunks(season)
            for row in self.get_rows("player", season):
                nba_id = str(row["EntityId"])
                card = cards.setdefault(nba_id, PlayerCard(row["Name"], "", nba_id=nba_id))
                counts = count_stats(row)
                name = normalize_name(row["Name"])
                counts["Dunks"], counts["DunkChances"] = (dunks[name], counts["AtRimFGM"]) if name in dunks else (0, 0)
                add_counts(self.counts.setdefault(nba_id, {}), counts, weight)
                if season == seasons[0]:
                    card.nba_team, card.minutes = row["TeamAbbreviation"], row["Minutes"]
                if row["GamesPlayed"] >= GAMES_FOR_REAL_MINUTES:
                    card.real_minutes = max(card.real_minutes or 0, round(row["Minutes"] / row["GamesPlayed"], 1))
        for nba_id, card in cards.items():
            card.possessions = self.counts[nba_id]["OffPoss"]
            card.position_group = self._guess_position_group(self.counts[nba_id])
        return cards

    @staticmethod
    def _guess_position_group(counts: dict) -> str:
        possessions = max(1, counts["OffPoss"])
        if (counts["OffRebounds"] + counts["Blocks"]) / possessions > 0.036:
            return "B"
        return "G" if counts["Assists"] / possessions > 0.055 else "W"

    def add_rates(self, cards: dict[str, PlayerCard]) -> dict[str, dict[str, float]]:
        group_counts = {"G": {}, "W": {}, "B": {}}
        for nba_id, card in cards.items():
            add_counts(group_counts[card.position_group], self.counts[nba_id])
        averages = {group: {rate: counts[made] / counts[out_of] for rate, (made, out_of, _) in RATE_SOURCES.items()}
                    for group, counts in group_counts.items()}

        for nba_id, card in cards.items():
            counts, average = self.counts[nba_id], averages[card.position_group]
            for rate, (made, out_of, mixed_in) in RATE_SOURCES.items():
                setattr(card, rate, (counts[made] + mixed_in * average[rate]) / (counts[out_of] + mixed_in))
        return averages

    def add_pace(self, cards: dict[str, PlayerCard], seasons: dict[str, float] | None = None) -> None:
        lineups = []
        for season, weight in (seasons or dict(zip(self.seasons, SEASON_WEIGHTS))).items():
            rows = [row for row in self.get_rows("lineup", season) if row["OffPoss"]]
            total = sum(row["OffPoss"] for row in rows)
            average = sum(row["OffPoss"] * row["SecondsExcludingORebsPerPossOff"] for row in rows) / max(1, total)
            for row in rows:
                players = [cards[nba_id] for nba_id in row["EntityId"].split("-") if nba_id in cards]
                lineups.append([players, weight * row["OffPoss"], row["SecondsExcludingORebsPerPossOff"] - average])

        lineups_of = {}
        for lineup in lineups:
            for card in lineup[0]:
                lineups_of.setdefault(card.nba_id, []).append(lineup)
        for _ in range(30):
            for nba_id, played in lineups_of.items():
                card = cards[nba_id]
                unexplained = sum(possessions * (seconds + card.pace) for _, possessions, seconds in played)
                pace = unexplained / (sum(possessions for _, possessions, _ in played) + PACE_MIXED_IN)
                for lineup in played:
                    lineup[2] += card.pace - pace
                card.pace = pace

    @staticmethod
    def get_average_player(cards: list[PlayerCard]) -> PlayerCard:
        average = PlayerCard("Average player", "W")
        for rate in (*RATE_SOURCES, "pace"):
            weights = [card.minutes * (1 if rate in LINEUP_RATES else card.usage) for card in cards]
            setattr(average, rate, sum(w * getattr(card, rate) for w, card in zip(weights, cards)) / sum(weights))
        return average

    def get_league_averages(self) -> LeagueAverages:
        season = self.seasons[1]
        teams, pace = self.get_rows("team", season), self.get_rows("pace", season)
        counts, player_counts = {}, {}
        for row in teams:
            add_counts(counts, count_stats(row))
        for row in self.get_rows("player", season):
            add_counts(player_counts, count_stats(row))
        possessions = counts["OffPoss"]

        def total(key):
            return sum(row.get(key) or 0 for row in teams)

        def average(key, rows=teams):
            return sum(row.get(key) or 0 for row in rows) / len(rows)

        def start(name):
            return StartAverages(points=average(f"ppp_off_{name}", pace), seconds=average(f"spp_off_{name}", pace))

        short, long = total("ShortMidRangeFGA"), total("LongMidRangeFGA")
        mid_range_rebounds = (average("OffShortMidRangeReboundPct") * short + average("OffLongMidRangeReboundPct") * long) / (short + long)
        three_rebounds = average("OffThreePtReboundPct") or average("OffArc3ReboundPct") * 0.74 + average("OffCorner3ReboundPct") * 0.26
        offensive_rebounds = total("OffRebounds") / possessions
        second_chance_seconds = (average("SecondsPerPossOff") - average("SecondsExcludingORebsPerPossOff")) / offensive_rebounds

        box_score = {"FGA": counts["FGA"], "3PA": counts["FG3A"], "FTA": counts["FTA"], "TOV": counts["Turnovers"],
                     "OREB": total("OffRebounds"), "AST": counts["Assists"], "STL": counts["Steals"], "BLK": counts["Blocks"],
                     "PF": total("Fouls")}
        return LeagueAverages(
            points=counts["Points"] / possessions,
            effective_fg_pct=(counts["FG2M"] + 1.5 * counts["FG3M"]) / counts["FGA"],
            starts={ChanceStart.STEAL: start("steal"), ChanceStart.DEFENSIVE_REBOUND: start("missed_fg"),
                    ChanceStart.MADE_SHOT: start("made_fg"), ChanceStart.MADE_FREE_THROW: start("made_ft"),
                    ChanceStart.DEAD_BALL: start("deadball")},
            offensive_rebound_pct={ShotType.RIM: average("OffAtRimReboundPct"), ShotType.MID_RANGE: mid_range_rebounds,
                                   ShotType.THREE: three_rebounds, ShotType.FREE_THROW: average("OffFTReboundPct")},
            first_chance_seconds=average("SecondsExcludingORebsPerPossOff"),
            second_chance_points=total("SecondChancePoints") / total("SecondChanceOffPoss"),
            second_chance_seconds=second_chance_seconds,
            offensive_rebounds=offensive_rebounds,
            shots=counts["FGA"] / possessions,
            floor_fouls=counts["FloorFouls"] / possessions,
            technical_fouls=total("Technical Free Throw Trips") / possessions,
            shot_clock_violations=max(0.0, counts["Turnovers"] - player_counts["Turnovers"]) / possessions,
            bonus_share=total("PenaltyOffPoss") / possessions,
            per_100={stat: 100 * count / possessions for stat, count in box_score.items()})
