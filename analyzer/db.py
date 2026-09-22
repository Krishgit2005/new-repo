import os
import sqlite3
import time
import functools
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger("analyzer.db")

def with_retry(max_retries: int = 5, initial_delay: float = 0.05):
    """
    Decorator for database write operations to handle 'database is locked' errors
    with exponential backoff retries.
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            delay = initial_delay
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except sqlite3.OperationalError as e:
                    if "database is locked" in str(e).lower() and attempt < max_retries - 1:
                        logger.warning(f"Database locked on {func.__name__} (attempt {attempt + 1}/{max_retries}), retrying in {delay:.2f}s...")
                        time.sleep(delay)
                        delay *= 2
                    else:
                        raise
        return wrapper
    return decorator

class DatabaseManager:
    def __init__(self, db_path: str = "./.analyzer/analyzer.db"):
        self.db_path = os.path.abspath(db_path)
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.init_db()

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        # Enable WAL mode and 5000ms busy timeout on every connection
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    @with_retry()
    def init_db(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.executescript("""
                CREATE TABLE IF NOT EXISTS test_runs (
                    run_id          TEXT PRIMARY KEY,
                    started_at      TEXT NOT NULL,
                    finished_at     TEXT,
                    git_sha         TEXT,
                    git_branch      TEXT,
                    ci_run_url      TEXT,
                    total_tests     INTEGER DEFAULT 0,
                    total_passed    INTEGER DEFAULT 0,
                    total_failed    INTEGER DEFAULT 0,
                    total_skipped   INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS error_clusters (
                    cluster_hash    TEXT PRIMARY KEY,
                    label           TEXT NOT NULL,
                    example_trace   TEXT NOT NULL,
                    first_seen_run  TEXT REFERENCES test_runs(run_id),
                    last_seen_run   TEXT REFERENCES test_runs(run_id),
                    occurrence_count INTEGER DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS test_results (
                    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id              TEXT NOT NULL REFERENCES test_runs(run_id),
                    test_id             TEXT NOT NULL,
                    outcome             TEXT NOT NULL CHECK(outcome IN ('passed','failed','skipped','error')),
                    duration_ms         INTEGER,
                    error_type          TEXT,
                    error_message       TEXT,
                    error_cluster_hash  TEXT REFERENCES error_clusters(cluster_hash),
                    stdout_path         TEXT,
                    stderr_path         TEXT,
                    screenshot_path      TEXT,
                    browser_log_path    TEXT,
                    UNIQUE(run_id, test_id)
                );

                CREATE INDEX IF NOT EXISTS idx_results_test_id ON test_results(test_id);
                CREATE INDEX IF NOT EXISTS idx_results_cluster ON test_results(error_cluster_hash);

                CREATE TABLE IF NOT EXISTS flaky_metrics (
                    test_id             TEXT PRIMARY KEY,
                    window_size         INTEGER NOT NULL,
                    flip_count          INTEGER NOT NULL,
                    flakiness_score     INTEGER NOT NULL,
                    status              TEXT NOT NULL CHECK(status IN ('insufficient_data','stable','watch','flaky')),
                    last_calculated_at  TEXT NOT NULL
                );
            """)
            conn.commit()

    @with_retry()
    def record_run(self, run_id: str, started_at: str, git_sha: str = None, git_branch: str = None, ci_run_url: str = None):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR IGNORE INTO test_runs (run_id, started_at, git_sha, git_branch, ci_run_url)
                VALUES (?, ?, ?, ?, ?)
            """, (run_id, started_at, git_sha, git_branch, ci_run_url))
            conn.commit()

    @with_retry()
    def finish_run(self, run_id: str, finished_at: str, total: int, passed: int, failed: int, skipped: int):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE test_runs
                SET finished_at = ?, total_tests = ?, total_passed = ?, total_failed = ?, total_skipped = ?
                WHERE run_id = ?
            """, (finished_at, total, passed, failed, skipped, run_id))
            conn.commit()

    @with_retry()
    def save_error_cluster(self, cluster_hash: str, label: str, example_trace: str, run_id: str):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT cluster_hash, occurrence_count FROM error_clusters WHERE cluster_hash = ?", (cluster_hash,))
            row = cursor.fetchone()
            if row:
                cursor.execute("""
                    UPDATE error_clusters
                    SET last_seen_run = ?, occurrence_count = occurrence_count + 1
                    WHERE cluster_hash = ?
                """, (run_id, cluster_hash))
            else:
                cursor.execute("""
                    INSERT INTO error_clusters (cluster_hash, label, example_trace, first_seen_run, last_seen_run, occurrence_count)
                    VALUES (?, ?, ?, ?, ?, 1)
                """, (cluster_hash, label, example_trace, run_id, run_id))
            conn.commit()

    @with_retry()
    def record_result(self, run_id: str, test_id: str, outcome: str, duration_ms: int = None,
                      error_type: str = None, error_message: str = None, error_cluster_hash: str = None,
                      stdout_path: str = None, stderr_path: str = None,
                      screenshot_path: str = None, browser_log_path: str = None):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR IGNORE INTO test_results (
                    run_id, test_id, outcome, duration_ms, error_type, error_message,
                    error_cluster_hash, stdout_path, stderr_path, screenshot_path, browser_log_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (run_id, test_id, outcome, duration_ms, error_type, error_message,
                  error_cluster_hash, stdout_path, stderr_path, screenshot_path, browser_log_path))
            conn.commit()

    def get_historical_outcomes(self, test_id: str, limit: int = 20) -> List[str]:
        """
        Returns list of outcomes for a test ordered from oldest to newest within the limit window.
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT outcome FROM test_results
                WHERE test_id = ?
                ORDER BY id DESC
                LIMIT ?
            """, (test_id, limit))
            rows = cursor.fetchall()
            # Reverse so it's ordered from oldest to newest
            return [row["outcome"] for row in reversed(rows)]

    def get_all_test_ids(self) -> List[str]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT test_id FROM test_results")
            return [row["test_id"] for row in cursor.fetchall()]

    @with_retry()
    def update_flaky_metrics(self, test_id: str, window_size: int, flip_count: int,
                             flakiness_score: int, status: str, last_calculated_at: str):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO flaky_metrics (test_id, window_size, flip_count, flakiness_score, status, last_calculated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(test_id) DO UPDATE SET
                    window_size = excluded.window_size,
                    flip_count = excluded.flip_count,
                    flakiness_score = excluded.flakiness_score,
                    status = excluded.status,
                    last_calculated_at = excluded.last_calculated_at
            """, (test_id, window_size, flip_count, flakiness_score, status, last_calculated_at))
            conn.commit()

    def get_latest_run_id(self) -> Optional[str]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT run_id FROM test_runs ORDER BY started_at DESC LIMIT 1")
            row = cursor.fetchone()
            return row["run_id"] if row else None

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM test_runs WHERE run_id = ?", (run_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_run_results(self, run_id: str) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT r.*, c.label as cluster_label, c.example_trace as cluster_example_trace, f.flakiness_score, f.status as flaky_status
                FROM test_results r
                LEFT JOIN error_clusters c ON r.error_cluster_hash = c.cluster_hash
                LEFT JOIN flaky_metrics f ON r.test_id = f.test_id
                WHERE r.run_id = ?
            """, (run_id,))
            return [dict(row) for row in cursor.fetchall()]

    def get_error_clusters_summary(self, run_id: str) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT c.cluster_hash, c.label, c.example_trace, c.occurrence_count,
                       COUNT(r.id) as run_occurrence_count
                FROM error_clusters c
                JOIN test_results r ON c.cluster_hash = r.error_cluster_hash
                WHERE r.run_id = ?
                GROUP BY c.cluster_hash
            """, (run_id,))
            return [dict(row) for row in cursor.fetchall()]

    def get_flaky_metrics_all(self, threshold: int = 0) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM flaky_metrics
                WHERE flakiness_score >= ? OR status = 'flaky'
                ORDER BY flakiness_score DESC
            """, (threshold,))
            return [dict(row) for row in cursor.fetchall()]

    @with_retry()
    def prune_history(self, keep_runs: int = 100):
        """
        Prunes old test runs outside keep_runs limit, orphaned clusters, and corresponding artifact files.
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            # Find runs to delete
            cursor.execute("""
                SELECT run_id FROM test_runs
                ORDER BY started_at DESC
                LIMIT -1 OFFSET ?
            """, (keep_runs,))
            runs_to_delete = [row["run_id"] for row in cursor.fetchall()]

            if not runs_to_delete:
                return 0

            for run_id in runs_to_delete:
                # Delete artifact directory if exists
                artifact_dir = os.path.join("./.analyzer/artifacts", run_id)
                if os.path.exists(artifact_dir):
                    import shutil
                    shutil.rmtree(artifact_dir, ignore_errors=True)

                cursor.execute("DELETE FROM test_results WHERE run_id = ?", (run_id,))
                cursor.execute("DELETE FROM test_runs WHERE run_id = ?", (run_id,))

            # Delete orphaned clusters (occurrence_count <= 0 or not referenced)
            cursor.execute("""
                DELETE FROM error_clusters
                WHERE cluster_hash NOT IN (SELECT DISTINCT error_cluster_hash FROM test_results WHERE error_cluster_hash IS NOT NULL)
            """)

            conn.commit()
            return len(runs_to_delete)
