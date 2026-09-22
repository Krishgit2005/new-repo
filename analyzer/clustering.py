import re
import hashlib
from typing import Tuple

def extract_raised_in_function(traceback_str: str) -> str:
    """
    Extracts the function/method name where the exception was raised (last frame in traceback).
    """
    if not traceback_str:
        return "unknown_func"
    lines = traceback_str.strip().splitlines()
    for line in reversed(lines):
        match = re.search(r'in\s+([A-Za-z0-9_]+)', line)
        if match:
            return match.group(1)
    return "unknown_func"

def normalize_traceback(traceback_str: str, error_type: str = "", error_message: str = "") -> str:
    """
    Normalizes stack traces and error messages according to strict rules:
    Stripped:
    - Absolute temp paths -> <TMPDIR>
    - Full file paths -> basename only
    - Line numbers (line 42, :42:) -> removed
    - Memory addresses (0x...) -> removed
    - Timestamps and durations -> removed
    - UUIDs / GUIDs -> <ID>

    Preserved:
    - Exception class name
    - Raised in function name
    - Selenium selector/locator strings in error messages
    """
    text = f"{error_type}: {error_message}\n{traceback_str}" if traceback_str else f"{error_type}: {error_message}"

    # 1. Temp dir paths
    text = re.sub(r'(?:[A-Za-z]:)?(?:\/|\\)[^\s:]*?(?:pytest-\d+|tmp[^\s:\/\\]*)', '<TMPDIR>', text, flags=re.IGNORECASE)

    # 2. Memory addresses: 0x7f8a1c...
    text = re.sub(r'0x[0-9a-fA-F]+', '', text)

    # 3. UUIDs / GUIDs
    text = re.sub(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}', '<ID>', text)

    # 4. ISO8601 Timestamps & durations (e.g. 2026-09-22T18:24:45, took 3.42s)
    text = re.sub(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?', '', text)
    text = re.sub(r'took\s+\d+(?:\.\d+)?s', '', text)

    # 5. File paths -> basename only (e.g., /path/to/test_x.py -> test_x.py)
    # Match unix or windows paths ending in .py
    def path_replacer(match):
        full_path = match.group(0)
        basename = full_path.replace('\\', '/').split('/')[-1]
        return basename

    text = re.sub(r'(?:[A-Za-z]:)?(?:\/|\\)[^\s:]+?\.py', path_replacer, text)

    # 6. Line numbers: line 42, :42:, line 123 in ...
    text = re.sub(r'line\s+\d+', '', text)
    text = re.sub(r':\d+:', ':', text)
    text = re.sub(r', line \d+,', ',', text)

    # Clean up excess spaces/newlines
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)

def compute_cluster_hash(error_type: str, raised_in_func: str, normalized_msg: str) -> str:
    """
    Computes cluster_hash = sha256(exception_type + "|" + raised_in_function + "|" + normalized_message)
    """
    key = f"{error_type}|{raised_in_func}|{normalized_msg}".encode('utf-8')
    return hashlib.sha256(key).hexdigest()

def get_heuristic_label(error_type: str, error_message: str) -> str:
    """
    Map error types and messages to display labels.
    """
    combined = f"{error_type} {error_message}".lower()
    if "nosuchelementexception" in combined or "unable to locate element" in combined:
        return "Element Not Found"
    elif "timeoutexception" in combined or "timed out" in combined:
        return "Timeout Exceeded"
    elif "assertionerror" in combined or "assert " in combined:
        return "Assertion Failure"
    elif "connectionrefusederror" in combined or "connectionerror" in combined or "connection refused" in combined:
        return "Connection Refused"
    elif "staleelementreferenceexception" in combined or "stale element" in combined:
        return "Stale Element"
    else:
        return "Uncategorized"

def categorize_failure(error_type: str, error_message: str, traceback_str: str) -> Tuple[str, str, str]:
    """
    Analyzes failure and returns (cluster_hash, heuristic_label, normalized_trace).
    """
    raised_in = extract_raised_in_function(traceback_str)
    norm_trace = normalize_traceback(traceback_str, error_type, error_message)
    cluster_hash = compute_cluster_hash(error_type or "UnknownError", raised_in, norm_trace)
    label = get_heuristic_label(error_type or "", error_message or "")
    return cluster_hash, label, norm_trace
