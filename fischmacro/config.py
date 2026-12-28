"""Settings on disk. Every change is saved at once; each mode keeps its own values and profiles."""
import copy
import json
import os
import re
import secrets
import sys
import threading
import time
from pathlib import Path

import numpy as np

from . import autotune
from .engine import Memory
from .keys import HOTKEY_BLOCKED, VK
from .locate import Layout
from .schema import InvalidValue, Setting as S
from .targets import Tracker
from .wardrobe import KNOWN, MOST_SKINS, OWN, how_read, same_skin

APP_SETTINGS = [
    S("perfect_cast", "Always perfect cast", "Watches the cast meter next to your character and lets go when the white bar is in the green. Replaces Cast hold time in every mode.",
      "toggle", False, "Casting"),
    S("stream_deck", "Stream Deck keys", "Listens to F13, F14 and F15 as start, pause and stop. No keyboard has these keys, so nothing else presses them.",
      "toggle", True, "Stream Deck"),
    S("auto_update", "Update by itself", "Gets the newest version from GitHub every time you start the app.",
      "toggle", True, "Updates"),
    S("focus_roblox", "Switch to Roblox on start", "Brings the game to the front when you press Start. If Windows refuses, click into Roblox yourself.",
      "toggle", True, "Running"),
    S("auto_resume", "Resume when Roblox is back", "The macro always pauses when Roblox loses focus. With this on it carries on by itself once you return.",
      "toggle", True, "Running"),
    S("start_delay", "Start delay", "Countdown before the first cast, so you can get in position.",
      "number", 2, "Running", 0, 15, 1, "s"),
    S("session_limit", "Session limit", "Stops the macro after this long. 0 means no limit.",
      "number", 0, "Running", 0, 720, 5, "min"),
    S("confirm_switch", "Ask before stopping to switch mode", "Switching mode stops a running macro. Turn off to switch without being asked.",
      "toggle", True, "Interface"),
    S("toasts", "Pop-up notifications", "Shows messages in the corner. Everything is also listed in Activity.",
      "toggle", True, "Interface"),
    S("sound", "Sound on error", "Plays a short tone when the macro stops because of a problem.",
      "toggle", True, "Interface"),
    S("reduce_motion", "Reduce motion", "Turns off transitions and animated movement.",
      "toggle", False, "Interface"),
    S("on_top", "Keep window on top", "Keeps this window above the game.",
      "toggle", False, "Interface"),
]
KEYBINDS = [
    {"key": "start", "label": "Start or resume", "help": "Starts the active mode, or resumes it when paused.", "default": "F6"},
    {"key": "pause", "label": "Pause or resume", "help": "Lets go of the mouse and waits.", "default": "F7"},
    {"key": "stop", "label": "Emergency stop", "help": "Ends the run and releases the mouse at once. Always needs a key.", "default": "F8"},
    {"key": "capture", "label": "Take calibration picture", "help": "Captures the game for Calibration. Press it while the reel bar is on screen.", "default": "F4"},
]

# Fixed keys for a Stream Deck. Its Hotkey action can send them, and neither Roblox nor a keyboard uses them.
DECK = {"start": "F13", "pause": "F14", "stop": "F15"}


def config_dir():
    if os.environ.get("FISCH_MACRO_HOME"):
        return Path(os.environ["FISCH_MACRO_HOME"])
    base = os.environ.get("APPDATA") if sys.platform == "win32" else os.path.expanduser("~/.config")
    return Path(base) / "FischMacro"


COLOURS = ("accent", "base", "water", "bar")
MOST_FISH, MOST_PICTURES, MOST_SWIMMERS = 14, 60, 40


# Casting and shaking work the same with every rod, so these count for all modes at once.
EVERYWHERE = ("cast_hold", "cast_settle", "recast_delay", "shake_method", "shake_interval", "max_failed", "requip", "rod_slot")


