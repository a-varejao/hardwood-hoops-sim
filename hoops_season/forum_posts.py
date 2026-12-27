from datetime import date

from .enums import Stage
from .forum_code import bold, center, font, heading, image, spacing_row, table, tag
from .league_games import PlayedGame
from .playoffs import Series
from .season import Season
from .standings import CONFERENCES, PLAY_IN_SPOTS, PLAYOFF_SPOTS, Standings, TeamRecord
from .statistics import LEADER_CATEGORIES, PlayerTotals, TeamTotals

BOX_HEADER = ("Min", "FG", "3PT", "FT", "TO", "Blk", "Stl", "Reb", "Ast", "Pts")
PLAYOFF_BOX_HEADER = ("Min", "FGA", "3PT", "FTA", "Tov", "Blk", "Stl", "Reb", "Ast", "Pts")
STANDINGS_HEADER = ("HW", "HL", "AW", "AL", "DW", "DL", "CW", "CL", "PCT", "GB")
CONFERENCE_COLORS = {"Eastern": "114b8d", "Western": "d00f44"}
LIGHT_GRAY, DARK_GRAY = "999999", "666666"
PLAY_IN_GRAY = "a5a5a5"
AVERAGES = ("tov", "blk", "stl", "reb", "ast")
SERIES_NAMES = {Stage.PLAY_IN: "{} Play-In", Stage.FIRST_ROUND: "{}R1", Stage.SECOND_ROUND: "{}R2", Stage.CONFERENCE_FINALS: "{}CF", Stage.FINALS: "Finals"}


