"""The cast -> shake -> reel loop shared by all fishing modes."""
import threading
import time

import numpy as np

from .autotune import AutoController
from .castmeter import AREA, perfect_hold
from .control import BarController
from .prompt import find_button
from .locate import SEARCH, Layout, locate, progress_area, read_progress, reel_from_progress
from .schema import rgb
from .shapes import locate_mirrored
from .skins import Watch, learn_look
from .vision import find_reel, find_shake, static_mask


class MacroError(RuntimeError):
    """Stops the macro. The message is shown to the user, so it says how to fix the problem."""


class Interrupted(Exception):
    """The macro was paused; start the cycle again from what is on screen."""


def fish_forever(ctx, mode):
    failed, real, after_catch = 0, True, False
    while True:
        try:
            ctx.check()
            game = {}
            # What looked like a reel a moment ago but wasn't one must not keep the rod from being cast.
            fresh = not real or not reel_visible(ctx, mode)
            real = True
            if fresh:
                cast(ctx, mode)
                if not shake(ctx, mode, game):
                    failed += 1
                    s = ctx.settings()
                    if after_catch:                # the game may not have been ready yet, so give it longer next time
                        ctx.rest = min(3.0, ctx.rest + 0.6)
                    after_catch = False
                    if failed >= s["max_failed"]:
                        raise MacroError(f"{failed} {'cast' if failed == 1 else 'casts in a row'} got no bite. Check that your rod is out and you face the water, "
                                         "then check the reel bar in Calibration.")
                    if s["requip"]:
                        ctx.key(s["rod_slot"])
                        ctx.sleep(0.6)
                    continue
            failed, after_catch = 0, True
            if game.get("found"):
                mode.play(ctx, mode, game["found"])
            else:
                real = reel(ctx, mode, fresh)
            ctx.phase("Waiting to cast")
            ctx.sleep(ctx.settings()["recast_delay"] / 1000 + ctx.rest)
        except Interrupted:
            continue


def reel_visible(ctx, mode, tally=None, watch=None):
    reeler = mode.reeler(mode, ctx.settings)
    # Two frames in a row, so a single odd frame can't start a reel.
    for _ in range(2):
        seen = reeler.read(ctx.grab(reeler.region()), ctx.now())
        if not (seen.visible and seen.sure):
            if ctx.settings()["auto_find"]:
                look = watch.add(reeler.track, ctx.now()) if watch else None
                if look:
                    ctx.look = look                # a recoloured bar: it can only be recognised by its shape
                    return True
                if ctx.now() - ctx.searched > (0.35 if ctx.found != ctx.backend.size() else 2.5) and find_layout(ctx):
                    return True
            if tally is not None:
                tally["fish"] += seen.fish is not None
                tally["bar"] += seen.left is not None
            return False
        ctx.sleep(0.015)
    return True


def cast(ctx, mode):
    s = ctx.settings()
    ctx.phase("Casting")
    ctx.move(0.5, 0.45)
    ctx.sleep(0.05)
    if s["shake_method"] == "click" and s["shake_ignore_static"]:
        ctx.static = static_mask(ctx.grab(s["shake"]), rgb(s["shake_colour"]), s["tolerance"])
    else:
        ctx.static = None
    perfect = s.get("perfect_cast") and ctx.unseen < 3
    before = ctx.grab(AREA) if perfect else None
    ctx.mouse(True)
    if perfect:
        delay = ctx.learned(mode.id).get("delay", s["game_delay"] / 1000)
        result = perfect_hold(ctx, before, ctx.now(), delay)
        blocked = result == "blocked"
    else:
        # Without the meter in sight, hold as long as the perfect casts so far needed.
        hold = ctx.learned("cast").get("time") if s.get("perfect_cast") else None
        hold = hold or s["cast_hold"] / 1000
        ctx.sleep(hold / 2)
        blocked = not ctx.backend.left_is_down()
    if blocked:                            # Windows drops input to programs with higher rights without an error
        ctx.mouse(False)
        ctx.blocked += 1
        if ctx.blocked < 3:                # you clicking at the same moment looks the same, so try again first
            ctx.sleep(1)
            raise Interrupted
        raise MacroError("Windows is blocking the mouse click, so the rod can't cast. Close Fisch Macro, then right-click "
                         "Start Fisch Macro.bat and choose Run as administrator.")
    ctx.blocked = 0
    if perfect:
        note_cast(ctx, result)
    else:
        ctx.sleep(hold / 2)
        ctx.mouse(False)
    ctx.stats["casts"] += 1
    if s["shake_method"] != "navigation":  # Enter can start at once; it does nothing until a button is there
        ctx.sleep(s["cast_settle"] / 1000)


