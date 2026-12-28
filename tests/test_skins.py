"""Any skin in any mode, the Black Fairy, perfect casts as measured on video, chosen and kept skins, Stream Deck keys."""
import json

import numpy as np
import pytest

from fischmacro.app import App
from fischmacro.castmeter import Wave, best_lag
from fischmacro.config import DECK, Config
from fischmacro.keys import VK
from fischmacro.knife import Line, find_line, knife_area
from fischmacro.locate import usual_place
from fischmacro.modes import load_modes
from fischmacro.schema import InvalidValue
from fischmacro.skins import learn_look
from fischmacro.wardrobe import KNOWN, resize, same_skin, sample
from helpers import FakeClock
from realistic import LOOKS, RealSim, play
from test_modes import play as play_plain

MODES = [i for i, m in load_modes().items() if not m.play]


# every mode with one look each, so that over all of them each look comes up at least twice
@pytest.mark.parametrize("mode, look", [(m, LOOKS[(i * 4 + 3) % len(LOOKS)]) for i, m in enumerate(MODES)])
def test_a_skin_of_another_rod_works_in_every_mode(mode, look):
    _, game, logs = play(mode, "day", seconds=80 if mode == "pinions_aria" else 40, seed=3, rod=look)
    print(mode, look, game.caught, game.lost, game.hits, game.misses)
    assert game.caught >= 2 and game.lost == 0, logs


@pytest.mark.parametrize("look", ["lullaby", "red", "wood", "vampire", "guitar"])
def test_parries_with_other_skins(look):
    """It used to see landing spots only where the bar already was."""
    _, game, _ = play("oppressor", "day", seconds=60, seed=3, rod=look)
    print(look, game.hits, game.misses)
    assert game.hits >= 2 * game.misses and game.caught >= 3


def reel_picture(look, **more):
    clock = FakeClock()
    game = RealSim(clock, rod=look, seed=4, width=0.42, **more)
    game._advance()
    game.state, game.shakes = "shake", 1
    game._shaken()
    game.unlocked, game.t, game.hooked = True, clock.t, clock.t - 1.8
    return game


@pytest.mark.parametrize("look", LOOKS)
def test_bar_and_fish_are_read_while_the_fish_leaves(look):
    game, box = reel_picture(look), usual_place(16 / 9).reel
    at = lambda f: ((game.x0 + f * game.L) / game.W - box[0]) / (box[2] - box[0])
    still = game.grab(box).copy()
    reader = learn_look([still] * 3)
    assert reader is not None
    for k in range(80):
        game.pos, game.fish = 0.5 - 0.0035 * min(k, 60) + 0.01 * max(0, k - 60), 0.5 + 0.006 * min(k, 60)
        seen = reader.read(game.grab(box))
        assert abs((seen.left + seen.right) / 2 - at(game.pos)) < 0.02 and abs(seen.fish - at(game.fish)) < 0.02, (look, k)


# --- Black Fairy ----------------------------------------------------------------------------
@pytest.mark.parametrize("scene, options", [("day", {}), ("player", {"frame": 1 / 30}), ("snow", {"delay": 0.09}), ("night", {"sim": {"judge_speed": 0.21}})])
def test_soul_judgement_hits_the_middle(scene, options):
    _, game, _ = play("black_fairy", scene, seconds=70, seed=2, **options)
    print(scene, game.caught, game.lost, "centre", game.hits, "beside", game.misses, "not pressed", game.edge, "stray", game.stray)
    assert game.lost == 0 and game.caught >= 5 and game.hits >= 5 and game.misses + game.edge + game.stray <= 1


@pytest.mark.parametrize("size", [(1366, 768), (1920, 1080), (2560, 1440)])
def test_the_line_is_found_only_when_it_is_there(size):
    game = reel_picture("guitar", judge=True, scene="player", size=size)
    area = knife_area(size[0] / size[1])
    assert find_line(game.grab(area), area) is None
    for side in (-1, 1):
        for since in (0.1, 0.3, 0.5, 0.72):
            game.knife = [side, game.t - since, 0.0]
            assert abs(find_line(game.grab(area), area) - game.knife_at()) < 0.002


def test_the_line_must_really_slide():
    line = Line()
    for k in range(20):
        line.add(0.42, k / 60)             # something that stands still
    assert line.arrives() is None
    line = Line()
    for k in range(8):
        line.add(0.40 + 0.176 * k / 60, 5 + k / 60)
    assert abs(line.arrives() - (5 + 0.1 / 0.176)) < 0.02


# --- perfect cast ---------------------------------------------------------------------------
@pytest.mark.parametrize("sim, delay, frame, uneven", [({}, 0.05, 1 / 60, False), ({}, 0.07, 1 / 60, True), ({"cast_speed": 1.5}, 0.09, 1 / 60, False),
                                                       ({}, 0.11, 1 / 40, False), ({"cast_speed": 1.0}, 0.13, 1 / 60, False)])
