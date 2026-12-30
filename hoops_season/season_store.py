import gzip
import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from hoops_sim.game import Play

from .enums import Role
from .league_games import PlayedDay
from .user import User


class DayAlreadyPlayedError(Exception):
    pass


class SeasonStore:
    TABLES = ("CREATE TABLE IF NOT EXISTS days (season TEXT, date TEXT, saved_at TEXT, data {blob}, plays {blob}, PRIMARY KEY (season, date))",
              "CREATE TABLE IF NOT EXISTS files (name TEXT PRIMARY KEY, saved_at TEXT, data {blob})",
              "CREATE TABLE IF NOT EXISTS users (email TEXT PRIMARY KEY, name TEXT, role TEXT, team_id INTEGER, joined_at TEXT)")

    def __init__(self, database: str):
        self.database = database
        self.is_postgres = database.startswith(("postgres://", "postgresql://"))
        self.loaded_days = {}
        blob = "BYTEA" if self.is_postgres else "BLOB"
        for table in self.TABLES:
            self._execute(table.format(blob=blob))
        if not self._has_plays():
            self._execute(f"ALTER TABLE days ADD COLUMN plays {blob}")

    def _has_plays(self) -> bool:
        columns = "information_schema.columns WHERE table_schema = current_schema() AND table_name = 'days'" if self.is_postgres else "pragma_table_info('days')"
        name = "column_name" if self.is_postgres else "name"
        return ("plays",) in self._execute(f"SELECT {name} FROM {columns}")

    def _connect(self):
        if self.is_postgres:
            import psycopg
            return psycopg.connect(self.database, prepare_threshold=None)  # a shared connection pool can't keep prepared statements
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self.database)

    def _execute(self, sql: str, rows: list[tuple] = ((),)) -> list[tuple]:
        connection = self._connect()
        try:
            with connection:
                cursor = connection.cursor()
                for values in rows:
                    cursor.execute(sql.replace("?", "%s") if self.is_postgres else sql, values)
                return cursor.fetchall() if cursor.description else []
        except Exception as error:
            if type(error).__name__ in ("IntegrityError", "UniqueViolation"):
                raise DayAlreadyPlayedError("That day has already been played") from error
            raise
        finally:
            connection.close()

    def get_days(self, season: str) -> list[PlayedDay]:
        saved = dict(self._execute("SELECT date, saved_at FROM days WHERE season = ? ORDER BY date", [(season,)]))
        missing = [date for date, saved_at in saved.items() if self.loaded_days.get((season, date), (None,))[0] != saved_at]
        if missing:
            rows = self._execute("SELECT date, saved_at, data FROM days WHERE season = ? AND date >= ? AND date <= ?",
                                 [(season, min(missing), max(missing))])
            for date, saved_at, data in rows:
                self.loaded_days[season, date] = saved_at, PlayedDay.from_json(unpack(data))
        return [self.loaded_days[season, date][1] for date in saved]

    def add_days(self, season: str, days: list[PlayedDay]) -> None:
        self._execute("INSERT INTO days (season, date, saved_at, data, plays) VALUES (?, ?, ?, ?, ?)",
                      [(season, day.date, get_time(), pack(day.to_json()), pack(day.get_plays())) for day in days])

    def get_plays(self, season: str, date: str, key: str) -> list[Play]:
        rows = self._execute("SELECT plays FROM days WHERE season = ? AND date = ? AND plays IS NOT NULL", [(season, date)])
        return [Play(*play) for play in unpack(rows[0][0]).get(key, [])] if rows else []

    def archive_season(self, season: str, archive: str) -> None:
        self._execute("UPDATE days SET season = ? WHERE season = ?", [(archive, season)])

    def delete_days(self, season: str, from_date: str) -> None:
        self._execute("DELETE FROM days WHERE season = ? AND date >= ?", [(season, from_date)])

    def get_file(self, name: str) -> bytes | None:
        rows = self._execute("SELECT data FROM files WHERE name = ?", [(name,)])
        return gzip.decompress(bytes(rows[0][0])) if rows else None

    def get_file_times(self) -> dict[str, str]:
        return dict(self._execute("SELECT name, saved_at FROM files"))

    def get_secret(self, name: str) -> str:
        self._execute("INSERT INTO files VALUES (?, ?, ?) ON CONFLICT (name) DO NOTHING",
                      [(name, get_time(), gzip.compress(secrets.token_hex(32).encode()))])
        return self.get_text(name)

    def get_text(self, name: str) -> str | None:
        content = self.get_file(name)
        return content.decode() if content is not None else None

    def save_file(self, name: str, content: bytes) -> None:
        self._execute("INSERT INTO files VALUES (?, ?, ?) ON CONFLICT (name) DO UPDATE SET saved_at = excluded.saved_at, data = excluded.data",
                      [(name, get_time(), gzip.compress(content))])

    def get_users(self) -> list[User]:
        return [User(email, name, {role for role in Role if role in roles.split(",")}, team_id)
                for email, name, roles, team_id in self._execute("SELECT email, name, role, team_id FROM users ORDER BY joined_at")]

    def get_user(self, email: str) -> User | None:
        return next((user for user in self.get_users() if user.email == email), None)

    def add_user(self, email: str) -> None:
        self._execute("INSERT INTO users (email, name, role, joined_at) VALUES (?, ?, ?, ?) ON CONFLICT (email) DO NOTHING",
                      [(email, "", "", get_time())])

    def add_name(self, email: str, name: str) -> None:
        self._execute("UPDATE users SET name = ? WHERE email = ? AND name = ''", [(name, email)])

    def change_user(self, email: str, name: str, roles: set[Role], team_id: int | None) -> None:
        self._execute("UPDATE users SET name = ?, role = ?, team_id = ? WHERE email = ?", [(name, ",".join(sorted(roles)), team_id, email)])

    def claim_team(self, email: str, team_id: int) -> bool:
        self._execute("UPDATE users SET team_id = ? WHERE email = ? AND team_id IS NULL AND NOT EXISTS (SELECT 1 FROM users WHERE team_id = ?)",
                      [(team_id, email, team_id)])
        return self.get_user(email).team_id == team_id


def get_time() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def pack(content: dict) -> bytes:
    return gzip.compress(json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode())


def unpack(data: bytes) -> dict:
    return json.loads(gzip.decompress(bytes(data)))
