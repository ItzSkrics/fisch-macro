import json, urllib.request, urllib.error
import numpy as np, pytest
from fischmacro import simulator, vision
from fischmacro.app import App
from fischmacro.config import Config
from fischmacro.engine import RealClock
from fischmacro.fishing import MacroError
from fischmacro.modes import load_modes
from fischmacro.schema import InvalidValue
from fischmacro.server import serve


def test_settings_survive_restart_and_stay_separate(tmp_path):
    c = Config(load_modes(), tmp_path)
    c.set_mode_value("normal", "damping", 300); c.set_mode_value("pinions_aria", "note", "#aabbcc")
    c.set_active("pinions_aria"); c.set_app("start_delay", 7); c.set_keybind("start", "F2"); c.save_profile("normal", " My  rod ")
    c.set_mode_value("normal", "damping", 55)
    d = Config(load_modes(), tmp_path)
    assert d.notice is None and d.active.id == "pinions_aria"
    assert d.values("normal")["damping"] == 55 and d.values("pinions_aria")["damping"] == 200
    assert d.values("pinions_aria")["note"] == "#AABBCC" and "note" not in d.values("normal")
    assert d.data["app"]["start_delay"] == 7 and d.data["keybinds"]["start"] == "F2"
    d.load_profile("normal", "My rod"); assert d.values("normal")["damping"] == 300


def test_damaged_and_invalid_files(tmp_path):
    f = tmp_path / "settings.json"
    f.write_text("{oops"); c = Config(load_modes(), tmp_path)
    assert "damaged" in c.notice and list(tmp_path.glob("settings.damaged-*"))
    f.write_text(json.dumps({"active_mode": "gone", "app": {"start_delay": 999}, "keybinds": {"start": "F8"}, "modes": {"normal": {"values": {"damping": "x", "game_delay": 70}}, "pinions_aria": 5}}))
    c = Config(load_modes(), tmp_path)
    assert "Start delay" in c.notice and c.active.id == "normal" and c.values("normal")["game_delay"] == 70 and c.data["keybinds"]["start"] == "F6"


def test_rejects_bad_values(tmp_path):
    c = Config(load_modes(), tmp_path)
    for f in (lambda: c.set_mode_value("normal", "damping", 9999), lambda: c.set_mode_value("normal", "fish", "red"), lambda: c.set_mode_value("normal", "reel", [.5, .5, .4, .6]),
              lambda: c.set_keybind("start", "F8"), lambda: c.set_keybind("stop", None), lambda: c.set_keybind("start", "W"), lambda: c.save_profile("normal", " ")):
        with pytest.raises(InvalidValue):
            f()


def test_reset_only_touches_its_scope(tmp_path):
    c = Config(load_modes(), tmp_path)
    c.set_mode_value("normal", "damping", 300); c.set_mode_value("normal", "fish", "#010203")
    c.reset("settings", "normal"); assert c.values("normal")["damping"] == 120 and c.values("normal")["fish"] == "#010203"
    c.reset("calibration", "normal"); assert c.values("normal")["fish"] == "#434B5B"


def test_vision_ignores_scenery():
    strip = np.full((20, 400, 3), 30, np.uint8)
    strip[:, 0:80] = (67, 75, 91)                      # a wide patch in the fish colour
    strip[:, 200:300] = 255; strip[:, 240:246] = (67, 75, 91)
    r = vision.find_reel(strip, (67, 75, 91), ((255,) * 3, None), 12)
    assert abs(r.fish - 243 / 400) < .01 and (r.left, r.right) == (.5, .75)


def test_start_needs_note_colour_and_roblox(tmp_path):
    class Closed:
        def available(self): return False
    a = App(tmp_path, Closed())
    with pytest.raises(MacroError, match="Roblox isn't open"): a.start()
    a.set_mode("pinions_aria")
    with pytest.raises(MacroError, match="Roblox isn't open"): a.start()     # learns the colours by itself
    a.set_value("pinions_aria", "auto_find", False)
    with pytest.raises(MacroError, match="note"): a.start()


