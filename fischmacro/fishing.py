"""The cast -> shake -> reel loop shared by all fishing modes."""
import threading
import time

import numpy as np

from .autotune import AutoController
from .castmeter import AREA, perfect_hold
from .control import BarController
from .prompt import find_button
from .locate import SEARCH, Layout, locate, progress_area, read_progress, reel_from_progress, usual_place
from .schema import rgb
from .shapes import frame_area, framed, locate_mirrored
from .skins import Watch, learn_look
from .vision import find_reel, find_shake, static_mask


class MacroError(RuntimeError):
    """Stops the macro. The message is shown to the user, so it says how to fix the problem."""


class Interrupted(Exception):
    """The macro was paused; start the cycle again from what is on screen."""


def fish_forever(ctx, mode):
    failed, real, after_catch, resumed = 0, True, False, 0
    while True:
        try:
            ctx.check()
            game = {}
            # What looked like a reel a moment ago but wasn't one must not keep the rod from being cast.
            fresh = not real or not reel_visible(ctx, mode)
            again, real = real is None and resumed < 3, True
            if fresh:
                if again:                          # lost sight of it right away: the line is most likely still in the water
                    resumed += 1
                    ctx.trace("reel lost at once, looking again without casting")
                else:
                    resumed = 0
                    cast(ctx, mode)
                if not shake(ctx, mode, game):
                    failed += 1
                    s = ctx.settings()
                    if after_catch:                # the game may not have been ready yet, so give it longer next time
                        ctx.rest = min(1.8, ctx.rest + 0.6)
                    after_catch = False
                    if failed >= s["max_failed"]:
                        raise MacroError(f"{failed} {'cast' if failed == 1 else 'casts in a row'} got no bite. Check that your rod is out and you face the water, "
                                         "then check the reel bar in Calibration.")
                    if s["requip"]:
                        ctx.key(s["rod_slot"])
                        ctx.sleep(0.6)
                    continue
                elif after_catch:
                    ctx.rest = max(0.0, ctx.rest - 0.1)
            failed, after_catch = 0, True
            if game.get("found"):
                mode.play(ctx, mode, game["found"])
            else:
                real = reel(ctx, mode, fresh)
                if real is None:
                    after_catch = False
                    continue
            ctx.phase("Waiting to cast")
            ctx.sleep(ctx.settings()["recast_delay"] / 1000 + ctx.rest)
        except Interrupted:
            continue


def reel_visible(ctx, mode, tally=None, watch=None):
    reeler = mode.reeler(mode, ctx.settings)
    reeler.aspect = ctx.aspect
    # Two frames in a row, so a single odd frame can't start a reel.
    for _ in range(2):
        seen = reeler.read(ctx.grab(reeler.region()), ctx.now())
        if not (seen.visible and seen.sure):
            if ctx.settings()["auto_find"]:
                look = watch.add(reeler.track, ctx.now()) if watch else None
                if look:
                    ctx.look = look                # a recoloured bar: it can only be recognised by its shape
                    return True
                known = ctx.found == ctx.backend.size() or ctx.sure
                if ctx.now() - ctx.searched > (2.5 if known else 0.35) and find_layout(ctx):
                    return True
            if tally is not None:
                tally["fish"] += seen.fish is not None
                tally["bar"] += seen.left is not None
            return False
        ctx.sleep(0.015)
    if not ctx.settings()["auto_find"] or on_screen(ctx) >= max(1, ctx.outline):
        ctx.unframed = None
        return True
    if ctx.outline:
        return False                       # this rod's reels have a clear outline, so without one it isn't a reel
    # Something reads like a reel, but its outline isn't there: text or scenery. Only believed when it stays.
    ctx.unframed = ctx.unframed or ctx.now()
    if ctx.now() - ctx.unframed < 1.2:
        return False
    ctx.unframed = None
    return True


def on_screen(ctx):
    """Is the outline of the reel display there? Works even while the fish or the bar can't be read."""
    reel = ctx.settings()["reel"]
    return outline_at(ctx, reel)


