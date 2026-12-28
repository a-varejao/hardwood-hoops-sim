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


class Source(StrEnum):
    SIM = "sim"
    NBA_LIVE = "nba_live"
