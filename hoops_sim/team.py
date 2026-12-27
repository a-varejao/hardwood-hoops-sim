from .player_card import PlayerCard


class Team:
    def __init__(self, name: str, players: list[PlayerCard], minutes: list[float], starters: list[PlayerCard] | None = None):
        playing = [(player, planned) for player, planned in zip(players, minutes) if planned > 0]
        total = sum(planned for _, planned in playing)
        self.name = name
        self.players = [player for player, _ in playing]
        self.minutes = [planned * 240 / total for _, planned in playing]
        by_minutes = sorted(range(len(playing)), key=lambda i: -self.minutes[i])
        self.closers = by_minutes[:5]
        self.starters = [self.players.index(player) for player in starters] if starters else self.closers

    @property
    def impact(self) -> float:
        return sum(minutes / 48 * player.impact for minutes, player in zip(self.minutes, self.players))
