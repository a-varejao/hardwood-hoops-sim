from dataclasses import dataclass, field
from itertools import product

from .google_sheet import POSITIONS, GoogleSheetService
from .league import League
from .minutes_penalty import get_minutes_penalty
from .player_card import PlayerCard, normalize_name
from .team import Team

BENCH_MIN, BENCH_MAX = 3, 7

REGULAR_MINUTES = (36, 33.5, 32, 29.5, 27, 22, 18, 16, 12.5, 8.5, 3.5, 1.5)
PLAYOFF_MINUTES = (40, 38.5, 35.5, 32.5, 30, 19.5, 16, 12, 7.5, 5, 2.5, 1)


@dataclass
class Lineup:
    starters: list[int]
    bench: list[int]
    changes: list[str] = field(default_factory=list)
    team: Team | None = None
    playoff_team: Team | None = None
    roster: list[int] = field(default_factory=list)

    def get_planned_minutes(self) -> list[tuple[PlayerCard, float]]:
        return list(zip(self.team.players, self.team.minutes))


def fix_lineup(submitted: list[dict], active: list[dict], injured: set[str]) -> Lineup:
    names = {player["id"]: player["name"] for player in active}
    slots, bench, changes = read_submitted(submitted, active, injured)

    starters = fill_empty_spots(slots, active) if None in slots else slots
    for position, old, new in zip(POSITIONS, slots, starters):
        if old != new:
            changes.append(f"{position}: {names[new]} starts (the spot was empty)")

    bench = [player_id for player_id in bench if player_id not in starters][:BENCH_MAX]
    unused = sorted((player for player in active if player["id"] not in starters + bench), key=lambda player: -player["overall"])
    for player in unused[:max(0, BENCH_MIN - len(bench))]:
        bench.append(player["id"])
        changes.append(f"Added {player['name']} to the bench: at least {BENCH_MIN} needed")
    return Lineup(starters, bench, changes)


def read_submitted(submitted: list[dict], active: list[dict], injured: set[str]) -> tuple[list, list[int], list[str]]:
    active_ids = {normalize_name(player["name"]): player["id"] for player in active}
    slots, bench, changes = [None] * 5, [], []
    for spot, row in enumerate(submitted):
        name = row["name"]
        player_id = active_ids.get(normalize_name(name))
        if not name:
            continue
        if name.startswith("#"):
            changes.append(f"Ignored a broken cell on the sheet ({name})")
        elif player_id is None:
            changes.append(f"Took out {name}: {'on IR' if normalize_name(name) in injured else 'not on the active roster'}")
        elif player_id in slots + bench:
            changes.append(f"Took out the second {name}: listed twice")
        elif spot < 5:
            slots[spot] = player_id
        else:
            bench.append(player_id)
    return slots, bench, changes


def fill_empty_spots(slots: list, active: list[dict]) -> list[int]:
    def own_positions(player):
        return player["allowed"]

    def nearby_positions(player):
        return {POSITIONS[j] for allowed in player["allowed"] for j in range(5) if abs(j - POSITIONS.index(allowed)) <= 1}

    def any_position(player):
        return POSITIONS

    def get_total(five):
        return sum(player["overall"] for player in five)

    def has_no_repeats(five):
        return len({player["id"] for player in five}) == 5

    for get_positions in (own_positions, nearby_positions, any_position):
        options = [[player for player in active if (player["id"] == slot if slot else position in get_positions(player))]
                   for position, slot in zip(POSITIONS, slots)]
        best = max(filter(has_no_repeats, product(*options)), key=get_total, default=None)
        if best:
            return [player["id"] for player in best]
    raise ValueError("fewer than five active players")


def rank_starters(league: League, lineup: Lineup) -> list[int]:
    by_impact = sorted(lineup.starters, key=lambda player_id: -league.cards[player_id].impact)
    top_two = sorted(by_impact, key=lambda player_id: get_minutes_penalty(league.cards[player_id], REGULAR_MINUTES[0]) > 0)[:2]
    return top_two + [player_id for player_id in by_impact if player_id not in top_two]


def get_minutes(ranked: list[int], slots: tuple[float, ...]) -> dict[int, float]:
    minutes = dict(zip(ranked, slots))
    bench = ranked[5:len(slots)]
    if len(bench) == BENCH_MIN:
        minutes |= dict.fromkeys(bench, sum(slots[5:]) / BENCH_MIN)
    elif len(bench) > BENCH_MIN:
        share = sum(slots[5:]) / sum(minutes[player_id] for player_id in bench)
        minutes |= {player_id: minutes[player_id] * share for player_id in bench}
    total = sum(minutes.values())
    return {player_id: planned * 240 / total for player_id, planned in minutes.items()}


def get_league_lineups(league: League) -> dict[int, Lineup]:
    sheet = GoogleSheetService()
    submitted, rosters = sheet.get_lineups(league.teams), sheet.get_rosters(league.teams)
    return {team_id: get_team_lineup(league, team["name"], submitted[team_id], rosters[team_id]) for team_id, team in league.teams.items()}


def get_team_lineup(league: League, team_name: str, submitted: list[dict], roster: dict[str, bool]) -> Lineup:
    listed_positions = {normalize_name(row["name"]): (row["primary"], row["secondary"]) for row in submitted if row["name"]}
    player_ids = {normalize_name(card.name): player_id for player_id, card in reversed(league.cards.items())}
    injured = {name for name, on_ir in roster.items() if on_ir}
    healthy = [name for name in roster if name not in injured]

    active = []
    for name in healthy:
        if name not in player_ids:
            continue
        player = league.players[player_ids[name]]
        listed = listed_positions.get(name, ("", ""))
        allowed = {player["position"], player["sheet_position"], player["sheet_position2"], *listed} & set(POSITIONS)
        active.append({"id": player["player_id"], "name": player["name"], "overall": player["overall"] or 0, "allowed": allowed or {"SF"}})

    lineup = fix_lineup(submitted, active, injured)
    lineup.changes += [f"No player data for {name}: left out" for name in healthy if name not in player_ids]
    lineup.roster = [player_ids[name] for name in roster if name in player_ids]
    ranked = rank_starters(league, lineup) + lineup.bench
    minutes, playoff_minutes = get_minutes(ranked, REGULAR_MINUTES), get_minutes(ranked, PLAYOFF_MINUTES)
    order = lineup.starters + lineup.bench
    cards = [league.get_card(player_id, minutes[player_id]) for player_id in order]
    lineup.team = Team(team_name, cards, [minutes[player_id] for player_id in order], cards[:5])
    lineup.playoff_team = Team(team_name, cards, [playoff_minutes[player_id] for player_id in order], cards[:5])
    return lineup
