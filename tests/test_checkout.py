import os
import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

def test_successful_checkout(driver, local_web_server):
    driver.get(local_web_server)
    driver.find_element(By.ID, "pay_now_btn").click()
    WebDriverWait(driver, 2).until(
        EC.text_to_be_present_in_element((By.ID, "checkout_msg"), "Payment Processed Successfully!")
    )

def test_checkout_timeout(driver, local_web_server):
    driver.get(local_web_server)
    # Timeout waiting for element that never appears
    WebDriverWait(driver, 0.5).until(
        EC.visibility_of_element_located((By.ID, "nonexistent_spinner"))
    )

def test_missing_payment_selector(driver, local_web_server):
    driver.get(local_web_server)
    driver.find_element(By.CSS_SELECTOR, "#payment_method_input")

def test_flaky_checkout_gateway(driver, local_web_server):
    flag_file = "./.analyzer/flaky_counter_checkout.txt"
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
        assert False, f"Gateway connection timeout intermittent flip (Count #{val})"
    else:
        assert True