def note_cast(ctx, result):
    if result is None:
        ctx.unseen += 1
        ctx.trace("cast meter not seen")
        if ctx.unseen == 3:
            ctx.log("warning", "The cast meter can't be seen, so casts use a fixed hold time for now. Turn the camera so the bar next to your character is in view, then start again.")
        return
    ctx.unseen = 0
    ctx.stats["seen"] = ctx.stats.get("seen", 0) + 1
    ctx.stats["perfect"] = ctx.stats.get("perfect", 0) + result


WIDE = [0.02, 0.06, 0.98, 0.90]                # SHAKE can also pop up near the edges


class Prompts:
    """Says where to click during one cast. Every click beside the button pulls the line back in."""

    def __init__(self, ctx):
        self.ctx, self.start = ctx, ctx.now()
        self.last, self.spot, self.clicked = self.start, None, -9.0      # the last button, where, and when it was clicked
        self.guesses, self.looks, self.waited = 0, 0, 0.0
        self.before, self.bad, self.stuck, self.looked = None, [], None, -9.0

    def patience(self, limit, clicking=True):
        """How long to wait for a button before deciding that the line isn't in the water."""
        if self.ctx.buttons or self.ctx.wait:
            # With Enter most buttons are gone before they can be seen, so not seeing one means less.
            return min(limit, max(8.0 if clicking else 14.0, 2 * self.ctx.wait + 3))
        return min(limit, 15.0 if clicking else limit)

    def ignored(self, s):
        """Enter is being pressed all the time. Returns a button that stays anyway, so it has to be clicked."""
        now = self.ctx.now()
        if now - self.looked < 0.25:
            return None                                    # looking takes time, and the reel may start any moment
        self.looked = now
        spot = self.look(s, guess=False)
        if spot is None:
            if now - self.last > 0.5:
                self.stuck = None
            return None
        if self.stuck and abs(spot[0] - self.stuck[0]) < 0.012 and abs(spot[1] - self.stuck[1]) < 0.02:
            return spot if now - self.stuck[2] > 0.9 else None
        self.stuck = (*spot, now)
        return None

    def look(self, s, guess=True):
        """The place to click now, as fractions of the window, or None."""
        ctx, now = self.ctx, self.ctx.now()
        self.looks += 1
        box = WIDE if now - self.last > 1.2 and self.looks % 2 else s["shake"]
        height = ctx.backend.size()[1]
        hit = find_button(ctx.grab(box), height)
        now = ctx.now()
        if hit:
            spot = box[0] + hit[0] * (box[2] - box[0]), box[1] + hit[1] * (box[3] - box[1])
            again = self.spot and abs(spot[0] - self.spot[0]) < 0.012 and abs(spot[1] - self.spot[1]) < 0.02
            if again and now - self.clicked < 0.25:
                return None                                # just clicked; it needs a moment to disappear
            self.waited = max(self.waited, now - self.last)
            self.last, self.spot, self.clicked = now, spot, now
            ctx.buttons += 1
            return spot
        if not guess or ctx.buttons or ctx.guessing < 0 or now - self.start < (0.3 if ctx.guessing > 0 else 4):
            return None
        return self._guess(s, now)

    def _guess(self, s, now):
        """Only while no real button was ever seen, e.g. because a skin changed it: new white letters that stand still."""
        box = s["shake"]
        hit = find_shake(self.ctx.grab(box), rgb(s["shake_colour"]), s["tolerance"], self.ctx.static)
        still, self.before = hit and self.before and abs(hit[0] - self.before[0]) < 0.01 and abs(hit[1] - self.before[1]) < 0.01, hit
        if not still or any(abs(hit[0] - x) < 0.05 and abs(hit[1] - y) < 0.05 and n >= 2 for x, y, n in self.bad):
            return None
        for b in self.bad:
            if abs(hit[0] - b[0]) < 0.05 and abs(hit[1] - b[1]) < 0.05:
                b[2] += 1
                break
        else:
            self.bad.append([*hit, 1])
        self.guesses, self.last, self.before = self.guesses + 1, now, None
        return box[0] + hit[0] * (box[2] - box[0]), box[1] + hit[1] * (box[3] - box[1])

    def bite(self):
        """The reel started, so whatever was clicked was right."""
        self.ctx.wait = max(self.ctx.wait, self.waited, self.ctx.now() - self.last)
        if self.guesses and not self.ctx.buttons:
            self.ctx.guessing = 1

    def nothing(self):
        if self.guesses and not self.ctx.buttons and self.ctx.guessing < 1:
            self.ctx.guessing -= 0.5                       # two casts lost to guesses are enough


ENTER_EVERY = 0.02


