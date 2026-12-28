"""Following and hitting every target: speeds, spawn patterns, several at once, targets that turn around."""
import numpy as np
import pytest

from fischmacro.learn import learn_items
from fischmacro.targets import Steerer, Tracker
from realistic import play


def rate(sim):
    print("reachable", sim.got, "of", sim.possible, "| all", sim.hits, "of", sim.hits + sim.misses, "| caught", sim.caught, "lost", sim.lost, f"| on fish {np.mean(sim.history):.0%}")
    return sim.got / sim.possible


@pytest.mark.parametrize("scene, seed, sim", [
    ("day", 3, {}),                                      # as on the video: 0.6 window heights a second
    ("night", 7, {"note_gap": 1.0}),
    ("player", 5, {"note_gap": 0.7}),                    # two in the air at any time
    ("day", 2, {"note_gap": 1.0, "note_speed": 0.9}),    # faster than seen so far
    ("snow", 4, {"note_speed": 0.4, "note_gap": 1.2}),
])
def test_notes_at_every_speed_and_rhythm(scene, seed, sim):
    _, game, _ = play("pinions_aria", scene, seconds=70, seed=seed, sim=sim)
    assert rate(game) >= 0.9 and game.lost <= 1 and np.mean(game.history) > 0.6


@pytest.mark.parametrize("mode, scene, seed, sim", [
    ("starshell", "day", 1, {"item_speed": 0.6, "item_gap": (0.4, 1.0)}),
    ("starshell", "night", 4, {"drift": 0.4, "item_speed": 0.5}),            # they slide sideways and turn around
    ("fruitline", "day", 1, {"item_colours": 5}),
    ("candy_cane", "player", 2, {"push": 1.41}),
    ("meteoric", "day", 1, {}),
])
def test_items_of_every_kind(mode, scene, seed, sim):
    """With the bar speed of a real PC. The first catch counts too, although it still learns what they look like."""
    _, game, _ = play(mode, scene, seconds=70, seed=seed, sim={"push": 0.66, **sim})
    assert rate(game) >= 0.8 and game.lost == 0 and np.mean(game.history) > 0.8


def fall(tracker, things, until, fps=60):
    """things: [(x, vx, start, speed)]. Returns what landed, and what was announced at 0.3 seconds before."""
    landed = []
    for i in range(int(until * fps)):
        now = i / fps
        blobs = [(x + vx * (now - s), v * (now - s)) for x, vx, s, v in things if 0 <= v * (now - s) <= 1]
        landed += [(round(now, 2), x) for x, _ in tracker.update(blobs, now)]
    return landed


def test_tracker_follows_many_at_once_and_knows_where_and_when():
    things = [(0.2, 0.0, 0.0, 1.0), (0.24, 0.0, 0.25, 1.0), (0.8, -0.25, 0.1, 1.2), (0.5, 0.0, 0.3, 0.7), (0.52, 0.0, 0.9, 2.0)]
    landed = fall(Tracker(), things, 3)
    assert len(landed) == len(things)
    for (x, vx, s, v) in things:
        assert min(abs(t - (s + 1 / v)) + abs(p - (x + vx / v)) for t, p in landed) < 0.08


def test_tracker_ignores_scenery_and_survives_gaps():
    tracker, landed = Tracker(), []
    for i in range(120):
        now, blobs = i / 60, [(0.7, 0.4)]                  # a lamp that never moves
        y = now * 0.9
        if y <= 1 and not 0.8 < y and i % 5:               # sometimes unseen, and it fades out before it lands
            blobs.append((0.3, y))
        landed += tracker.update(blobs, now)
    assert [round(x, 1) for x, _ in landed] == [0.3]
    assert not tracker.coming(2.0)


@pytest.mark.parametrize("scene, seed", [("day", 1), ("player", 2), ("fog", 5)])
def test_the_bar_is_never_mistaken_when_the_fish_leaves_it(scene, seed):
    """Pinion's Aria turns the bar greyish red then. A light piece of the track used to pass for the bar, for seconds."""
    from fischmacro.modes.base import Reeler
    import realistic
    games, wrong, original, start = [], [], Reeler.read_track, realistic.RealSim.__init__
    def init(self, *a, **k):
        start(self, *a, **k); games.append(self)
    def read(self, strip, s):
        seen, g = original(self, strip, s), games[-1]
        if g.state == "reel" and g.t - g.hooked > 1.7 and seen.left is not None:
            at = lambda f: (g.x0 + f * g.L - s["reel"][0] * g.W) / ((s["reel"][2] - s["reel"][0]) * g.W)
            wrong.append(abs((seen.left + seen.right) / 2 - at(g.pos)) > 0.03)
        return seen
    Reeler.read_track, realistic.RealSim.__init__ = read, init
    try:
        play("pinions_aria", scene, seconds=60, seed=seed)
    finally:
        Reeler.read_track, realistic.RealSim.__init__ = original, start
    assert len(wrong) > 1000 and np.mean(wrong) < 0.01


