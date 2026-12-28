"""Starts Fisch Macro."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def edge_window(url, folder):
    """Fallback when pywebview isn't available: Microsoft Edge without browser controls."""
    places = [shutil.which("msedge")] + [Path(os.environ.get(v, "")) / "Microsoft/Edge/Application/msedge.exe"
                                         for v in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
    edge = next((str(p) for p in places if p and Path(p).is_file()), None)
    if not edge:
        raise SystemExit("Neither the app window nor Microsoft Edge could be opened. Run: pip install pywebview")
    subprocess.run([edge, f"--app={url}", f"--user-data-dir={folder / 'window'}", "--window-size=1240,820",
                    "--no-first-run", "--no-default-browser-check"])


def wants_updates():
    """Read straight from the settings file, before anything else of the app is loaded."""
    try:
        from fischmacro.config import config_dir
        return json.loads((config_dir() / "settings.json").read_text("utf-8"))["app"].get("auto_update", True) is not False
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return True


def main():
    if sys.platform == "win32":
        from fischmacro.windows import exact_clock, set_dpi_aware
        set_dpi_aware()
        exact_clock()
    from fischmacro import APP_NAME, VERSION, update
    updated, note = "--updated" in sys.argv, None
    if not updated and "--no-update" not in sys.argv and wants_updates():
        version, note = update.at_start()
        if version:
            return update.start_again("--updated")          # a new process, so nothing of the old version is left in it
    try:
        from fischmacro.app import FULL, App
        from fischmacro.server import serve
        app = App()
        _, url = serve(app)
    except Exception:
        if updated and update.restore(skip=VERSION):
            return update.start_again("--no-update", "--failed")
        raise
    if updated:
        app.log("success", f"Updated to version {VERSION}.")
    elif "--failed" in sys.argv:
        app.log("warning", "The newest version didn't start on this PC, so the one before was put back.")
    elif note:
        app.log("warning", note)
    app.watch_updates()
    try:
        try:
            import webview
        except ImportError:
            edge_window(url, app.config.path.parent)
        else:
            app.window = webview.create_window(APP_NAME, url, width=FULL[0], height=FULL[1], min_size=(340, 180),
                                               background_color="#0f1115", on_top=app.config.data["app"]["on_top"])
            webview.start(gui="edgechromium")
    finally:
        app.stop()                         # closing the window always releases the mouse
    if app.restart:
        update.start_again()


if __name__ == "__main__":
    main()
