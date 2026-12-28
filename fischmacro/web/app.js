import { call } from "./api.js";
import { calibratePage } from "./calibrate.js";
import { LABEL, diagram, kindOf } from "./diagram.js";
import { Aquarium, applyLook, skinImage } from "./look.js";
import { lookPage } from "./lookpage.js";
import { Stage } from "./stage.js";
import { aboutTab, ask, button, el, explainAll, ico, initTooltips, keyButton, levelIcon, settingGroups, toast } from "./ui.js";

const $ = (id) => document.getElementById(id);
const STATUS = { idle: "Idle", running: "Running", paused: "Paused", stopped: "Stopped", error: "Error" };
const PAGES = [["fish", "Fish", "fish"], ["modes", "Modes", "rod"], ["tuning", "Tuning", "tune"], ["look", "Look", "look"], ["app", "App", "app"]];
const clock = (s) => [Math.floor(s / 3600), Math.floor(s / 60) % 60, Math.floor(s) % 60].map((n, i) => (i ? String(n).padStart(2, "0") : n)).join(":");
const plain = (text) => text.trim().toLowerCase().replaceAll("’", "'");

const app = {
  boot: null, config: null, state: null, events: [], page: "fish", tab: { tuning: "settings", app: "settings" }, view: null, mini: null,
  get mode() { return this.boot.modes.find((m) => m.id === this.config.active_mode); },
  get slot() { return this.config.modes[this.config.active_mode]; },
  get values() { return this.slot.values; },
  notify(level, text) { if (this.config?.app.toasts !== false || level === "error") toast(level, text); },
  /** Call the macro. Problems are shown to the user; returns undefined if it failed. */
  async run(action, args) {
    try { return (await call(action, args)) ?? true; } catch (e) { this.notify("error", e.message); return undefined; } finally { poll(); }
  },
  /** Same, for calls that return the new configuration. */
  async change(action, args) {
    const config = await this.run(action, args);
    if (!config) return false;
    this.config = config; paint(); return true;
  },
  get calm() { return this.config.app.reduce_motion || matchMedia("(prefers-reduced-motion: reduce)").matches; },
  refreshLook() { aquarium.refresh(!this.mini && this.config.look.everywhere && this.config.look.fish.length > 0, this.calm); },
  saveValue(key, value) { return this.change("set_value", { mode: this.mode.id, key, value }); },
};

const aquarium = new Aquarium($("aquarium"));

// --- pages --------------------------------------------------------------------------
const head = (title, text, ...tools) => el("div", { class: "head" }, el("div", {}, el("h1", {}, title), text && el("p", {}, text)), tools.length ? el("div", { class: "tools" }, tools) : null);

/** What the big line on the water says. */
function headline(s) {
  if (s.status === "error") return ["The macro stopped", s.error || "Look under Activity for the reason."];
  if (s.status === "paused") return ["Paused", s.phase === "Paused" ? "" : s.phase];
  if (s.active) {
    const p = s.live?.progress;
    if (s.live?.resonance) return ["Resonance", "Only the notes matter now."];
    if (s.live) return ["Reeling", s.live.lanes ? "Playing the notes" : s.live.bar && s.live.fish >= s.live.bar[0] && s.live.fish <= s.live.bar[1] ? (p != null ? `On the fish, ${Math.round(p * 100)}% there` : "On the fish") : "Getting back to the fish"];
    return [s.phase, { Casting: app.config.app.perfect_cast ? "Waiting for the green" : "Throwing the line out", Shaking: "Waiting for a bite", "Waiting to cast": "Next cast in a moment" }[s.phase] || ""];
  }
  if (!app.boot.can_run) return ["Fishing needs Windows", "You can still try a practice run here."];
  return s.roblox ? ["Ready to fish", "Stand by the water with your rod out, then press Start."] : ["Open Roblox first", "Join Fisch and hold your rod, then come back here."];
}

