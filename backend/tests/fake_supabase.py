"""A tiny in-memory stand-in for the Supabase client, to test the repositories without a database.

It understands what the repositories use: select with explicit columns, eq, neq, gte, lt, in_,
is_, order, limit, insert, update and delete. It also enforces the unique indexes of
`UNIQUE_INDEXES` (an insert that breaks one raises the same `APIError` PostgREST answers). It records every select so a test can check which columns a
query asked for. REUTILIZABLE: the tests of any repository can use it.
"""

import uuid
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from postgrest.exceptions import APIError

from app.core.enums import EstadoEstudio
from app.modules.presupuesto_pago.estado import TRANSITIONS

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
    "notifications",
}
# The tables whose id is a uuid the database generates.
UUID_TABLES = {
    "patients",
    "notification_deliveries",
}
# The unique indexes of schema.sql: name -> (table, the columns, which rows it covers).
UNIQUE_INDEXES = {
    "appointments_one_per_slot": (
        "appointments",
        ("lab_id", "starts_at"),
        lambda row: row["status"] != "Cancelado",
    ),
    "notification_deliveries_idempotency_key_key": (
        "notification_deliveries",
        ("idempotency_key",),
        lambda row: True,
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
    "resamplings": {
        "detail": "",
        "requested_by": None,
        "resolved_at": None,
    },
    "studies": {
        "state": "Creado",
    },
    "appointments": {
        "status": "Programado",
        "reminder_at": None,
        "reminder_cancelled": False,
    },
    "users": {
        "blocked": False,
    },
    "notifications": {
        "study_id": None,
        "is_read": False,
    },
    "notification_deliveries": {
        "notification_id": None,
        "external_notice_id": None,
        "status": "registrado",
        "external_status_code": None,
        "last_checked_at": None,
    },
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
        self.conflict_columns: list[str] = []
        self.ignore_duplicates = False
        self.row_range: tuple[int, int] | None = None
    def range(self, start: int, end: int) -> "FakeQuery":
        if start < 0 or end < start:
            raise ValueError("Invalid query range.")

        self.row_range = (start, end)
        return self
    def select(self, columns: str = "*"):
        self.mode = "select"
        self.columns = [c.strip() for c in columns.split(",")]
        self.db.selects.append((self.name, columns))
        return self

    def insert(self, payload):
        self.mode, self.payload = "insert", payload
        return self
    def upsert(
        self,
        payload,
        on_conflict: str = "",
        ignore_duplicates: bool = False,
    ):
        self.mode = "upsert"
        self.payload = payload
        self.conflict_columns = [
            column.strip()
            for column in on_conflict.split(",")
            if column.strip()
        ]
        self.ignore_duplicates = ignore_duplicates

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
        self.filters.append(
            lambda row: (
                row.get(column) is not None
                and row[column] >= value
            )
        )
        return self

    def lte(self, column, value):
        self.filters.append(
            lambda row: (
                row.get(column) is not None
                and row[column] <= value
            )
        )
        return self

    def gt(self, column, value):
        self.filters.append(
            lambda row: (
                row.get(column) is not None
                and row[column] > value
            )
        )
        return self

    def lt(self, column, value):
        self.filters.append(
            lambda row: (
                row.get(column) is not None
                and row[column] < value
            )
        )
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

    def execute(self):
        rows = self.db.tables.setdefault(self.name, [])

        if self.mode in {"insert", "upsert"}:
            items = (
                self.payload
                if isinstance(self.payload, list)
                else [self.payload]
            )

            created = []

            for item in items:
                if self.mode == "upsert" and self.conflict_columns:
                    existing = next(
                        (
                            row
                            for row in rows
                            if all(
                                row.get(column) == item.get(column)
                                for column in self.conflict_columns
                            )
                        ),
                        None,
                    )

                    if existing is not None:
                        if self.ignore_duplicates:
                            continue

                        existing.update(item)
                        created.append(existing)
                        continue

                row = self.db.complete(
                    self.name,
                    dict(item),
                )

                self.db.check_unique(self.name, row)

                rows.append(row)
                created.append(row)

            return SimpleNamespace(
                data=[dict(row) for row in created]
            )

        matching = [
            row
            for row in rows
            if all(
                condition(row)
                for condition in self.filters
            )
        ]

        if self.mode == "update":
            for row in matching:
                row.update(self.payload)

                if self.name == "notification_deliveries":
                    row["updated_at"] = self.db.now()

            return SimpleNamespace(
                data=[dict(row) for row in matching]
            )

        if self.mode == "delete":
            for row in matching:
                rows.remove(row)

            return SimpleNamespace(
                data=[dict(row) for row in matching]
            )

        for column, desc in reversed(self.orders):
            matching.sort(
                key=lambda row, c=column: (
                    row.get(c) is None,
                    row.get(c),
                ),
                reverse=desc,
            )

        if self.row_range is not None:
            start, end = self.row_range
            matching = matching[start:end + 1]

        if self.max_rows is not None:
            matching = matching[:self.max_rows]

        if self.columns == ["*"]:
            return SimpleNamespace(
                data=[dict(row) for row in matching]
            )

        return SimpleNamespace(
            data=[
                {
                    column: row.get(column)
                    for column in self.columns
                }
                for row in matching
            ]
        )

class FakeRPC:
    """In-memory implementation of supported database RPC operations."""

    def __init__(
        self,
        db: "FakeSupabase",
        name: str,
        params: dict,
    ):
        self.db = db
        self.name = name
        self.params = dict(params)

    def execute(self):
        if self.name == "change_study_state_atomic":
            return self._change_study_state_atomic()

        raise NotImplementedError(
            f"Unsupported RPC: {self.name}"
        )

    def _change_study_state_atomic(self):
        study_id = self.params["p_study_id"]
        from_state = self.params["p_from_state"]
        to_state = self.params["p_to_state"]
        changed_by = self.params["p_changed_by"]

        if study_id is None or study_id <= 0:
            raise APIError(
                {
                    "message": "Invalid study ID",
                    "code": "P0001",
                    "details": None,
                    "hint": None,
                }
            )

        if from_state is None or to_state is None:
            raise APIError(
                {
                    "message": "Study states are required",
                    "code": "P0001",
                    "details": None,
                    "hint": None,
                }
            )

        try:
            current_state = EstadoEstudio(from_state)
            target_state = EstadoEstudio(to_state)

            valid_transition = (
                target_state in TRANSITIONS[current_state]
            )

        except (ValueError, KeyError):
            valid_transition = False

        if not valid_transition:
            raise APIError(
                {
                    "message": (
                        "Invalid study state transition: "
                        f"{from_state} -> {to_state}"
                    ),
                    "code": "P0001",
                    "details": None,
                    "hint": None,
                }
            )

        matching_study = next(
            (
                study
                for study in self.db.rows("studies")
                if study["id"] == study_id
                and study["state"] == from_state
            ),
            None,
        )

        if matching_study is None:
            return SimpleNamespace(data=None)

        original_studies = deepcopy(
            self.db.rows("studies")
        )

        original_history = deepcopy(
            self.db.rows("study_state_history")
        )

        changed_at = self.db.now()

        try:
            updated_rows = (
                self.db.table("studies")
                .update(
                    {
                        "state": to_state,
                        "state_changed_at": changed_at,
                    }
                )
                .eq("id", study_id)
                .eq("state", from_state)
                .execute()
                .data
            )

            if not updated_rows:
                return SimpleNamespace(data=None)

            (
                self.db.table("study_state_history")
                .insert(
                    {
                        "study_id": study_id,
                        "from_state": from_state,
                        "to_state": to_state,
                        "changed_by": changed_by,
                        "changed_at": changed_at,
                    }
                )
                .execute()
            )

            return SimpleNamespace(
                data=updated_rows[0]
            )

        except Exception:
            self.db.rows("studies")[:] = original_studies

            self.db.rows("study_state_history")[:] = (
                original_history
            )

            raise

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

    def rpc(self, name: str, params: dict) -> FakeRPC:
        return FakeRPC(self, name, params)

    def now(self) -> str:
        self._ticks += 1
        return (START + timedelta(seconds=self._ticks)).isoformat()

    def complete(self, name: str, row: dict) -> dict:
        """Apply the database-generated identifiers and default values."""

        if name in SERIAL_TABLES and "id" not in row:
            existing = [
                record["id"]
                for record in self.tables.get(name, [])
            ]

            self._serial[name] = max(
                self._serial.get(name, 0),
                *existing,
                0,
            ) + 1

            row["id"] = self._serial[name]

        if name in UUID_TABLES and "id" not in row:
            row["id"] = str(uuid.uuid4())

        for column, value in COLUMN_DEFAULTS.get(name, {}).items():
            row.setdefault(column, value)

        row.setdefault("created_at", self.now())

        if name in TIMESTAMP_DEFAULTS:
            row.setdefault(
                TIMESTAMP_DEFAULTS[name],
                self.now(),
            )

        if name == "notification_deliveries":
            row.setdefault(
                "updated_at",
                row["created_at"],
            )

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