def drive(targets, fish=0.5, push=0.66, width=0.3, seconds=2.5, pos=0.5, **more):
    """targets: [(x, lands at)]. Plays the bar and returns which it covered, and how often the button changed."""
    steerer, vel, covered, changes, was = Steerer(), 0.0, [], 0, None
    for i in range(int(seconds * 60)):
        now = i / 60
        held = steerer.choose(pos, vel, width, push, push, fish, [(x, t - now, 0.04, 1) for x, t in targets if t > now], worth=1.0, rate=0.24, **more)
        if abs(steerer.gain) < 8e-4 and was is not None:
            held = was
        changes, was = changes + (held != was), held
        for _ in range(4):
            vel += (push if held else -push) / 240
            pos += vel / 240
            if not width / 2 <= pos <= 1 - width / 2:
                pos, vel = min(max(pos, width / 2), 1 - width / 2), -0.35 * vel
        covered += [x for x, t in targets if now < t <= now + 1 / 60 and abs(x - pos) <= width / 2]
    return covered, changes, pos


def test_plans_for_all_targets_not_only_the_next():
    # Sitting in the middle under the first one would be too late for the second: it must take the first at the bar's left edge.
    covered, changes, pos = drive([(0.5, 0.6), (0.93, 1.25)])
    assert covered == [0.5, 0.93] and abs(pos - 0.5) < 0.16 and changes < 25
    assert drive([(0.3, 0.8), (0.55, 0.8)])[0] == [0.3, 0.55]                 # both at once fit under one bar


def test_never_gets_stuck_at_a_wall_and_returns_to_the_fish():
    for start in (0.15, 0.85, 0.151, 0.0, 1.0):
        assert abs(drive([], fish=0.5, pos=start, width=0.3)[2] - 0.5) < 0.13
        assert abs(drive([], fish=0.5, pos=start, width=0.453)[2] - 0.5) < 0.2


def test_leaves_a_wall_however_it_got_there():
    """Looking ahead through the game's delay leaves some speed into the wall, which used to hide the way out."""
    for width in (0.3, 0.303, 0.45):
        for near in (-0.002, 0.0, 0.0002):
            for speed in (0, 0.03, 0.07, 0.4, 1.2):
                steerer = Steerer()
                assert steerer.choose(width / 2 + near, -speed, width, 1.33, 1.33, 0.7, [], worth=1.0, rate=0.24) and steerer.gain > 0.002
                assert not steerer.choose(1 - width / 2 - near, speed, width, 1.33, 1.33, 0.3, [], worth=1.0, rate=0.24) and steerer.gain < -0.002


def test_stays_clear_of_rocks():
    steerer, pos, vel = Steerer(), 0.5, 0.0
    for i in range(72):
        held = steerer.choose(pos, vel, 0.3, 1.0, 1.0, 0.5, [(0.55, 1.2 - i / 60, 0.04, -1)], worth=0.3, rate=0.24)
        vel += (1 if held else -1) / 60
        pos += vel / 60
    assert abs(pos - 0.55) > 0.15 and abs(pos - 0.5) < 0.2


def test_white_names_are_not_items():
    """1.11 took the letters of names over heads for items, because they come and go like items do."""
    rng, frames, times = np.random.default_rng(1), [], []
    for i in range(120):
        img = np.full((120, 260, 3), (60, 90, 120), np.uint8)
        for k in range(10):
            if (i // 12 + k) % 3:
                img[30:38, 40 + k * 18:44 + k * 18] = 250
        frames.append(img); times.append(i * 0.06)
    assert learn_items(frames, times) == {}
    for start, x, colour in ((5, 60, (90, 200, 120)), (50, 200, (235, 120, 60))):           # two falls, each in its own colour
        for i in range(start, start + 40):
            y = (i - start) * 3
            if y < 112:
                frames[i][y:y + 8, x:x + 9] = colour
    found = learn_items(frames, times)
    assert {found["item"], found["item_alt"]} == {"#5AC878", "#EB783C"}