function fishPage() {
  const m = app.mode, v = app.values, canvas = el("canvas", { role: "img", "aria-label": "Live view: your bar, the fish and how far the catch is" }), stage = new Stage(canvas);
  const title = el("h1"), sub = el("p"), landing = el("div", { class: "landing" }), alert = el("div"), stats = el("dl", { class: "numbers" }), strip = el("div", { class: "catches" }), legend = el("div", { class: "legend" }), ready = el("ul", { class: "rows" });
  const perfect = app.config.app.perfect_cast, auto = v.auto_find, uncalibrated = !auto && [...m.regions, ...m.colours].every((d) => JSON.stringify(v[d.key]) === JSON.stringify(d.default));
  const node = el("div", {}, el("div", { class: "sea" }, canvas, el("div", { class: "sea-head" }, el("div", {}, title, sub)), landing),
    el("div", { class: "fishing" }, alert, stats, el("div", { class: "two" },
      el("section", {}, el("h2", {}, "Last catches"), strip, legend),
      el("section", {}, el("h2", {}, "Checks"), ready))));
  let readyKey = "", statKey = "", catchKey = "", lastCatch = app.state.catches.at(-1)?.id ?? 0, alertKey, headKey = "";
  return { node, tick(s) {
    stage.update(s, { kind: kindOf(m), calm: app.calm });
    const [a, b] = headline(s), hk = `${a}|${b}|${s.practice}`;
    if (hk !== headKey) { headKey = hk; title.textContent = a; sub.textContent = b; landing.replaceChildren(...(s.active && s.practice ? [el("b", {}, "Practice"), el("span", {}, "Nothing is sent to Roblox")] : [])); }

    const count = s.stats.caught ?? 0, rate = s.elapsed > 90 && count ? Math.round(count / s.elapsed * 3600) : null;
    const mine = s.run_mode === m.id ? s.stats : {}, show = m.stats.filter(([k]) => k !== "caught").map(([k, label]) => [label, mine[k] ?? 0]);
    show.unshift(["Caught", mine.caught ?? 0], ["Fish per hour", rate ?? "–"], ["Time", clock(s.elapsed)]);
    if (perfect) show.push(["Perfect casts", mine.seen ? `${mine.perfect} of ${mine.seen}` : "–"]);
    const sk = JSON.stringify(show);
    if (sk !== statKey) { statKey = sk; stats.replaceChildren(...show.map(([k, val]) => el("div", {}, el("dt", {}, k), el("dd", { class: "num" }, String(val))))); }

    const latest = s.catches.at(-1);
    if (latest && latest.id > lastCatch) { lastCatch = latest.id; if (latest.landed !== false) stage.caught(); }
    const ck = `${latest?.id}|${s.totals.caught}|${s.totals.lost}`;
    if (ck !== catchKey) {
      catchKey = ck;
      const all = s.totals.caught + s.totals.lost, word = (c) => (c.landed ? "Caught" : c.landed === false ? "Lost" : "Finished, result not read");
      strip.replaceChildren(...(s.catches.length ? s.catches.slice(-40).map((c) => el("i", { class: c.landed ? "" : c.landed === false ? "lost" : "unknown", style: `height:${Math.max(6, c.on * 100)}%`, "data-tip": `${word(c)} in ${c.seconds} s, on the fish ${Math.round(c.on * 100)}% of the time${c.practice ? " (practice)" : ""}` }))
        : [el("p", {}, "Every catch adds a bar here. The taller it is, the better your bar stayed on the fish.")]));
      legend.replaceChildren(el("span", {}, s.catches.length ? "Height: time on the fish" : ""), el("span", { "data-tip": "Counted since version 1.5. Practice runs don't count." }, all ? `${s.totals.caught} caught and ${s.totals.lost} lost in total` : ""));
    }
    if (alertKey !== s.error) { alertKey = s.error; alert.hidden = !s.error; alert.replaceChildren(...(s.error ? [el("div", { class: "note error" }, ico("error"), el("div", {}, s.error), button("Open activity", null, () => go("app", "activity")))] : [])); }

    const rk = `${s.roblox}|${s.missing}|${s.found}|${s.tuned.reels}|${s.tuned.delay}|${s.active}`;
    if (rk !== readyKey) {
      readyKey = rk;
      const line = (icon, tone, text, ...rest) => el("li", {}, el("i", { class: tone }, ico(icon)), el("span", {}, text), ...rest), fix = () => button("Calibrate", null, () => go("tuning", "calibration"));
      ready.replaceChildren(...[
        app.boot.can_run && line(s.roblox ? "check" : "warn", s.roblox ? "ok" : "warn", s.roblox ? "Roblox is open" : "Roblox isn't open"),
        auto ? line(s.found || m.music ? "check" : "scan", "ok", m.music ? "Finds the music lanes by itself" : s.found ? "Reel bar found" : "Finds your reel bar at the first catch")
          : s.missing.length || uncalibrated ? line("warn", "warn", s.missing.length ? `Pick a colour: ${s.missing.join(", ")}` : "Calibration not checked on your screen", fix()) : line("check", "ok", "Calibrated by you"),
        v.auto_tune && !m.music && line(s.tuned.reels ? "check" : "tune", "ok", s.tuned.reels ? `Tuned over ${s.tuned.reels} ${s.tuned.reels === 1 ? "catch" : "catches"}` : "Tunes itself while you fish", s.tuned.reels ? el("span", { class: "soft num", "data-tip": "How fast the game reacts to a click on your PC" }, `${Math.round(s.tuned.delay * 1000)} ms delay`) : null),
        m.notice && line("warn", "warn", m.notice),
        el("li", { "data-tip": "Watches the bar next to your character and lets go in the green. Works in every mode." }, el("i", { class: perfect ? "ok" : "" }, ico("target")), el("span", {}, "Always perfect cast"),
          el("button", { class: "switch", type: "button", role: "switch", "aria-checked": String(perfect), "aria-label": "Always perfect cast", onclick: () => app.change("set_app", { key: "perfect_cast", value: !perfect }) })),
        line("flask", "", "Try it on a simulated fish", button("Practice run", null, async () => { if (await app.run("practice")) $("page").scrollTo({ top: 0, behavior: app.calm ? "auto" : "smooth" }); }, { disabled: s.active, "data-tip": "Starts from nothing, so you can watch it find and learn everything." }))].filter(Boolean));
    }
  } };
}

