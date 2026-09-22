import os
import random
import pytest
from selenium.webdriver.common.by import By
from selenium.common.exceptions import NoSuchElementException

def test_successful_login(driver, local_web_server):
    driver.get(local_web_server)
    driver.find_element(By.ID, "username_input").send_keys("admin")
    driver.find_element(By.ID, "password_input").send_keys("secret123")
    driver.find_element(By.ID, "login_btn").click()
    msg = driver.find_element(By.ID, "message").text
    assert "Logged in successfully" in msg

def test_invalid_password(driver, local_web_server):
    driver.get(local_web_server)
    driver.find_element(By.ID, "username_input").send_keys("admin")
    driver.find_element(By.ID, "password_input").send_keys("wrongpass")
    driver.find_element(By.ID, "login_btn").click()
    msg = driver.find_element(By.ID, "message").text
    assert "Invalid credentials" in msg

def test_missing_submit_button(driver, local_web_server):
    driver.get(local_web_server)
    # Intentional failure: selector does not exist
    element = driver.find_element(By.CSS_SELECTOR, "#submit_btn_nonexistent")
    element.click()

def test_flaky_login_service(driver, local_web_server):
    driver.get(local_web_server)
    # Simulated flaky test using dynamic flip file counter
    flag_file = "./.analyzer/flaky_counter_login.txt"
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

    # Flips status every run: even val -> pass, odd val -> fail
    if val % 2 == 1:
        assert False, f"Flaky Login Service intermittent failure (Attempt #{val})"
    else:
        assert True
