"""SQLite persistence and strict state machine for AI analysis jobs, SHA-256 dedup, cache, and API usage."""

import json
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path

from . import config as ai_config


class JobStatus(str, Enum):
    AUTO_SKIPPED = "auto_skipped"
    PROPOSED = "proposed"
    PROCESSING = "processing"
    DONE = "done"
    SKIPPED = "skipped"
    FAILED = "failed"
    BUDGET_BLOCKED = "budget_blocked"


VALID_STATUSES = tuple(s.value for s in JobStatus)
CLAIMABLE_STATUSES = (JobStatus.PROPOSED.value, JobStatus.FAILED.value, JobStatus.BUDGET_BLOCKED.value)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256 TEXT NOT NULL UNIQUE,
    source_path TEXT NOT NULL,
    rel_path TEXT NOT NULL DEFAULT '',
    moodle_file_id TEXT NOT NULL DEFAULT '',
    course_name TEXT NOT NULL,
    filename TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN (
        'auto_skipped', 'proposed', 'processing', 'done', 'skipped', 'failed', 'budget_blocked'
    )),
    skip_reason TEXT NOT NULL DEFAULT '',
    detected_mode TEXT NOT NULL DEFAULT 'notes',
    selected_mode TEXT NOT NULL DEFAULT '',
    selected_model TEXT NOT NULL DEFAULT 'light' CHECK(selected_model IN ('light', 'strong')),
    page_count INTEGER NOT NULL DEFAULT 0,
    char_count INTEGER NOT NULL DEFAULT 0,
    text_density REAL NOT NULL DEFAULT 0.0,
    est_input_tokens INTEGER NOT NULL DEFAULT 0,
    est_cost_light REAL NOT NULL DEFAULT 0.0,
    est_cost_strong REAL NOT NULL DEFAULT 0.0,
    warnings_json TEXT NOT NULL DEFAULT '[]',
    page_range TEXT NOT NULL DEFAULT '',
    custom_instruction TEXT NOT NULL DEFAULT '',
    telegram_message_id INTEGER,
    output_path TEXT NOT NULL DEFAULT '',
    output_rel_path TEXT NOT NULL DEFAULT '',
    cached_file_type TEXT NOT NULL DEFAULT '',
    cached_pages_json TEXT NOT NULL DEFAULT '',
    cached_tabular_context TEXT NOT NULL DEFAULT '',
    last_error TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS api_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER REFERENCES jobs(id),
    provider TEXT NOT NULL DEFAULT 'anthropic',
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL CHECK(input_tokens >= 0),
    output_tokens INTEGER NOT NULL CHECK(output_tokens >= 0),
    cost_usd REAL NOT NULL CHECK(cost_usd >= 0.0),
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

MIGRATION_COLUMNS: tuple[tuple[str, str], ...] = (
    ("rel_path", "TEXT NOT NULL DEFAULT ''"),
    ("moodle_file_id", "TEXT NOT NULL DEFAULT ''"),
    ("telegram_message_id", "INTEGER"),
    ("output_rel_path", "TEXT NOT NULL DEFAULT ''"),
    ("cached_file_type", "TEXT NOT NULL DEFAULT ''"),
    ("cached_pages_json", "TEXT NOT NULL DEFAULT ''"),
    ("cached_tabular_context", "TEXT NOT NULL DEFAULT ''"),
)
USAGE_MIGRATION_COLUMNS: tuple[tuple[str, str], ...] = (
    ("provider", "TEXT NOT NULL DEFAULT 'anthropic'"),
)


@dataclass(frozen=True)
class JobRecord:
    id: int
    sha256: str
    source_path: str
    rel_path: str
    moodle_file_id: str
    course_name: str
    filename: str
    status: JobStatus
    skip_reason: str
    detected_mode: str
    selected_mode: str
    selected_model: str
    page_count: int
    char_count: int
    text_density: float
    est_input_tokens: int
    est_cost_light: float
    est_cost_strong: float
    warnings: tuple[str, ...]
    page_range: str
    custom_instruction: str
    telegram_message_id: int | None
    output_path: str
    output_rel_path: str
    cached_file_type: str
    cached_pages_json: str
    cached_tabular_context: str
    last_error: str
    created_at: float
    updated_at: float


