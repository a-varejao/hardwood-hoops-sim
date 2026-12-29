from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import NamedTuple

from .cap_sheet import CapSheet, Contract
from .draft_pick import DraftPick
from .enums import Option

MATCHING_RATE, MATCHING_EXTRA = 1.25, 100_000
FEWEST_PLAYERS, MOST_PLAYERS, MOST_OFFSEASON_PLAYERS = 12, 15, 21
MOST_TEAMS = 4
YEARS_AHEAD = 4
PROTECTIONS = (*range(1, 12), 14, *range(16, 31))
DEADLINE = "04-01"


class Check(NamedTuple):
    is_ok: bool | None
    text: str


@dataclass
class TradeAsset:
    key: str
    contract: Contract | None = None
    pick: DraftPick | None = None
    protection: int | None = None
    swap_for: DraftPick | None = None
    new_team_id: int | None = None

    @property
    def salary(self) -> int:
        return self.contract.salaries[0].amount if self.contract and self.contract.salaries[0] else 0

    @property
    def is_player(self) -> bool:
        return self.contract is not None and not self.contract.is_dead_money

    @property
    def can_have_terms(self) -> bool:
        return self.pick is not None and self.pick.round == 1 and not self.pick.protection and not self.pick.note


@dataclass
class TradeSide:
    team_id: int
    sheet: CapSheet
    assets: list[TradeAsset]
    sent: list[TradeAsset] = field(default_factory=list)

    @property
    def salary(self) -> int:
        return sum(asset.salary for asset in self.sent)

    def send(self, keys: list[str], terms: dict[str, str], new_teams: dict[str, int], others: list["TradeSide"]) -> None:
        self.sent = [asset for asset in self.assets if asset.key in keys]
        for asset in self.sent:
            new_team_id = new_teams.get(asset.key)
            asset.new_team_id = new_team_id if new_team_id in [other.team_id for other in others] else others[0].team_id
            if asset.can_have_terms:
                self._set_terms(asset, terms.get(asset.key, ""), others)

    def _set_terms(self, asset: TradeAsset, terms: str, others: list["TradeSide"]) -> None:
        kind, _, value = terms.partition("-")
        if kind == "top" and value in map(str, PROTECTIONS):
            asset.protection = int(value)
        elif kind == "swap":
            for other in others:
                for theirs in other.assets:
                    if theirs.key == value and theirs.can_have_terms and theirs.pick.year == asset.pick.year:
                        asset.swap_for, asset.new_team_id = theirs.pick, other.team_id


