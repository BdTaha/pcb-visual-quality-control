"""Persist inspection metadata without storing uploaded images or filenames."""
import builtins
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

JSON_FIELDS = ("localization", "assessment", "category_classification")


class ReviewConflictError(Exception):
    """The inspection was reviewed after the client loaded it."""


class InspectionStore:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("""CREATE TABLE IF NOT EXISTS batches (
                batch_id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL, is_simulated INTEGER NOT NULL DEFAULT 1 CHECK (is_simulated = 1)
            )""")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS inspections (
                    inspection_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    category TEXT NOT NULL,
                    status TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    defect_score REAL,
                    threshold REAL,
                    anomaly_detected INTEGER,
                    model_version TEXT,
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    format TEXT NOT NULL,
                    elapsed_ms REAL NOT NULL,
                    message TEXT NOT NULL
                )
            """)
            columns = {row[1] for row in connection.execute("PRAGMA table_info(inspections)")}
            if "category_source" not in columns:
                connection.execute("ALTER TABLE inspections ADD COLUMN category_source TEXT NOT NULL DEFAULT 'manual'")
            for name, definition in {
                "human_decision": "TEXT",
                "review_comment": "TEXT",
                "reviewed_at": "TEXT",
                "review_revision": "INTEGER NOT NULL DEFAULT 0",
                "batch_id": "TEXT REFERENCES batches(batch_id)",
                "localization_json": "TEXT",
                "assessment_json": "TEXT",
                "category_classification_json": "TEXT",
                "defect_type": "TEXT NOT NULL DEFAULT 'unspecified'",
                "severity": "TEXT NOT NULL DEFAULT 'unspecified'",
            }.items():
                if name not in columns:
                    connection.execute(f"ALTER TABLE inspections ADD COLUMN {name} {definition}")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS inspection_reviews (
                    inspection_id TEXT NOT NULL REFERENCES inspections(inspection_id),
                    revision INTEGER NOT NULL,
                    human_decision TEXT NOT NULL CHECK (human_decision IN ('accept', 'reject', 'needs_review')),
                    review_comment TEXT NOT NULL CHECK (length(review_comment) <= 1000),
                    reviewed_at TEXT NOT NULL,
                    PRIMARY KEY (inspection_id, revision)
                )
            """)
            review_columns = {row[1] for row in connection.execute("PRAGMA table_info(inspection_reviews)")}
            for name in ("defect_type", "severity"):
                if name not in review_columns:
                    connection.execute(f"ALTER TABLE inspection_reviews ADD COLUMN {name} TEXT NOT NULL DEFAULT 'unspecified'")
            connection.execute("CREATE INDEX IF NOT EXISTS inspection_time ON inspections(created_at DESC, inspection_id DESC)")
            connection.execute("CREATE INDEX IF NOT EXISTS inspection_category_time ON inspections(category, created_at DESC, inspection_id DESC)")

    def available(self) -> bool:
        try:
            with closing(sqlite3.connect(self.path, timeout=5)) as connection:
                connection.execute("SELECT inspection_id FROM inspections LIMIT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    def save(self, record: dict[str, Any]) -> None:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.execute("PRAGMA foreign_keys=ON")
            record = record.copy()
            for name in JSON_FIELDS:
                record[name + "_json"] = json.dumps(record[name]) if record.get(name) else None
            connection.execute("""
                INSERT INTO inspections (
                    inspection_id, created_at, category, status, decision, defect_score,
                    threshold, anomaly_detected, model_version, width, height, format,
                    elapsed_ms, message, category_source, batch_id, localization_json, assessment_json,
                    category_classification_json
                ) VALUES (
                    :inspection_id, :created_at, :category, :status, :decision, :defect_score,
                    :threshold, :anomaly_detected, :model_version, :width, :height, :format,
                    :elapsed_ms, :message, :category_source, :batch_id, :localization_json, :assessment_json,
                    :category_classification_json
                )
            """, record)

    def list(self, limit: int, offset: int, category: str | None, batch_id: str | None = None) -> tuple[list[dict[str, Any]], int]:
        conditions = (["category = ?"] if category else []) + (["batch_id = ?"] if batch_id else [])
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        parameters = tuple(value for value in (category, batch_id) if value)
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")
            total = int(connection.execute("SELECT COUNT(*) FROM inspections" + where, parameters).fetchone()[0])
            rows = connection.execute(
                "SELECT * FROM inspections" + where + " ORDER BY created_at DESC, inspection_id DESC LIMIT ? OFFSET ?",
                (*parameters, limit, offset),
            ).fetchall()
            return [self.decode(row) for row in rows], total

    def get(self, inspection_id: str) -> dict[str, Any] | None:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute("SELECT * FROM inspections WHERE inspection_id = ?", (inspection_id,)).fetchone()
            return self.decode(row) if row else None

    def review(self, inspection_id: str, decision: str, comment: str,
               reviewed_at: str, expected_revision: int, defect_type: str = "unspecified",
               severity: str = "unspecified") -> dict[str, Any] | None:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT review_revision FROM inspections WHERE inspection_id = ?",
                                     (inspection_id,)).fetchone()
            if row is None:
                return None
            if row["review_revision"] != expected_revision:
                raise ReviewConflictError
            revision = expected_revision + 1
            connection.execute("""
                INSERT INTO inspection_reviews
                    (inspection_id, revision, human_decision, review_comment, reviewed_at, defect_type, severity)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (inspection_id, revision, decision, comment, reviewed_at, defect_type, severity))
            connection.execute("""
                UPDATE inspections SET human_decision = ?, review_comment = ?, reviewed_at = ?, review_revision = ?, defect_type = ?, severity = ?
                WHERE inspection_id = ?
            """, (decision, comment, reviewed_at, revision, defect_type, severity, inspection_id))
            result = connection.execute("SELECT * FROM inspections WHERE inspection_id = ?", (inspection_id,)).fetchone()
            return self.decode(result)

    def reviews(self, inspection_id: str, limit: int, offset: int) -> tuple[builtins.list[dict[str, Any]], int] | None:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")
            if connection.execute("SELECT 1 FROM inspections WHERE inspection_id = ?", (inspection_id,)).fetchone() is None:
                return None
            total = int(connection.execute("SELECT COUNT(*) FROM inspection_reviews WHERE inspection_id = ?",
                                           (inspection_id,)).fetchone()[0])
            rows = connection.execute("""
                SELECT * FROM inspection_reviews WHERE inspection_id = ?
                ORDER BY revision DESC LIMIT ? OFFSET ?
            """, (inspection_id, limit, offset)).fetchall()
            return [dict(row) for row in rows], total

    @staticmethod
    def decode(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        for name in JSON_FIELDS:
            result[name] = json.loads(result.pop(name + "_json", None) or "null")
        return result

    def create_batch(self, batch_id: str, name: str, created_at: str) -> dict[str, Any]:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.execute("INSERT INTO batches (batch_id, name, created_at) VALUES (?, ?, ?)", (batch_id, name, created_at))
        return {"batch_id": batch_id, "name": name, "created_at": created_at, "is_simulated": True}

    def batches(self) -> builtins.list[dict[str, Any]]:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute("SELECT * FROM batches ORDER BY created_at DESC, batch_id DESC")]

    def quality_records(self) -> builtins.list[dict[str, Any]]:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute("SELECT batch_id, category, status, anomaly_detected, model_version, human_decision, defect_type, severity FROM inspections")]
