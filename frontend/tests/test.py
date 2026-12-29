"""Open the website in a browser without a window and check every control: python frontend/tests/test.py

The own-artifacts page needs Pyodide from the internet. This downloads it once, checks it and hands it to the page,
so a bad connection skips those checks and doesn't fail them.
"""
import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from functools import partial
from http.client import HTTPException
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
sys.path[:0] = [str(SITE), str(SITE.parent)]
import build  # noqa: E402
import custom  # noqa: E402
from gsim.artifacts import ALLOWED_MAIN_STATS  # noqa: E402
from gsim.build import KQMS_ROLL  # noqa: E402

WORKER = (SITE / "worker.js").read_text()
VERSION = re.search(r'VERSION = "([\d.]+)"', WORKER)[1]
CDN = f"https://cdn.jsdelivr.net/pyodide/v{VERSION}/full/"
CACHE = Path(tempfile.gettempdir()) / f"pyodide-{VERSION}"
TRIED = ("yxs3c1", 1, 0)                           # the setup, weapon and set the browser simulates
REPORT_ERRORS = """<script>onerror = message => fetch("/outcome", {method: "POST", body: "FAIL " + message});
onunhandledrejection = event => onerror(event.reason);</script>"""


def download():
    """The Pyodide files by name, or None without a connection. A file with a wrong hash is an error."""
    files = {}
    for name, wanted in re.findall(r'"([\w.]+)": "sha384-([^"]+)"', WORKER):
        saved = CACHE / name
        try:
            body = saved.read_bytes() if saved.exists() else urllib.request.urlopen(CDN + name, timeout=20).read()
        except (OSError, HTTPException) as error:
            print(f"skip Pyodide couldn't be downloaded, so the own-artifacts page is only partly checked: {error}")
            return None
        if base64.b64encode(hashlib.sha384(body).digest()).decode() != wanted:
            sys.exit(f"FAIL {CDN + name} doesn't match the hash in worker.js")
        CACHE.mkdir(exist_ok=True)
        saved.write_bytes(body)
        files[name] = body
    return files


def facts(online):
    """What check.js compares the page with: the simulator's own lists, and DPS from Python here."""
    results = custom.read_results(SITE / "results.js")
    row = next(r for r in results["rows"] if (r["s"], r["w"], r["a"]) == TRIED)
    setup, totals, expected = results["setups"][row["s"]], [], []
    for number, each in enumerate(custom.fights(custom.prepare(setup, custom.own_row(results, row)), 40, setup["order"])):
        totals.append(sum(each))
        expected.append(sum(totals) / (number + 1))
    labels = {piece.title(): sorted(custom.LABELS[stat] for stat in stats) for piece, stats in ALLOWED_MAIN_STATS.items()}
    return {"online": online, "mains": labels, "rolls": {custom.LABELS[s]: v for s, v in KQMS_ROLL.items()},
            "tried": ".".join(map(str, TRIED)), "expected": expected}


class Handler(build.Handler):
    def do_GET(self):
        if self.path.startswith("/pyodide/") and self.path[9:] in (self.server.pyodide or {}):
            kind = {"wasm": "application/wasm", "mjs": "text/javascript"}.get(self.path.rpartition(".")[2], "application/zip")
            return self.answer(self.server.pyodide[self.path[9:]], kind)
        if self.path == "/worker.js":
            return self.answer(WORKER.replace("https://cdn.jsdelivr.net/pyodide/v${VERSION}/full/", "/pyodide/").encode(),
                               "text/javascript")
        if self.path != "/check":
            return super().do_GET()
        page = (SITE / "index.html").read_text().replace("<head>", "<head>" + REPORT_ERRORS).replace(
            "</body>", f"<script>const GSIM = {json.dumps(self.server.facts)};{(HERE / 'check.js').read_text()}</script></body>")
        self.answer(page.encode())

    def do_POST(self):
        self.server.outcome = self.server.outcome or self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.answer(b"")
        self.server.finished.set()


def browser_command(url, folder):
    for name in ("google-chrome", "chromium", "chromium-browser"):
        if path := shutil.which(name):
            return [path, "--headless", f"--user-data-dir={folder}", "--window-size=1100,900", url]
    if path := shutil.which("firefox"):
        return [path, "--headless", "--no-remote", "--profile", folder, "--width", "1100", "--height", "900", url]
    sys.exit("This needs Chrome, Chromium or Firefox")


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=SITE))
    server.outcome, server.finished, server.pyodide = "", threading.Event(), download()
    server.facts = facts(bool(server.pyodide))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        browser = subprocess.Popen(browser_command(f"http://127.0.0.1:{server.server_port}/check", folder),
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        server.finished.wait(120)
        browser.terminate()
        browser.wait()
    print(server.outcome or "FAIL The page didn't answer within 120 seconds")
    if not server.outcome or "FAIL" in server.outcome:
        sys.exit(1)


if __name__ == "__main__":
    main()
