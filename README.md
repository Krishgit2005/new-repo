# Intelligent Test Failure Analyzer 🧠🔍

A production-grade Python tool and Pytest plugin designed to capture, cluster, and diagnose automated test failures across CI runs, detect flaky tests using historical execution metrics stored in SQLite, and generate interactive HTML failure dashboards with inline screenshots, logs, and tracebacks.

---

## Key Features

- **Automated Artifact Capture**: Captures browser screenshots, browser console logs, `stdout`, `stderr`, and exception tracebacks on Pytest & Selenium test failures.
- **Fingerprint Failure Clustering**: Normalizes volatile stack traces (stripping line numbers, memory addresses, timestamps, temp paths) while preserving diagnostic identity (Selenium locator strings, assertion structures, function names) to hash and cluster related failures.
- **Mathematical Flakiness Detection**: Evaluates status flip frequency ($\text{Pass} \leftrightarrow \text{Fail}$) combined with pass-rate variance over a rolling historical window ($N=20$) to score flakiness (0–100%).
- **SQLite Concurrency (WAL Mode)**: Built with SQLite Write-Ahead Logging (`PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;`) and exponential backoff write retries.
- **Interactive HTML Dashboard**: Generates a self-contained, responsive HTML dashboard with base64-inlined screenshots, failure cluster accordions, flakiness alerts, and client-side category/search filters.
- **Offline / Sandbox Ready**: Supports auto-driver resolution via Selenium Manager as well as custom offline binary paths via the `DRIVER_PATH` environment variable.
- **GitHub Actions CI Integration**: CI pipeline workflow (`.github/workflows/ci.yml`) to automatically execute test analysis and upload diagnostic report artifacts.

---

## Flakiness Detection Formula

To differentiate single-incident failures from chronic test instability, the analyzer uses a hybrid metric:

$$\text{flip\_ratio} = \frac{\text{flip\_count}}{\max(1, N - 1)}$$

$$p = \frac{\text{pass\_count}}{N}, \quad \text{variance\_term} = 4 \cdot p \cdot (1 - p)$$

$$\text{flakiness\_score} = \text{round}\left(100 \times \left(0.6 \cdot \text{flip\_ratio} + 0.4 \cdot \text{variance\_term}\right)\right)$$

### Classification Bands:
- **`insufficient_data`**: Fewer than 5 historical runs recorded.
- **`stable`** ($< 20\%$ score): Stable or single-incident failure.
- **`watch`** ($20\% - 49\%$ score): Moderate flip frequency; monitoring recommended.
- **`flaky`** ($\ge 50\%$ score): High alternation frequency (e.g. $98\%$ for alternating pass/fail).
- **Persistent Failure** ($0\%$ flakiness for $100\%$ fail rate): Consistently broken tests are routed to failure clusters rather than flagged as flaky.

---

## CLI Reference

### 1. Execute Tests & Record Run
```bash
python -m analyzer run --pytest-args "tests/" --flaky-window 20
```

### 2. Generate Interactive HTML Failure Dashboard
```bash
python -m analyzer report --out reports/failure_dashboard.html
```
*(Supports `--no-inline-assets` to copy artifacts alongside HTML instead of base64 inlining for extra-large runs)*

### 3. List Flaky Tests
```bash
python -m analyzer flaky list --threshold 50 --format table
```

### 4. Inspect Test History & Breakdown
```bash
python -m analyzer flaky show "tests/test_ui_login.py::test_flaky_login_service"
```

### 5. Prune Old Runs & Artifacts
```bash
python -m analyzer prune --keep-runs 100
```

---

## Directory Structure

```
├── .github/workflows/ci.yml    # GitHub Actions workflow configuration
├── analyzer/
│   ├── db.py                   # SQLite persistence, WAL connection, and retry decorator
│   ├── clustering.py           # Stack trace normalization and fingerprint hashing
│   ├── flakiness.py            # Mathematical flakiness scoring algorithm
│   ├── plugin.py               # Pytest plugin hooks and artifact capture
│   ├── dashboard.py            # Standalone HTML dashboard generator
│   ├── cli.py                  # CLI subcommands (run, report, flaky, prune)
│   └── __main__.py             # Package entrypoint
├── sample_app/
│   └── index.html              # Local web application for Selenium UI testing
├── tests/
│   ├── conftest.py             # Pytest configuration, server fixture, headless WebDriver
│   ├── test_ui_login.py        # Selenium UI test suite (passing, failing, flaky)
│   ├── test_checkout.py        # Selenium UI checkout tests (timeout, missing element, flaky)
│   ├── test_api_service.py     # API/Unit test suite (assertions, connection error, flaky)
│   └── analyzer_unit/          # Meta-unit tests verifying analyzer logic itself
├── pytest.ini                  # Pytest configuration file
├── requirements.txt            # Pinned dependency requirements
└── README.md                   # Project documentation
```

---

## Running Meta-Tests

Verify the core analyzer logic (normalization, hashing, flakiness math):

```bash
pytest tests/analyzer_unit/
```

---

## License

MIT License.
