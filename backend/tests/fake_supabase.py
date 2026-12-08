"""A tiny in-memory stand-in for the Supabase client, to test the repositories without a database.

It understands what the repositories use: select with explicit columns, eq, neq, gte, lt, in_,
is_, order, limit, insert, update and delete. It also enforces the unique indexes of
`UNIQUE_INDEXES` (an insert that breaks one raises the same `APIError` PostgREST answers). It records every select so a test can check which columns a
query asked for. REUTILIZABLE: the tests of any repository can use it.
"""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from postgrest.exceptions import APIError

SERIAL_TABLES = {
    "studies",
    "budgets",
    "authorizations",
    "coupons",
    "payments",
    "study_state_history",
    "resamplings",
    "appointments",
    "samples",
    "pathologies",
}
# The tables whose id is a uuid the database generates.
UUID_TABLES = {"patients"}
# The unique indexes of schema.sql: name -> (table, the columns, which rows it covers).
UNIQUE_INDEXES = {
    "appointments_one_per_slot": (
        "appointments",
        ("lab_id", "starts_at"),
        lambda row: row["status"] != "Cancelado",
    ),
    "appointments_one_active_per_study": (
        "appointments",
        ("study_id",),
        lambda row: row["status"] == "Programado",
    ),
}
# The timestamp column the database fills in by itself when it is not sent.
TIMESTAMP_DEFAULTS = {
    "study_state_history": "changed_at",
    "payments": "paid_at",
    "budgets": "issued_at",
}
# The columns the database leaves empty (or with a default) when they are not sent.
COLUMN_DEFAULTS = {
    "resamplings": {"detail": "", "requested_by": None, "resolved_at": None},
    "studies": {"state": "Creado"},
    "appointments": {"status": "Programado", "reminder_at": None, "reminder_cancelled": False},
}
START = datetime(2026, 11, 26, 10, 0, tzinfo=UTC)


class FakeQuery:
    def __init__(self, db: "FakeSupabase", name: str):
        self.db, self.name = db, name
        self.mode = "select"
        self.columns: list[str] = []
        self.payload = None
        self.filters = []
        self.orders: list[tuple[str, bool]] = []
        self.max_rows: int | None = None
        self.window: tuple[int, int] | None = None

    def select(self, columns: str = "*"):
        self.mode = "select"
        self.columns = [c.strip() for c in columns.split(",")]
        self.db.selects.append((self.name, columns))
        return self

    def insert(self, payload):
        self.mode, self.payload = "insert", payload
        return self

    def update(self, payload):
        self.mode, self.payload = "update", payload
        return self

    def delete(self):
        self.mode = "delete"
        return self

    def eq(self, column, value):
        self.filters.append(lambda r: r.get(column) == value)
        return self

    def neq(self, column, value):
        self.filters.append(lambda r: r.get(column) != value)
        return self

    def gte(self, column, value):
        self.filters.append(lambda r: r.get(column) >= value)
        return self

    def lt(self, column, value):
        self.filters.append(lambda r: r.get(column) < value)
        return self

    def ilike(self, column, pattern):
        self.filters.append(lambda r: str(r.get(column)).lower() == pattern.lower())
        return self

    def in_(self, column, values):
        self.filters.append(lambda r: r.get(column) in values)
        return self

    def is_(self, column, value):
        assert value == "null"
        self.filters.append(lambda r: r.get(column) is None)
        return self

    def order(self, column, desc=False):
        self.orders.append((column, desc))
        return self

    def limit(self, count):
        self.max_rows = count
        return self

    def range(self, start, end):
        self.window = (start, end)
        return self

    def execute(self):
        rows = self.db.tables.setdefault(self.name, [])
        if self.mode == "insert":
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            created = []
            for item in items:
                row = self.db.complete(self.name, dict(item))
                self.db.check_unique(self.name, row)
                rows.append(row)
                created.append(row)
            return SimpleNamespace(data=[dict(r) for r in created])
        matching = [r for r in rows if all(f(r) for f in self.filters)]
        if self.mode == "update":
            for row in matching:
                row.update(self.payload)
            return SimpleNamespace(data=[dict(r) for r in matching])
        if self.mode == "delete":
            for row in matching:
                rows.remove(row)
            return SimpleNamespace(data=[dict(r) for r in matching])
        for column, desc in reversed(self.orders):
            matching.sort(key=lambda r, c=column: (r.get(c) is None, r.get(c)), reverse=desc)
        if self.window is not None:
            matching = matching[self.window[0] : self.window[1] + 1]
        if self.max_rows is not None:
            matching = matching[: self.max_rows]
        if self.columns == ["*"]:
            return SimpleNamespace(data=[dict(r) for r in matching])
        return SimpleNamespace(data=[{c: r.get(c) for c in self.columns} for r in matching])


class FakeSupabase:
    def __init__(self, **tables: list[dict]):
        self.selects: list[tuple[str, str]] = []
        self._ticks = 0
        self._serial: dict[str, int] = {}
        self.tables = {}
        for name, rows in tables.items():
            self.tables[name] = []
            for row in rows:
                self.tables[name].append(self.complete(name, dict(row)))

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self, name)

    def now(self) -> str:
        self._ticks += 1
        return (START + timedelta(seconds=self._ticks)).isoformat()

    def complete(self, name: str, row: dict) -> dict:
        """What the database adds to a new row: the serial id and the default timestamps."""
        if name in SERIAL_TABLES and "id" not in row:
            existing = [r["id"] for r in self.tables.get(name, [])]
            self._serial[name] = max(self._serial.get(name, 0), *existing, 0) + 1
            row["id"] = self._serial[name]
        if name in UUID_TABLES and "id" not in row:
            row["id"] = str(uuid.uuid4())
        for column, value in COLUMN_DEFAULTS.get(name, {}).items():
            row.setdefault(column, value)
        row.setdefault("created_at", self.now())
        if name in TIMESTAMP_DEFAULTS:
            row.setdefault(TIMESTAMP_DEFAULTS[name], self.now())
        return row

    def check_unique(self, name: str, row: dict) -> None:
        for index, (table, columns, covers) in UNIQUE_INDEXES.items():
            if table != name or not covers(row):
                continue
            for other in self.tables.get(name, []):
                if other is not row and covers(other) and all(other[c] == row[c] for c in columns):
                    raise APIError(
                        {
                            "message": f'duplicate key value violates unique constraint "{index}"',
                            "code": "23505",
                            "details": f"Key ({', '.join(columns)}) already exists.",
                            "hint": None,
                        }
                    )

    def rows(self, name: str) -> list[dict]:
        return self.tables.setdefault(name, [])

    def columns_requested(self, table: str) -> set[str]:
        """Every column any select on that table asked for."""
        return {c.strip() for name, cols in self.selects if name == table for c in cols.split(",")}