def test_casts_get_perfect_and_stay_perfect(sim, delay, frame, uneven):
    """The meter as on video: 0.82 seconds up and down, then it jumps up in size and turns pink."""
    engine, game, _ = play_plain("normal", seconds=130, seed=3, delay=delay, frame=frame, uneven=uneven,
                                 sim_options={"cast_at": (0.60, 0.30, 8, 230), **sim}, perfect_cast=True)
    good = [c >= 0.968 for c in game.casts]
    print([round(float(c), 2) for c in game.casts], engine.stats["perfect"], engine.stats["seen"])
    assert len(good) >= 8 and sum(good[3:]) >= 0.8 * len(good[3:]) and min(game.casts[3:]) > 0.93
    assert engine.learned["cast"]["time"] < 0.75 * 2 / game.cast_speed          # on the first way up, not after going up and down for a while


def test_two_casts_tell_early_from_late_and_one_odd_reading_changes_little():
    truth, room = 0.085, 0.013
    ahead = [0.050, 0.110]
    seen = [[a, abs(truth - a), 0] for a in ahead]
    assert abs(best_lag(seen, 0.06) - truth) < 0.006
    good = [[truth, 0.002, room]] * 4
    assert abs(best_lag([*good, [truth, 0.35, 0]], 0.06) - best_lag(good, 0.06)) < 0.004


def test_wave_knows_the_next_top():
    wave = Wave(0.82)
    for k in range(9):
        t = 0.02 * k
        wave.add(3 + t, 0.1 + t * 2 / 0.82)
        ready = wave.fit()
    assert ready and abs(wave.next_top(3.1) - (3 + 0.9 * 0.41)) < 0.012


# --- choosing and keeping skins -------------------------------------------------------------
def test_new_skins_are_kept_and_can_be_chosen_in_another_mode(tmp_path):
    engine, game, _ = play("normal", "day", seconds=30, seed=3, rod="red")
    kept = engine.memory.skins
    assert [k["how"] for k in kept] == ["shape"] and kept[0]["name"] == "My skin 1"
    config = Config(load_modes(), tmp_path)
    look = learn_look([kept[0]["strip"]] * 3)
    entry = config.keep_skin(kept[0]["strip"], look)
    assert entry and config.keep_skin(kept[0]["strip"], look) is None          # only once
    for mode in ("lullaby", "black_fairy"):
        config.set_mode_value(mode, "skin", entry["id"])
    again = Config(load_modes(), tmp_path)
    assert again.values("lullaby")["skin"] == entry["id"] and again.skin(entry["id"])[1] == "shape"
    again.rename_skin(entry["id"], "  Red   one ")
    assert again.data["skins"][0]["name"] == "Red one"
    again.delete_skin(entry["id"])
    assert again.values("black_fairy")["skin"] == "auto" and again.skin(entry["id"]) is None
    with pytest.raises(InvalidValue):
        again.set_mode_value("normal", "skin", "../../secret")


@pytest.mark.parametrize("chosen", [k[0] for k in KNOWN])
def test_a_wrongly_chosen_skin_never_stops_the_fishing(chosen):
    _, game, _ = play("normal", "day", seconds=30, seed=3, rod="aria", skin=chosen)
    assert game.caught >= 2 and game.lost == 0


def test_the_same_skin_is_recognised_at_any_size_and_length():
    a, b = reel_picture("lullaby"), reel_picture("lullaby", size=(2560, 1369))
    b.width = 0.55
    box = lambda g: usual_place(g.W / g.H).reel
    first, second, other = a.grab(box(a)).copy(), b.grab(box(b)).copy(), reel_picture("red").grab(box(a)).copy()
    assert same_skin(first, second) and not same_skin(first, other)
    assert resize(first, 20, 300).shape == (20, 300, 3) and all(sample(k[0]).shape == (30, 420, 3) for k in KNOWN)


def test_damaged_skin_files_are_ignored(tmp_path):
    config = Config(load_modes(), tmp_path)
    (tmp_path / "skins").mkdir()
    (tmp_path / "skins" / "own_00000000.npy").write_bytes(b"not a picture")
    raw = config.data; raw["skins"] = [{"id": "own_00000000", "name": "x", "how": "shape"}, {"id": "own_11111111", "name": "gone", "how": "shape"}, 5]
    config.save()
    again = Config(load_modes(), tmp_path)
    assert [s["id"] for s in again.data["skins"]] == ["own_00000000"] and again.skin("own_00000000") is None


# --- Stream Deck ----------------------------------------------------------------------------
def test_stream_deck_keys(tmp_path):
    assert VK["F13"] == 0x7C and VK["F15"] == 0x7E and VK["F24"] == 0x87
    app = App(tmp_path, object())
    pairs = app.hotkeys()
    assert {("start", "F13"), ("pause", "F14"), ("stop", "F15"), ("start", "F6"), ("stop", "F8")} <= set(pairs)
    app.set_keybind("capture", "F13")                          # your own choice wins
    assert ("start", "F13") not in app.hotkeys() and ("capture", "F13") in app.hotkeys()
    app.set_app("stream_deck", False)
    assert not {("pause", DECK["pause"]), ("stop", DECK["stop"])} & set(app.hotkeys())
    json.dumps(app.boot(), default=float)