async function switchMode(m) {
  if (app.state.active && app.config.app.confirm_switch && !(await ask({ title: `Switch to ${m.name}?`, text: "The macro is running. Switching stops it first.", confirm: "Stop and switch" }))) return false;
  return app.change("set_mode", { mode: m.id });
}


let rodQuery = "", looking = null;
function modesPage() {
  const active = app.mode, modes = app.boot.modes, byId = (id) => modes.find((x) => x.id === id), node = el("div", { class: "wrap" }), left = el("div"), detail = el("aside", { class: "detail", "aria-live": "polite" });
  looking = byId(looking) ? looking : active.id;
  const use = (m) => (m.id === active.id ? button("Open tuning", "tune", () => go("tuning", "settings")) : button(`Use ${m.name}`, null, () => switchMode(m), { class: "main" }));
  function showDetail() {
    const m = byId(looking), picture = diagram(kindOf(m));
    if (!app.calm) picture.classList.add("play");
    detail.dataset.accent = m.accent;
    detail.replaceChildren(picture, el("h2", {}, m.name), el("p", { class: "soft" }, m.description), ...(m.notice ? [el("p", { class: "experimental" }, ico("warn"), el("span", {}, m.notice))] : []), use(m));
    for (const t of left.querySelectorAll(".tile")) t.setAttribute("aria-pressed", String(t.dataset.id === looking));
  }
  const tile = (m) => el("button", { type: "button", class: `tile ${m.id === "normal" ? "wide" : ""}`, "data-id": m.id, "data-accent": m.accent, "aria-label": m.name, onclick: () => { looking = m.id; showDetail(); }, ondblclick: () => m.id !== active.id && switchMode(m) },
    diagram(kindOf(m)), m.id === "normal" ? el("span", {}, el("b", {}, "Normal"), el("small", {}, "For every rod without its own minigame")) : [el("b", {}, m.name), el("small", {}, LABEL[kindOf(m)])], m.id === active.id && el("i", { class: "using", "data-tip": "In use" }, ico("check")));
  const results = el("div"), search = el("input", { class: "text", type: "search", placeholder: "Which rod do you have?", "aria-label": "Find your rod", value: rodQuery });
  function show() {
    rodQuery = search.value;
    const q = plain(rodQuery);
    if (!q) results.replaceChildren(el("div", { class: "gallery" }, modes.map(tile)));
    else {
      const hits = app.boot.rods.filter((r) => plain(r.name).includes(q)).slice(0, 8), row = (m, name, ok, text) => el("li", { "data-accent": m.accent }, el("i", { class: ok ? "ok" : "warn" }, ico(ok ? "check" : "warn")), el("span", {}, el("b", {}, name), el("p", { class: "soft" }, text)), m.id === active.id ? el("span", { class: "soft" }, "In use") : button(`Use ${m.name}`, null, () => switchMode(m)));
      results.replaceChildren(el("ul", { class: "rows hits" }, hits.length ? hits.map((r) => row(byId(r.mode), r.name, r.played === "full", [r.played === "full" ? `${byId(r.mode).name} mode.` : "Reels the fish, but not everything is played.", r.note].filter(Boolean).join(" ")))
        : [row(byId("normal"), "Not on the list", true, "Rods without their own minigame work in Normal, with any skin.")]));
    }
    showDetail();
  }
  search.addEventListener("input", show);
  left.append(el("div", { class: "searchbox" }, ico("search"), search), results);
  node.append(head("Modes", "One for every rod with its own minigame. Any skin works, because the colours are read by themselves."), el("div", { class: "rodpage" }, left, detail));
  show();
  return { node };
}

