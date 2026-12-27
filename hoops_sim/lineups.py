from dataclasses import dataclass, field
from itertools import product

from .google_sheet import POSITIONS, GoogleSheetService
from .league import League
from .player_card import PlayerCard, normalize_name
from .team import Team

BENCH_MIN, BENCH_MAX = 3, 7
START_RULES = ((1, 1), (2, 3), (3, 5))

STARTER_MINUTES, STARTER_STAMINA = 36.18, 1.157
BENCH_MINUTES, BENCH_STAMINA = (17.24, 15.86, 13.10, 9.40, 7.06, 5.38, 5.15), 0.766
SAME_POSITION_AHEAD = -1.748


@dataclass
class Lineup:
    starters: list[int]
    bench: list[int]
    changes: list[str] = field(default_factory=list)
    team: Team | None = None

    def get_planned_minutes(self) -> list[tuple[PlayerCard, float]]:
        return list(zip(self.team.players, self.team.minutes))


def get_broken_rules(active: list[dict], starters: set[int]) -> list[str]:
    ranked = sorted(active, key=lambda player: -player["overall"])
    broken = []
    for needed, top in START_RULES:
        if len(ranked) < top:
            continue
        top_players = [player for player in ranked if player["overall"] >= ranked[top - 1]["overall"]]
        if sum(player["id"] in starters for player in top_players) < needed:
            broken.append(f"must start {ranked[0]['name']}, the best player" if top == 1 else f"must start {needed} of the top {top} by OVR")
    return broken


def fix_lineup(submitted: list[dict], active: list[dict], injured: set[str]) -> Lineup:
    names = {player["id"]: player["name"] for player in active}
    slots, bench, changes = read_submitted(submitted, active, injured)

    broken = get_broken_rules(active, set(slots) - {None})
    starters = slots
    if None in slots or broken:
        starters = get_best_legal_five(slots, active)
        reason = "a starting spot was empty" if None in slots else "; ".join(broken)
        for position, old, new in zip(POSITIONS, slots, starters):
            if old != new:
                replaced = f" instead of {names[old]}" if old else ""
                changes.append(f"{position}: {names[new]} starts{replaced} ({reason})")

    benched = [player_id for player_id in slots if player_id and player_id not in starters]
    bench = (benched + [player_id for player_id in bench if player_id not in starters])[:BENCH_MAX]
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


def get_best_legal_five(slots: list, active: list[dict]) -> list[int]:
    def own_positions(player):
        return player["allowed"]

    def nearby_positions(player):
        return {POSITIONS[j] for allowed in player["allowed"] for j in range(5) if abs(j - POSITIONS.index(allowed)) <= 1}

    def any_position(player):
        return POSITIONS

    def score(five):
        ids = [player["id"] for player in five]
        return (sum(player_id in slots for player_id in ids), sum(player_id == slot for player_id, slot in zip(ids, slots)),
                sum(player["overall"] for player in five))

    def is_legal(five):
        ids = {player["id"] for player in five}
        return len(ids) == 5 and not get_broken_rules(active, ids)

    for get_positions in (own_positions, nearby_positions, any_position):
        options = [[player for player in active if position in get_positions(player) or player["id"] == slot]
                   for position, slot in zip(POSITIONS, slots)]
        best = max(filter(is_legal, product(*options)), key=score, default=None)
        if best:
            return [player["id"] for player in best]
    raise ValueError("fewer than five active players")


def get_minutes(lineup: Lineup, stamina: dict[int, int], positions: dict[int, str]) -> dict[int, float]:
    minutes = {player_id: STARTER_MINUTES + STARTER_STAMINA * ((stamina[player_id] or 85) - 85) / 10 for player_id in lineup.starters}
    bench_positions = [positions[player_id] for player_id in lineup.bench]
    for spot, player_id in enumerate(lineup.bench):
        ahead = bench_positions[:spot].count(bench_positions[spot])
        planned = BENCH_MINUTES[spot] + BENCH_STAMINA * ((stamina[player_id] or 80) - 80) / 10 + SAME_POSITION_AHEAD * ahead
        minutes[player_id] = max(0.0, planned)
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

    active, positions = [], {}
    for name in healthy:
        if name not in player_ids:
            continue
        player = league.players[player_ids[name]]
        listed = listed_positions.get(name, ("", ""))
        allowed = {player["position"], player["sheet_position"], player["sheet_position2"], *listed} & set(POSITIONS)
        active.append({"id": player["player_id"], "name": player["name"], "overall": player["overall"] or 0, "allowed": allowed or {"SF"}})
        positions[player["player_id"]] = listed[0] or player["sheet_position"]

    lineup = fix_lineup(submitted, active, injured)
    lineup.changes += [f"No player data for {name}: left out" for name in healthy if name not in player_ids]
    stamina = {player_id: league.players[player_id]["stamina"] for player_id in lineup.starters + lineup.bench}
    minutes = get_minutes(lineup, stamina, positions)
    lineup.team = Team(team_name, [league.cards[player_id] for player_id in minutes], list(minutes.values()),
                       [league.cards[player_id] for player_id in lineup.starters])
    return lineup