def _row_to_job(row: sqlite3.Row) -> JobRecord:
    try:
        warnings = tuple(json.loads(row["warnings_json"] or "[]"))
    except ValueError:
        warnings = ()
    return JobRecord(
        id=int(row["id"]),
        sha256=row["sha256"],
        source_path=row["source_path"],
        rel_path=row["rel_path"],
        moodle_file_id=row["moodle_file_id"],
        course_name=row["course_name"],
        filename=row["filename"],
        status=JobStatus(row["status"]),
        skip_reason=row["skip_reason"],
        detected_mode=row["detected_mode"],
        selected_mode=row["selected_mode"],
        selected_model=row["selected_model"],
        page_count=int(row["page_count"]),
        char_count=int(row["char_count"]),
        text_density=float(row["text_density"]),
        est_input_tokens=int(row["est_input_tokens"]),
        est_cost_light=float(row["est_cost_light"]),
        est_cost_strong=float(row["est_cost_strong"]),
        warnings=warnings,
        page_range=row["page_range"],
        custom_instruction=row["custom_instruction"],
        telegram_message_id=row["telegram_message_id"],
        output_path=row["output_path"],
        output_rel_path=row["output_rel_path"],
        cached_file_type=row["cached_file_type"],
        cached_pages_json=row["cached_pages_json"],
        cached_tabular_context=row["cached_tabular_context"],
        last_error=row["last_error"],
        created_at=float(row["created_at"]),
        updated_at=float(row["updated_at"]),
    )


def _migrate_schema(conn: sqlite3.Connection) -> None:
    existing_jobs = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()}
    for col, col_def in MIGRATION_COLUMNS:
        if col not in existing_jobs:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {col} {col_def}")
    existing_usage = {row["name"] for row in conn.execute("PRAGMA table_info(api_usage)").fetchall()}
    for col, col_def in USAGE_MIGRATION_COLUMNS:
        if col not in existing_usage:
            conn.execute(f"ALTER TABLE api_usage ADD COLUMN {col} {col_def}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_tg_msg ON jobs(telegram_message_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_out_rel ON jobs(output_rel_path)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_provider_ts ON api_usage(provider, created_at)")


