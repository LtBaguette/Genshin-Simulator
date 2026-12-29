"""Open the website in a browser without a window and check every control: python frontend/tests/test.py"""
import shutil
import subprocess
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
SITE = HERE.parent
REPORT_ERRORS = '<script>onerror = message => fetch("/outcome", {method: "POST", body: "FAIL " + message});</script>'


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/check":
            return super().do_GET()
        page = (SITE / "index.html").read_text().replace("<head>", "<head>" + REPORT_ERRORS).replace(
            "</body>", f"<script>{(HERE / 'check.js').read_text()}</script></body>")
        self.answer(page.encode())

    def do_POST(self):
        self.server.outcome = self.server.outcome or self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.answer(b"")
        self.server.finished.set()

    def answer(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *arguments):
        pass


def browser_command(url, folder):
    for name in ("google-chrome", "chromium", "chromium-browser"):
        if path := shutil.which(name):
            return [path, "--headless", f"--user-data-dir={folder}", "--window-size=1100,900", url]
    if path := shutil.which("firefox"):
        return [path, "--headless", "--no-remote", "--profile", folder, "--width", "1100", "--height", "900", url]
    sys.exit("This needs Chrome, Chromium or Firefox")


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=SITE))
    server.outcome, server.finished = "", threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        browser = subprocess.Popen(browser_command(f"http://127.0.0.1:{server.server_port}/check", folder),
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        server.finished.wait(60)
        browser.terminate()
        browser.wait()
    print(server.outcome or "FAIL The page didn't answer within 60 seconds")
    if not server.outcome or "FAIL" in server.outcome:
        sys.exit(1)


if __name__ == "__main__":
    main()
