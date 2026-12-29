"""Packs the simulator for the website, which runs it in the visitor's browser.

    python frontend/build.py             write simulator.zip, before publishing
    python frontend/build.py --serve     open the website on this computer, always with the current simulator
"""
import argparse
import io
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent


def simulator_zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.write(SITE / "custom.py", "custom.py")
        for path in sorted([*(ROOT / "gsim").rglob("*"), *(ROOT / "teams").glob("*.toml")]):
            if path.suffix in (".py", ".json", ".toml"):
                archive.write(path, path.relative_to(ROOT))
    return buffer.getvalue()


class Handler(SimpleHTTPRequestHandler):
    """Serves the website, and packs the simulator again every time it is asked for."""
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}

    def do_GET(self):
        if self.path.partition("?")[0] == "/simulator.zip":
            return self.answer(simulator_zip(), "application/zip")
        super().do_GET()

    def answer(self, body, kind="text/html; charset=utf-8"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *arguments):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serve", action="store_true", help="open the website on this computer")
    parser.add_argument("--port", type=int, default=8000)
    options = parser.parse_args()
    if not options.serve:
        (SITE / "simulator.zip").write_bytes(simulator_zip())
        return
    server = ThreadingHTTPServer(("127.0.0.1", options.port), partial(Handler, directory=SITE))
    print(f"Open http://localhost:{options.port}/ (Ctrl+C stops it)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
