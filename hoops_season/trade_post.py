from .cap_sheet import Salary
from .enums import Option
from .forum_code import bold, font
from .trade import Trade, TradeAsset, TradeSide, to_dollars

OPTION_TAGS = {Option.TEAM: "TO", Option.PLAYER: "PO", Option.QUALIFYING_OFFER: "QO"}
OPTION_COLORS = {Option.TEAM: "e61919", Option.PLAYER: "1979e6", Option.QUALIFYING_OFFER: "19e621"}


class TradePost:
    def __init__(self, trade: Trade, teams: dict[int, dict]):
        self.trade, self.teams = trade, teams

    def get_title(self) -> str:
        return " - ".join(self.teams[side.team_id]["abbrev"] for side in self.trade.sides)

    def get_offer(self) -> str:
        return "\n\n".join(self._write_side(side, is_post=False) for side in self.trade.sides)

    def get_post(self) -> str:
        return "\n\n".join([*(self._write_side(side, is_post=True) for side in self.trade.sides), "I accept"])

    def _write_side(self, side: TradeSide, is_post: bool) -> str:
        text = self._write_assets(side, "Trade", side.sent, is_post)
        if len(self.trade.sides) > 2:
            text += "\n\n" + self._write_assets(side, "Receive", self.trade.get_received(side), is_post)
        return text

    def _write_assets(self, side: TradeSide, verb: str, assets: list[TradeAsset], is_post: bool) -> str:
        heading = f"{self.teams[side.team_id]['name']} {verb}:"
        lines = [bold(heading) if is_post else heading, ""]
        lines += [self._write_pick(asset) if asset.pick else self._write_contract(asset, is_post) for asset in assets] or ["Nothing"]
        total = sum(asset.salary for asset in assets)
        if total:
            lines += ["", f"Total: {to_dollars(total)}"]
        return "\n".join(lines)

    def _write_contract(self, asset: TradeAsset, is_post: bool) -> str:
        salaries = " ".join(write_salary(salary, is_post) for salary in asset.contract.salaries if salary)
        return f"{asset.contract.name}{' (dead money)' if asset.contract.is_dead_money else ''} {salaries}"

    def _write_pick(self, asset: TradeAsset) -> str:
        pick, abbreviation = asset.pick, lambda team_id: self.teams[team_id]["abbrev"]
        text = f"{pick.year} {abbreviation(pick.team_id)} {'1st' if pick.round == 1 else '2nd'}"
        protection = asset.protection or pick.protection
        if asset.swap_for:
            return f"{text} (swap with {asset.swap_for.year} {abbreviation(asset.swap_for.team_id)} 1st, favors {abbreviation(asset.new_team_id)})"
        return f"{text} (Top {protection} Protected)" if protection else f"{text} {pick.note}".rstrip()


def write_salary(salary: Salary, is_post: bool) -> str:
    amount = to_dollars(salary.amount)
    if salary.option not in OPTION_TAGS:
        return amount
    return font(amount, color=OPTION_COLORS[salary.option]) if is_post else f"{amount} ({OPTION_TAGS[salary.option]})"