def clean_look(look, pictures):
    """How the app looks: colours that replace the usual ones, and the fish in the water."""
    if not isinstance(look, dict):
        raise InvalidValue("That look can't be used.")
    known = {p["id"] for p in pictures}
    colour = lambda v: v.lower() if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) else None
    fish_id = lambda v: v if isinstance(v, str) and (v[4:] in known if v.startswith("pic:") else re.fullmatch(r"[a-z_]{2,30}", v)) else None
    number = lambda v, low, high, usual: min(high, max(low, v)) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else usual
    fish, left = [], MOST_SWIMMERS          # more would take power away from the game
    for f in look.get("fish") if isinstance(look.get("fish"), list) else []:
        if isinstance(f, dict) and fish_id(f.get("id")) and len(fish) < MOST_FISH and left > 0:
            count = min(left, int(number(f.get("count"), 1, 10, 1)))
            left -= count
            fish.append({"id": f["id"], "count": count, "size": round(float(number(f.get("size"), 0.4, 3, 1)), 2),
                         "colour": colour(f.get("colour")), "flip": f.get("flip") is True})
    return {**{k: colour(look.get(k)) for k in COLOURS}, "fish": fish, "hooked": fish_id(look.get("hooked")),
            "shadows": look.get("shadows") is not False, "everywhere": look.get("everywhere") is True}