def outline_at(ctx, reel):
    return framed(ctx.grab(frame_area(reel, ctx.aspect)), reel, ctx.aspect)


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
            return min(limit, max(7.0 if clicking else 9.0, 2 * self.ctx.wait + 3))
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
    tally, watch, prompts = {"fish": 0, "bar": 0}, Watch(ctx.wear(mode)[0]), Prompts(ctx)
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
    ctx.empty += 1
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
        for place in [Layout(box, None, None) for box in locate_mirrored(screen, SEARCH)] + [reel_from_progress(screen), usual_place(ctx.aspect)]:
            if place and _fits(ctx, place) and outlined(ctx, place) and _is_reel(ctx, place):
                found = place
                break
    if found is not None:
        found = _settled(ctx, found)
    if found is None or not _fits(ctx, found, True) or not outlined(ctx, found):
        return None
    ctx.empty, ctx.placed = 0, ctx.now()
    first = not ctx.found
    ctx.found = ctx.backend.size()
    ctx.learn("shared", {**found.values(), "window": None})           # proven by the first reel that goes well with it
    if first:
        ctx.log("success", "Found your reel bar automatically.")
    return found


def _settled(ctx, place):
    """The display slides up from below for more than half a second. Waits until it stands still, then says where.
    None when it goes away instead."""
    start, lost, still = ctx.now(), 0, 0
    wide = place.reel[2] - place.reel[0]
    while ctx.now() - start < 1.5:
        ctx.sleep(0.03)
        screen = ctx.grab(SEARCH)
        here = locate(screen)
        options = [here] if here else []
        options += [Layout(box, None, None) for box in locate_mirrored(screen, SEARCH)]
        options = [o for o in options if abs(o.reel[2] - o.reel[0] - wide) < wide * 0.02]
        if not options:
            lost += 1
            if lost > 6:                   # seen once, but never as part of a whole display
                return place if start_is_plain(ctx, place) else None
            continue
        near = min(options, key=lambda o: abs(o.reel[1] - place.reel[1]))
        moved = abs(near.reel[1] - place.reel[1])
        lost, place = 0, near
        still = still + 1 if moved < 0.0012 else 0
        if still >= 3:
            break
    ctx.searched = ctx.now()
    return place


def _fits(ctx, place, stands=False):
    """Is it as large as a reel bar, and once it stands still, also in the right place? The one that was already used for a
    whole reel says exactly how it has to be. Before that: on every picture and video so far it was 40% of the window
    wide and near its bottom. Only after two casts without a reel is something else accepted, if it has a full outline."""
    x0, y0, x1, y1 = place.reel
    if ctx.sure:
        reel = ctx.settings()["reel"]
        return abs((x1 - x0) / (reel[2] - reel[0]) - 1) < 0.03 and (not stands or abs(y0 + y1 - reel[1] - reel[3]) < 0.03)
    usual = 0.375 < x1 - x0 < 0.435 and (not stands or 0.80 < (y0 + y1) / 2 < 0.92)
    return usual or (ctx.empty >= 2 and (not stands or outline_at(ctx, place.reel) == 2))


def outlined(ctx, place):
    """Has this place as much of an outline as the reels before it had?"""
    return not ctx.outline or outline_at(ctx, place.reel) >= ctx.outline


def start_is_plain(ctx, place):
    """Some skins hide the ends of the track. Then the bar and the fish themselves have to be readable."""
    return _is_reel(ctx, place)