class EnterSpam:
    """Presses Enter every 20 ms on a thread of its own, so looking at the screen never slows it down."""

    def __init__(self, ctx, on):
        self.ctx, self.on, self.off = ctx, on, threading.Event()
        self.thread = None

    def __enter__(self):
        if self.on and not self.ctx.clock.instant:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
        return self

    def __exit__(self, *_):
        self.off.set()
        if self.thread:
            self.thread.join(1)

    def _run(self):
        engine, backend = self.ctx.engine, self.ctx.backend
        due = time.perf_counter()
        try:
            while not self.off.is_set() and not engine._stop.is_set():
                if not engine._pause.is_set() and backend.focused():       # never type into another program
                    backend.key("Enter", ENTER_EVERY / 2)
                due = max(due + ENTER_EVERY, time.perf_counter())
                self.off.wait(max(0.001, due - time.perf_counter()))
        except Exception as e:                     # the window is gone: the main loop meets the same problem and reports it
            self.ctx.trace(f"Enter stopped: {e}")

    def step(self):
        """For test clocks, where no second thread can run along."""
        if self.on and self.thread is None:
            self.ctx.key("Enter")


def shake(ctx, mode, game):
    with EnterSpam(ctx, ctx.settings()["shake_method"] == "navigation") as enter:
        return _shake(ctx, mode, game, enter)


def _shake(ctx, mode, game, enter):
    ctx.phase("Shaking")
    start = ctx.now()
    tally, watch, prompts = {"fish": 0, "bar": 0}, Watch(), Prompts(ctx)
    while ctx.now() - start < ctx.settings()["bite_timeout"]:
        if mode.appears:
            game["found"] = mode.appears(ctx, mode, game)
            if game["found"]:
                prompts.bite()
                return True
        if reel_visible(ctx, mode, tally, watch):
            prompts.bite()
            return True
        s = ctx.settings()
        enter.step()
        spot = prompts.ignored(s) if enter.on else prompts.look(s)
        if spot:
            ctx.click(*spot)
        if ctx.now() - prompts.last > prompts.patience(s["bite_timeout"], not enter.on):
            ctx.trace(f"no SHAKE button for {ctx.now() - prompts.last:.0f}s, {ctx.buttons} seen so far")
            break
        ctx.sleep(ENTER_EVERY if enter.on else s["shake_interval"] / 1000)
    prompts.nothing()
    ctx.missed()
    ctx.log("warning", f"No bite after {ctx.now() - start:.0f} seconds, so the line is probably not in the water. Casting again.")
    if tally["fish"] > 20 and not ctx.settings()["auto_find"]:
        ctx.log("warning", "The fish line was visible but your bar wasn't. Pick the colour of Your bar again in Calibration.")
    elif tally["bar"] > 20 and not ctx.settings()["auto_find"]:
        ctx.log("warning", "Your bar was visible but the fish line wasn't. Pick the Fish marker colour again in Calibration.")
    return False


def find_layout(ctx):
    """Looks for the reel bar on the whole screen. Remembers and returns it when found."""
    ctx.searched = ctx.now()
    screen = ctx.grab(SEARCH)
    found = locate(screen)
    if found is None:                      # another skin, or something bright behind it: go by shape and progress bar
        for place in [Layout(box, None, None) for box in locate_mirrored(screen, SEARCH)] + [reel_from_progress(screen)]:
            if place and _is_reel(ctx, place):
                found = place
                break
        if found is None:
            return None
    first = not ctx.found
    ctx.found = ctx.backend.size()
    ctx.learn("shared", found.values())
    if first:
        ctx.log("success", "Found your reel bar automatically.")
    return found


def _is_reel(ctx, place):
    """Looks closely at a place where a reel may be."""
    strips = []
    for _ in range(3):
        strips.append(ctx.grab(place.reel).copy())
        ctx.sleep(0.03)
    look = learn_look(strips)
    if look is not None:
        ctx.look = look
        return True
    # Not at its start any more. The game's own look, or the skin of the last reel, can still be recognised.
    seen = [find_reel(q, STANDARD_FISH, [STANDARD_BAR], 20) for q in strips]
    if ctx.look is not None:
        seen = seen if all(q.visible and q.sure for q in seen) else [ctx.look.read(q) for q in strips]
    return all(q.visible and q.sure for q in seen)


STANDARD_FISH, STANDARD_BAR = (67, 75, 91), (241, 241, 241)


class Frozen:
    """Notices a picture that only looks like a reel: nothing in it moves, whatever the mouse does."""

    def __init__(self, now):
        self.since, self.at = now, None

    def add(self, now, fish, bar, progress):
        at = fish, bar, progress or 0.0
        if self.at is None or any(abs(a - b) > 0.004 for a, b in zip(at, self.at)):
            self.at, self.since = at, now
        return now - self.since > 8