def test_pause_focus_loss_and_stop_release_mouse(tmp_path):
    import time
    sim = simulator.Simulator(RealClock()); sim.available = lambda: True; sim.focus_calls = 0
    sim.focus = True
    a = App(tmp_path, sim); a.set_app("start_delay", 0); a.set_app("focus_roblox", False)
    sent = []; send = sim.mouse; sim.mouse = lambda d: (sent.append(d), send(d))
    def until(f):
        end = time.time() + 3
        while not f() and time.time() < end: time.sleep(.01)
        assert f()
    a.start(); until(lambda: True in sent)
    a.pause(); until(lambda: a.engine.status == "paused"); assert sent[-1] is False
    a.start(); until(lambda: a.engine.status == "running")
    sim.focus = False; until(lambda: a.engine.status == "paused" and "Click into" in a.engine.phase); assert sent[-1] is False
    sim.focus = True; until(lambda: a.engine.status == "running")
    a.stop(); assert a.engine.status == "stopped" and sent[-1] is False and not a.engine.active


def test_server_rejects_strangers(tmp_path):
    server, url = serve(App(tmp_path, object())); base = url.split("#")[0]
    def post(headers):
        return urllib.request.urlopen(urllib.request.Request(base + "call", b'{"do":"boot"}', headers))
    with pytest.raises(urllib.error.HTTPError): post({})
    key = {"X-Key": url.split("#")[1]}
    with pytest.raises(urllib.error.HTTPError): post({**key, "Host": "evil.example"})
    assert json.load(post(key))["ok"]["name"] == "Fisch Macro"
    with pytest.raises(urllib.error.HTTPError): urllib.request.urlopen(base + "../app.py")
    server.shutdown()


def real_strip(bar=(241, 241, 241)):
    """Colours and proportions measured on a real Fisch screenshot."""
    s = np.full((44, 768, 3), (13, 12, 18), np.uint8)
    s[:, 4:276] = bar
    s[14:28, 24:48] = s[14:28, 240:262] = 131              # arrows
    s[:, 226:234] = (67, 75, 91)
    return s


@pytest.mark.parametrize("bar", [(241, 241, 241), (150, 150, 152)])
def test_real_bar_is_found_with_defaults(bar):
    from fischmacro.schema import rgb
    v = load_modes()["normal"].defaults()
    r = vision.find_reel(real_strip(bar), rgb(v["fish"]), (rgb(v["bar"]), rgb(v["bar_off"])), v["tolerance"])
    assert abs(r.fish - 230 / 768) < .005 and abs(r.left - 4 / 768) < .005 and abs(r.right - 276 / 768) < .005


def test_upgrade_replaces_only_old_defaults(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"version": 1, "keybinds": {"start": "F6", "pause": "F7", "stop": "F8", "capture": "F9"},
        "modes": {"normal": {"values": {"bar": "#FFFFFF", "tolerance": 12, "cast_hold": 530, "reel": [.303, .835, .703, .878]}}, "pinions_aria": {"values": {"tolerance": 30}}}}))
    c = Config(load_modes(), tmp_path); v = c.values("normal")
    assert c.notice is None and c.data["keybinds"]["capture"] == "F4" and c.data["version"] == 4
    assert v["bar"] == "#F1F1F1" and v["tolerance"] == 20 and v["cast_hold"] == 530 and v["reel"][0] == .303
    assert c.values("pinions_aria")["tolerance"] == 30


def test_recording_can_be_forced(tmp_path):
    import json as j, time, zipfile
    from fischmacro.recorder import Recorder
    sim = simulator.Simulator(RealClock()); logs = []
    rec = Recorder(sim, tmp_path / "r.zip", lambda: False, lambda *a: logs.append(a))
    rec.start(); time.sleep(.2); assert rec.state == "waiting"
    rec.start_now(); time.sleep(.5); assert rec.state == "recording"
    rec.cancel(); rec._thread.join(3)
    z = zipfile.ZipFile(tmp_path / "r.zip"); assert len(z.namelist()) > 5 and j.loads(z.read("info.json"))["area"]


