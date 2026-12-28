"""Updating, against a small pretend GitHub on this computer."""
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

from fischmacro import VERSION, update

HERE = Path(__file__).resolve().parents[1]
STUB = '''
import sys, time, pathlib
def create_window(*a, **k):
    class W: on_top = False
    return W()
def start(**k): pathlib.Path(__import__("os").environ["SEEN"]).open("a").write(__import__("fischmacro").VERSION + " " + " ".join(sys.argv[1:]) + "\\n")
'''


def folder(path, version, change=lambda files: None):
    """A copy of the app with another version number."""
    files = {p.relative_to(HERE).as_posix(): p.read_bytes() for top in ("fischmacro", "tests") for p in (HERE / top).rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    for name in ("main.py", "README.md", "requirements.txt", "Start Fisch Macro.bat"):
        files[name] = (HERE / name).read_bytes()
    files["fischmacro/__init__.py"] = f'APP_NAME = "Fisch Macro"\nVERSION = "{version}"\n'.encode()
    change(files)
    if path:
        for name, content in files.items():
            (path / name).parent.mkdir(parents=True, exist_ok=True)
            (path / name).write_bytes(content)
    return files


def zipped(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr("fisch-macro-main/" + name, content)
    return out.getvalue()


@pytest.fixture
def github():
    """github.files is what is on the page."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_): pass
        def do_GET(self):
            body = self.server.body(self.path)
            self.send_response(200 if body is not None else 404); self.end_headers(); self.wfile.write(body or b"")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.files, server.zip = {}, None
    server.body = lambda path: server.files.get("fischmacro/__init__.py") if path == "/newest" else server.zip or zipped(server.files) if path == "/zip" else None
    server.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


@pytest.fixture
def here(tmp_path, github, monkeypatch):
    folder(tmp_path, VERSION)
    monkeypatch.setattr(update, "ROOT", tmp_path)
    monkeypatch.setattr(update, "NEWEST", github.url + "/newest")
    monkeypatch.setattr(update, "DOWNLOAD", github.url + "/zip")
    return tmp_path


def snapshot(path):
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob("*") if p.is_file() and p.relative_to(path).parts[0] not in (".previous", ".installed.json")}


def test_only_a_higher_number_is_newer(here, github):
    for version, expected in ((VERSION, None), ("1.0.0", None), ("1.10.0", "1.10.0"), ("99.0", "99.0"), ("rubbish", None)):
        github.files = folder(None, version)
        assert update.newer() == expected
    (here / ".git").mkdir()
    assert update.newer() is None


def test_no_internet_is_no_problem(here, monkeypatch):
    monkeypatch.setattr(update, "NEWEST", "http://127.0.0.1:9/none")
    start = time.time()
    assert update.at_start() == (None, None) and time.time() - start < 6


def test_installs_and_can_go_back(here, github):
    mine = here / "fischmacro/modes/my_own.py"; mine.write_text("# mine")
    before = snapshot(here)
    github.files = folder(None, "99.0", lambda f: f.update({"fischmacro/extra.py": b"x = 1\n", "evil.exe": b"no", "README.md": b"new"}))
    assert update.at_start() == ("99.0", None)
    assert (here / "README.md").read_bytes() == b"new" and (here / "fischmacro/extra.py").exists() and mine.exists() and not (here / "evil.exe").exists()
    github.files = folder(None, "99.1")                     # this one no longer has extra.py
    assert update.at_start()[0] == "99.1" and not (here / "fischmacro/extra.py").exists() and mine.exists()
    assert update.restore(skip="99.1") and '99.0' in (here / "fischmacro/__init__.py").read_text() and (here / "fischmacro/extra.py").exists()
    assert update.newer() is None                            # 99.1 didn't work, so it isn't tried again
    github.files = folder(None, "99.2")
    assert update.newer() == "99.2" and set(before) <= set(snapshot(here))


@pytest.mark.parametrize("what", ["cut", "syntax", "missing", "outside"])
def test_a_bad_download_changes_nothing(here, github, what):
    before = snapshot(here)
    change = {"cut": lambda f: None, "syntax": lambda f: f.update({"fischmacro/app.py": b"def ("}), "missing": lambda f: f.pop("main.py"),
              "outside": lambda f: f.update({"fischmacro/../../evil.py": b"x"})}[what]
    github.files = folder(None, "99.0", change)
    if what == "cut":
        github.zip = zipped(github.files)[:90_000]
    version, note = update.at_start()
    assert version is None and "99.0" in note and snapshot(here) == before and not (here.parent / "evil.py").exists()


@pytest.mark.parametrize("broken", [False, True])
def test_the_whole_way(tmp_path, github, broken):
    """Starts the old app for real: it updates itself and opens the new version. A broken one is undone."""
    app, stub, seen = tmp_path / "app", tmp_path / "stub", tmp_path / "seen.txt"
    stub.mkdir(); (stub / "webview.py").write_text(STUB)

    def address(files):
        code = files["fischmacro/update.py"].decode()
        code = re.sub(r"^NEWEST = .*$", f'NEWEST = "{github.url}/newest"', code, flags=re.M)
        files["fischmacro/update.py"] = re.sub(r"^DOWNLOAD = .*$", f'DOWNLOAD = "{github.url}/zip"', code, flags=re.M).encode()
    folder(app, "1.9.0", address)

    def new(files):
        address(files)
        if broken:
            files["fischmacro/app.py"] = b"raise RuntimeError('oops')\n"
    github.files = folder(None, "99.0", new)
    env = {**os.environ, "PYTHONPATH": str(stub), "SEEN": str(seen), "FISCH_MACRO_HOME": str(tmp_path / "home")}
    run = lambda: subprocess.run([sys.executable, str(app / "main.py")], env=env, cwd=app, timeout=60, capture_output=True)

    def wait(lines):
        end = time.time() + 30
        while time.time() < end and (not seen.exists() or len(seen.read_text().splitlines()) < lines): time.sleep(0.1)
        return seen.read_text().splitlines()
    run()
    assert wait(1) == (["1.9.0 --no-update --failed"] if broken else ["99.0 --updated"])
    log = (tmp_path / "home/activity.log").read_text()
    assert ("didn't start on this PC" if broken else "Updated to version 99.0") in log
    run()
    assert wait(2)[1].strip() == ("1.9.0" if broken else "99.0")          # no loop, no second update

    shutil.rmtree(app); folder(app, "1.9.0", address)
    (tmp_path / "home/settings.json").write_text(json.dumps({"version": 2, "app": {"auto_update": False}}))
    run()
    assert wait(3)[2].strip() == "1.9.0"                                   # switched off