class Trade:
    def __init__(self, sides: list[TradeSide], picks: list[DraftPick], date: str, first_draft: int, is_offseason: bool):
        self.sides, self.picks = sides, picks
        self.first_draft = first_draft
        self.is_past_deadline = date >= f"{first_draft}-{DEADLINE}"
        self.is_offseason = is_offseason
        self.checks = [list(self._check(side)) for side in sides]

    @property
    def is_empty(self) -> bool:
        return not any(side.sent for side in self.sides)

    @property
    def is_valid(self) -> bool:
        return not any(check.is_ok is False for checks in self.checks for check in checks)

    def get_received(self, side: TradeSide) -> list[TradeAsset]:
        return [asset for other in self.sides for asset in other.sent if asset.new_team_id == side.team_id]

    def _check(self, side: TradeSide) -> Iterator[Check]:
        received = self.get_received(side)
        if not side.sent and not received:
            yield Check(None, "Not part of the trade yet")
            return
        yield from self._check_salary(side, sum(asset.salary for asset in received))
        yield self._check_roster(side, received)
        for asset in side.sent:
            if asset.is_player and self.is_past_deadline:
                yield from self._check_deadline(asset.contract)
            if asset.pick:
                yield from self._check_pick(side, asset)

    def _check_salary(self, side: TradeSide, incoming: int) -> Iterator[Check]:
        payroll = side.sheet.totals[0] - side.salary + incoming
        most = int(side.salary * MATCHING_RATE) + MATCHING_EXTRA
        if payroll <= side.sheet.salary_cap:
            yield Check(True, f"Takes back {to_dollars(incoming)} and ends {to_dollars(side.sheet.salary_cap - payroll)} under the cap")
        elif incoming <= most:
            yield Check(True, f"Takes back {to_dollars(incoming)}, limit {to_dollars(most)}")
        else:
            yield Check(False, f"Takes back {to_dollars(incoming)}, {to_dollars(incoming - most)} over its limit of {to_dollars(most)}")
        room = side.sheet.hard_cap - payroll
        yield Check(room >= 0, f"Ends {to_dollars(abs(room))} {'under' if room >= 0 else 'over'} the hard cap")

    def _check_roster(self, side: TradeSide, received: list[TradeAsset]) -> Check:
        players = sum(asset.is_player for asset in side.assets) - sum(asset.is_player for asset in side.sent) + sum(asset.is_player for asset in received)
        most = MOST_OFFSEASON_PLAYERS if self.is_offseason else MOST_PLAYERS
        if players > most:
            return Check(False, f"{players} players after the trade, {players - most} too many")
        if players < FEWEST_PLAYERS and not self.is_offseason:
            return Check(None, f"{players} players after the trade, so {FEWEST_PLAYERS - players} must be signed")
        return Check(True, f"{players} players after the trade")

    def _check_deadline(self, contract: Contract) -> Iterator[Check]:
        next_salary = contract.salaries[1]
        if next_salary is None:
            yield Check(False, f"{contract.name}: expiring contracts can't be traded after the deadline")
        elif next_salary.option == Option.PLAYER:
            yield Check(False, f"{contract.name}: player options can't be traded after the deadline")
        elif next_salary.option == Option.QUALIFYING_OFFER:
            yield Check(False, f"{contract.name}: restricted free agents can't be traded after the deadline")
        elif next_salary.option == Option.TEAM:
            yield Check(None, f"{contract.name}: the team option is picked up if traded after the deadline")

    def _check_pick(self, side: TradeSide, asset: TradeAsset) -> Iterator[Check]:
        pick = asset.pick
        name = f"{pick.year} {'1st' if pick.round == 1 else '2nd'}"
        if asset.swap_for and any(is_sent(asset.swap_for, other) for other in self.sides):
            yield Check(False, f"{name}: the pick it swaps with is also being traded")
        if pick.team_id != side.team_id:
            return
        before, after = self._find_own(pick, -1), self._find_own(pick, 1)
        if pick.round == 1 and any(is_gone(own) or is_sent(own, side) for own in (before, after)):
            yield Check(False, f"{name}: own 1sts can't be traded or swapped in consecutive years")
        elif pick.year == self.first_draft and is_gone(after):
            yield Check(False, f"{name}: can't be traded before the draft without the {pick.year + 1} pick")
        elif pick.year == self.first_draft and is_sent(after, side):
            yield Check(None, f"{name}: ask the league about sending the {pick.year + 1} pick with it")

    def _find_own(self, pick: DraftPick, years: int) -> DraftPick | None:
        return next((own for own in self.picks if (own.year, own.round, own.team_id) == (pick.year + years, pick.round, pick.team_id)), None)


def is_gone(pick: DraftPick | None) -> bool:
    return pick is not None and (pick.is_traded or "swap" in pick.note.lower())


def is_sent(pick: DraftPick | None, side: TradeSide) -> bool:
    return pick is not None and any(asset.pick == pick for asset in side.sent)


def get_assets(team_id: int, sheet: CapSheet, picks: list[DraftPick], first_draft: int) -> list[TradeAsset]:
    names = Counter()
    contracts = []
    for contract in sheet.contracts:
        names[contract.name] += 1
        contracts.append(TradeAsset(contract.name if names[contract.name] == 1 else f"{contract.name} {names[contract.name]}", contract))
    owned = [TradeAsset(f"{pick.year}-{pick.round}-{pick.team_id}", pick=pick) for pick in picks
             if pick.owner_id == team_id and first_draft <= pick.year < first_draft + YEARS_AHEAD]
    owned.sort(key=lambda asset: (asset.pick.year, asset.pick.round))
    return [asset for asset in contracts if asset.is_player] + owned + [asset for asset in contracts if not asset.is_player]


def to_dollars(amount: int) -> str:
    return f"${amount:,}"