/** Every skin, for the mode that is open. The ones the macro met on this PC come after the known ones. */
function skinPicker(m) {
  const own = app.config.skins, using = app.values.skin, def = m.settings.find((s) => s.key === "skin");
  const card = (s, mine) => el("div", { class: "skin" },
    el("button", { type: "button", role: "radio", "aria-checked": String(using === s.id), class: "skinpick", "data-tip": s.about || "Met on this PC", onclick: () => using !== s.id && app.saveValue("skin", s.id) },
      s.id === "auto" ? el("span", { class: "anyskin" }, ico("scan")) : skinImage(s.id), el("b", {}, s.name)),
    mine && el("div", { class: "pair" },
      button("", "sliders", async () => { const name = await ask({ title: "Rename skin", confirm: "Rename", input: { placeholder: "Name", value: s.name } }); if (name != null) app.change("rename_skin", { skin: s.id, name }); }, { class: "quiet", "aria-label": `Rename ${s.name}`, "data-tip": "Rename" }),
      button("", "trash", async () => { if (await ask({ title: `Delete “${s.name}”?`, text: "It is learned again when the macro meets it.", confirm: "Delete", danger: true })) app.change("delete_skin", { skin: s.id }); }, { class: "quiet", "aria-label": `Delete ${s.name}`, "data-tip": "Delete" })));
  return el("section", { class: "panel pad" }, el("div", { class: "head" }, el("div", {}, el("h2", {}, "Skin"), el("p", { class: "soft" }, `For ${m.name}. Automatic reads any skin. New ones it meets are added here.`))),
    el("div", { class: "skins", role: "radiogroup", "aria-label": "Skin" }, app.boot.skins.map((s) => card(s, false)), own.map((s) => card(s, true))), aboutTab("skin", "Skin", def.about, "Automatic"));
}

function tuneSettings() {
  const m = app.mode, slot = app.slot;
  const select = el("select", { "aria-label": "Load a profile", disabled: !slot.profiles.length, onchange: async (e) => {
    const name = e.target.value;
    if (!slot.profile || slot.profile_changed) {
      if (!(await ask({ title: `Load “${name}”?`, text: "Your current settings and calibration for this mode aren't saved in a profile and will be replaced.", confirm: "Load" }))) return paint();
    }
    await app.change("load_profile", { mode: m.id, name });
  } }, el("option", { value: "", selected: !slot.profile, disabled: true }, slot.profiles.length ? "Load a profile" : "No profiles yet"), slot.profiles.map((p) => el("option", { value: p, selected: p === slot.profile }, p)));
  const saveAs = async () => {
    const name = await ask({ title: "Save as profile", text: "Keeps this mode's settings and calibration, for example one per rod.", confirm: "Save", input: { placeholder: "Profile name", value: slot.profile } });
    if (name == null) return;
    const clean = name.trim().split(/\s+/).join(" ");
    if (slot.profiles.includes(clean) && clean !== slot.profile && !(await ask({ title: `Replace “${clean}”?`, text: "A profile with this name already exists.", confirm: "Replace", danger: true }))) return;
    app.change("save_profile", { mode: m.id, name });
  };
  return { node: el("div", { class: "stack", style: "gap:26px" },
    el("div", { class: "head" }, el("p", { style: "margin:0" }, "Changes are saved right away and apply while the macro runs."), el("div", { class: "pair" }, button("Explain all", "info", explainAll), button("Reset settings", "reset", async () => {
      if (await ask({ title: `Reset ${m.name} settings?`, text: "Every setting on this page goes back to its default. Calibration and saved profiles stay.", confirm: "Reset", danger: true })) app.change("reset", { scope: "settings", mode: m.id });
    }, { class: "danger" }))),
    el("section", { class: "panel pad profiles" }, el("div", { class: "grow" }, el("h2", {}, "Profiles"), el("p", { class: "soft" }, slot.profile ? (slot.profile_changed ? `Changed since “${slot.profile}” was saved` : `Using “${slot.profile}”`) : "Save one per rod or setup.")), select,
      button("Save", "save", () => app.change("save_profile", { mode: m.id, name: slot.profile }), { disabled: !slot.profile_changed, "data-tip": "Update the loaded profile" }), button("Save as", null, saveAs),
      button("", "trash", async () => { if (await ask({ title: `Delete “${slot.profile}”?`, text: "The profile is removed. Your current settings stay as they are.", confirm: "Delete", danger: true })) app.change("delete_profile", { mode: m.id, name: slot.profile }); }, { disabled: !slot.profile, "aria-label": "Delete profile", "data-tip": "Delete the loaded profile" })),
    m.settings.some((s) => s.key === "skin") && skinPicker(m),
    settingGroups(m.settings.filter((s) => s.key !== "skin"), app.values, (k, v) => app.saveValue(k, v))) };
}

