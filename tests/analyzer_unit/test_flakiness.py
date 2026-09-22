import pytest
from analyzer.flakiness import calculate_flakiness

def test_flakiness_all_pass():
    outcomes = ["passed"] * 20
    res = calculate_flakiness(outcomes, window=20)
    assert res["flakiness_score"] == 0
    assert res["status"] == "stable"
    assert res["flip_count"] == 0

def test_flakiness_alternating():
    outcomes = ["passed", "failed"] * 10
    res = calculate_flakiness(outcomes, window=20)
    assert res["flakiness_score"] >= 90
    assert res["status"] == "flaky"
    assert res["flip_count"] == 19

def test_flakiness_single_incident():
    outcomes = ["passed"] * 19 + ["failed"]
    res = calculate_flakiness(outcomes, window=20)
    # 1 flip out of 19 flips max -> flip_ratio ~0.05
    # pass rate p = 19/20 = 0.95 -> variance_term = 4 * 0.95 * 0.05 = 0.19
    # score = round(100 * (0.6 * 0.05 + 0.4 * 0.19)) = round(100 * 0.106) = 11%
    assert res["flakiness_score"] <= 15
    assert res["status"] == "stable"
    assert res["flip_count"] == 1

def test_flakiness_all_fail():
    outcomes = ["failed"] * 20
    res = calculate_flakiness(outcomes, window=20)
    assert res["flakiness_score"] == 0
    assert res["status"] == "stable"
    assert res["flip_count"] == 0

def test_flakiness_insufficient_data():
    outcomes = ["passed", "failed", "passed"]
    res = calculate_flakiness(outcomes, window=20)
    assert res["status"] == "insufficient_data"
    assert res["flakiness_score"] == 0
