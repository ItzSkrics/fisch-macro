"""Every mode against screens drawn like real screenshots of the game: see-through track, icons, scenery that moves."""

import numpy as np
import pytest

from fischmacro.dial import SPAN, Dial, dial_area
from fischmacro.locate import SEARCH, progress_area, read_progress
from fischmacro.modes import load_modes
from fischmacro.shapes import learn_shape, locate_mirrored
from helpers import FakeClock
from realistic import RealSim, play

MODES = load_modes()


@pytest.mark.parametrize("mode", list(MODES))
def test_every_mode_catches_fish_on_a_real_looking_screen(mode):
    engine, sim, logs = play(mode, "player", seconds=60)
    print(mode, sim.caught, sim.lost, sim.hits, sim.misses, sim.off_beat)
    assert sim.lost == 0 and sim.caught >= (2 if mode == "pinions_aria" else 3), logs
    if mode != "tranquility":
        assert abs(engine.stats["caught"] - sim.caught) <= 1 and not engine.stats["lost"]


@pytest.mark.parametrize("scene", ["day", "snow"])
def test_lullaby_beats(scene):
    _, sim, _ = play("lullaby", scene, seconds=70)
    assert sim.lost == 0 and sim.hits >= 35 and sim.off_beat <= 2


def test_aria_notes():
    _, sim, _ = play("pinions_aria", "day", seconds=100, seed=2)
    assert sim.lost == 0 and sim.hits / (sim.hits + sim.misses) > 0.85


def test_music_game_hits_every_note():
    _, sim, _ = play("tranquility", "player", seconds=60)
    assert sim.hits > 80 and sim.misses <= 2


@pytest.mark.parametrize("mode", ["tranquility", "lullaby", "candy_cane", "halibut_harpoon", "pinions_aria"])
def test_special_modes_still_fish_without_their_extra(mode):
    off = dict(items=False, harpoons=False, metronome=False, aria=False, lanes=False)
    _, sim, _ = play(mode, "day", seconds=60, sim=off, rod="normal")
    assert sim.lost == 0 and sim.caught >= 3


@pytest.mark.parametrize("size", [(1366, 768), (1920, 1080), (2560, 1369), (3440, 1440)])
@pytest.mark.parametrize("rod", ["normal", "lullaby", "aria"])
@pytest.mark.parametrize("scene", ["day", "night", "player", "snow"])
def test_reel_is_found_by_its_shape(size, rod, scene):
    clock = FakeClock()
    sim = RealSim(clock, rod=rod, scene=scene, size=size, metronome=rod == "lullaby", aria=rod == "aria")
    sim.shakes = 1; sim._shaken(); clock.sleep(0.8)
    look = None
    for place in locate_mirrored(sim.grab(SEARCH), SEARCH):
        look = learn_shape([sim.grab(place).copy() for _ in range(3) if clock.sleep(0.03) is None])
        if look:
            break
    assert look and abs((place[2] - place[0]) * sim.W - sim.L) < 4 and abs((place[1] + place[3]) / 2 * sim.H - sim.y) < 6
    assert abs(look.width - sim.width) < 0.02


def test_dial_position_is_exact():
    clock = FakeClock()
    sim = RealSim(clock, rod="lullaby", scene="night", metronome=True, width=0.55)
    sim.shakes = 1; sim._shaken()
    h = 27 * sim.k * 0.72
    reel = [sim.x0 / sim.W, (sim.y - h) / sim.H, (sim.x0 + sim.L) / sim.W, (sim.y + h) / sim.H]
    dial, box, off = Dial(), dial_area(reel), []
    for i in range(300):
        clock.sleep(1 / 60)
        sim.progress = 0.5
        x, lit = dial.read(sim.grab(box), reel, box, clock.now())
        if i > 60:
            assert x is not None and len(lit) == 3
            off.append(abs(x - sim.pendulum()) * SPAN)
    assert np.percentile(off, 95) < 2.5


@pytest.mark.parametrize("rod", ["normal", "lullaby", "aria"])
@pytest.mark.parametrize("scene", ["day", "night", "player", "fog", "snow"])
def test_progress_is_read_with_a_stripe_on_it(rod, scene):
    """At night the dark scenery beside the bar was taken for an empty bar, so every catch counted as lost."""
    clock = FakeClock()
    sim = RealSim(clock, rod=rod, scene=scene, size=(2560, 1369), metronome=rod == "lullaby", aria=rod == "aria")
    sim.shakes = 1; sim._shaken()
    h = 27 * sim.k * 0.72
    box = progress_area([sim.x0 / sim.W, (sim.y - h) / sim.H, (sim.x0 + sim.L) / sim.W, (sim.y + h) / sim.H], sim.W / sim.H)
    right = seen = 0
    for i in range(80):
        clock.sleep(0.05); sim.grab([0.4, 0.4, 0.5, 0.5]); sim.progress = 0.1 + i / 100
        value = read_progress(sim.grab(box))
        seen += value is not None
        right += value is not None and abs(value - sim.progress) < 0.03
    assert seen >= 60 and right >= seen * 0.95, (right, seen)