function keysPage() {
  return { node: el("div", { class: "stack", style: "gap:22px" }, el("div", { class: "head" }, el("p", { style: "margin:0" }, "These work everywhere, also while Roblox is in front."), button("Reset keybinds", "reset", async () => {
    if (await ask({ title: "Reset keybinds?", text: "All keys go back to their defaults.", confirm: "Reset", danger: true })) app.change("reset", { scope: "keybinds" });
  }, { class: "danger" })),
  !app.boot.can_run && el("div", { class: "note warn" }, ico("warn"), el("div", {}, "Hotkeys only work on Windows.")),
  el("section", {}, app.boot.keybinds.map((k) => el("div", { class: "set" }, el("div", {}, el("h3", {}, k.label), el("p", {}, k.help)),
    el("div", { class: "control" }, keyButton(app.config.keybinds[k.key], (key) => app.change("set_keybind", { action: k.key, key }), { clearable: k.key !== "stop", label: k.label })), aboutTab(`key-${k.key}`, k.label, k.about, k.default)))),
  app.boot.can_run && el("section", { class: "group" }, el("h2", {}, "Stream Deck"), el("ul", { class: "rows", style: "margin:0" }, [["Start or resume", "start"], ["Pause or resume", "pause"], ["Stop", "stop"]].map(([label, k]) => el("li", {}, el("span", {}, label), el("kbd", {}, app.boot.deck[k]))),
    el("li", { style: "display:block" }, el("p", { class: "soft" }, app.config.app.stream_deck ? "In the Stream Deck app, drag Hotkey onto a key and choose one of these." : "Turned off under Settings."))))) };
}

function settingsPage() {
  const limits = [["Keeping or appraising fish, selling, totems and moving around", "Not included. This app only casts, shakes and reels."],
    ["Some rods' own minigames", "The rod finder under Modes says which rods are only reeled in without playing their extra."],
    ["Caught and lost", "Read from the progress bar at the end of a reel. If it can't be read, the catch isn't counted."],
    ["Notes caught, missed and streak", "Worked out from where your bar was when each note landed, not read from the game."],
    ["Perfect casts", "Judged by where the white bar stopped. Casts whose meter couldn't be seen aren't counted."],
    ["Harpoons covered and beats clicked", "Worked out from what the macro saw and did, not read from the game."],
    ["Parries pressed", "How many landing spots got a press. The macro can't tell whether the game counted the parry."],
    ["Practice run", "The bar, the fish and the start move as measured in a recording of a real reel. Rod extras and how far a fish swims are still estimates."]];
  return { node: el("div", { class: "stack", style: "gap:26px" }, el("div", { class: "head" }, el("p", { style: "margin:0" }, "These apply to the whole app. Fishing options are under Tuning."), el("div", { class: "pair" }, button("Explain all", "info", explainAll), button("Reset settings", "reset", async () => {
    if (await ask({ title: "Reset app settings?", text: "Everything on this page goes back to its default. Modes, profiles and keybinds stay.", confirm: "Reset", danger: true })) app.change("reset", { scope: "app" });
  }, { class: "danger" }))),
  settingGroups(app.boot.app_settings, app.config.app, (key, value) => app.change("set_app", { key, value })),
  el("section", { class: "group" }, el("h2", {}, "What this app doesn't do"), el("ul", { class: "rows", style: "margin:0" }, limits.map(([a, b]) => el("li", { style: "display:block" }, el("b", {}, a), el("p", { class: "soft" }, b))))),
  el("section", { class: "group" }, el("h2", {}, "How it works, and the risk"), el("div", {}, el("p", { class: "soft", style: "max-width:70ch" }, "It takes screenshots of the Roblox window and sends normal mouse and key input. It never reads game memory or changes the game. Macros can still break Roblox's or Fisch's rules, so check the current rules and use it at your own risk."),
    el("p", { class: "faint", style: "margin-top:10px;user-select:text;overflow-wrap:anywhere" }, `Your settings are saved in ${app.boot.folder}`)))) };
}

