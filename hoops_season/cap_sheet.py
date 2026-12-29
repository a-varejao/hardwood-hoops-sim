import re
from dataclasses import dataclass, field
from html import unescape

from hoops_sim.player_card import normalize_name

from .enums import Option

OPTION_COLORS = {"#ff0000": Option.TEAM, "#eb323a": Option.TEAM, "#008080": Option.PLAYER, "#7ac143": Option.QUALIFYING_OFFER, "#00ffff": Option.CAP_HOLD}
DEAD_MONEY_COLOR = "#999999"
SLOT, RATING, BIRD_RIGHTS, NAME = range(4)


@dataclass
class Salary:
    amount: int
    option: Option | None = None


@dataclass
class Contract:
    name: str
    salaries: list[Salary | None]
    bird_rights: str = ""
    is_injured: bool = False
    is_dead_money: bool = False


@dataclass
class CapSheet:
    seasons: list[str]
    salary_cap: int
    hard_cap: int
    contracts: list[Contract] = field(default_factory=list)
    totals: list[int] = field(default_factory=list)
    cap_space: int | None = None
    hard_cap_space: int | None = None


def read_cap_sheets(page: str, teams: dict[int, dict]) -> dict[int, CapSheet]:
    rows = read_rows(page)
    text = " ".join(cell for row in rows[:6] for cell, _ in row)
    salary_cap, hard_cap = (to_money(re.search(rf"{name} Cap:\s*(\$[\d,]+)", text)[1]) for name in ("Salary", "Hard"))
    seasons = next([cell for cell, _ in row if cell] for row in rows if sum(bool(re.fullmatch(r"\d{4}/\d\d", cell)) for cell, _ in row) > 2)
    last = NAME + 1 + len(seasons)

    team_ids = {normalize_name(team["name"]): team_id for team_id, team in teams.items()}
    sheets, sheet = {}, None
    for row in rows:
        row = row + [("", "")] * (last - len(row))
        slot, rating, label, name = (cell for cell, _ in row[:NAME + 1])
        amounts = [to_money(cell) for cell, _ in row[NAME + 1:last]]
        if normalize_name(name) in team_ids:
            sheet = sheets[team_ids[normalize_name(name)]] = CapSheet(seasons, salary_cap, hard_cap)
        elif sheet is None:
            continue
        elif label == "Totals:":
            sheet.totals = [amount or 0 for amount in amounts]
        elif label == "Salary Cap:":
            sheet.cap_space = amounts[0]
        elif label == "Hard Cap:":
            sheet.hard_cap_space = amounts[0]
        elif name and any(amounts):
            salaries = [Salary(amount, OPTION_COLORS.get(color)) if amount else None for amount, (_, color) in zip(amounts, row[NAME + 1:])]
            is_dead_money = row[NAME][1] == DEAD_MONEY_COLOR or not (slot or rating)
            sheet.contracts.append(Contract(name, salaries, label, slot == "IR", is_dead_money))
    if len(sheets) != len(teams) or not all(sheet.contracts and sheet.totals for sheet in sheets.values()):
        raise ValueError(f"The Rosters sheet changed: read {len(sheets)} teams of {len(teams)}")
    return sheets


def read_rows(page: str) -> list[list[tuple[str, str]]]:
    colors = {}
    for name, style in re.findall(r"\.ritz \.waffle \.(s\d+)\{([^}]*)\}", page):
        color = re.search(r"(?:^|;)color:([^;]+)", style)
        colors[name] = color[1].strip().lower() if color else ""
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = []
        for attributes, content in re.findall(r"<td([^>]*)>(.*?)</td>", row, re.S):
            style, span = re.search(r'class="(s\d+)', attributes), re.search(r'colspan="(\d+)"', attributes)
            cells.append((unescape(re.sub(r"<[^>]+>", "", content)).strip(), colors.get(style[1], "") if style else ""))
            cells += [("", "")] * (int(span[1]) - 1 if span else 0)
        rows.append(cells)
    return rows


def to_money(text: str) -> int | None:
    amount = re.fullmatch(r"(-?)\$([\d,]+)", text.strip())
    return int(amount[1] + amount[2].replace(",", "")) if amount else None
