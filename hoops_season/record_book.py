from .season_summary import LONGEST_LIST, PLAYER_STATS, Mark, PlayerSeason, SeasonSummary, pick_highest
from .standings import SEASON_GAMES
from .statistics import LEADER_DECIMALS, LEADER_SHARE_OF_GAMES


class RecordBook:
    def __init__(self, summaries: list[SeasonSummary], is_playoffs: bool = False, with_live: bool = True):
        self.is_playoffs, self.with_live = is_playoffs, with_live
        self.summaries = summaries
        self.full_summaries = [summary for summary in summaries if with_live or not summary.is_live]

    def get_game_records(self, stat: str) -> list[Mark]:
        marks = [mark for summary in self.summaries for mark in (summary.playoff_marks if self.is_playoffs else summary.regular_marks)[stat]]
        return pick_highest([mark for mark in marks if self.with_live or not mark.is_live])

    def get_season_records(self, stat: str) -> list[Mark]:
        return pick_highest([mark for summary in self.full_summaries for mark in get_averages(summary, stat)])

    def get_career_records(self, stat: str) -> list[Mark]:
        careers = {}
        for summary in self.summaries:
            for player in summary.players:
                if player.is_playoffs == self.is_playoffs and (self.with_live or not player.is_live):
                    career = careers.setdefault(player.player_id, Mark(0, player.team_id, summary.season, False))
                    career.value += getattr(player, stat)
                    career.name, career.team_id, career.season = player.name, player.team_id, summary.season
                    career.is_live |= player.is_live
        return pick_highest(list(careers.values()))

    def get_best_seasons(self) -> list[Mark]:
        return pick_highest([mark for summary in self.full_summaries for mark in summary.team_seasons])

    def get_worst_seasons(self) -> list[Mark]:
        seasons = [mark for summary in self.full_summaries for mark in summary.team_seasons]
        return sorted(seasons, key=lambda mark: (mark.value, mark.season))[:LONGEST_LIST]

    def get_win_streaks(self) -> list[Mark]:
        return pick_highest([mark for summary in self.full_summaries for mark in summary.win_streaks])

    def get_losing_streaks(self) -> list[Mark]:
        return pick_highest([mark for summary in self.full_summaries for mark in summary.losing_streaks])


def get_averages(summary: SeasonSummary, stat: str) -> list[Mark]:
    if not summary.team_seasons:
        return []
    parts: dict[int, list[PlayerSeason]] = {}
    for player in summary.players:
        if not player.is_playoffs:
            parts.setdefault(player.player_id, []).append(player)
    averages = []
    for played in parts.values():
        games = sum(part.games for part in played)
        if games >= LEADER_SHARE_OF_GAMES * SEASON_GAMES:
            average = round(sum(getattr(part, stat) for part in played) / games, LEADER_DECIMALS.get(stat, 1))
            averages.append(Mark(average, played[-1].team_id, summary.season, summary.is_live, played[-1].name))
    return averages


def get_season_leaders(summary: SeasonSummary) -> dict[str, Mark]:
    return {stat: pick_highest(averages)[0] for stat in PLAYER_STATS if (averages := get_averages(summary, stat))}
