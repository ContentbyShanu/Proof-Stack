"""SQLite persistence layer for ProofStack."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from app.engine.reliability import calculate_reliability_score

DEFAULT_DB_PATH = Path("data") / "proofstack.db"
SCHEMA_VERSION = 1

# Columns that must already exist in an old table. projects.last_scan_at and
# findings.category are left out because initialize() can add them in place.
REQUIRED_COLUMNS = {
    "schema_migrations": {"version", "applied_at"},
    "projects": {"id", "name", "path", "created_at"},
    "findings": {
        "id", "project_id", "rule", "severity", "title", "description",
        "file_path", "line_number", "fingerprint", "created_at",
    },
    "evidence": {"id", "project_id", "title", "type", "content", "created_at"},
    "settings": {"key", "value"},
}
ADDABLE_COLUMNS = {"projects": {"last_scan_at"}, "findings": {"category"}}


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class DatabaseError(Exception):
    """Raised when a SQLite operation fails."""


class Database:
    """Thread-safe local SQLite storage with parameterized queries and migrations."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Context manager providing explicit commit and rollback handling."""
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise DatabaseError(f"Database operation failed: {exc}") from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _set_aside_incompatible_database(self) -> Path | None:
        """Rename a database with an unusable old schema so a fresh one is created."""
        if not self.db_path.exists():
            return None

        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        try:
            incompatible = False
            for table, required in REQUIRED_COLUMNS.items():
                info = conn.execute(f"PRAGMA table_info({table});").fetchall()
                if not info:
                    continue  # Table does not exist yet; it will be created.
                # Row layout: cid, name, type, notnull, default, primary_key
                names = {row[1] for row in info}
                known = required | ADDABLE_COLUMNS.get(table, set())
                blocks_insert = any(
                    row[1] not in known and row[3] and row[4] is None and not row[5]
                    for row in info
                )
                if not required <= names or blocks_insert:
                    incompatible = True
        finally:
            conn.close()

        if not incompatible:
            return None

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        backup = self.db_path.with_name(f"{self.db_path.stem}.old_{stamp}.db")
        for suffix in ("", "-wal", "-shm"):
            source = Path(f"{self.db_path}{suffix}")
            if source.exists():
                source.rename(f"{backup}{suffix}")
        print(f"Old database format found. Saved a backup at: {backup}")
        return backup

    def initialize(self) -> None:
        """Create schema and run idempotent migrations without deleting data."""
        self._set_aside_incompatible_database()
        with self.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    path TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    last_scan_at TEXT
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS findings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    rule TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'static_analysis_warning',
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    line_number INTEGER NOT NULL,
                    fingerprint TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    UNIQUE (project_id, fingerprint)
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS evidence (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    type TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_findings_project ON findings(project_id);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_findings_severity ON findings(severity);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_evidence_project ON evidence(project_id);"
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS scan_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    scanned_at TEXT NOT NULL,
                    files_scanned INTEGER NOT NULL DEFAULT 0,
                    critical INTEGER NOT NULL DEFAULT 0,
                    high INTEGER NOT NULL DEFAULT 0,
                    medium INTEGER NOT NULL DEFAULT 0,
                    low INTEGER NOT NULL DEFAULT 0,
                    score REAL NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS test_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    run_at TEXT NOT NULL,
                    target TEXT NOT NULL,
                    status TEXT NOT NULL,
                    passed INTEGER NOT NULL DEFAULT 0,
                    failed INTEGER NOT NULL DEFAULT 0,
                    skipped INTEGER NOT NULL DEFAULT 0,
                    errors INTEGER NOT NULL DEFAULT 0,
                    duration REAL NOT NULL DEFAULT 0,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                """
            )

            # Safe upgrade check for older schemas missing projects.last_scan_at
            project_columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(projects);").fetchall()
            }
            if "last_scan_at" not in project_columns:
                conn.execute("ALTER TABLE projects ADD COLUMN last_scan_at TEXT;")

            # Safe upgrade check for older schemas missing findings.category
            columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(findings);").fetchall()
            }
            if "category" not in columns:
                conn.execute(
                    "ALTER TABLE findings ADD COLUMN category TEXT NOT NULL DEFAULT 'static_analysis_warning';"
                )

            # Seed default settings only if absent
            defaults = {
                "theme": "dark",
                "test_timeout": "60",
            }
            for key, value in defaults.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?);",
                    (key, value),
                )

            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?, ?);",
                (SCHEMA_VERSION, utc_now_iso()),
            )

            # Projects scanned before history existed get one starting point.
            unrecorded = conn.execute(
                """
                SELECT id, last_scan_at FROM projects
                WHERE last_scan_at IS NOT NULL
                  AND id NOT IN (SELECT project_id FROM scan_history);
                """
            ).fetchall()
            for row in unrecorded:
                self._record_scan(conn, int(row["id"]), str(row["last_scan_at"]), 0)

    def _record_scan(
        self,
        conn: sqlite3.Connection,
        project_id: int,
        scanned_at: str,
        files_scanned: int,
    ) -> None:
        """Snapshot the project's current finding counts into scan_history."""
        rows = conn.execute(
            "SELECT severity FROM findings WHERE project_id = ?;", (project_id,)
        ).fetchall()
        report = calculate_reliability_score([dict(r) for r in rows])
        counts = report.severity_counts
        conn.execute(
            """
            INSERT INTO scan_history (
                project_id, scanned_at, files_scanned,
                critical, high, medium, low, score
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                project_id, scanned_at, int(files_scanned),
                counts["critical"], counts["high"], counts["medium"], counts["low"],
                report.score,
            ),
        )

    # ------------------------------------------------------------------
    # Projects
    # ------------------------------------------------------------------
    def create_project(self, name: str, path: str) -> dict[str, Any]:
        """Register a new local project and return the created record."""
        clean_name = name.strip()
        clean_path = str(Path(path).expanduser().resolve())
        if not clean_name:
            raise ValueError("Project name cannot be empty.")

        now = utc_now_iso()
        with self.transaction() as conn:
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO projects (name, path, created_at, last_scan_at)
                    VALUES (?, ?, ?, NULL);
                    """,
                    (clean_name, clean_path, now),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(
                    "A project with this folder path is already registered."
                ) from exc
            project_id = int(cursor.lastrowid)
            row = conn.execute(
                "SELECT * FROM projects WHERE id = ?;", (project_id,)
            ).fetchone()
            return dict(row)

    def list_projects(self) -> list[dict[str, Any]]:
        """Return all registered projects ordered by newest first, with finding counts."""
        with self.transaction() as conn:
            rows = conn.execute(
                """
                SELECT
                    p.id,
                    p.name,
                    p.path,
                    p.created_at,
                    p.last_scan_at,
                    COUNT(f.id) AS finding_count,
                    SUM(CASE WHEN LOWER(f.severity) = 'critical' THEN 1 ELSE 0 END) AS critical_count,
                    SUM(CASE WHEN LOWER(f.severity) = 'high' THEN 1 ELSE 0 END) AS high_count
                FROM projects p
                LEFT JOIN findings f ON f.project_id = p.id
                GROUP BY p.id
                ORDER BY p.created_at DESC, p.id DESC;
                """
            ).fetchall()
            result: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                item["finding_count"] = int(item.get("finding_count") or 0)
                item["critical_count"] = int(item.get("critical_count") or 0)
                item["high_count"] = int(item.get("high_count") or 0)
                result.append(item)
            return result

    def get_project(self, project_id: int) -> dict[str, Any] | None:
        """Fetch a single project by ID."""
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE id = ?;", (int(project_id),)
            ).fetchone()
            return dict(row) if row else None

    def delete_project(self, project_id: int) -> bool:
        """Delete a project and cascade-delete its findings and evidence."""
        with self.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM projects WHERE id = ?;", (int(project_id),)
            )
            return cursor.rowcount > 0

    def update_project_last_scan(
        self, project_id: int, scanned_at: str | None = None
    ) -> str:
        """Update a project's last scan timestamp."""
        ts = scanned_at or utc_now_iso()
        with self.transaction() as conn:
            conn.execute(
                "UPDATE projects SET last_scan_at = ? WHERE id = ?;",
                (ts, int(project_id)),
            )
        return ts

    # ------------------------------------------------------------------
    # Findings
    # ------------------------------------------------------------------
    def replace_project_findings(
        self,
        project_id: int,
        findings: list[dict[str, Any]],
        files_scanned: int = 0,
    ) -> int:
        """Atomically replace findings for a project after a fresh scan."""
        now = utc_now_iso()
        with self.transaction() as conn:
            conn.execute(
                "DELETE FROM findings WHERE project_id = ?;", (int(project_id),)
            )
            inserted = 0
            for item in findings:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO findings (
                        project_id, rule, severity, category, title,
                        description, file_path, line_number, fingerprint, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        int(project_id),
                        str(item["rule"]),
                        str(item["severity"]).lower(),
                        str(item.get("category", "static_analysis_warning")),
                        str(item["title"]),
                        str(item["description"]),
                        str(item["file_path"]),
                        int(item.get("line_number", 1)),
                        str(item["fingerprint"]),
                        str(item.get("created_at") or now),
                    ),
                )
                inserted += 1
            conn.execute(
                "UPDATE projects SET last_scan_at = ? WHERE id = ?;",
                (now, int(project_id)),
            )
            self._record_scan(conn, int(project_id), now, files_scanned)
            return inserted

    def list_findings(
        self,
        project_id: int | None = None,
        severity: str | None = None,
    ) -> list[dict[str, Any]]:
        """List findings optionally filtered by project_id and/or severity."""
        clauses: list[str] = []
        params: list[Any] = []
        if project_id is not None:
            clauses.append("f.project_id = ?")
            params.append(int(project_id))
        if severity and severity.lower() != "all":
            clauses.append("LOWER(f.severity) = ?")
            params.append(severity.lower())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"""
            SELECT
                f.*,
                p.name AS project_name
            FROM findings f
            JOIN projects p ON p.id = f.project_id
            {where_sql}
            ORDER BY
                CASE LOWER(f.severity)
                    WHEN 'critical' THEN 1
                    WHEN 'high' THEN 2
                    WHEN 'medium' THEN 3
                    WHEN 'low' THEN 4
                    ELSE 5
                END ASC,
                f.file_path ASC,
                f.line_number ASC;
        """
        with self.transaction() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
            return [dict(r) for r in rows]

    def get_finding_counts_by_severity(
        self, project_id: int | None = None
    ) -> dict[str, int]:
        """Return counts for critical, high, medium, and low findings."""
        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        with self.transaction() as conn:
            if project_id is not None:
                rows = conn.execute(
                    """
                    SELECT LOWER(severity) AS sev, COUNT(*) AS cnt
                    FROM findings
                    WHERE project_id = ?
                    GROUP BY LOWER(severity);
                    """,
                    (int(project_id),),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT LOWER(severity) AS sev, COUNT(*) AS cnt
                    FROM findings
                    GROUP BY LOWER(severity);
                    """
                ).fetchall()
        for row in rows:
            sev = str(row["sev"])
            if sev in counts:
                counts[sev] = int(row["cnt"])
        return counts

    def get_global_stats(self) -> dict[str, Any]:
        """Return real aggregated dashboard metrics from SQLite."""
        with self.transaction() as conn:
            total_projects = int(
                conn.execute("SELECT COUNT(*) FROM projects;").fetchone()[0]
            )
            total_findings = int(
                conn.execute("SELECT COUNT(*) FROM findings;").fetchone()[0]
            )
            total_evidence = int(
                conn.execute("SELECT COUNT(*) FROM evidence;").fetchone()[0]
            )
            latest_scan_row = conn.execute(
                """
                SELECT id, name, last_scan_at
                FROM projects
                WHERE last_scan_at IS NOT NULL
                ORDER BY last_scan_at DESC
                LIMIT 1;
                """
            ).fetchone()

        severity_counts = self.get_finding_counts_by_severity()
        return {
            "total_projects": total_projects,
            "total_findings": total_findings,
            "total_evidence": total_evidence,
            "critical_high_findings": severity_counts["critical"]
            + severity_counts["high"],
            "severity_counts": severity_counts,
            "latest_scan": dict(latest_scan_row) if latest_scan_row else None,
        }

    # ------------------------------------------------------------------
    # Evidence
    # ------------------------------------------------------------------
    def add_evidence(
        self, project_id: int, title: str, evidence_type: str, content: str
    ) -> dict[str, Any]:
        """Persist an investigation evidence note against a project."""
        clean_title = title.strip()
        clean_type = evidence_type.strip() or "Observation"
        clean_content = content.strip()
        if not clean_title:
            raise ValueError("Evidence title cannot be empty.")
        if not clean_content:
            raise ValueError("Evidence content cannot be empty.")

        now = utc_now_iso()
        with self.transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO evidence (project_id, title, type, content, created_at)
                VALUES (?, ?, ?, ?, ?);
                """,
                (int(project_id), clean_title, clean_type, clean_content, now),
            )
            ev_id = int(cursor.lastrowid)
            row = conn.execute(
                """
                SELECT e.*, p.name AS project_name
                FROM evidence e
                JOIN projects p ON p.id = e.project_id
                WHERE e.id = ?;
                """,
                (ev_id,),
            ).fetchone()
            return dict(row)

    def list_evidence(self, project_id: int | None = None) -> list[dict[str, Any]]:
        """List saved evidence records, newest first."""
        with self.transaction() as conn:
            if project_id is not None:
                rows = conn.execute(
                    """
                    SELECT e.*, p.name AS project_name
                    FROM evidence e
                    JOIN projects p ON p.id = e.project_id
                    WHERE e.project_id = ?
                    ORDER BY e.created_at DESC, e.id DESC;
                    """,
                    (int(project_id),),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT e.*, p.name AS project_name
                    FROM evidence e
                    JOIN projects p ON p.id = e.project_id
                    ORDER BY e.created_at DESC, e.id DESC;
                    """
                ).fetchall()
            return [dict(r) for r in rows]

    def delete_evidence(self, evidence_id: int) -> bool:
        """Delete a single evidence entry by ID."""
        with self.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM evidence WHERE id = ?;", (int(evidence_id),)
            )
            return cursor.rowcount > 0

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def list_scan_history(self, project_id: int | None = None) -> list[dict[str, Any]]:
        """Scan snapshots, oldest first."""
        where = "WHERE h.project_id = ?" if project_id is not None else ""
        params = (int(project_id),) if project_id is not None else ()
        with self.transaction() as conn:
            rows = conn.execute(
                f"""
                SELECT h.*, p.name AS project_name
                FROM scan_history h
                JOIN projects p ON p.id = h.project_id
                {where}
                ORDER BY h.id ASC;
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def add_test_run(
        self,
        project_id: int,
        target: str,
        status: str,
        passed: int,
        failed: int,
        skipped: int,
        errors: int,
        duration: float,
    ) -> None:
        """Persist the outcome of one user-confirmed pytest run."""
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO test_runs (
                    project_id, run_at, target, status,
                    passed, failed, skipped, errors, duration
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    int(project_id), utc_now_iso(), str(target), str(status),
                    int(passed), int(failed), int(skipped), int(errors), float(duration),
                ),
            )

    def list_test_runs(self, project_id: int | None = None) -> list[dict[str, Any]]:
        """Stored test runs, oldest first."""
        where = "WHERE t.project_id = ?" if project_id is not None else ""
        params = (int(project_id),) if project_id is not None else ()
        with self.transaction() as conn:
            rows = conn.execute(
                f"""
                SELECT t.*, p.name AS project_name
                FROM test_runs t
                JOIN projects p ON p.id = t.project_id
                {where}
                ORDER BY t.id ASC;
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def clear_history(self) -> None:
        """Delete trend history. Findings, projects and evidence are kept."""
        with self.transaction() as conn:
            conn.execute("DELETE FROM scan_history;")
            conn.execute("DELETE FROM test_runs;")

    def table_counts(self) -> dict[str, int]:
        """Row counts per table for the Settings screen."""
        tables = ("projects", "findings", "evidence", "scan_history", "test_runs")
        with self.transaction() as conn:
            return {
                t: int(conn.execute(f"SELECT COUNT(*) FROM {t};").fetchone()[0])
                for t in tables
            }

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        """Fetch a single setting value."""
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?;", (key,)
            ).fetchone()
            return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        """Upsert a setting value."""
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value;
                """,
                (str(key), str(value)),
            )

    def get_all_settings(self) -> dict[str, str]:
        """Return all stored key-value settings."""
        with self.transaction() as conn:
            rows = conn.execute("SELECT key, value FROM settings;").fetchall()
            return {str(r["key"]): str(r["value"]) for r in rows}