def reel(ctx, mode, fresh=True):
    """Plays one reel. False when it turned out not to be one."""
    ctx.phase("Reeling")
    s = ctx.settings()
    reeler = mode.reeler(mode, ctx.settings)
    reeler.fresh = fresh
    if s["auto_tune"]:
        bar = AutoController(ctx.learned(mode.id), ctx.tuner, fresh)
        ctx.tuner = bar.tuner
    else:
        bar = BarController(ctx.settings)
    start = last_seen = ctx.now()
    last_fish, changed = 0.5, -9.0
    watch, area = Watch() if s["auto_find"] else None, s["reel"]
    if s["auto_find"]:
        reeler.look = ctx.look                     # as it was a moment ago; read anew while the bar is locked
    frozen = Frozen(start)
    checked, progress, read_at = not s["auto_find"], None, 0.0
    while True:
        now = ctx.now()
        if not checked and now - start > 0.6:      # the bar slides into place first
            checked = True
            find_layout(ctx)
            now = ctx.now()
            if ctx.settings()["reel"] != area:     # measured more exactly, so look again too
                area, reeler.look, watch = ctx.settings()["reel"], None, Watch()
        image = ctx.grab(reeler.region())
        now = ctx.now()                            # the picture shows this moment, not the one before the capture
        seen = reeler.read(image, now)
        s = ctx.settings()
        if watch and fresh and now - start < 1.6:
            look = watch.add(reeler.track, now)
            if look:
                reeler.look, ctx.look, watch = look, look, None
                seen = reeler.read_track(reeler.track, s)
                told = None if look.plain else look.describe()
                if told and told != ctx.skin_told:
                    ctx.log("info", "Your reel bar has its own colours. Learned them.")
                    ctx.trace(f"look: {told}")
                ctx.skin_told = told
        whole = seen.visible
        if seen.left is not None:
            bar.observe(seen.left, seen.right, now)
        elif seen.fish is not None and bar.pos is not None and now - last_seen < 0.4:
            bar.coast(now)
            seen.left, seen.right = max(0.0, bar.pos - bar.width / 2), min(1.0, bar.pos + bar.width / 2)
        if seen.fish is None and seen.left is not None and now - last_seen < 0.4:
            seen.fish = last_fish
        if seen.visible:
            last_seen, last_fish = now if whole else last_seen, seen.fish
            target = reeler.target(seen, bar, now, ctx.stats)
            hold = bar.hold(target, now)
            if hold != ctx.held and now - changed < 0.018:
                hold = ctx.held                    # faster than a game frame would simply be missed
            hold = reeler.steer(hold, target, seen, bar, now, ctx.stats)
            if hold != ctx.held:
                changed = now
            ctx.mouse(hold)
            bar.pressed(hold, ctx.now())
            bar.score(seen.fish, target, now)
            bar.refine(now)
            reeler.act(ctx, bar, now)
            ctx.live({"fish": round(seen.fish, 4), "bar": [round(seen.left, 4), round(seen.right, 4)],
                      "target": round(target, 4), "hold": hold, "progress": progress, **reeler.live()})
            if whole and frozen.add(now, seen.fish, (seen.left + seen.right) / 2, progress):
                ctx.mouse(False)
                ctx.live(None)
                ctx.look = None
                ctx.trace("not a reel: nothing in it moved for 8s")
                return False
        elif now - last_seen > s["reel_lost"] / 1000:
            break
        if s["auto_find"] and now - read_at > 0.2:
            read_at = now
            width, height = ctx.backend.size()
            value = read_progress(ctx.grab(progress_area(s["reel"], width / height)))
            if value is not None and seen.visible:
                progress = reeler.progress = value
        ctx.sleep(0.004)
    ctx.mouse(False)
    ctx.live(None)
    seconds = last_seen - start
    if seconds < 1:
        return False                               # a flicker, not a catch
    ctx.stats["on_fish"] = f"{bar.on_fish:.0%}"
    if progress is not None and not 0.3 < progress < 0.7:
        ctx.stats["caught" if progress >= 0.7 else "lost"] += 1
    ctx.caught(seconds, bar.on_fish, None if progress is None or 0.3 <= progress <= 0.7 else progress > 0.7)
    learned = bar.finish()
    if learned:
        ctx.learn(mode.id, learned)
    ctx.trace(f"reel {seconds:.1f}s, on fish {bar.on_fish:.0%}, progress {progress if progress is None else round(progress, 2)}, learned {learned}")
    reeler.finish(ctx, seconds)
    return True