function activityPage() {
  const list = el("ul", { class: "log" }), panel = el("section", {}, list), empty = el("div", { class: "panel empty", style: "margin:auto" }, el("h2", {}, "Nothing here yet"), el("p", {}, "Starts, mode changes and problems are listed here."));
  let shown = -1;
  return { node: el("div", { class: "stack", style: "gap:18px" }, el("div", { class: "head" }, el("p", { style: "margin:0" }, "What happened since you opened the app."), button("Clear", "trash", async () => { if (await app.run("clear_log")) { app.events = []; shown = -1; } })), panel, empty), tick() {
    const last = app.events.length ? app.events.at(-1).id : 0;
    if (last === shown) return;
    shown = last; panel.hidden = !app.events.length; empty.hidden = !!app.events.length;
    list.replaceChildren(...[...app.events].reverse().map((e) => el("li", { class: e.level }, el("time", { class: "num" }, new Date(e.time * 1000).toLocaleTimeString("en-GB")), levelIcon(e.level), el("span", {}, e.text))));
  } };
}

/** A page with tabs. Each tab brings its own node and tick. */
function tabbed(page, title, tabs) {
  const current = tabs.find((t) => t[0] === app.tab[page]) || tabs[0], view = current[2]();
  return { tick: view.tick, node: el("div", { class: "wrap" }, head(title), el("div", {}, el("div", { class: "tabs" }, tabs.map(([id, label]) => el("button", { type: "button", "aria-label": label, "aria-current": id === current[0] ? "page" : null, onclick: () => go(page, id) }, label)))), view.node) };
}
const BUILD = { look: () => lookPage(app), fish: fishPage, modes: modesPage,
  tuning: () => tabbed("tuning", app.mode.id === "normal" ? "Tuning" : `Tuning for ${app.mode.name}`, [["settings", "Settings", tuneSettings], ["calibration", "Calibration", () => calibratePage(app)]]),
  app: () => tabbed("app", "App", [["settings", "Settings", settingsPage], ["keys", "Keybinds", keysPage], ["activity", "Activity", activityPage]]) };

// --- quick switcher -----------------------------------------------------------------
function openSwitcher() {
  const box = $("switcher");
  if (box.open || document.querySelector("dialog[open]") || app.mini) return;
  const list = el("ul", { role: "listbox", id: "switch-list", "aria-label": "Modes" }), field = el("input", { class: "text", type: "text", role: "combobox", "aria-expanded": "true", "aria-controls": "switch-list", placeholder: "Type a rod or mode", "aria-label": "Type a rod or mode" });
  let items = [], at = 0;
  const pick = async (i) => { const it = items[i]; if (!it) return; box.close(); if (it.m.id !== app.mode.id) await switchMode(it.m); };
  const mark = () => [...list.children].forEach((li, i) => { li.setAttribute("aria-selected", String(i === at)); if (i === at) { field.setAttribute("aria-activedescendant", li.id); li.scrollIntoView({ block: "nearest" }); } });
  const show = () => {
    const q = plain(field.value), seen = new Set();
    items = [...app.boot.modes.map((m) => ({ m, name: m.name, note: m.id === "normal" ? "Every rod without its own minigame" : LABEL[kindOf(m)] })),
      ...(q ? app.boot.rods.filter((r) => r.played !== "full").map((r) => ({ m: app.boot.modes.find((m) => m.id === r.mode), name: r.name, note: `Normal mode. ${r.note}` })) : [])]
      .filter((x) => plain(x.name).includes(q) && !seen.has(x.name) && seen.add(x.name)).slice(0, 24);
    at = q ? 0 : Math.max(0, items.findIndex((x) => x.m.id === app.mode.id));
    list.replaceChildren(...(items.length ? items.map((x, i) => el("li", { role: "option", id: `sw${i}`, "data-accent": x.m.accent, onclick: () => pick(i), onpointermove: () => { if (at !== i) { at = i; mark(); } } }, el("i", {}, ico(x.m.icon)), el("span", {}, el("b", {}, x.name), x.note && el("small", {}, x.note)), x.m.id === app.mode.id && x.name === x.m.name && ico("check"))) : [el("li", { class: "none" }, "Not on the list. Rods without their own minigame work in Normal.")]));
    mark();
  };
  field.addEventListener("input", show);
  field.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (items.length) at = (at + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length; mark(); }
    if (e.key === "Enter") { e.preventDefault(); pick(at); }
  });
  box.onclick = (e) => { if (e.target === box) box.close(); };
  box.replaceChildren(el("div", { class: "searchbox" }, ico("search"), field), list);
  box.showModal(); show(); field.focus();
}