class Config:
    def __init__(self, modes, folder=None):
        self.modes = modes
        self.path = Path(folder or config_dir()) / "settings.json"
        self.fish_folder = self.path.parent / "fish"      # pictures of fish the user added
        self.lock = threading.RLock()
        self.notice = None                 # something to tell the user after loading
        self.data = self._load()

    # --- loading and saving ------------------------------------------------------------
    def _fresh(self):
        return {"version": 4, "active_mode": next(iter(self.modes)),
                "app": {s.key: s.default for s in APP_SETTINGS},
                "keybinds": {k["key"]: k["default"] for k in KEYBINDS},
                "learned": {}, "totals": {"caught": 0, "lost": 0},
                "look": clean_look({}, []), "pictures": [], "skins": [],
                "modes": {i: {"values": m.defaults(), "profiles": {}, "profile": None} for i, m in self.modes.items()}}

    def _load(self):
        data = self._fresh()
        try:
            saved = json.loads(self.path.read_text("utf-8"))
            if not isinstance(saved, dict):
                raise ValueError
        except FileNotFoundError:
            return data
        except (OSError, ValueError):
            backup = self.path.with_name(f"settings.damaged-{int(time.time())}.json")
            try:
                self.path.replace(backup)
                self.notice = f"The settings file was damaged, so defaults were loaded. The old file is kept as {backup.name}."
            except OSError:
                self.notice = "The settings file could not be read, so defaults were loaded."
            return data

        if saved.get("version", 1) < 2:
            self._upgrade_from_1(saved)
        if saved.get("version", 1) < 4:
            self._upgrade_from_3(saved)

        skipped = []
        section = lambda parent, key: parent.get(key) if isinstance(parent.get(key), dict) else {}

        def merge(into, source, definitions):
            for key, value in source.items():
                if key in definitions:
                    try:
                        into[key] = definitions[key].clean(value)
                    except InvalidValue:
                        skipped.append(definitions[key].label)

        merge(data["app"], section(saved, "app"), {s.key: s for s in APP_SETTINGS})
        binds = section(saved, "keybinds")
        merged = {k: binds.get(k, v) for k, v in data["keybinds"].items()}
        used = [v for v in merged.values() if v]
        if all(v is None or (v in VK and v not in HOTKEY_BLOCKED) for v in merged.values()) and len(set(used)) == len(used) and merged["stop"]:
            data["keybinds"] = merged
        else:
            skipped.append("Keybinds")
        for mode_id, mode in self.modes.items():
            stored = section(section(saved, "modes"), mode_id)
            slot, definitions = data["modes"][mode_id], mode.definitions()
            merge(slot["values"], section(stored, "values"), definitions)
            for name, values in section(stored, "profiles").items():
                if isinstance(values, dict):
                    slot["profiles"][name] = mode.defaults()
                    merge(slot["profiles"][name], values, definitions)
            if stored.get("profile") in slot["profiles"]:
                slot["profile"] = stored["profile"]
        for p in saved.get("pictures") if isinstance(saved.get("pictures"), list) else []:
            if isinstance(p, dict) and re.fullmatch(r"[0-9a-f]{12}", str(p.get("id"))) and (self.fish_folder / f"{p['id']}.png").is_file():
                data["pictures"].append({"id": p["id"], "name": str(p.get("name") or "My fish")[:40]})
        data["look"] = clean_look(section(saved, "look"), data["pictures"])
        for k in saved.get("skins") if isinstance(saved.get("skins"), list) else []:
            if isinstance(k, dict) and OWN.fullmatch(str(k.get("id"))) and k.get("how") in ("shape", "colours", "pattern", "plate") and self._skin_file(k["id"]).is_file():
                data["skins"].append({"id": k["id"], "name": str(k.get("name") or "My skin")[:40], "how": k["how"]})
        kept_skins = {k["id"] for k in data["skins"]} | {k[0] for k in KNOWN}
        for slot in data["modes"].values():
            for values in (slot["values"], *slot["profiles"].values()):
                if values.get("skin", "auto") not in kept_skins:
                    values["skin"] = "auto"
        for key, value in section(saved, "totals").items():
            if key in data["totals"] and isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                data["totals"][key] = value
        for key, stored in section(saved, "learned").items():
            if not isinstance(stored, dict):
                continue
            if key == "cast":
                number = lambda v, lo, hi: isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi
                kept = {k: stored[k] for k, lo, hi in (("time", 0, 8), ("period", 0.4, 4)) if number(stored.get(k), lo, hi)}
                rows = stored.get("seen") if isinstance(stored.get("seen"), list) else []
                kept["seen"] = [r for r in rows if isinstance(r, list) and len(r) == 3 and all(number(v, -1, 2) for v in r)][-12:]
                if "period" in kept:           # older versions measured something else
                    data["learned"]["cast"] = kept
                continue
            definitions = next(iter(self.modes.values())).definitions() if key == "shared" else self.modes[key].definitions() if key in self.modes else {}
            if key == "shared":
                for mode in self.modes.values():
                    definitions = {**definitions, **{d.key: d for d in mode.regions}}
            kept = {}
            for name, value in stored.items():
                if name in autotune.DEFAULTS:
                    if autotune.clean({name: value})[name] == value:
                        kept[name] = value
                elif name == "targets" and isinstance(value, dict):
                    tracker = Tracker()        # takes only what makes sense
                    tracker.recall(value)
                    kept[name] = tracker.memory()
                elif name == "more" and isinstance(value, list):
                    kept[name] = [v for v in value if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v)][:8]
                elif name == "looks" and isinstance(value, int) and 0 <= value < 100:
                    kept[name] = value
                elif name in definitions:
                    try:
                        kept[name] = definitions[name].clean(value)
                    except InvalidValue:
                        pass                   # it will simply be learned again
            if kept:
                data["learned"][key] = kept
        if saved.get("active_mode") in self.modes:
            data["active_mode"] = saved["active_mode"]
        if saved.get("version", 1) < 3:
            self._share(data)
        if skipped:
            self.notice = "Some saved values weren't valid and were reset: " + ", ".join(sorted(set(skipped))) + "."
        return data

    def _share(self, data):
        """Until version 3 each mode had casting settings of its own, so a working setup in one didn't help the others."""
        order = [data["active_mode"], *self.modes]
        for key in EVERYWHERE:
            usual = {m: self.modes[m].defaults().get(key) for m in self.modes}
            changed = next((data["modes"][m]["values"][key] for m in order if data["modes"][m]["values"].get(key) != usual[m]), None)
            if changed is not None:
                for m in self.modes:
                    if data["modes"][m]["values"].get(key) == usual[m]:
                        data["modes"][m]["values"][key] = changed

    @staticmethod
    def _upgrade_from_3(saved):
        """Notes and items used to be looked for from halfway down only, and white names could pass for items."""
        part = lambda d, key: d.get(key) if isinstance(d, dict) and isinstance(d.get(key), dict) else {}
        for slot in part(saved, "modes").values():
            for values in (part(slot, "values"), *part(slot, "profiles").values()):
                if not isinstance(values, dict):
                    continue
                if values.get("notes_area") == [0.3010, 0.4500, 0.6990, 0.8360]:
                    del values["notes_area"]
                if values.get("note_priority") == "fish":
                    values["reach"] = "fish"
        part(part(saved, "learned"), "shared").pop("notes_area", None)
        reel = part(part(saved, "learned"), "shared").get("reel")
        if isinstance(reel, list) and len(reel) == 4 and all(isinstance(v, (int, float)) for v in reel):
            saved["learned"]["shared"]["notes_area"] = Layout(reel, None, None).values()["notes_area"]
        for key, stored in part(saved, "learned").items():
            if key != "shared" and isinstance(stored, dict):
                for name in ("item", "item_alt", "mark", "note"):         # learned again within one catch, and more carefully
                    stored.pop(name, None)

    @staticmethod
    def _upgrade_from_1(saved):
        """Version 1 shipped a wrong bar colour and used F9, which opens Roblox's console.
        Only values still at those old defaults are dropped, so the new defaults take over."""
        binds = saved.get("keybinds")
        if isinstance(binds, dict) and binds.get("capture") == "F9":
            taken = {v for k, v in binds.items() if k != "capture"}
            binds["capture"] = next(k for k in ("F4", "F3", "F2", "F5") if k not in taken)
        modes = saved.get("modes") if isinstance(saved.get("modes"), dict) else {}
        for slot in modes.values():
            if not isinstance(slot, dict):
                continue
            profiles = slot.get("profiles") if isinstance(slot.get("profiles"), dict) else {}
            for values in (slot.get("values"), *profiles.values()):
                if isinstance(values, dict):
                    for key, old in {"bar": "#FFFFFF", "tolerance": 12, "reel": [0.3016, 0.8425, 0.6984, 0.8685],
                                     "notes_area": [0.3016, 0.45, 0.6984, 0.838]}.items():
                        if values.get(key) == old:
                            del values[key]

    def save(self):
        with self.lock:
            text = json.dumps(self.data, indent=2)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(text, "utf-8")
            temp.replace(self.path)        # never leaves a half-written file behind

    # --- reading -----------------------------------------------------------------------
    @property
    def active(self):
        return self.modes[self.data["active_mode"]]

    def values(self, mode_id):
        return self.data["modes"][mode_id]["values"]

    def snapshot(self):
        with self.lock:
            out = copy.deepcopy(self.data)
        for mode_id, slot in out["modes"].items():
            slot["effective"] = self.apply(slot["values"], mode_id)
            slot["profile_changed"] = bool(slot["profile"]) and slot["profiles"][slot["profile"]] != slot["values"]
            slot["profiles"] = sorted(slot["profiles"], key=str.lower)
        return out

    # --- skins it has met, or that were chosen -----------------------------------------
    def _skin_file(self, name):
        return self.path.parent / "skins" / f"{name}.npy"

    def skin_strip(self, name):
        """The kept picture of a skin, or None. Never trusted blindly: it is a file."""
        try:
            strip = np.load(self._skin_file(name), allow_pickle=False)
        except (OSError, ValueError):
            return None
        ok = strip.ndim == 3 and strip.shape[2] == 3 and strip.dtype == np.uint8 and 6 <= strip.shape[0] <= 400 and 100 <= strip.shape[1] <= 8000
        return strip if ok else None

    def skin(self, name):
        entry = next((s for s in self.data["skins"] if s["id"] == name), None)
        strip = self.skin_strip(name) if entry else None
        return None if strip is None else (strip, entry["how"])

    def keep_skin(self, strip, look):
        how = how_read(look)
        with self.lock:
            if how is None or len(self.data["skins"]) >= MOST_SKINS:
                return None
            for s in self.data["skins"]:
                old = self.skin_strip(s["id"])
                if old is not None and same_skin(strip, old):
                    return None
            taken = {s["name"] for s in self.data["skins"]}
            name = next(f"My skin {i}" for i in range(1, 99) if f"My skin {i}" not in taken)
            entry = {"id": f"own_{secrets.token_hex(4)}", "name": name, "how": how}
            try:
                self._skin_file(entry["id"]).parent.mkdir(parents=True, exist_ok=True)
                np.save(self._skin_file(entry["id"]), strip, allow_pickle=False)
                self.data["skins"] = [*self.data["skins"], entry]
                self.save()
            except OSError:
                return None                # a full disk must never stop the fishing
            return entry

    def rename_skin(self, name, text):
        text = " ".join(str(text).split())[:40]
        if not text:
            raise InvalidValue("Give the skin a name.")
        with self.lock:
            if not any(s["id"] == name for s in self.data["skins"]):
                raise InvalidValue("That skin doesn't exist any more.")
            self.data["skins"] = [{**s, "name": text} if s["id"] == name else s for s in self.data["skins"]]
            self.save()

    def delete_skin(self, name):
        with self.lock:
            self.data["skins"] = [s for s in self.data["skins"] if s["id"] != name]
            for slot in self.data["modes"].values():
                for values in (slot["values"], *slot["profiles"].values()):
                    if values.get("skin") == name:
                        values["skin"] = "auto"
            self.save()
            if OWN.fullmatch(str(name)):
                self._skin_file(name).unlink(missing_ok=True)

    # --- what the macro learned (same methods as engine.Memory) -------------------------
    def learned(self, key):
        return self.data["learned"].get(key, {})

    def learn(self, key, values):
        with self.lock:
            self.data["learned"] = {**self.data["learned"], key: {**self.learned(key), **values}}
            self.save()

    def count(self, landed):
        with self.lock:
            key = "caught" if landed else "lost"
            self.data["totals"] = {**self.data["totals"], key: self.data["totals"][key] + 1}
            self.save()

    def forget(self, key, names):
        with self.lock:
            left = {k: v for k, v in self.learned(key).items() if k not in names}
            self.data["learned"] = {**self.data["learned"], key: left}
            self.save()

    def apply(self, values, mode_id):
        return Memory.apply(self, values, mode_id)

    def effective(self, mode_id):
        """The settings the macro really uses: yours, plus whatever it found by itself."""
        return self.apply(self.values(mode_id), mode_id)

    def keep_found(self, mode_id, except_key):
        """Someone calibrates by hand: start from what was found, and stop finding automatically."""
        with self.lock:
            values = {**self.effective(mode_id), except_key: self.values(mode_id)[except_key], "auto_find": False}
            self._replace(mode_id, values)

    # --- changing ----------------------------------------------------------------------
    def _slot(self, mode_id):
        if mode_id not in self.modes:
            raise InvalidValue("That mode doesn't exist.")
        return self.data["modes"][mode_id]

    def _replace(self, mode_id, values):
        # Swapped as a whole: the running macro never sees a half-changed set.
        self._slot(mode_id)["values"] = values
        self.save()

    def set_app(self, key, value):
        found = next((s for s in APP_SETTINGS if s.key == key), None)
        if not found:
            raise InvalidValue("That setting doesn't exist.")
        with self.lock:
            self.data["app"] = {**self.data["app"], key: found.clean(value)}
            self.save()

    def set_look(self, look):
        with self.lock:
            self.data["look"] = clean_look(look, self.data["pictures"])
            self.save()

    def add_picture(self, name, content):
        if not content.startswith(b"\x89PNG\r\n\x1a\n") or not 60 < len(content) <= 2_000_000:
            raise InvalidValue("That picture can't be used. Try another one.")
        with self.lock:
            if len(self.data["pictures"]) >= MOST_PICTURES:
                raise InvalidValue(f"There is room for {MOST_PICTURES} pictures. Delete one first.")
            new = {"id": secrets.token_hex(6), "name": " ".join(str(name).split())[:40] or "My fish"}
            self.fish_folder.mkdir(parents=True, exist_ok=True)
            (self.fish_folder / f"{new['id']}.png").write_bytes(content)
            self.data["pictures"] = [*self.data["pictures"], new]
            self.save()
        return new["id"]

    def delete_picture(self, picture):
        with self.lock:
            if all(p["id"] != picture for p in self.data["pictures"]):
                raise InvalidValue("That picture is already gone.")
            self.data["pictures"] = [p for p in self.data["pictures"] if p["id"] != picture]
            self.data["look"] = clean_look(self.data["look"], self.data["pictures"])      # takes it out of the water too
            self.save()
            (self.fish_folder / f"{picture}.png").unlink(missing_ok=True)

    def set_mode_value(self, mode_id, key, value):
        with self.lock:
            slot = self._slot(mode_id)
            definition = self.modes[mode_id].definitions().get(key)
            if not definition:
                raise InvalidValue("That setting doesn't exist.")
            value = definition.clean(value)
            for other in self.modes if key in EVERYWHERE else [mode_id]:
                if key in self.values(other):
                    self._slot(other)["values"] = {**self.values(other), key: value}
            self.save()

    def set_active(self, mode_id):
        with self.lock:
            self._slot(mode_id)
            self.data["active_mode"] = mode_id
            self.save()

    def set_keybind(self, action, key):
        info = next((k for k in KEYBINDS if k["key"] == action), None)
        if not info:
            raise InvalidValue("That action doesn't exist.")
        if key is None:
            if action == "stop":
                raise InvalidValue("Emergency stop always needs a key.")
        elif key not in VK:
            raise InvalidValue("That key can't be used. Try a function key, letter or number.")
        elif key in HOTKEY_BLOCKED:
            raise InvalidValue(f"{key} is used by the game. Pick another key.")
        else:
            for other in KEYBINDS:
                if other["key"] != action and self.data["keybinds"][other["key"]] == key:
                    raise InvalidValue(f"{key} is already used for {other['label'].lower()}.")
        with self.lock:
            self.data["keybinds"] = {**self.data["keybinds"], action: key}
            self.save()

    def reset(self, scope, mode_id=None):
        with self.lock:
            if scope == "app":
                self.data["app"] = self._fresh()["app"]
            elif scope == "keybinds":
                self.data["keybinds"] = self._fresh()["keybinds"]
            elif scope == "learned":
                self._slot(mode_id)
                self.data["learned"] = {k: v for k, v in self.data["learned"].items() if k not in (mode_id, "shared", "cast")}
            elif scope in ("settings", "calibration"):
                slot, mode = self._slot(mode_id), self.modes[mode_id]
                tuning = {s.key for s in mode.settings}
                self._replace(mode_id, {k: v if (k in tuning) == (scope == "settings") else slot["values"][k]
                                        for k, v in mode.defaults().items()})
            else:
                raise InvalidValue("Nothing to reset.")
            self.save()

    def copy_calibration(self, source, target):
        """Copies the areas and colours both modes have. Returns the labels copied."""
        with self.lock:
            a, b = self._slot(source)["values"], self._slot(target)["values"]
            mode = self.modes[target]
            shared = [d for d in (*mode.regions, *mode.colours) if d.key in a]
            self._replace(target, {**b, **{d.key: copy.deepcopy(a[d.key]) for d in shared}})
            return [d.label for d in shared]

    # --- profiles ----------------------------------------------------------------------
    def save_profile(self, mode_id, name):
        name = " ".join(str(name).split())
        if not 1 <= len(name) <= 40:
            raise InvalidValue("Give the profile a name of 1 to 40 characters.")
        with self.lock:
            slot = self._slot(mode_id)
            slot["profiles"][name] = copy.deepcopy(slot["values"])
            slot["profile"] = name
            self.save()
        return name

    def load_profile(self, mode_id, name):
        with self.lock:
            slot = self._slot(mode_id)
            if name not in slot["profiles"]:
                raise InvalidValue("That profile no longer exists.")
            slot["profile"] = name
            self._replace(mode_id, copy.deepcopy(slot["profiles"][name]))

    def delete_profile(self, mode_id, name):
        with self.lock:
            slot = self._slot(mode_id)
            slot["profiles"].pop(name, None)
            if slot["profile"] == name:
                slot["profile"] = None
            self.save()