def _is_reel(ctx, place):
    """Looks closely at a place where a reel may be."""
    strips = []
    for _ in range(3):
        strips.append(ctx.grab(place.reel).copy())
        ctx.sleep(0.03)
    if any(q.shape != strips[0].shape for q in strips):                # the window was just resized
        return False
    look = learn_look(strips, ctx.prefer)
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
    reeler.aspect = ctx.aspect
    reeler.fresh = fresh
    if s["auto_tune"]:
        bar = AutoController(ctx.learned(mode.id), ctx.tuner, fresh)
        ctx.tuner = bar.tuner
    else:
        bar = BarController(ctx.settings)
    start = last_seen = ctx.now()
    last_fish, changed = 0.5, -9.0
    prefer, saved = ctx.wear(mode)                 # the skin chosen for this mode, if any
    watch, area = Watch(prefer) if s["auto_find"] else None, s["reel"]
    if s["auto_find"]:
        reeler.look = ctx.look or saved()          # as it was a moment ago; read anew while the bar is locked
    frozen = Frozen(start)
    settled = ctx.sure or start - ctx.placed < 2
    checked, progress, read_at = not s["auto_find"] or settled, None, 0.0
    outline, looked, gone, checks = 0, start, 0, s["auto_find"]        # is the display itself still on screen?
    steady, shown = 0, [0, 0, 0]
    while True:
        now = ctx.now()
        if not checked and now - start > 0.6:      # the bar slides into place first
            checked = True
            find_layout(ctx)
            now = ctx.now()
            if ctx.settings()["reel"] != area:     # measured more exactly, so look again too
                old, area, watch = area, ctx.settings()["reel"], Watch(prefer)
                wide, high = ctx.backend.size()
                pixels = lambda r: (round(r[2] * wide) - round(r[0] * wide), round(r[3] * high) - round(r[1] * high))
                if pixels(old) != pixels(area) or abs(old[1] - area[1]) * high > 4:
                    reeler.look = None             # what was learned doesn't fit any more; otherwise it stays
        image = ctx.grab(reeler.region())
        now = ctx.now()                            # the picture shows this moment, not the one before the capture
        seen = reeler.read(image, now)
        s = ctx.settings()
        if watch and fresh and now - start < 1.6:
            look = watch.add(reeler.track, now)
            if look:
                if hasattr(look, "like"):
                    look.like(ctx.look)
                ctx.memory.keep_skin(watch.strips[-1], look)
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
        if seen.fish is None and seen.left is not None and now - last_seen < (1.5 if outline and not gone else 0.4):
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
            bar.score(seen.fish, target, now, tune=not getattr(reeler, "leaving", False))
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
        if checks and now - looked > (0.25 if whole and not gone else 0.07):
            looked = now
            there = on_screen(ctx)
            shown[there] += 1
            if now - start > 0.8:                  # what it shows nearly all the time is what this skin has
                steady = shown[1] + shown[2]
                outline = 2 if shown[2] > 0.9 * sum(shown) else 1 if steady > 0.8 * sum(shown) else 0
            gone = 0 if there else gone + 1
        if outline and gone >= 2:
            break                                  # it left the screen, so the rod can be cast again
        if not seen.visible and now - last_seen > (8 if outline and not gone else s["reel_lost"] / 1000):
            break
        if s["auto_find"] and now - read_at > 0.2 and not gone:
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
        return None                                # a flicker, not a catch
    ctx.stats["on_fish"] = f"{bar.on_fish:.0%}"
    progress = reeler.final_progress(progress, last_seen)
    if progress is not None and not 0.3 < progress < 0.7:
        ctx.stats["caught" if progress >= 0.7 else "lost"] += 1
    if seconds > 3 and bar.on_fish > 0.5 and steady >= 6:
        ctx.outline = max(ctx.outline, outline)
    if seconds > 3 and bar.on_fish > 0.5 and outline and ctx.placed > start - 3 and s["auto_find"] and not ctx.sure:
        ctx.learn("shared", {"window": list(ctx.backend.size())})      # this place is right: no need to search again
    ctx.caught(seconds, bar.on_fish, None if progress is None or 0.3 <= progress <= 0.7 else progress > 0.7)
    learned = bar.finish()
    if learned:
        ctx.learn(mode.id, learned)
    ctx.trace(f"reel {seconds:.1f}s, on fish {bar.on_fish:.0%}, progress {progress if progress is None else round(progress, 2)}, learned {learned}")
    reeler.finish(ctx, seconds)
    return True