// --- mini view ----------------------------------------------------------------------
async function setMini(on) {
  if (!(await app.run("mini", { on }))) return;
  app.mini = null; $("mini").hidden = !on; $("shell").hidden = on; $("toasts").hidden = on;
  if (!on) { $("mini").replaceChildren(); paint(); return; }
  app.view = null; $("page").replaceChildren(); aquarium.refresh(false);
  const canvas = el("canvas", { role: "img", "aria-label": "Live view of the reel" }), stage = new Stage(canvas, { mini: true }), lamp = el("span"), a = el("b"), b = el("span"), count = el("p", { class: "num" }), keys = el("div", { class: "mini-keys" }), kb = app.config.keybinds;
  $("mini").replaceChildren(el("header", {}, lamp, el("div", {}, a, b), button("", "expand", () => setMini(false), { class: "quiet", "aria-label": "Back to the full window", "data-tip": "Back to the full window" })), canvas, el("footer", {}, count, keys));
  let shown = "";
  app.mini = { tick(s) {
    stage.update(s, { kind: kindOf(app.mode), calm: app.calm });
    const [x, y] = headline(s), key = `${s.status}|${s.active}`;
    lamp.className = `lamp ${s.status}`; a.textContent = x; b.textContent = y;
    count.replaceChildren(el("b", {}, String(s.stats.caught ?? 0)), ` caught, ${clock(s.elapsed)}`);
    if (key === shown) return;
    shown = key;
    const label = (text, k) => [text, kb[k] && el("kbd", {}, kb[k])];
    keys.replaceChildren(...(s.active ? [button(label(s.status === "paused" ? "Resume" : "Pause", "pause"), null, () => app.run("pause")), button(label("Stop", "stop"), null, () => app.run("stop"), { class: "danger" })] : [button(label("Start", "start"), "play", () => app.run("start"), { class: "main" })]));
  } };
  tick();
}

// --- frame --------------------------------------------------------------------------
function go(page, tab) { app.page = page; if (tab) app.tab[page] = tab; paint(); $("page").scrollTop = 0; }

function paint() {
  const m = app.mode, page = $("page"), scroll = page.scrollTop, focus = document.activeElement?.getAttribute("aria-label");
  document.documentElement.dataset.accent = m.accent;
  document.documentElement.classList.toggle("calm", app.config.app.reduce_motion);
  applyLook(app.config.look); app.refreshLook();
  if (app.mini) return;
  $("nav").replaceChildren(...PAGES.map(([id, label, icon]) => el("button", { type: "button", "aria-current": id === app.page ? "page" : null, "aria-label": label, onclick: () => go(id) }, ico(icon), el("span", {}, label))));
  $("deck-end").replaceChildren(...[el("button", { type: "button", class: "rod", id: "rod", "aria-label": `Mode: ${m.name}. Change it`, "data-tip": "Change mode (Ctrl+K)", onclick: openSwitcher }, el("i", {}, ico(m.icon)), el("span", {}, el("b", {}, m.name), el("small", {}, app.slot.profile ? `${app.slot.profile}${app.slot.profile_changed ? ", changed" : ""}` : "Change mode"))),
    app.boot.can_mini && button("", "minimise", () => setMini(true), { class: "quiet", "aria-label": "Mini view", "data-tip": "Mini view: a small window in the corner of the game" })].filter(Boolean));
  app.view = BUILD[app.page]();
  page.replaceChildren(app.view.node);
  page.scrollTop = scroll;
  if (focus) [...document.querySelectorAll("[aria-label]")].find((n) => n.getAttribute("aria-label") === focus)?.focus({ preventScroll: true });
  runKey = ""; tick();
}

