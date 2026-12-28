import numpy as np
"""Both modes play the simulated game by looking at its pixels."""
import pytest
from fischmacro import simulator
from fischmacro.engine import Engine, Memory
from fischmacro.modes import load_modes
from helpers import FrameClock

MODES = load_modes()


def play(mode_id, seconds=100, sim_options=None, seed=1, frame=1 / 60, delay=0.05, bites=True, lockout=1.0, uneven=False, **changes):
    clock = FrameClock(frame)
    mode = MODES[mode_id]
    sim = simulator.Simulator(clock, **{**mode.simulation, **(sim_options or {})}, seed=seed, delay=delay, bites=bites, lockout=lockout)
    grab = sim.grab
    rng = np.random.default_rng(seed)
    def slow_grab(region):          # uneven: like a busy PC, where pictures come late now and then
        clock.sleep(frame * rng.uniform(0.7, 2.5) + (0.25 if rng.random() < 0.02 else 0) if uneven else frame)
        return grab(region)
    sim.grab = slow_grab
    # Nothing is calibrated: the app has to find and learn everything by itself.
    s = {**mode.defaults(), **changes}
    memory = Memory()
    logs = []
    engine = Engine(lambda level, text: logs.append((level, text)), limit_minutes=lambda: seconds / 60)
    engine.start(mode, sim, lambda: memory.apply(s, mode_id), clock=clock, memory=memory)
    engine.learned = memory.data
    engine._thread.join(120)
    assert not engine.active
    return engine, sim, logs


@pytest.mark.parametrize("seed", range(3))
def test_normal_catches_fish(seed):
    engine, sim, logs = play("normal", seed=seed)
    on = sum(sim.history) / len(sim.history)
    assert engine.learned["shared"]["fish"] == "#434B5B" and engine.learned["normal"]["reels"] >= 5
    print("normal", sim.caught, sim.lost, f"on fish {on:.0%}")
    assert engine.status == "stopped" and sim.lost == 0 and sim.caught >= 5 and on > 0.96
    assert abs(engine.stats["caught"] - sim.caught) <= 1


@pytest.mark.parametrize("seed", range(3))
def test_aria_catches_notes_and_fish(seed):
    engine, sim, logs = play("pinions_aria", seed=seed)
    rate = sim.hits / (sim.hits + sim.misses)
    print("aria", sim.caught, sim.lost, "notes", sim.hits, sim.misses, f"{rate:.0%}", engine.stats)
    assert sim.lost == 0 and sim.caught >= 4 and rate > 0.9 and engine.learned["pinions_aria"]["note"] == "#F2C14E"
    # A note that lands in the last moment of a reel isn't counted, so allow one per reel.
    assert abs(engine.stats["notes_caught"] - sim.hits) <= sim.caught + 1 and abs(engine.stats["notes_missed"] - sim.misses) <= 3


def test_aria_beats_normal_on_notes():
    _, aria, _ = play("pinions_aria", seed=9)
    mode = MODES["pinions_aria"]
    _, fish_only, _ = play("pinions_aria", seed=9, note_priority="fish", resonance=False)
    r = lambda s: s.hits / (s.hits + s.misses)
    print(r(aria), r(fish_only))
    assert r(aria) > r(fish_only) + 0.1


@pytest.mark.parametrize("mode", ["normal", "pinions_aria", "oppressor", "halibut_harpoon", "santas_wishkeeper"])
def test_slow_and_laggy(mode):
    _, sim, _ = play(mode, frame=1 / 30, delay=0.09, game_delay=90)
    print(mode, sim.caught, sim.lost, sim.hits, sim.misses)
    assert sim.caught >= 3 and sim.lost <= 1


def test_navigation_shake():
    _, sim, _ = play("normal", shake_method="navigation")
    assert sim.caught >= 5


def test_no_bites_ends_in_clear_error():
    engine, sim, logs = play("normal", seconds=600, bites=False, bite_timeout=5, max_failed=3)
    assert engine.status == "error" and "3 casts in a row" in engine.error and engine.stats["casts"] == 3
    assert not sim.down or sim.queue[-1][1] is False


def test_prompt_already_up_when_casting():
    """Releasing the mouse as the reel ends can cast by accident; the macro must recover."""
    engine, sim, _ = play("normal", lockout=0.0)
    print(sim.caught)
    assert engine.status == "stopped" and sim.caught >= 4


@pytest.mark.parametrize("seed", range(3))
def test_oppressor_parries_without_any_colour(seed):
    engine, sim, _ = play("oppressor", seed=seed, seconds=150)
    print("oppressor", sim.caught, sim.lost, "parried", sim.hits, "missed", sim.misses, "stray", sim.stray, engine.stats)
    assert sim.lost == 0 and sim.caught >= 5 and sim.hits / (sim.hits + sim.misses) > 0.9 and sim.stray <= 2


