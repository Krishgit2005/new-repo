import os
import sys
import time
import functools
import http.server
import socketserver
import threading
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

# Local HTTP Server for sample web app
SERVER_PORT = 8088

class QuietHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

@pytest.fixture(scope="session", autouse=True)
def local_web_server():
    app_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sample_app")
    handler = functools.partial(QuietHTTPRequestHandler, directory=app_dir)
    httpd = socketserver.TCPServer(("127.0.0.1", SERVER_PORT), handler)
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()
    yield f"http://127.0.0.1:{SERVER_PORT}/index.html"
    httpd.shutdown()

@pytest.fixture
def driver(request):
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1280,720")

    driver_path = os.environ.get("DRIVER_PATH")
    if driver_path:
        service = Service(executable_path=driver_path)
        driver_inst = webdriver.Chrome(service=service, options=options)
    else:
        # Default: Selenium Manager auto-resolution
        driver_inst = webdriver.Chrome(options=options)

    # Attach driver to pytest request item so plugin can access it on failure
    request.node._driver = driver_inst

    yield driver_inst

    try:
        driver_inst.quit()
    except Exception:
        pass
