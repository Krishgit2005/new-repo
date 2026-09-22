import pytest
from analyzer.clustering import normalize_traceback, compute_cluster_hash, categorize_failure, extract_raised_in_function

def test_normalize_traceback_strips_volatile_tokens():
    raw_trace = """Traceback (most recent call last):
  File "/home/ci/runner/_work/tests/test_ui_login.py", line 42, in test_bad_password
    element = driver.find_element(By.CSS_SELECTOR, "#submit_btn")
  File "C:\\Users\\krish\\AppData\\Local\\Temp\\pytest-of-user\\pytest-123\\test.py", line 105, in find_element
    raise NoSuchElementException("Unable to locate element: #submit_btn", address=0x7f8a1c90)
took 3.42s at 2026-09-22T18:24:45Z
"""
    norm = normalize_traceback(raw_trace, "NoSuchElementException", "Unable to locate element: #submit_btn")

    # Assert volatile elements are stripped
    assert "/home/ci/runner" not in norm
    assert "line 42" not in norm
    assert "0x7f8a1c90" not in norm
    assert "took 3.42s" not in norm
    assert "2026-09-22T18:24:45Z" not in norm

    # Assert basenames and selectors are preserved
    assert "test_ui_login.py" in norm
    assert "#submit_btn" in norm
    assert "test_bad_password" in norm

def test_distinct_selectors_yield_different_clusters():
    trace1 = """File "test_ui.py", line 10, in test_login
    driver.find_element(By.CSS_SELECTOR, "#username_input")"""
    hash1, label1, _ = categorize_failure("NoSuchElementException", "Unable to locate element: #username_input", trace1)

    trace2 = """File "test_ui.py", line 10, in test_login
    driver.find_element(By.CSS_SELECTOR, "#password_input")"""
    hash2, label2, _ = categorize_failure("NoSuchElementException", "Unable to locate element: #password_input", trace2)

    assert hash1 != hash2, "Distinct selectors must produce different cluster hashes"
    assert label1 == "Element Not Found"
    assert label2 == "Element Not Found"

def test_extract_raised_in_function():
    trace = """  File "tests/test_checkout.py", line 88, in test_credit_card_pay
    assert payment_status == "SUCCESS" """
    func = extract_raised_in_function(trace)
    assert func == "test_credit_card_pay"