def test_oppressor_with_picked_glow_and_shift():
    engine, sim, _ = play("oppressor", spot="#803496", glow="#E260FF", parry_button="Shift")
    assert sim.hits / (sim.hits + sim.misses) > 0.9 and sim.stray <= 2


def test_normal_reeling_never_presses_parry():
    from fischmacro.modes.oppressor import MODE
    clock = FrameClock(1 / 60)
    _, sim, _ = play("normal", seconds=60)
    clock = FrameClock(1 / 60); plain = simulator.Simulator(clock, seed=4); presses = []
    plain.right_click = lambda: presses.append(1)
    grab = plain.grab; plain.grab = lambda r: (clock.sleep(1 / 60), grab(r))[1]
    engine = Engine(lambda *a: None, limit_minutes=lambda: 1)
    engine.start(MODE, plain, lambda: {**MODE.defaults(), **simulator.LAYOUT, **simulator.COLOURS}, clock=clock); engine._thread.join(60)
    assert plain.caught >= 3 and not presses


def test_harpoons_never_cost_the_fish():
    _, sim, _ = play("halibut_harpoon", seed=2)
    assert sim.lost == 0 and sim.caught >= 5 and sum(sim.history) / len(sim.history) > 0.95


@pytest.mark.parametrize("swing, strict", [(2.4, False), (4.8, False), (2.4, True)])
def test_lullaby_keeps_the_beat_and_the_fish(swing, strict):
    _, sim, _ = play("lullaby", seed=3, only_on_beat=strict, sim_options={"swing": swing})
    print("lullaby", swing, strict, sim.caught, sim.lost, sim.hits, sim.off_beat)
    assert sim.lost == 0 and sim.caught >= 2 and sim.hits >= 144 / swing and sim.off_beat <= sim.hits * 0.12


SKINS = {
    "red": {"bar": (200, 40, 40), "off": (60, 14, 14)},
    "gradient": {"bar": [(255, 220, 120), (230, 170, 70), (180, 90, 20)]},
    "dark on dark": {"bar": (66, 68, 78), "track": (28, 30, 36), "fish": (150, 160, 180)},
    "lemon on wood": {"bar": (250, 225, 90), "track": (120, 78, 44)},
    "vampire": {"decorated": "fish", "bar": (205, 0, 4), "track": (200, 200, 200), "teeth": (240, 240, 238), "fish": (116, 60, 38), "flower": (120, 4, 8)},
    "vampire, jaws on the bar": {"decorated": "bar", "bar": (205, 0, 4), "track": (200, 200, 200), "teeth": (240, 240, 238), "fish": (116, 60, 38), "flower": (120, 4, 8)},
    "frozen garden": {"decorated": "fish", "bar": (90, 190, 235), "track": (46, 60, 110), "teeth": (225, 245, 255), "fish": (250, 214, 90), "flower": (150, 90, 200)},
    "blue on white": {"bar": (60, 120, 230), "track": (225, 228, 232)},
}


@pytest.mark.parametrize("skin", SKINS)
def test_any_skin_is_recognised(skin):
    engine, sim, logs = play("normal", seconds=60, sim_options={"skin": SKINS[skin]})
    assert sim.lost == 0 and sim.caught >= 4 and sum(sim.history) / len(sim.history) > 0.97, logs


NEW = [i for i, m in MODES.items() if m.order >= 60]


@pytest.mark.parametrize("mode", NEW)
def test_every_rod_mode_catches_fish(mode):
    engine, sim, logs = play(mode, seconds=60, seed=2)
    print(mode, sim.caught, sim.lost, sim.hits, sim.misses, sim.uses, engine.stats)
    assert engine.status == "stopped" and sim.lost == 0 and sim.caught >= 3
    if MODES[mode].simulation.get("ability"):
        assert sim.uses >= sim.caught
    elif "holds" in MODES[mode].simulation or "clicks" in MODES[mode].simulation:
        assert sim.hits >= 6
    else:
        assert sim.hits > sim.misses


@pytest.mark.parametrize("uneven", [False, True])
def test_tranquility_plays_the_music(uneven):
    engine, sim, _ = play("tranquility", seconds=80, seed=1, uneven=uneven)
    print(sim.caught, sim.lost, sim.hits, sim.misses, sim.stray)
    assert sim.caught >= 3 and sim.hits > sim.misses * (6 if uneven else 20) and sim.stray <= sim.caught * 4


