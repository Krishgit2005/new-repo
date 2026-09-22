import argparse
import sys
import os
import json
import pytest

from analyzer.db import DatabaseManager
from analyzer.flakiness import calculate_flakiness
from analyzer.dashboard import generate_dashboard
from analyzer.plugin import AnalyzerPlugin

def main():
    parser = argparse.ArgumentParser(prog="python -m analyzer", description="Intelligent Test Failure Analyzer CLI")
    parser.add_argument("--db", default="./.analyzer/analyzer.db", help="Path to SQLite database")

    subparsers = parser.add_subparsers(dest="subcommand", help="Available subcommands")

    # 1. run subcommand
    run_parser = subparsers.add_parser("run", help="Run pytest with failure analyzer plugin")
    run_parser.add_argument("--pytest-args", default="tests/", help="Arguments to pass to pytest (e.g. 'tests/')")
    run_parser.add_argument("--flaky-window", type=int, default=20, help="Window size for flakiness calculation")

    # 2. report subcommand
    report_parser = subparsers.add_parser("report", help="Generate HTML failure dashboard")
    report_parser.add_argument("--out", default="reports/failure_dashboard.html", help="Output HTML file path")
    report_parser.add_argument("--run-id", default=None, help="Test run ID (defaults to latest run)")
    report_parser.add_argument("--no-inline-assets", action="store_true", help="Do not inline assets as base64 URIs")

    # 3. flaky subcommand (list / show)
    flaky_parser = subparsers.add_parser("flaky", help="Flaky test management")
    flaky_subparsers = flaky_parser.add_subparsers(dest="flaky_cmd")

    flaky_list_parser = flaky_subparsers.add_parser("list", help="List flaky tests above threshold")
    flaky_list_parser.add_argument("--threshold", type=int, default=50, help="Flakiness score threshold (0-100)")
    flaky_list_parser.add_argument("--format", choices=["table", "json"], default="table", help="Output format")

    flaky_show_parser = flaky_subparsers.add_parser("show", help="Show history breakdown for a test")
    flaky_show_parser.add_argument("test_id", help="Full test nodeid")
    flaky_show_parser.add_argument("--window", type=int, default=20, help="Window size")

    # 4. prune subcommand
    prune_parser = subparsers.add_parser("prune", help="Prune old test runs and artifacts")
    prune_parser.add_argument("--keep-runs", type=int, default=100, help="Number of recent runs to keep")

    args = parser.parse_args()

    if not args.subcommand:
        parser.print_help()
        sys.exit(1)

    db_path = args.db

    if args.subcommand == "run":
        plugin = AnalyzerPlugin(db_path=db_path, flaky_window=args.flaky_window)
        pytest_args_list = args.pytest_args.split() if isinstance(args.pytest_args, str) else args.pytest_args
        ret_code = pytest.main(pytest_args_list, plugins=[plugin])
        print(f"\n[Analyzer] Execution finished with status code {ret_code}. Data stored in {db_path}")
        sys.exit(ret_code)

    elif args.subcommand == "report":
        out_path = generate_dashboard(
            db_path=db_path,
            run_id=args.run_id,
            output_path=args.out,
            inline_assets=not args.no_inline_assets
        )
        print(f"[Analyzer] HTML Failure Dashboard generated at: {os.path.abspath(out_path)}")

    elif args.subcommand == "flaky":
        db = DatabaseManager(db_path)
        if args.flaky_cmd == "list":
            metrics = db.get_flaky_metrics_all(threshold=args.threshold)
            if args.format == "json":
                print(json.dumps(metrics, indent=2))
            else:
                print(f"{'TEST ID':<65} | {'SCORE':<7} | {'STATUS':<15} | {'FLIPS'}")
                print("-" * 100)
                for m in metrics:
                    print(f"{m['test_id']:<65} | {m['flakiness_score']:<7}% | {m['status']:<15} | {m['flip_count']}/{m['window_size']}")
        elif args.flaky_cmd == "show":
            history = db.get_historical_outcomes(args.test_id, limit=args.window)
            res = calculate_flakiness(history, window=args.window)
            print(f"Test ID: {args.test_id}")
            print(f"Outcomes History (oldest->newest): {' -> '.join(history)}")
            print(f"Flakiness Score: {res['flakiness_score']}%")
            print(f"Status: {res['status']}")
            print(f"Flips: {res['flip_count']} / {res['window_size']}")

    elif args.subcommand == "prune":
        db = DatabaseManager(db_path)
        pruned_count = db.prune_history(keep_runs=args.keep_runs)
        print(f"[Analyzer] Successfully pruned {pruned_count} old test runs and associated disk artifacts.")

if __name__ == "__main__":
    main()
