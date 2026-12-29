from enum import IntEnum, StrEnum


class Stage(IntEnum):
    REGULAR = 0
    PLAY_IN = 1
    FIRST_ROUND = 2
    SECOND_ROUND = 3
    CONFERENCE_FINALS = 4
    FINALS = 5

    @property
    def is_playoffs(self) -> bool:
        return self >= Stage.FIRST_ROUND


class Role(StrEnum):
    DEVELOPER = "developer"
    COMMISSIONER = "commissioner"


class Source(StrEnum):
    SIM = "sim"
    NBA_LIVE = "nba_live"


class Per(StrEnum):
    GAME = "game"
    MINUTES = "36"
    POSSESSIONS = "100"


class Option(StrEnum):
    TEAM = "team-option"
    PLAYER = "player-option"
    QUALIFYING_OFFER = "qualifying-offer"
    CAP_HOLD = "cap-hold"