def test_blocked_click_is_reported_and_logged(tmp_path):
    sim = simulator.Simulator(RealClock()); sim.available = lambda: True; sim.left_is_down = lambda: False
    a = App(tmp_path, sim); a.set_app("start_delay", 0); a.set_app("focus_roblox", False)
    a.start(); a.engine._thread.join(12)
    assert a.engine.status == "error" and "blocking the mouse" in a.engine.error
    text = (tmp_path / "activity.log").read_text("utf-8"); assert "running: Casting" in text and "blocking" in text


def test_aria_needs_colours_but_halibut_does_not(tmp_path):
    class Open:
        def available(self): return False
    a = App(tmp_path, Open()); a.set_mode("pinions_aria"); a.set_value("pinions_aria", "auto_find", False)
    with pytest.raises(MacroError, match="note"): a.start()
    a.set_mode("halibut_harpoon")
    with pytest.raises(MacroError, match="Roblox isn't open"): a.start()


def test_learned_values_are_saved_checked_and_forgotten(tmp_path):
    c = Config(load_modes(), tmp_path)
    c.learn("shared", {"reel": [.31, .8, .69, .83], "bar": "#F0F0F0", "notes_area": [.31, .4, .69, .79]})
    c.learn("pinions_aria", {"note": "#ABCDEF", "push": 3.2, "delay": .06})
    raw = json.loads((tmp_path / "settings.json").read_text()); raw["learned"]["pinions_aria"]["brake"] = "x"; raw["learned"]["shared"]["fish"] = 7
    (tmp_path / "settings.json").write_text(json.dumps(raw))
    d = Config(load_modes(), tmp_path); e = d.effective("pinions_aria")
    assert e["reel"][0] == .31 and e["note"] == "#ABCDEF" and e["notes_area"][1] == .4 and e["fish"] == "#434B5B"
    assert d.learned("pinions_aria") == {"note": "#ABCDEF", "push": 3.2, "delay": .06}
    assert d.effective("normal")["bar"] == "#F0F0F0" and d.values("normal")["bar"] == "#F1F1F1"
    d.set_mode_value("normal", "auto_find", False); assert d.effective("normal")["bar"] == "#F1F1F1"
    d.reset("learned", "pinions_aria"); assert d.effective("pinions_aria")["note"] is None


def test_what_1_11_saved_wrongly_is_repaired(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"version": 3, "modes": {
        "pinions_aria": {"values": {"notes_area": [0.3010, 0.4500, 0.6990, 0.8360], "note_priority": "fish"}}, "fruitline": {"values": {"notes_area": [0.3, 0.5, 0.7, 0.8]}}},
        "learned": {"shared": {"reel": [.298, .838, .702, .876], "notes_area": [.298, .448, .702, .833]}, "candy_cane": {"item": "#FAFAFA", "push": 0.7, "fit": 0.9}}}))
    c = Config(load_modes(), tmp_path); e = c.effective("pinions_aria")
    assert e["notes_area"][1] < 0.27 and e["reach"] == "fish" and c.values("pinions_aria")["notes_area"][1] == 0.26
    assert c.values("fruitline")["notes_area"][1] == 0.5 and c.learned("candy_cane") == {"push": 0.7, "fit": 0.9}
    c.learn("fruitline", {"item": "#5AC878", "more": ["#112233", 5], "looks": 2, "targets": {"speed": 0.8, "notice": "x", "lives": [1, "a", 99], "fell": 4}})
    d = Config(load_modes(), tmp_path).learned("fruitline")
    assert d["more"] == ["#112233"] and d["looks"] == 2 and d["targets"]["speed"] == 0.8 and d["targets"]["lives"] == [1] and d["targets"]["notice"] == 0.8


def test_marking_by_hand_switches_to_own_calibration(tmp_path):
    a = App(tmp_path, object()); a.config.learn("shared", {"fish": "#111111", "bar": "#EEEEEE"})
    a.set_value("normal", "fish", "#222222"); v = a.config.effective("normal")
    assert v["fish"] == "#222222" and v["bar"] == "#EEEEEE" and v["auto_find"] is False


