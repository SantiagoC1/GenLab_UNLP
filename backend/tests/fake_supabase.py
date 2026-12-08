"""A tiny in-memory stand-in for the Supabase client, to test the repositories without a database.

It understands what the repositories use: select with explicit columns, eq, neq, gte, lt, in_,
is_, order, limit, insert, update and delete. It also enforces the unique indexes of
`UNIQUE_INDEXES` (an insert that breaks one raises the same `APIError` PostgREST answers). It records every select so a test can check which columns a
query asked for. REUTILIZABLE: the tests of any repository can use it.
"""

import uuid
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from threading import RLock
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

                if self.name == "notifications":
                    for delivery in self.db.rows(
                        "notification_deliveries"
                    ):
                        if (
                            delivery["notification_id"]
                            == row["id"]
                        ):
                            delivery["notification_id"] = None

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

        if self.name == "register_study_resampling_atomic":
            return self._register_study_resampling_atomic()

        if self.name == "register_notification_delivery_atomic":
            return self._register_notification_delivery_atomic()

        raise NotImplementedError(
            f"Unsupported RPC: {self.name}"
        )


    def _register_notification_delivery_atomic(self):
        """Simulate the atomic notification registration RPC."""

        user_id = self.params["p_user_id"]
        study_id = self.params["p_study_id"]
        message = self.params["p_message"]
        idempotency_key = self.params["p_idempotency_key"]
        recipient_email = self.params["p_recipient_email"]
        subject = self.params["p_subject"]

        def rpc_error(message: str):
            return APIError(
                {
                    "message": message,
                    "code": "P0001",
                    "details": None,
                    "hint": None,
                }
            )

        if (
            user_id is None
            or not message
            or not message.strip()
            or not idempotency_key
            or not idempotency_key.strip()
            or len(idempotency_key) > 200
            or not recipient_email
            or not recipient_email.strip()
            or len(recipient_email) > 320
            or not subject
            or not subject.strip()
            or len(subject) > 200
        ):
            raise rpc_error(
                "Invalid notification parameters"
            )

        with self.db._notification_atomic_lock:

            existing_delivery = next(
                (
                    row
                    for row in self.db.rows(
                        "notification_deliveries"
                    )
                    if row["idempotency_key"] == idempotency_key
                ),
                None,
            )

            if existing_delivery is not None:

                if (
                    existing_delivery["recipient_email"]
                    != recipient_email
                    or existing_delivery["subject"] != subject
                ):
                    raise rpc_error(
                        "Notification idempotency conflict"
                    )

                notification_id = existing_delivery[
                    "notification_id"
                ]

                if notification_id is None:
                    return SimpleNamespace(
                        data={
                            "created": False,
                            "notification": None,
                            "delivery": deepcopy(
                                existing_delivery
                            ),
                        }
                    )

                notification = next(
                    (
                        row
                        for row in self.db.rows(
                            "notifications"
                        )
                        if row["id"] == notification_id
                    ),
                    None,
                )

                if notification is None:
                    raise rpc_error(
                        "Associated notification not found"
                    )

                if (
                    notification["user_id"] != user_id
                    or notification["study_id"] != study_id
                    or notification["message"] != message
                ):
                    raise rpc_error(
                        "Notification idempotency conflict"
                    )

                return SimpleNamespace(
                    data={
                        "created": False,
                        "notification": deepcopy(notification),
                        "delivery": deepcopy(
                            existing_delivery
                        ),
                    }
                )

            original_tables = deepcopy(self.db.tables)

            try:
                notification = (
                    self.db.table("notifications")
                    .insert(
                        {
                            "user_id": user_id,
                            "study_id": study_id,
                            "message": message,
                        }
                    )
                    .execute()
                    .data[0]
                )

                delivery = (
                    self.db.table("notification_deliveries")
                    .insert(
                        {
                            "notification_id": notification["id"],
                            "idempotency_key": idempotency_key,
                            "recipient_email": recipient_email,
                            "subject": subject,
                        }
                    )
                    .execute()
                    .data[0]
                )

                return SimpleNamespace(
                    data={
                        "created": True,
                        "notification": deepcopy(notification),
                        "delivery": deepcopy(delivery),
                    }
                )

            except Exception:
                self.db.tables.clear()
                self.db.tables.update(original_tables)
                raise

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

    def _raise_rpc_error(self, message: str):
        raise APIError(
            {
                "message": message,
                "code": "P0001",
                "details": None,
                "hint": None,
            }
        )

    def _register_study_resampling_atomic(self):
        study_id = self.params["p_study_id"]
        reason = self.params["p_reason"]
        detail = self.params["p_detail"]
        requested_by = self.params["p_requested_by"]
        expected_analysis_id = self.params.get(
            "p_expected_analysis_id"
        )

        if study_id is None or study_id <= 0:
            self._raise_rpc_error("Invalid study ID")

        if reason not in (
            "mala_calidad_de_muestra",
            "adn_desnaturalizado",
        ):
            self._raise_rpc_error("Invalid resampling reason")

        if (
            expected_analysis_id is not None
            and expected_analysis_id <= 0
        ):
            self._raise_rpc_error("Invalid expected analysis ID")

        study = next(
            (
                row
                for row in self.db.rows("studies")
                if row["id"] == study_id
            ),
            None,
        )

        if study is None:
            self._raise_rpc_error("Study not found")

        previous_state = study["state"]

        if previous_state not in (
            "EnViajeACorea",
            "EnElAreaDeBioinformatica",
            "EnAnalisisPorUnBioinformatico",
        ):
            self._raise_rpc_error(
                "Study is not eligible for resampling"
            )

        pending_resampling = any(
            row["study_id"] == study_id
            and row.get("resolved_at") is None
            for row in self.db.rows("resamplings")
        )

        if pending_resampling:
            self._raise_rpc_error(
                "Study already has a pending resampling"
            )

        open_analysis = next(
            (
                row
                for row in self.db.rows("analyses")
                if row["study_id"] == study_id
                and row.get("finished_at") is None
            ),
            None,
        )

        analysis_id = None

        if previous_state == "EnAnalisisPorUnBioinformatico":
            if reason != "adn_desnaturalizado":
                self._raise_rpc_error(
                    "Invalid resampling reason during analysis"
                )

            if expected_analysis_id is None:
                self._raise_rpc_error(
                    "Expected analysis ID is required"
                )

            if (
                open_analysis is None
                or open_analysis["id"] != expected_analysis_id
            ):
                self._raise_rpc_error(
                    "Expected analysis is no longer open"
                )

            if (
                requested_by is None
                or open_analysis.get("bioinformatician_id")
                != requested_by
            ):
                self._raise_rpc_error(
                    "Analysis does not belong to this bioinformatician"
                )

            analysis_id = open_analysis["id"]

        else:
            if expected_analysis_id is not None:
                self._raise_rpc_error(
                    "Study is no longer in the expected analysis"
                )

            if open_analysis is not None:
                self._raise_rpc_error(
                    "Study has an inconsistent open analysis"
                )

        previous_batch_id = study.get("batch_id")
        previous_batch_state = None

        if previous_batch_id is not None:
            batch = next(
                (
                    row
                    for row in self.db.rows("batches")
                    if row["id"] == previous_batch_id
                ),
                None,
            )

            if batch is None:
                self._raise_rpc_error(
                    "Associated batch not found"
                )

            previous_batch_state = batch["state"]

            if previous_batch_state != "EnViajeACorea":
                self._raise_rpc_error(
                    "Study and batch states are inconsistent"
                )

        original_tables = deepcopy(self.db.tables)

        try:
            changed_study = FakeRPC(
                self.db,
                "change_study_state_atomic",
                {
                    "p_study_id": study_id,
                    "p_from_state": previous_state,
                    "p_to_state": "TurnoSacado",
                    "p_changed_by": requested_by,
                },
            ).execute().data

            if changed_study is None:
                self._raise_rpc_error(
                    "Concurrent study state change"
                )

            created_at = changed_study["state_changed_at"]

            if analysis_id is not None:
                updated_analyses = (
                    self.db.table("analyses")
                    .update(
                        {
                            "outcome": "ADNInsuficiente",
                            "finished_at": created_at,
                            "result_pdf_path": None,
                        }
                    )
                    .eq("id", analysis_id)
                    .is_("finished_at", "null")
                    .execute()
                    .data
                )

                if not updated_analyses:
                    self._raise_rpc_error(
                        "Concurrent analysis completion"
                    )

            if previous_batch_id is not None:
                (
                    self.db.table("studies")
                    .update({"batch_id": None})
                    .eq("id", study_id)
                    .execute()
                )

            resampling = (
                self.db.table("resamplings")
                .insert(
                    {
                        "study_id": study_id,
                        "reason": reason,
                        "detail": detail if detail is not None else "",
                        "requested_by": requested_by,
                        "created_at": created_at,
                        "resolved_at": None,
                    }
                )
                .execute()
                .data[0]
            )

            if previous_batch_id is not None:
                (
                    self.db.table("audit_log")
                    .insert(
                        {
                            "entity": "lote",
                            "entity_id": str(previous_batch_id),
                            "action": "modificacion",
                            "changed_by": requested_by,
                            "changed_at": created_at,
                            "details": {
                                "operation": (
                                    "study_detached_for_resampling"
                                ),
                                "study_id": study_id,
                                "resampling_id": resampling["id"],
                                "previous_batch_id": previous_batch_id,
                                "new_batch_id": None,
                                "previous_batch_state": (
                                    previous_batch_state
                                ),
                                "new_batch_state": previous_batch_state,
                                "reason": reason,
                            },
                        }
                    )
                    .execute()
                )

            return SimpleNamespace(data=resampling)

        except Exception:
            self.db.tables.clear()
            self.db.tables.update(original_tables)
            raise

class FakeSupabase:
    def __init__(self, **tables: list[dict]):
        self.selects: list[tuple[str, str]] = []
        self._ticks = 0
        self._serial: dict[str, int] = {}
        self.tables = {}
        self._notification_atomic_lock = RLock()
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
