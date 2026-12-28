"""Keeps the app up to date from its public GitHub page.

At every start: ask which version is newest, download it if it is newer, check it, keep a copy of the old files, swap.
Whatever goes wrong, the version that is already here stays usable. Uses only Python's standard library.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from . import VERSION

REPO = "ItzSkrics/fisch-macro"
NEWEST = f"https://raw.githubusercontent.com/{REPO}/main/fischmacro/__init__.py"
DOWNLOAD = f"https://github.com/{REPO}/archive/refs/heads/main.zip"
ROOT = Path(__file__).resolve().parents[1]
OURS = ("fischmacro", "tests", "main.py", "README.md", "CHANGELOG.md", "requirements.txt", "Start Fisch Macro.bat")
LIMIT = 30_000_000


class UpdateError(Exception):
    pass


def number(version):
    return tuple(int(n) for n in version.split("."))


def _read(url, timeout):
    request = urllib.request.Request(url, headers={"User-Agent": "FischMacro", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        data = reply.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise UpdateError("the download is far too big")
    return data


def _version(source):
    found = re.search(r'^VERSION = "(\d+(?:\.\d+){1,3})"', source, re.M)
    return found and found[1]


def possible():
    """Not in a git checkout, where files are edited by hand."""
    return not (ROOT / ".git").exists()


def newer(timeout=4):
    """The newest version when it is newer than this one, else None. No internet simply means None."""
    if not possible():
        return None
    try:
        latest = _version(_read(NEWEST, timeout).decode("utf-8", "replace"))
        if latest and number(latest) > number(VERSION) and latest != _skipped():
            return latest
    except (OSError, ValueError, UpdateError):
        pass
    return None


def _skipped():
    try:
        return (ROOT / ".skip-version").read_text("utf-8").strip()
    except OSError:
        return None


def _unpack(data):
    """The files of the download by their place in the app folder, after checking that they are complete and whole."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            files = {}
            for item in archive.infolist():
                parts = PurePosixPath(item.filename).parts[1:]        # GitHub puts everything in one folder
                if item.is_dir() or not parts or parts[0] not in OURS:
                    continue
                if any(p in ("..", "") or "\\" in p or ":" in p for p in parts):
                    raise UpdateError("the download has a file in a strange place")
                files["/".join(parts)] = archive.read(item)            # also checks that it arrived undamaged
    except (zipfile.BadZipFile, EOFError, RuntimeError) as e:
        raise UpdateError("the download was damaged") from e
    for needed in ("main.py", "requirements.txt", "fischmacro/__init__.py", "fischmacro/app.py", "fischmacro/web/index.html"):
        if needed not in files:
            raise UpdateError(f"{needed} is missing from the download")
    for name, content in files.items():
        if name.endswith(".py"):
            try:
                compile(content, name, "exec")
            except (SyntaxError, ValueError) as e:
                raise UpdateError(f"{name} in the new version is broken") from e
    return files


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".new")
    part.write_bytes(content)
    os.replace(part, path)


def install():
    """Downloads and installs the newest version. Returns its number, or None when it isn't newer after all."""
    files = _unpack(_read(DOWNLOAD, 30))
    version = _version(files["fischmacro/__init__.py"].decode("utf-8"))
    if not version or number(version) <= number(VERSION):
        return None
    needs = ROOT / "requirements.txt"
    if not needs.exists() or needs.read_bytes().split() != files["requirements.txt"].split():
        _packages(files["requirements.txt"])
    # What this version is made of, so files that a later one no longer has can go. Your own modes stay.
    record = ROOT / ".installed.json"
    try:
        before = [n for n in json.loads(record.read_text("utf-8")) if isinstance(n, str) and ".." not in n and n.split("/")[0] in OURS]
    except (OSError, ValueError):
        before = []
    old = ROOT / ".previous"
    shutil.rmtree(old, ignore_errors=True)
    for name in {*files, *before}:
        if (ROOT / name).is_file():
            (old / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, old / name)
    try:
        for name, content in files.items():
            _write(ROOT / name, content)
        for name in set(before) - set(files):
            (ROOT / name).unlink(missing_ok=True)
        _write(record, json.dumps(sorted(files)).encode())
    except OSError:
        restore()
        raise
    return version


def _packages(needs):
    path = ROOT / "requirements.new.txt"
    path.write_bytes(needs)
    python = Path(sys.executable)
    python = python.with_name("python.exe") if python.name.lower() == "pythonw.exe" else python
    try:
        done = subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(path)], cwd=ROOT,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if done.returncode:
            raise UpdateError("a package it needs couldn't be installed")
    except subprocess.TimeoutExpired as e:
        raise UpdateError("a package it needs took too long to install") from e
    finally:
        path.unlink(missing_ok=True)


def restore(skip=None):
    """Puts the previous version back. skip: a version that didn't work and must not be installed again."""
    old = ROOT / ".previous"
    if not (old / "main.py").is_file():
        return False
    for path in old.rglob("*"):
        if path.is_file():
            _write(ROOT / path.relative_to(old), path.read_bytes())
    if skip:
        (ROOT / ".skip-version").write_text(skip, "utf-8")
    return True


def at_start():
    """Returns (new version or None, a sentence for the activity list or None)."""
    latest = newer()
    if not latest:
        return None, None
    try:
        return install(), None
    except (OSError, UpdateError) as e:
        reason = str(e) if isinstance(e, UpdateError) else "the files couldn't be downloaded or replaced"
        return None, f"Version {latest} is out, but updating didn't work: {reason}. It tries again at the next start."


def start_again(*options):
    subprocess.Popen([sys.executable, str(ROOT / "main.py"), *options], cwd=ROOT)
