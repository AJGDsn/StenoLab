"""Runs tests/web/viewer_test.html, which drives the iPad viewer in a real
browser, in headless Edge or Chrome and reports each of its checks."""
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import threading

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CANDIDATES = [
    os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
    os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
    os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
    shutil.which("chromium") or "", shutil.which("google-chrome") or "",
]
BROWSER = next((p for p in CANDIDATES if p and os.path.exists(p)), None)


class _Handler(http.server.SimpleHTTPRequestHandler):
    """Serves the repository and takes the page's results at POST /results."""
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(204)
        self.end_headers()
        if self.path == "/results":
            self.server.results = json.loads(body)
            self.server.finished.set()

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Handler, directory=ROOT))
    server.finished = threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/tests/web/viewer_test.html"
    profile = tmp_path_factory.mktemp("browser-profile")
    browser = subprocess.Popen(
        [BROWSER, "--headless=new", "--disable-gpu", "--no-first-run",
         f"--user-data-dir={profile}", url],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert server.finished.wait(120), "the test page did not finish"
    finally:
        browser.kill()
        browser.wait()
        server.shutdown()
    return server.results


def _names():
    with open(os.path.join(os.path.dirname(__file__), "viewer_test.html"), encoding="utf-8") as f:
        return re.findall(r'^  \["([^"]+)", async', f.read(), re.M)


@pytest.mark.skipif(BROWSER is None, reason="Edge or Chrome is not installed")
@pytest.mark.parametrize("name", _names())
def test_viewer(results, name):
    result = next((r for r in results if r["name"] == name), None)
    assert result is not None, f"{name} did not run"
    assert result["ok"], result.get("error")
