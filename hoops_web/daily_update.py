from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from threading import Lock, Thread

from hoops_season.season_store import SeasonStore

LAST_UPDATE_DAY = "last-update-day.txt"
READY_HOUR = 10


class DailyUpdate:
    def __init__(self, store: SeasonStore, update: Callable[[], str]):
        self.store, self.update = store, update
        self.lock = Lock()
        self.last_day = store.get_text(LAST_UPDATE_DAY)

    @property
    def is_due(self) -> bool:
        return self.last_day != get_update_day()

    def start(self) -> None:
        if self.is_due and not self.lock.locked():
            Thread(target=self.finish, daemon=True).start()

    def finish(self) -> None:
        with self.lock:
            if self.is_due:
                self.update()
                self.last_day = get_update_day()
                self.store.save_file(LAST_UPDATE_DAY, self.last_day.encode())


def get_update_day() -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=READY_HOUR)).date().isoformat()