class ForumPosts:
    def __init__(self, season: Season, players: dict[int, dict]):
        self.season, self.teams, self.players = season, season.teams, players

    def get_results(self, date: str) -> str:
        return "".join(self.get_game(game) for game in self.season.get_games(date))

    def get_game(self, game: PlayedGame) -> str:
        return self._get_matchup(game) + "".join(self._get_box(game, team_id, BOX_HEADER) for team_id in (game.away_team_id, game.home_team_id))

    def get_playoff_game(self, game: PlayedGame) -> str:
        title = "PLAY-IN" if game.stage == Stage.PLAY_IN else f"GAME {game.game_number}"
        boxes = [center(self._get_box(game, team_id, PLAYOFF_BOX_HEADER)) for team_id in (game.away_team_id, game.home_team_id)]
        return center(bold(font(title, size=6))) + center(self._get_matchup(game, show_score=False)) + "\n\n" + "".join(boxes)

    def get_standings(self, date: str) -> str:
        standings = self.season.get_standings(date)
        conferences = [heading(f"{name.upper()} CONFERENCE", 6, CONFERENCE_COLORS[name]) + self._get_standings_table(standings, name)
                       for name in CONFERENCES]
        return "\n\n\n".join([*conferences, heading("FULL STANDINGS", 6) + self._get_standings_table(standings)])

    def get_leaders(self, date: str) -> str:
        statistics = self.season.get_statistics(date)
        tables = [heading(f"{name.upper()} PER GAME", 4) + "\n" + center(self._get_leader_table(statistics.get_leaders(stat, count), stat))
                  for stat, (name, count) in LEADER_CATEGORIES.items()]
        return "\n".join([heading("LEAGUE LEADERS", 6), *tables]) + "\n\n"

    def get_player_statistics(self, date: str) -> str:
        statistics = self.season.get_statistics(date)
        tables = [self._get_team_label(team_id) + center(self._get_player_table(team_id, statistics.get_team_players(team_id))) for team_id in self.teams]
        return "\n".join([heading("PLAYER STATISTICS", 6), *tables]) + "\n\n"

    def get_team_statistics(self, date: str) -> str:
        header = [bold(center(font(name, color=color))) for name, color in
                  zip(("G", "FG%", "3P%", "FT%", "Tov", "Blk", "Stl", "Reb", "Ast", "For/Agst", "Diff"), (LIGHT_GRAY, LIGHT_GRAY, *(DARK_GRAY, LIGHT_GRAY) * 4, DARK_GRAY))]
        rows = [row for team in self.season.get_statistics(date).teams.values() for row in self._get_team_rows(team)]
        spacing = spacing_row("SPACINGSPACINGSPACING", "SP", *["SPAC"] * 10)
        return heading("TEAM STATISTICS", 6) + "\n" + table([["", *header], *rows, spacing]) + "\n\n"

    def get_series(self, series: Series) -> str:
        return bold(tag("i", font(self.get_series_title(series), size=3))) + "\n\n" + "\n\n".join(self._get_stakes(series))

    def get_series_title(self, series: Series) -> str:
        side = series.conference[:4].rstrip("e") if series.stage == Stage.PLAY_IN else series.conference[:1]
        high, low = (self.teams[team_id]["name"] for team_id in series.team_ids)
        return f"{SERIES_NAMES[series.stage].format(side)}: [{series.high_seed}] {high} vs {low} [{series.low_seed}]"

    def get_tiebreakers(self) -> str:
        standings = self.season.get_standings()
        sections = []
        for conference in CONFERENCES:
            seeded = standings.get_table(conference)
            for group in standings.get_tied_groups(seeded):
                first_seed = seeded.index(group[0]) + 1
                if len(group) > 1 and first_seed <= PLAY_IN_SPOTS:
                    sections.append(self._get_tiebreaker(standings, conference, group, first_seed))
        return center(bold(font("Playoff Tie-Breakers:", size=4))) + "\n\n" + "\n\n".join(sections or ["No teams finished level."])

    def _get_matchup(self, game: PlayedGame, show_score: bool = True) -> str:
        away, home = self.teams[game.away_team_id], self.teams[game.home_team_id]
        away_name, home_name = (font(bold(font(team["name"], color=team["color"])), size=3) for team in (away, home))
        away_name = tag("div", away_name, align="right")
        logos = [center(image(team["logo"])) for team in (away, home)]
        spacing = spacing_row("SPACINGSPACINGSPAC", *["SPACINGSPA"] * 3, "SPACINGSPACINGSPAC")
        if not show_score:
            return table([spacing, [away_name, logos[0], center("@"), logos[1], home_name]])
        away_score, home_score = (center(font(bold(font(game.get_points(team["team_id"]), color=team["color"])), size=6)) for team in (away, home))
        return table([spacing, ["", logos[0], center("OT" if game.periods > 4 else ""), logos[1], ""], [away_name, away_score, center("@"), home_score, home_name]])

    def _get_box(self, game: PlayedGame, team_id: int, header: tuple[str, ...]) -> str:
        color, box = self.teams[team_id]["color"], game.get_box(team_id)
        rows = [[bold(font(center(name) if name else "", color=color)) for name in ("", "", *header)]]
        rows += [[font(self._pad_name(line["id"], line["name"], 13), color=color), "", *map(center, get_line_cells(line))] for line in box]
        totals = {stat: sum(line[stat] for line in box) for stat in box[0] if stat not in ("id", "name", "min")}
        rows.append([font(bold("Totals"), color=color), "", "", *(font(bold(center(cell)), color=color) for cell in get_line_cells({"min": 0, **totals})[1:])])
        rows.append(spacing_row("SPACINGSPACINGSPACING", "S", "SPAC", *["SPACIN"] * 3, *["SPAC"] * 6))
        return table(rows)

    def _get_standings_table(self, standings: Standings, conference: str | None = None) -> str:
        records = standings.get_table(conference)
        rows = [["", "", center(bold("W")), center(bold("L")), "Streak", *map(center, STANDINGS_HEADER)]]
        for rank, record in enumerate(records, 1):
            games_behind = standings.get_games_behind(record, records[0])
            details = [record.streak, *record.home, *record.away, *record.in_division, *record.in_conference,
                       format_pct(record.pct), f"{games_behind:.1f}" if rank > 1 else "0"]
            gray = None if conference is None or rank <= PLAYOFF_SPOTS else PLAY_IN_GRAY if rank <= PLAY_IN_SPOTS else DARK_GRAY
            rows.append(self._get_standings_row(record, rank, details, standings.get_clinch(record), gray))
        width = 15 if conference == CONFERENCES[0] else 13
        rows.append(spacing_row("SPA", bold("SPACING SPACING SPACING SPA"), *["SPA"] * (width - 2)))
        return table(rows)

    def _get_standings_row(self, record: TeamRecord, rank: int, details: list, clinch: str, gray: str | None) -> list[str]:
        shade = {"color": gray} if gray else {}
        mark = f" {clinch}" if clinch == "x" else clinch
        color = self.teams[record.team_id]["color"]
        return [center(font(rank, **shade, size=1)), self._get_team_label(record.team_id, mark),
                *(center(bold(font(count, color=color))) for count in record.total),
                *(center(font(value, **shade) if gray else value) for value in details)]

    def _get_leader_table(self, leaders: list[PlayerTotals], stat: str) -> str:
        decimals = 2 if stat in ("blk", "stl") else 1
        rows = [["", "", bold(""), center(bold("PER")), center(bold("TOT"))]]
        for rank, player in enumerate(leaders, 1):
            label = self._get_team_label(player.team_id, text=self._pad_name(player.player_id, player.name, 12))
            rows.append(["", font(rank, size=1), label, center(f"{player.get_average(stat):.{decimals}f}"), center(getattr(player, stat))])
        return table([*rows, spacing_row("", "", "SPACINGSPACINGSPACINGSPACING", "SPACING", "SPACING")])

    def _get_player_table(self, team_id: int, players: list[PlayerTotals]) -> str:
        color = self.teams[team_id]["color"]
        header = [bold(font(name, color=color)) for name in ("G", "GS", "Min", "FG%", "3P%", "FT%", "Tov", "Blk", "Stl", "Reb", "Ast", "Pts")]
        rows = [["", *header[:3], *map(center, header[3:])]]
        for player in players:
            shooting = [center(f"{player.get_shooting(kind):.1f}\n" + font(f"{getattr(player, kind + 'm')}/{getattr(player, kind + 'a')}", color=LIGHT_GRAY, size=1))
                        for kind in ("fg", "tp", "ft")]
            rows.append([font(self._pad_name(player.player_id, player.name, 12), color=color), str(player.games), str(player.starts),
                         f"{player.minutes / max(player.games, 1):.1f}", *shooting, *(center(f"{player.get_average(stat):.1f}") for stat in (*AVERAGES, "pts"))])
        return table([*rows, spacing_row("SPACINGSPACINGSPACI", *[""] * 12), spacing_row("."), spacing_row(".")])

    def _get_team_rows(self, team: TeamTotals) -> list[list[str]]:
        games = max(team.games, 1)
        averages = [team.games, *(f"{team.get_shooting(kind):.1f}%" for kind in ("fg", "tp", "ft")), *(f"{team.get_average(stat):.1f}" for stat in AVERAGES),
                    f"{team.pts / games:.1f}/{team.points_against / games:.1f}", f"{team.average_margin:.1f}"]
        totals = [*(f"{getattr(team, kind + 'm')}/\n{getattr(team, kind + 'a')}" for kind in ("fg", "tp", "ft")), *(getattr(team, stat) for stat in AVERAGES),
                  f"{team.pts}/{team.points_against}", team.pts - team.points_against]
        color = self.teams[team.team_id]["color"]
        return [[self._get_team_label(team.team_id), *(center(font(value, color=color)) for value in averages)],
                ["", "", *(center(font(value, color=(LIGHT_GRAY, DARK_GRAY)[column % 2], size=1)) for column, value in enumerate(totals))]]

    def _get_team_label(self, team_id: int, mark: str = "", text: str | None = None) -> str:
        team = self.teams[team_id]
        return image(team["small_logo"]) + tag("sup", " " + font(bold(font((text or team["name"]) + mark, color=team["color"])), size=2))

    def _pad_name(self, player_id: int, name: str, width: int) -> str:
        first = self.players.get(player_id, {}).get("first_name") or name.split()[0]
        return f"{first:{width}}{name[len(first):].strip():13}"

    def _get_stakes(self, series: Series) -> list[str]:
        if series.stage != Stage.PLAY_IN:
            return ["Series starts tomorrow!", *([self._get_home_court(series)] if series.stage == Stage.FINALS else [])]
        seeds = self.season.playoffs.standings.get_table(series.conference)
        first, second = (f"the {self.teams[seeds[i].team_id]['name']}" for i in (0, 1))
        if (series.high_seed, series.low_seed) == (7, 8):
            nine, ten = (self.teams[seeds[i].team_id]["city"] for i in (8, 9))
            return [f"The winner will face {second} in the First Round of the Playoffs as 7th Seed.",
                    f"The loser will face either {nine} or {ten} to see which team will play {first} in the First Round of the Playoffs as 8th Seed."]
        if (series.high_seed, series.low_seed) == (9, 10):
            return ["Winner faces whoever loses out of [7] vs [8] Play-In game for eventual 8th Seed.", "Loser is eliminated."]
        return [f"The winner will face {first} in the First Round of the Playoffs as 8th Seed.", "The loser is eliminated."]

    def _get_home_court(self, series: Series) -> str:
        (high, high_wins), (low, low_wins) = ((self.teams[team_id]["city"], self.season.playoffs.standings.records[team_id].wins) for team_id in series.team_ids)
        record = f"{high} finished with {high_wins} wins compared to {low}'s {low_wins} wins" if high_wins != low_wins else f"{high} and {low} both finished with {high_wins} wins, and {high} wins the tie-breaker"
        return f"{record}, and therefore {'will have' if high_wins != low_wins else 'has'} home court advantage."

    def _get_tiebreaker(self, standings: Standings, conference: str, group: list[TeamRecord], first_seed: int) -> str:
        seeds = [str(first_seed + spot) for spot in range(len(group))]
        lines = [bold(tag("u", f"{conference} Conference {', '.join(seeds[:-1])} and {seeds[-1]} seed:"))]
        ids = [record.team_id for record in group]
        for seed, record in zip(seeds, group):
            wins, losses = record.get_record_against(ids)
            reason = ""
            if len(group) > 2:
                reason = f"is {wins}-{losses} against the others and "
            elif record is group[0]:
                reason = f"wins season series {wins}-{losses} and " if wins > losses else f"wins on {standings.get_deciding_tiebreaker(group)} and "
            play_in = " and participate in the play-in" if PLAYOFF_SPOTS < int(seed) <= PLAY_IN_SPOTS else ""
            lines.append(f"{self.teams[record.team_id]['city']} {reason}will be the {seed} seed{play_in}")
        return "\n".join(lines)


def get_line_cells(line: dict) -> list[str]:
    return [f"{line['min']:.0f}", *(f"{line[kind + 'm']}/{line[kind + 'a']}" for kind in ("fg", "tp", "ft")),
            *(line[stat] for stat in (*AVERAGES, "pts"))]


def format_pct(pct: float) -> str:
    return f"{pct:.3f}" if pct == 1 else f"{pct:.3f}"[1:]


def get_thread_title(day: str) -> str:
    when = date.fromisoformat(day)
    ending = "th" if when.day in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(when.day % 10, "th")
    return f"{when:%B} {when.day}{ending}"
