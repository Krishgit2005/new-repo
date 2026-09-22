import os
import pytest

def test_api_healthcheck():
    response = {"status": 200, "service": "online"}
    assert response["status"] == 200

def test_user_profile_assertion():
    user = {"id": 101, "name": "Alice", "role": "guest"}
    # Intentional failure: assertion error
    assert user["role"] == "admin", "User role must be admin for privileged access"

def test_database_connection_refused():
    # Intentional failure: connection refused
    raise ConnectionRefusedError("Connection refused: Unable to connect to DB at 10.0.0.5:5432")

def test_flaky_rate_limiter():
    flag_file = "./.analyzer/flaky_counter_api.txt"
    os.makedirs("./.analyzer", exist_ok=True)

    val = 0
    if os.path.exists(flag_file):
        try:
            with open(flag_file, "r") as f:
                val = int(f.read().strip())
        except Exception:
            val = 0

    val += 1
    with open(flag_file, "w") as f:
        f.write(str(val))

    if val % 2 == 1:
        assert False, f"429 Too Many Requests: Rate limiter threshold exceeded (Attempt #{val})"
    else:
        assert True