class AIDatabase:
    """SQLite storage for AI jobs, SHA-256 deduplication, temporary text cache, usage tracking, and polling offset."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else ai_config.db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            _migrate_schema(conn)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def get_by_sha256(self, sha256: str) -> JobRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE sha256 = ?", (sha256,)).fetchone()
            return _row_to_job(row) if row else None

    def get_job(self, job_id: int) -> JobRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return _row_to_job(row) if row else None

    def get_by_telegram_message_id(self, message_id: int) -> JobRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE telegram_message_id = ? ORDER BY id DESC LIMIT 1",
                (message_id,),
            ).fetchone()
            return _row_to_job(row) if row else None

    def has_output_rel_path(self, output_rel_path: str, *, exclude_sha256: str = "") -> bool:
        """Case-insensitive check whether another job already owns this relative .ai.md path."""
        needle = output_rel_path.casefold()
        if not needle:
            return False
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT sha256, output_rel_path FROM jobs WHERE output_rel_path != ''"
            ).fetchall()
        for row in rows:
            if row["output_rel_path"].casefold() == needle and row["sha256"] != exclude_sha256:
                return True
        return False

    def upsert_discovered(
        self,
        *,
        sha256: str,
        source_path: str,
        course_name: str,
        filename: str,
        status: JobStatus,
        rel_path: str = "",
        moodle_file_id: str = "",
        detected_mode: str = "notes",
        selected_model: str = "light",
        skip_reason: str = "",
        page_count: int = 0,
        char_count: int = 0,
        text_density: float = 0.0,
        est_input_tokens: int = 0,
        est_cost_light: float = 0.0,
        est_cost_strong: float = 0.0,
        warnings: list[str] | tuple[str, ...] = (),
        cached_file_type: str = "",
        cached_pages: list[str] | None = None,
        cached_tabular_context: str = "",
    ) -> tuple[JobRecord, bool]:
        """Insert a file keyed by SHA-256. If already present, return existing record with is_new=False."""
        now = time.time()
        tier = "strong" if selected_model == "strong" else "light"
        pages_json = json.dumps(cached_pages, ensure_ascii=False) if cached_pages is not None else ""
        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM jobs WHERE sha256 = ?", (sha256,)).fetchone()
            if existing is not None:
                return _row_to_job(existing), False
            cur = conn.execute(
                """
                INSERT INTO jobs (
                    sha256, source_path, rel_path, moodle_file_id, course_name, filename,
                    status, skip_reason, detected_mode, selected_mode, selected_model,
                    page_count, char_count, text_density,
                    est_input_tokens, est_cost_light, est_cost_strong,
                    warnings_json, cached_file_type, cached_pages_json, cached_tabular_context,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sha256, source_path, rel_path, moodle_file_id, course_name, filename,
                    status.value, skip_reason, detected_mode, tier,
                    page_count, char_count, text_density,
                    est_input_tokens, est_cost_light, est_cost_strong,
                    json.dumps(list(warnings)), cached_file_type, pages_json, cached_tabular_context,
                    now, now,
                ),
            )
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (cur.lastrowid,)).fetchone()
            return _row_to_job(row), True

    def set_telegram_message_id(self, job_id: int, message_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET telegram_message_id = ?, updated_at = ? WHERE id = ?",
                (message_id, time.time(), job_id),
            )

    def set_selected_model(self, job_id: int, tier: str) -> None:
        normalized = ai_config.normalize_tier(tier)
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET selected_model = ?, updated_at = ? WHERE id = ?",
                (normalized, time.time(), job_id),
            )

    def update_refinement(
        self,
        job_id: int,
        *,
        page_range: str | None = None,
        custom_instruction: str | None = None,
        page_count: int | None = None,
        char_count: int | None = None,
        est_input_tokens: int | None = None,
        est_cost_light: float | None = None,
        est_cost_strong: float | None = None,
        warnings: list[str] | tuple[str, ...] | None = None,
    ) -> JobRecord | None:
        updates = {
            "page_range": page_range,
            "custom_instruction": custom_instruction,
            "page_count": page_count,
            "char_count": char_count,
            "est_input_tokens": est_input_tokens,
            "est_cost_light": est_cost_light,
            "est_cost_strong": est_cost_strong,
            "warnings_json": json.dumps(list(warnings)) if warnings is not None else None,
        }
        fields = ["updated_at = ?"] + [f"{col} = ?" for col, val in updates.items() if val is not None]
        values = [time.time()] + [val for val in updates.values() if val is not None] + [job_id]
        with self._connect() as conn:
            conn.execute(f"UPDATE jobs SET {', '.join(fields)} WHERE id = ?", values)
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return _row_to_job(row) if row else None

    def claim_for_processing(self, job_id: int, mode: str, *, allow_rerun_from_done: bool = False) -> bool:
        """Atomically transition a job into PROCESSING. Returns True iff this caller won the claim."""
        allowed = list(CLAIMABLE_STATUSES)
        if allow_rerun_from_done:
            allowed.append(JobStatus.DONE.value)
        placeholders = ",".join("?" for _ in allowed)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE jobs SET status = ?, selected_mode = ?, last_error = '', updated_at = ? "
                f"WHERE id = ? AND status IN ({placeholders})",
                (JobStatus.PROCESSING.value, mode, time.time(), job_id, *allowed),
            )
            return cur.rowcount == 1

    def mark_done(
        self,
        job_id: int,
        output_path: str,
        *,
        output_rel_path: str = "",
        keep_cache: bool = False,
    ) -> None:
        """Mark job DONE and clear temporary extracted text cache (unless keep_cache for two-step options)."""
        if keep_cache:
            sql = (
                "UPDATE jobs SET status = ?, output_path = ?, output_rel_path = ?, "
                "last_error = '', updated_at = ? WHERE id = ?"
            )
            params = (JobStatus.DONE.value, output_path, output_rel_path, time.time(), job_id)
        else:
            sql = (
                "UPDATE jobs SET status = ?, output_path = ?, output_rel_path = ?, "
                "cached_pages_json = '', cached_tabular_context = '', "
                "last_error = '', updated_at = ? WHERE id = ?"
            )
            params = (JobStatus.DONE.value, output_path, output_rel_path, time.time(), job_id)
        with self._connect() as conn:
            conn.execute(sql, params)

    def mark_skipped(self, job_id: int, reason: str = "user_skipped") -> None:
        """Mark job SKIPPED and clear temporary extracted text cache."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = ?, skip_reason = ?, "
                "cached_pages_json = '', cached_tabular_context = '', updated_at = ? WHERE id = ?",
                (JobStatus.SKIPPED.value, reason, time.time(), job_id),
            )

    def mark_failed(self, job_id: int, error: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = ?, last_error = ?, updated_at = ? WHERE id = ?",
                (JobStatus.FAILED.value, error[:1000], time.time(), job_id),
            )

    def mark_budget_blocked(self, job_id: int, reason: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = ?, last_error = ?, updated_at = ? WHERE id = ?",
                (JobStatus.BUDGET_BLOCKED.value, reason[:1000], time.time(), job_id),
            )

    def release_to_proposed(self, job_id: int) -> None:
        """Return a claimed job back to PROPOSED (e.g. on HTTP 429) without discarding its cache."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = ?, last_error = '', updated_at = ? WHERE id = ? AND status = ?",
                (JobStatus.PROPOSED.value, time.time(), job_id, JobStatus.PROCESSING.value),
            )

    def record_usage(
        self,
        job_id: int | None,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
        *,
        provider: str = "anthropic",
    ) -> None:
        prov = (provider or "anthropic").strip().lower()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO api_usage (job_id, provider, model, input_tokens, output_tokens, cost_usd, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (job_id, prov, model, max(0, int(input_tokens)), max(0, int(output_tokens)), max(0.0, float(cost_usd)), time.time()),
            )

    def total_spent_usd(self, provider: str | None = None) -> float:
        with self._connect() as conn:
            if provider is not None:
                row = conn.execute(
                    "SELECT COALESCE(SUM(cost_usd), 0.0) AS total FROM api_usage WHERE provider = ?",
                    (provider.strip().lower(),),
                ).fetchone()
            else:
                row = conn.execute("SELECT COALESCE(SUM(cost_usd), 0.0) AS total FROM api_usage").fetchone()
            return float(row["total"]) if row else 0.0

    def daily_call_count(self, provider: str, now_ts: float | None = None) -> int:
        ts = time.time() if now_ts is None else now_ts
        start_of_day = datetime.fromtimestamp(ts).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM api_usage WHERE provider = ? AND created_at >= ?",
                (provider.strip().lower(), start_of_day),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def usage_summary(self, provider: str | None = None) -> dict:
        with self._connect() as conn:
            if provider is not None:
                prov = provider.strip().lower()
                row = conn.execute(
                    "SELECT COUNT(*) AS calls, COALESCE(SUM(input_tokens), 0) AS in_tok, "
                    "COALESCE(SUM(output_tokens), 0) AS out_tok, COALESCE(SUM(cost_usd), 0.0) AS spent "
                    "FROM api_usage WHERE provider = ?",
                    (prov,),
                ).fetchone()
                daily = self.daily_call_count(prov)
            else:
                row = conn.execute(
                    "SELECT COUNT(*) AS calls, COALESCE(SUM(input_tokens), 0) AS in_tok, "
                    "COALESCE(SUM(output_tokens), 0) AS out_tok, COALESCE(SUM(cost_usd), 0.0) AS spent "
                    "FROM api_usage"
                ).fetchone()
                daily = 0
            counts = {
                r["status"]: r["cnt"]
                for r in conn.execute("SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status").fetchall()
            }
        return {
            "calls": int(row["calls"]),
            "input_tokens": int(row["in_tok"]),
            "output_tokens": int(row["out_tok"]),
            "spent_usd": float(row["spent"]),
            "daily_calls": daily,
            "jobs_by_status": counts,
        }

    def list_jobs(self, status: JobStatus | None = None, limit: int = 50) -> list[JobRecord]:
        with self._connect() as conn:
            if status is not None:
                rows = conn.execute(
                    "SELECT * FROM jobs WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (status.value, limit),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [_row_to_job(r) for r in rows]

    def get_meta(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