let runKey = "";
function tick() {
  const s = app.state;
  if (!s) return;
  if (app.mini) return app.mini.tick(s);
  if ($("update").hidden === !!s.update) { $("update").hidden = !s.update; $("update").replaceChildren(ico("reset"), el("span", {}, `Update to ${s.update}`)); $("update").title = `Restart and update to version ${s.update}`; }
  const key = `${s.status}|${s.phase}|${s.active}|${s.practice}|${s.recording}|${s.capture_in != null && Math.ceil(s.capture_in)}`;
  if (key !== runKey) {
    runKey = key;
    const paused = s.status === "paused", kb = app.config.keybinds, k = (name) => kb[name] && el("kbd", {}, kb[name]);
    const what = s.recording ? (s.recording === "waiting" ? "Waiting for a reel to record" : "Recording the reel") : s.capture_in ? `Picture in ${Math.ceil(s.capture_in)}` : s.phase === STATUS[s.status] ? "" : `${s.phase}${s.active && s.practice ? " (practice)" : ""}`;
    $("status").replaceChildren(el("span", { class: `lamp ${s.status}` }), el("div", {}, el("b", {}, STATUS[s.status]), what && el("span", {}, what)));
    const had = document.activeElement?.id;
    $("run").replaceChildren(...(s.active
      ? [button([paused ? "Resume" : "Pause", k("pause")], paused ? "play" : "pause", () => app.run("pause"), { id: "pause", class: paused ? "main" : "" }), button(["Stop", k("stop")], "stop", () => app.run("stop"), { class: "danger", id: "stop" })]
      : [button(["Start fishing", k("start")], "play", () => app.run("start"), { class: "main", id: "start" })]));
    if (["start", "pause", "stop"].includes(had)) ($(had) || $("run").firstChild).focus();
  }
  app.view?.tick?.(s);
}

function beep() {
  const a = new AudioContext(), o = a.createOscillator(), g = a.createGain();
  o.frequency.value = 330; g.gain.setValueAtTime(0.12, a.currentTime); g.gain.exponentialRampToValueAtTime(0.001, a.currentTime + 0.5);
  o.connect(g).connect(a.destination); o.start(); o.stop(a.currentTime + 0.5); o.onended = () => a.close();
}

let since = 0, busy = false, again = false, misses = 0, timer = 0;
async function poll() {
  if (busy) { again = true; return; }
  busy = true; clearTimeout(timer);
  try {
    const s = await call("state", { since }), before = app.state?.status;
    misses = 0; document.querySelector(".off")?.remove();
    for (const e of s.events) if (e.id > since) { since = e.id; app.events.push(e); app.notify(e.level, e.text); }
    app.state = s;
    if (s.status === "error" && before && before !== "error" && app.config.app.sound) beep();
    tick();
  } catch {
    if (++misses === 4) document.body.append(el("div", { class: "off" }, el("h1", {}, "Fisch Macro was closed"), el("p", { class: "soft" }, "Close this window and start the app again.")));
  }
  busy = false;
  if (again) { again = false; return poll(); }
  timer = setTimeout(poll, app.state?.active ? 80 : 400);
}

$("update").addEventListener("click", async () => {
  if (app.state.active && !(await ask({ title: "Update now?", text: "The macro is running. Updating stops it and starts the app again.", confirm: "Stop and update" }))) return;
  call("update_now").catch((e) => toast("error", e.message));
});
initTooltips();
// Pictures of fish can be dropped or pasted on the Look page. Anywhere else a dropped file does nothing.
for (const type of ["dragover", "drop"]) addEventListener(type, (e) => { e.preventDefault(); if (type === "drop" && e.dataTransfer.files[0]) app.view?.drop?.(e.dataTransfer.files[0]); });
addEventListener("paste", (e) => { const file = [...e.clipboardData.files].find((f) => f.type.startsWith("image/")); if (file && app.view?.drop && !document.querySelector("dialog[open]")) { e.preventDefault(); app.view.drop(file); } });
addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSwitcher(); } });
app.boot = await call("boot");
app.config = app.boot.config;
$("version").textContent = `Version ${app.boot.version}`;
app.state = await call("state", { since: 0 });
app.state.events.forEach((e) => { since = e.id; app.events.push(e); app.notify(e.level, e.text); });
paint();
poll();
