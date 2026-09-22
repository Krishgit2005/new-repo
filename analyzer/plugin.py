import os
import sys
import uuid
import datetime
import logging
import pytest
from typing import Dict, Any, Optional

from analyzer.db import DatabaseManager
from analyzer.clustering import categorize_failure
from analyzer.flakiness import calculate_flakiness

logger = logging.getLogger("analyzer.plugin")

class AnalyzerPlugin:
    def __init__(self, db_path: str = "./.analyzer/analyzer.db", flaky_window: int = 20):
        self.db = DatabaseManager(db_path)
        self.flaky_window = flaky_window
        self.run_id = str(uuid.uuid4())
        self.started_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.artifacts_dir = os.path.join("./.analyzer/artifacts", self.run_id)
        self.stats = {"total": 0, "passed": 0, "failed": 0, "skipped": 0}

    def pytest_sessionstart(self, session):
        git_sha = os.environ.get("GITHUB_SHA") or os.environ.get("GIT_SHA")
        git_branch = os.environ.get("GITHUB_REF_NAME") or os.environ.get("GIT_BRANCH")
        ci_run_url = os.environ.get("CI_RUN_URL")
        if not ci_run_url and os.environ.get("GITHUB_RUN_ID"):
            server_url = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
            repo = os.environ.get("GITHUB_REPOSITORY", "")
            run_id = os.environ.get("GITHUB_RUN_ID", "")
            ci_run_url = f"{server_url}/{repo}/actions/runs/{run_id}"

        self.db.record_run(
            run_id=self.run_id,
            started_at=self.started_at,
            git_sha=git_sha,
            git_branch=git_branch,
            ci_run_url=ci_run_url
        )

    @pytest.hookimpl(tryfirst=True, hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        outcome = yield
        report = outcome.get_result()

        # We process 'call' phase, or 'setup' phase if setup failed
        if report.when == "call" or (report.when == "setup" and report.failed):
            self._process_test_report(item, report)

    def _process_test_report(self, item, report):
        test_id = item.nodeid
        self.stats["total"] += 1

        duration_ms = int(report.duration * 1000) if hasattr(report, "duration") else 0
        stdout_text = ""
        stderr_text = ""
        for section in getattr(report, "sections", []):
            name, content = section
            if "stdout" in name:
                stdout_text += content + "\n"
            elif "stderr" in name:
                stderr_text += content + "\n"

        if report.passed:
            self.stats["passed"] += 1
            outcome = "passed"
            error_type = None
            error_message = None
            cluster_hash = None
            screenshot_path = None
            browser_log_path = None
            stdout_path = None
            stderr_path = None
        elif report.skipped:
            self.stats["skipped"] += 1
            outcome = "skipped"
            error_type = None
            error_message = None
            cluster_hash = None
            screenshot_path = None
            browser_log_path = None
            stdout_path = None
            stderr_path = None
        else: # failed / error
            self.stats["failed"] += 1
            outcome = "failed"

            longrepr = str(report.longrepr) if report.longrepr else ""
            error_type = report.longreprrepr.reprcrash.message if hasattr(report, "longreprrepr") and hasattr(report.longreprrepr, "reprcrash") else ""
            if not error_type:
                exc_info = getattr(report, "excinfo", None)
                if exc_info:
                    error_type = exc_info.typename
                    error_message = str(exc_info.value)
                else:
                    error_type = "TestFailure"
                    error_message = longrepr.splitlines()[-1] if longrepr else "Test failed"
            else:
                error_message = error_type
                error_type = getattr(getattr(report, "excinfo", None), "typename", "TestFailure")

            cluster_hash, label, norm_trace = categorize_failure(error_type, error_message, longrepr)
            self.db.save_error_cluster(cluster_hash, label, norm_trace, self.run_id)

            # Capture artifacts to `./.analyzer/artifacts/<run_id>/<safe_test_id>/`
            safe_test_id = re_sub_filename(test_id)
            test_artifact_dir = os.path.join(self.artifacts_dir, safe_test_id)
            os.makedirs(test_artifact_dir, exist_ok=True)

            stdout_path = None
            if stdout_text.strip():
                stdout_path = os.path.join(test_artifact_dir, "stdout.log")
                with open(stdout_path, "w", encoding="utf-8") as f:
                    f.write(stdout_text)

            stderr_path = None
            if stderr_text.strip():
                stderr_path = os.path.join(test_artifact_dir, "stderr.log")
                with open(stderr_path, "w", encoding="utf-8") as f:
                    f.write(stderr_text)

            screenshot_path = None
            browser_log_path = None

            # Attempt to capture Selenium driver artifacts if available
            driver = getattr(item, "_driver", None) or self._find_driver_in_funcargs(item)
            if driver:
                try:
                    scr_file = os.path.join(test_artifact_dir, "screenshot.png")
                    driver.save_screenshot(scr_file)
                    screenshot_path = scr_file
                except Exception as e:
                    logger.warning(f"Failed to capture screenshot for {test_id}: {e}")

                try:
                    b_logs = driver.get_log("browser")
                    if b_logs:
                        blog_file = os.path.join(test_artifact_dir, "browser.log")
                        with open(blog_file, "w", encoding="utf-8") as f:
                            for log_entry in b_logs:
                                f.write(f"[{log_entry.get('timestamp')}] {log_entry.get('level')}: {log_entry.get('message')}\n")
                        browser_log_path = blog_file
                except Exception as e:
                    pass

        # Record result in database
        self.db.record_result(
            run_id=self.run_id,
            test_id=test_id,
            outcome=outcome,
            duration_ms=duration_ms,
            error_type=error_type,
            error_message=error_message,
            error_cluster_hash=cluster_hash,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
            screenshot_path=screenshot_path,
            browser_log_path=browser_log_path
        )

    def _find_driver_in_funcargs(self, item):
        if hasattr(item, "funcargs"):
            for arg_val in item.funcargs.values():
                if hasattr(arg_val, "save_screenshot") and hasattr(arg_val, "get_log"):
                    return arg_val
        return None

    def pytest_sessionfinish(self, session, exitstatus):
        finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.db.finish_run(
            run_id=self.run_id,
            finished_at=finished_at,
            total=self.stats["total"],
            passed=self.stats["passed"],
            failed=self.stats["failed"],
            skipped=self.stats["skipped"]
        )

        # Update flakiness metrics for all tests in DB
        all_test_ids = self.db.get_all_test_ids()
        now_str = finished_at
        for tid in all_test_ids:
            history = self.db.get_historical_outcomes(tid, limit=self.flaky_window)
            res = calculate_flakiness(history, window=self.flaky_window)
            self.db.update_flaky_metrics(
                test_id=tid,
                window_size=res["window_size"],
                flip_count=res["flip_count"],
                flakiness_score=res["flakiness_score"],
                status=res["status"],
                last_calculated_at=now_str
            )

def re_sub_filename(s: str) -> str:
    import re
    return re.sub(r'[^a-zA-Z0-9_\-.]', '_', s)