def test_bar_is_found_at_any_size_and_place():
    from fischmacro.locate import SEARCH, locate
    for w, h, y in ((1920, 1080, .86), (2560, 1440, .80), (1280, 720, .86), (1600, 1200, .75)):
        img = np.full((h, w, 3), (110, 125, 140), np.uint8); high = round(h * .0375); half = round(high * 19.15 / 2); c, m = w // 2, round(y * h)
        img[m - high * 2 // 5:m + high * 2 // 5, c - half:c + half] = (22, 24, 28)
        img[m - high // 2:m + high // 2, c - half // 3:c + half // 2] = 241
        img[m - high // 2 - 5:m + high // 2 + 5, c:c + max(3, round(high * .18))] = (67, 75, 91)
        crop = img[round(SEARCH[1] * h):round(SEARCH[3] * h), round(SEARCH[0] * w):round(SEARCH[2] * w)]
        found = locate(crop); assert found, (w, h)
        assert abs(found.reel[0] - (c - half) / w) < .004 and abs(found.reel[2] - (c + half) / w) < .004 and found.fish == "#434B5B" and found.bar == "#F1F1F1"


@pytest.mark.parametrize("push, fall, delay", [(2.2, 2.2, .05), (5, 3, .09), (1.2, 1.6, .03)])
def test_bar_physics_are_measured(push, fall, delay):
    from fischmacro.autotune import AutoController
    rng = np.random.default_rng(1); c = AutoController(); pos, vel, t, q, phys = .5, 0., 0., [], False
    while t < 8:
        c.observe(pos - .15, pos + .15, t); goal = .5 + .2 * (1 if int(t * .8) % 2 else -1); h = c.hold(goal, t); c.pressed(h, t); q.append((t + delay, h))
        for _ in range(8):
            t += .002
            while q and q[0][0] <= t: phys = q.pop(0)[1]
            vel += (push if phys else -fall) * .002; pos = min(max(pos + vel * .002, .15), .85)
    m = c.finish(); assert abs(m["push"] / push - 1) < .15 and abs(m["fall"] / fall - 1) < .15 and abs(m["delay"] - delay) <= .015, m


def test_rod_finder_points_at_real_modes():
    from fischmacro.rods import RODS
    modes = load_modes()
    assert len(modes) == 20 and len({m.name for m in modes.values()}) == 20
    assert all(mode in modes and played in ("full", "reel") for _, mode, played, _ in RODS)
    assert {m for _, m, _, _ in RODS} >= set(modes), "every mode is reachable from the finder"
    assert all(note for _, _, played, note in RODS if played == "reel"), "say what isn't played"


def test_scenery_is_not_a_locked_reel():
    from fischmacro.skins import learn_look
    rng = np.random.default_rng(0)
    for k in range(60):
        blocks = rng.integers(20, 235, (6, 24, 3)).repeat(8, 0).repeat(32, 1).astype(np.uint8)
        assert learn_look([blocks] * 3) is None


def test_catches_and_totals_are_kept(tmp_path):
    a = App(tmp_path)
    for landed in (True, True, False, None):
        a.engine.on_catch({"seconds": 9.5, "on": 0.98, "landed": landed})
    a.engine.practice = True
    a.engine.on_catch({"seconds": 9.5, "on": 0.98, "landed": True})
    s = a.state()
    assert len(s["catches"]) == 5 and s["totals"] == {"caught": 2, "lost": 1}
    assert App(tmp_path).state()["totals"] == {"caught": 2, "lost": 1}


def test_mini_view_needs_the_window_and_gives_it_back(tmp_path):
    class Window:
        on_top, sizes = False, []
        def resize(self, *size): self.sizes.append(size)
    a = App(tmp_path)
    with pytest.raises(MacroError):
        a.mini(True)
    a.window = Window()
    a.mini(True); assert a.window.on_top
    a.mini(False); assert not a.window.on_top and a.window.sizes[0][0] < 400 < a.window.sizes[1][0]


def test_look_is_cleaned_saved_and_pictures_need_the_key(tmp_path):
    import base64
    from fischmacro.png import png
    a = App(tmp_path); server, url = serve(a, token="k")
    picture = png(np.full((20, 40, 3), 90, np.uint8))
    new = a.add_fish_picture("  My   shark ", base64.b64encode(picture).decode())["id"]
    look = a.set_look({"accent": "#FF00aa", "base": "red", "bar": 5, "hooked": f"pic:{new}", "everywhere": True, "extra": 1,
                       "fish": [{"id": "megalodon", "count": 99, "size": -4, "colour": "#123456"}, {"id": f"pic:{new}", "flip": True}, {"id": "pic:000000000000"}, {"id": "../x"}, 7]})
    assert look["accent"] == "#ff00aa" and look["base"] is None and look["bar"] is None and "extra" not in look
    assert [f["id"] for f in look["fish"]] == ["megalodon", f"pic:{new}"] and look["fish"][0]["count"] == 10 and look["fish"][0]["size"] == 0.4
    b = App(tmp_path)
    assert b.config.data["look"] == look and b.config.data["pictures"] == [{"id": new, "name": "My shark"}]
    base = url.split("/#")[0]
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(f"{base}/fish/{new}")
    ask = lambda path: urllib.request.urlopen(urllib.request.Request(base + path, headers={"X-Key": "k"})).read()
    assert ask(f"/fish/{new}") == picture
    with pytest.raises(urllib.error.HTTPError):
        ask("/fish/../settings.json")
    for bad in ("!!", base64.b64encode(b"<svg onload=1>" * 9).decode()):
        with pytest.raises(InvalidValue):
            a.add_fish_picture("x", bad)
    a.delete_fish_picture(new)
    assert a.config.data["look"]["hooked"] is None and len(a.config.data["look"]["fish"]) == 1 and not list((tmp_path / "fish").iterdir())
    server.shutdown()


def test_every_setting_is_explained():
    from fischmacro.config import APP_SETTINGS, KEYBINDS
    from fischmacro.explain import ABOUT
    from fischmacro.modes import load_modes
    keys = {s.key for m in load_modes().values() for s in m.settings} | {s.key for s in APP_SETTINGS} | {f"key:{k['key']}" for k in KEYBINDS}
    assert keys == set(ABOUT)


def test_only_the_round_button_is_a_shake_prompt():
    import numpy as np
    from fischmacro.prompt import find_button
    from fischmacro.simulator import Simulator
    from helpers import FakeClock
    clock = FakeClock()
    sim = Simulator(clock, seed=4)
    for i in range(60):
        clock.sleep(0.3); sim.t = clock.t; sim.landed_at = clock.t - i % 8
        sim.state = "idle"
        assert find_button(sim.grab([0.02, 0.06, 0.98, 0.9]), 720) is None
        sim.state = "shake"; sim._prompt()
        x, y, _ = find_button(sim.grab([0.02, 0.06, 0.98, 0.9]), 720)
        assert abs(0.02 + x * 0.96 - sim.prompt[0]) < 0.01 and abs(0.06 + y * 0.84 - sim.prompt[1]) < 0.02


def test_casting_settings_count_for_every_mode(tmp_path):
    """A setup that worked in Normal used to be missing in Lullaby, so nothing but Normal got a bite."""
    c = Config(load_modes(), tmp_path)
    c.set_mode_value("normal", "shake_method", "navigation"); c.set_mode_value("normal", "bite_timeout", 9)
    assert all(c.values(m)["shake_method"] == "navigation" for m in c.modes) and c.values("lullaby")["bite_timeout"] == 30
    # Settings from before this change: taken over once.
    import json as j
    old = j.loads((tmp_path / "settings.json").read_text("utf-8")); old["version"] = 2
    for m, slot in old["modes"].items():
        slot["values"]["shake_method"] = "navigation" if m == "normal" else "click"
    (tmp_path / "settings.json").write_text(j.dumps(old), "utf-8")
    c = Config(load_modes(), tmp_path)
    assert c.data["version"] == 4 and c.values("lullaby")["shake_method"] == "navigation"
    c.set_mode_value("lullaby", "shake_method", "click")
    assert Config(load_modes(), tmp_path).values("normal")["shake_method"] == "click"
