"""Every mode against screens drawn like real screenshots of the game: see-through track, icons, scenery that moves."""

import numpy as np
import pytest

from fischmacro.dial import SPAN, Dial, dial_area
from fischmacro.locate import SEARCH, progress_area, read_progress
from fischmacro.modes import load_modes
from fischmacro.shapes import frame_area, framed, learn_shape, locate_mirrored
from fischmacro.simulator import SONGS
from helpers import FakeClock
from realistic import RealSim, play

MODES = load_modes()


@pytest.mark.parametrize("mode", list(MODES))
def test_every_mode_catches_fish_on_a_real_looking_screen(mode):
    engine, sim, logs = play(mode, "player", seconds=100 if mode == "pinions_aria" else 60)         # its catches take longest
    print(mode, sim.caught, sim.lost, sim.hits, sim.misses, sim.off_beat)
    assert sim.lost == 0 and sim.caught >= (2 if mode == "pinions_aria" else 3), logs
    if mode != "tranquility":
        assert abs(engine.stats["caught"] - sim.caught) <= 1 and not engine.stats["lost"]


@pytest.mark.parametrize("song", list(SONGS))
@pytest.mark.parametrize("scene", ["day", "night"])
def test_lullaby_hits_nearly_every_beat(song, scene):
    """All of the rod's modes, with the swing as measured on video: steady speed, 0.73 to 1.58 seconds."""
    _, sim, _ = play("lullaby", scene, seconds=70, sim={"song": song})
    print(song, scene, sim.caught, sim.lost, sim.hits, sim.chances, sim.off_beat)
    assert sim.lost == 0 and sim.hits >= sim.chances * 0.75 and sim.off_beat <= 3


@pytest.mark.parametrize("mode", ["normal", "lullaby"])
@pytest.mark.parametrize("scene", ["night", "player"])
def test_it_casts_again_soon_after_a_catch(mode, scene):
    """The news about the catch, written where the bar was, used to be played like another reel."""
    game, seen = {}, []
    from realistic import RealSim as Real
    button = Real._button
    def note(self, down):
        if down and self.caught > len(seen):
            seen.append(self.t - self.landed_at)
        button(self, down)
    Real._button = note
    try:
        engine, sim, logs = play(mode, scene, seconds=70, **{"shake_method": "navigation"})
    finally:
        Real._button = button
    print(mode, scene, [round(v, 1) for v in seen], engine.stats["casts"], sim.caught)
    assert sim.lost == 0 and len(seen) >= 4 and max(seen) < 2.6          # 1.5 of it is the setting Wait before recasting
    assert engine.stats["casts"] <= sim.caught + 1


def test_aria_notes():
    _, sim, _ = play("pinions_aria", "day", seconds=100, seed=2)
    assert sim.lost == 0 and sim.hits / (sim.hits + sim.misses) > 0.8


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
    sim.shakes = 1; sim._shaken(); clock.sleep(1.2)
    look = None
    for place in locate_mirrored(sim.grab(SEARCH), SEARCH):
        look = learn_shape([sim.grab(place).copy() for _ in range(3) if clock.sleep(0.03) is None])
        if look:
            break
    assert look and abs((place[2] - place[0]) * sim.W - sim.L) < 4 and abs((place[1] + place[3]) / 2 * sim.H - sim.y) < max(6, sim.L / 19.15 * 0.13)
    assert abs(look.width - sim.width) < 0.02


def test_dial_position_is_exact():
    clock = FakeClock()
    sim = RealSim(clock, rod="lullaby", scene="night", metronome=True, width=0.55)
    sim.shakes = 1; sim._shaken()
    h = 27 * sim.k * 0.72
    reel = [sim.x0 / sim.W, (sim.y - h) / sim.H, (sim.x0 + sim.L) / sim.W, (sim.y + h) / sim.H]
    dial, box, off = Dial(), dial_area(reel, 16 / 9), []
    for i in range(300):
        clock.sleep(1 / 60)
        sim.progress = 0.5
        x, lit = dial.read(sim.grab(box), reel, box, clock.now(), 16 / 9)
        if i > 60 and abs(sim.angle()) < 70:                     # further out it hides behind the bar
            assert x is not None and len(lit) == 3
            off.append(abs((x - 0.5) * SPAN - sim.angle()))
    assert np.percentile(off, 95) < 2.5


@pytest.mark.parametrize("rod", ["normal", "lullaby", "aria"])
@pytest.mark.parametrize("scene", ["day", "night", "player", "fog", "snow"])
def test_progress_is_read_with_a_stripe_on_it(rod, scene):
    """At night the dark scenery beside the bar was taken for an empty bar, so every catch counted as lost."""
    clock = FakeClock()
    sim = RealSim(clock, rod=rod, scene=scene, size=(2560, 1369), metronome=rod == "lullaby", aria=rod == "aria")
    sim.shakes = 1; sim._shaken(); clock.sleep(1.2)
    h = 27 * sim.k * 0.72
    box = progress_area([sim.x0 / sim.W, (sim.rest - h) / sim.H, (sim.x0 + sim.L) / sim.W, (sim.rest + h) / sim.H], sim.W / sim.H)
    right = seen = 0
    for i in range(80):
        clock.sleep(0.05); sim.grab([0.4, 0.4, 0.5, 0.5]); sim.progress = 0.1 + i / 100
        value = read_progress(sim.grab(box))
        seen += value is not None
        right += value is not None and abs(value - sim.progress) < 0.03
    assert seen >= 60 and right >= seen * 0.95, (right, seen)


@pytest.mark.parametrize("rod", ["normal", "lullaby", "aria"])
@pytest.mark.parametrize("scene", ["day", "night", "player", "fog", "snow"])
def test_the_outline_tells_whether_a_reel_is_on(rod, scene):
    clock = FakeClock()
    sim = RealSim(clock, rod=rod, scene=scene, metronome=rod == "lullaby", aria=rod == "aria")
    sim.shakes = 1; sim._shaken(); clock.sleep(1.5)
    h = 27 * sim.k * 0.72
    reel = [sim.x0 / sim.W, (sim.rest - h) / sim.H, (sim.x0 + sim.L) / sim.W, (sim.rest + h) / sim.H]
    look = lambda: framed(sim.grab(frame_area(reel, 16 / 9)), reel, 16 / 9)
    for _ in range(30):
        clock.sleep(0.1); sim.progress = 0.5
        assert look() >= 1
    sim.state, sim.landed_at = "idle", sim.t
    clock.sleep(0.4)
    for _ in range(30):
        clock.sleep(0.1)
        assert look() == 0