@pytest.mark.parametrize("options, uneven", [({}, False), ({"cast_curve": True}, True), ({"cast_speed": 1.6, "cast_at": (0.33, 0.35, 5, 120)}, False), ({"cast_at": (0.7, 0.1, 15, 380)}, True)])
def test_every_cast_is_perfect(options, uneven):
    engine, sim, _ = play("normal", seconds=80, seed=3, uneven=uneven, sim_options=options, perfect_cast=True)
    good = [c >= 0.955 for c in sim.casts]
    assert len(good) >= 5 and sum(good) >= len(good) - 1
    assert engine.stats["perfect"] <= sum(good) and sim.lost == 0


def test_cast_timing_corrects_itself_and_hidden_meter_is_survivable():
    engine, sim, _ = play("normal", seconds=20, frame=1 / 700, perfect_cast=True)      # a very fast PC
    assert sim.casts and all(c >= 0.955 for c in sim.casts)
    engine, sim, _ = play("normal", seconds=100, delay=0.13, sim_options={"cast_speed": 1.5}, perfect_cast=True)
    assert all(c >= 0.955 for c in sim.casts[3:]) and engine.learned["cast"]["lag"] > 0.08
    engine, sim, logs = play("normal", seconds=100, sim_options={"cast_at": (0.02, 0.3, 5, 120)}, perfect_cast=True)
    assert sim.caught >= 4 and sum("cast meter" in text for _, text in logs) == 1


@pytest.mark.parametrize("mode", ["normal", "lullaby"])
def test_every_cast_lands_although_messages_pop_up(mode):
    """The game writes white messages after a catch; clicking one of them would pull the next line back in."""
    engine, sim, logs = play(mode, seconds=180)
    assert sim.recasts == 0 and engine.stats["casts"] - sim.caught <= 2 and sim.caught >= 9
    assert not [t for level, t in logs if level == "warning"]


def test_unknown_button_look_still_works():
    engine, sim, _ = play("normal", seconds=180, sim_options={"prompt": "square", "messages": False})
    print(sim.caught, sim.recasts, engine.stats)
    assert sim.caught >= 5


def test_ignored_cast_is_repeated_soon():
    """The game isn't ready for the first cast after each catch: try again quickly and wait longer next time."""
    engine, sim, _ = play("normal", seconds=180, lockout=3.6)
    print(sim.caught, engine.stats["casts"])
    assert sim.caught >= 8 and engine.stats["casts"] - sim.caught <= 5


@pytest.mark.parametrize("mode", ["normal", "lullaby", "pinions_aria"])
def test_measured_practice_is_playable(mode):
    engine, sim, _ = play(mode, seconds=120, sim_options={"measured": True, **({} if mode == "lullaby" else {"width": 0.45, "push": 1.41})})
    print(mode, sim.caught, sim.lost)
    assert sim.caught >= 3 and sim.lost == 0


def test_a_button_is_clicked_when_enter_does_nothing():
    clock, pressed = FrameClock(1 / 60), []
    mode = MODES["normal"]
    sim = simulator.Simulator(clock, seed=2)
    grab, key = sim.grab, sim.key
    def slow(region): clock.sleep(1 / 60); return grab(region)
    def count(name): pressed.append(sim.state); (key(name) if sim.caught < 2 else None)      # then UI navigation stops working
    sim.grab, sim.key = slow, count
    memory = Memory()
    engine = Engine(lambda *a: None, limit_minutes=lambda: 3)
    s = {**mode.defaults(), "shake_method": "navigation"}
    engine.start(mode, sim, lambda: memory.apply(s, "normal"), clock=clock, memory=memory)
    engine._thread.join(120)
    print(sim.caught, len(pressed), sim.recasts)
    assert "reel" not in pressed and sim.recasts == 0 and sim.caught >= 6


def test_enter_is_spammed_every_20_ms_and_stops_for_the_reel():
    import time
    from fischmacro.engine import RealClock
    clock, pressed = RealClock(), []
    mode = MODES["normal"]
    sim = simulator.Simulator(clock, seed=2, width=0.6)
    key, prompt, sim.ready = sim.key, sim._prompt, 0
    def count(name, each=0.02): pressed.append((time.perf_counter(), sim.state)); (key(name) if len(pressed) > 60 else None)
    sim.key = count
    memory = Memory()
    engine = Engine(lambda *a: None)
    s = {**mode.defaults(), "shake_method": "navigation"}
    engine.start(mode, sim, lambda: memory.apply(s, "normal"), memory=memory)
    end = time.perf_counter() + 25
    while time.perf_counter() < end and sim.state != "reel": time.sleep(0.02)
    time.sleep(0.6)
    engine.pause(); time.sleep(0.1); n = len(pressed); time.sleep(0.3)
    assert len(pressed) == n
    engine.stop()
    gaps = np.diff([t for t, _ in pressed])
    print(len(pressed), np.median(gaps) * 1000, np.percentile(gaps, 90) * 1000)
    assert sim.state == "reel" and np.median(gaps) < 0.024 and sum(state == "reel" for _, state in pressed) < 25
