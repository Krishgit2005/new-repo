from typing import List, Dict, Any

def calculate_flakiness(outcomes: List[str], window: int = 20) -> Dict[str, Any]:
    """
    Calculates flakiness score and status based on historical outcomes window (oldest to newest).

    Formula:
      flip_ratio    = flip_count / max(1, max_possible_flips)
      p             = pass_count / len(outcomes)
      variance_term = 4 * p * (1 - p)
      score         = round(100 * (0.6 * flip_ratio + 0.4 * variance_term))

    Status:
      - insufficient_data (< 5 historical runs)
      - stable (score < 20)
      - watch (score 20-49)
      - flaky (score >= 50)
    """
    outcomes_window = outcomes[-window:] if len(outcomes) > window else outcomes
    n = len(outcomes_window)

    if n < 5:
        return {
            "window_size": n,
            "flip_count": 0,
            "flakiness_score": 0,
            "status": "insufficient_data"
        }

    # Normalize outcome strings to lower case
    norm_outcomes = [o.lower() for o in outcomes_window]

    # Calculate flip count
    flip_count = sum(1 for i in range(1, n) if norm_outcomes[i] != norm_outcomes[i-1])
    max_possible_flips = n - 1

    flip_ratio = flip_count / max(1, max_possible_flips)

    pass_count = sum(1 for o in norm_outcomes if o == 'passed')
    p = pass_count / n
    variance_term = 4 * p * (1 - p)

    flakiness_score = int(round(100 * (0.6 * flip_ratio + 0.4 * variance_term)))
    # Clamp score to [0, 100]
    flakiness_score = max(0, min(100, flakiness_score))

    if flakiness_score >= 50:
        status = "flaky"
    elif flakiness_score >= 20:
        status = "watch"
    else:
        status = "stable"

    return {
        "window_size": n,
        "flip_count": flip_count,
        "flakiness_score": flakiness_score,
        "status": status
    }
