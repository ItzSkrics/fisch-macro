"""Connects the interface to the app over a private local address (127.0.0.1 only, random port and key)."""
import json
import secrets
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .fishing import MacroError
from .png import png
from .schema import InvalidValue

WEB = Path(__file__).parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml"}
ALLOWED = {"boot", "state", "start", "practice", "update_now", "pause", "stop", "set_mode", "set_value", "set_app", "set_keybind", "reset",
           "copy_calibration", "save_profile", "load_profile", "delete_profile", "clear_log", "capture", "record", "mini", "check_picture", "set_look", "add_fish_picture", "delete_fish_picture", "rename_skin", "delete_skin"}


def serve(app, port=0, token=None):
    token = token or secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def reply(self, code, body, kind="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, default=float).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:")
            self.end_headers()
            self.wfile.write(body)

        def trusted(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            path = self.path.split("?")[0]
            if not self.trusted():
                return self.reply(403, {"error": "Forbidden"})
            if path == "/picture":
                if not secrets.compare_digest(self.headers.get("X-Key", ""), token):
                    return self.reply(403, {"error": "Forbidden"})
                picture = app.picture
                return self.reply(404, {"error": "No picture"}) if picture is None else self.reply(200, png(picture), "image/png")
            if path.startswith("/skin/"):
                if not secrets.compare_digest(self.headers.get("X-Key", ""), token):
                    return self.reply(403, {"error": "Forbidden"})
                strip = app.skin_picture(path[6:])
                return self.reply(404, {"error": "No picture"}) if strip is None else self.reply(200, png(strip), "image/png")
            if path.startswith("/fish/"):
                if not secrets.compare_digest(self.headers.get("X-Key", ""), token):
                    return self.reply(403, {"error": "Forbidden"})
                known = next((p["id"] for p in app.config.data["pictures"] if path == f"/fish/{p['id']}"), None)
                own = known and app.config.fish_folder / f"{known}.png"
                return self.reply(200, own.read_bytes(), "image/png") if own and own.is_file() else self.reply(404, {"error": "No picture"})
            file = (WEB / (path.lstrip("/") or "index.html")).resolve()
            if WEB.resolve() not in file.parents or not file.is_file():
                return self.reply(404, {"error": "Not found"})
            self.reply(200, file.read_bytes(), TYPES.get(file.suffix, "application/octet-stream"))

        def do_POST(self):
            body = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 3_000_000))
            if not self.trusted() or not secrets.compare_digest(self.headers.get("X-Key", ""), token):
                return self.reply(403, {"error": "Forbidden"})
            try:
                call = json.loads(body)
                if call["do"] not in ALLOWED:
                    raise InvalidValue("Unknown action.")
                self.reply(200, {"ok": getattr(app, call["do"])(**call.get("with", {}))})
            except (MacroError, InvalidValue) as e:
                self.reply(200, {"error": str(e)})
            except OSError as e:
                self.reply(200, {"error": f"Couldn't save your settings: {e.strerror or e}"})
            except Exception as e:
                traceback.print_exc()
                self.reply(200, {"error": f"Unexpected problem: {type(e).__name__}: {e}"})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/#{token}"
