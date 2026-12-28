# Fisch Macro

Casts, shakes and reels in Fisch by looking at the screen. It only takes screenshots and sends normal
mouse and key input. It never reads game memory. Macros can still break Roblox's or Fisch's rules: use at your own risk.

## Start (Windows)
1. Download **[FischMacro.zip](https://github.com/ItzSkrics/fisch-macro/releases/latest/download/FischMacro.zip)**. All versions are under [Releases](https://github.com/ItzSkrics/fisch-macro/releases).
2. Right-click the ZIP, choose **Extract All** and put the folder somewhere permanent.
3. Install [Python](https://www.python.org/downloads/) 3.10 or newer (3.13 recommended) if you don't have it. Tick **Add python.exe to PATH**.
4. Double-click **Start Fisch Macro.bat**. The first start downloads three small packages.

You only do this once. After that the app updates itself every time you start it, and your settings stay. If a new version
doesn't start, the old one comes back. Turn it off under App, **Update by itself**. See [what's new](CHANGELOG.md).

## No calibration needed
Put your rod in your hand, stand by the water and press **F6**. During the first catches the macro:
- finds the reel bar on your screen, at any window size, and measures its colours;
- measures how your bar moves and how fast the game reacts, and keeps tuning after every catch;
- learns what notes and harpoon marks look like in the special modes.

It remembers all of it. Each mode keeps its own tuning, so it also adapts to each rod. If something seems off, use
**Forget what it learned** under Tuning, Calibration. To do it by hand instead, mark things on that page, or turn off
**Find everything by itself** and **Tune reeling by itself** under Tuning.

Hotkeys: F6 start, F7 pause, **F8 emergency stop**, F4 calibration picture. Ctrl+K in the app changes the mode.

**Mini view** (the button next to the mode, bottom right) shrinks the app to a small window in the game's bottom left corner.

**Shaking.** The macro clicks only the round SHAKE button: a dark disc with a thin ring and the word in the middle. A click
anywhere else pulls your line back in. If no button shows up it casts again after 8 to 15 seconds. A picture of a cast
that got no bite is kept as `last-miss.png` in the settings folder, so the reason can be looked at.

**What a setting does.** Every setting has a tab under it, "What does this do?". *Explain all* opens them all.

## Always perfect cast
Turn on **Always perfect cast** on the Fish page. The macro watches the bar next to your character and lets go when the
white is in the green. Keep that bar in view and don't turn the camera while it casts. If a cast lands just off, it corrects the
timing for the next ones. Perfect casts throw furthest, so leave some water in front of you.

## Make it yours
Open **Look** to pick your own colours and put fish in the water: 57 creatures are drawn into the app, and **Any other fish** adds
a picture of your own (choose, drop or paste it). Pictures stay in the app's settings folder on your PC.

## Which mode for which rod
Open **Modes** and type your rod's name. The finder names the mode and says when a rod's extra minigame isn't played.
Rods without their own minigame work in Normal.

## Skins and recoloured bars
Every reel starts locked: the bar is centred and still for about a second. The macro uses that moment to learn what your
bar, track and fish line look like, so any colour or pattern works. Decorated skins (fangs, flowers, wings, chains) work too: it learns the shading of bar and track and
the shape of the fish marker, and ignores what lies in front. If the reel sits in a completely different place, mark
it by hand in Calibration.

## Experimental modes
Every mode except Normal is experimental. Lullaby was measured on video, Pinion's Aria and Tranquility on real pictures of their
minigames; the others from the Fisch wiki and guides. All of them were only tested on a simulated reel. To get one tuned, equip the rod, press **Record a reel** under Tuning, Calibration and catch one fish by hand.

## If something is off
| What you see | Try |
| --- | --- |
| Reeling got worse, or you changed rod | Forget what it learned |
| Fish lost while going for notes or items | Choose Stay on fish |
| Shaking is slow, or SHAKE isn't clicked | Set Shake method to Press Enter |
| Nothing is found | Close Roblox's console (F9), then Forget what it learned |

## Not tested or not included
- Normal mode has caught fish in the real game. Every other mode was only tested on a simulated minigame, drawn like real screenshots.
- The Mini view's place on the screen hasn't been checked on a real Windows PC.
- No selling, appraising, totems, movement or catch-message reading.

## Adding a mode
Add a file to `fischmacro/modes/` that ends with `MODE = YourMode()`. It appears in the app by itself, with its own
settings, calibration and profiles. Add its rods to `rods.py`. `normal.py` is the smallest example; `pinions_aria.py` shows a custom `Reeler`.

| File | Job |
| --- | --- |
| `vision.py`, `locate.py` | Pixels in, positions out |
| `learn.py` | Learning what notes and items look like |
| `lanes.py` | Tranquility: the rings, the falling notes, when to press |
| `control.py` | When to hold the mouse |
| `knife.py` | Black Fairy: finding the line on the knife and when it reaches the hole |
| `plates.py`, `shapes.py`, `skins.py` | Reading the bar and the fish in any skin |
| `wardrobe.py` | The skins that can be chosen, and keeping new ones |
| `targets.py` | Following every note, item and mark at once, and planning the bar for all of them |
| `fishing.py` | The cast, shake, reel loop |
| `engine.py` | Running, pausing, stopping, errors |
| `castmeter.py` | Finding the cast meter and letting go in the green |
| `dial.py`, `metronome.py` | Lullaby: reading the round metronome, planning the clicks |
| `config.py`, `schema.py` | Saved settings and their validation |
| `windows.py` | The only Windows-specific file |
| `update.py` | Getting new versions from GitHub |
| `web/` | The interface. `fish.js` draws the fish, `look.js` applies your colours |

To release a version: raise `VERSION` in `fischmacro/__init__.py`, note it in `CHANGELOG.md` and push to `main`. Every app picks it up at its next start.

Run the tests with `pip install pytest` and `python -m pytest tests`.
