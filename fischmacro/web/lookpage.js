// The Look page: colours, and the fish in the water.
import { call } from "./api.js";
import { FISH, naturalSize } from "./fish.js";
import { NO_COLOURS, PRESETS, applyLook, drawFish, fishName, loadPicture, scene } from "./look.js";
import { Stage } from "./stage.js";
import { ask, button, el, ico } from "./ui.js";

const FIELDS = [["accent", "Buttons and highlights", "Follows the mode"], ["base", "Background", "Charcoal"], ["water", "Water", "Blue"], ["bar", "Your bar", "Same as buttons"]];
const MOST = 14, SWIMMERS = 40;
let query = "";

/** A small still picture of a fish. */
function thumb(id, { colour = null, flip = false, w = 104, h = 66 } = {}) {
  const dpr = devicePixelRatio || 1, canvas = el("canvas", { "aria-hidden": "true", width: w * dpr, height: h * dpr, style: `width:${w}px;height:${h}px` }), c = canvas.getContext("2d");
  const draw = () => { c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, w, h); drawFish(c, id, { x: w / 2, y: h / 2, width: w * 0.96, face: 1, time: 0, colour, flip, still: true }); };
  if (id.startsWith("pic:")) loadPicture(id.slice(4)).then(draw); else draw();
  return canvas;
}

export function lookPage(app) {
  const look = () => app.config.look, own = () => app.config.pictures;
  let later = 0;
  /** Shows a change at once and saves it. `soon` waits until you stop dragging. */
  function set(patch, soon = false) {
    app.config.look = { ...look(), ...patch };
    applyLook(look()); app.refreshLook();
    clearTimeout(later);
    const save = () => call("set_look", { look: look() }).catch((e) => app.notify("error", e.message));
    if (soon) later = setTimeout(save, 250); else save();
  }
  const setFish = (i, patch, soon) => set({ fish: look().fish.map((f, n) => (n === i ? { ...f, ...patch } : f)) }, soon);

  // --- preview ---
  const canvas = el("canvas", { role: "img", "aria-label": "Preview with your colours and fish" }), stage = new Stage(canvas);
  const pretend = () => { const t = app.calm ? 1 : performance.now() / 1000, fish = 0.5 + 0.26 * Math.sin(t * 0.55), mid = 0.5 + 0.24 * Math.sin(t * 0.55 - 0.25); return { active: true, phase: "Reeling", live: { fish, bar: [mid - 0.16, mid + 0.16], target: fish, progress: 0.5 + 0.2 * Math.sin(t * 0.21) } }; };

  // --- colours ---
  const themes = el("div", { class: "themes" }), fields = el("div", { class: "colours" });
  function showColours() {
    const now = JSON.stringify(FIELDS.map(([k]) => look()[k] ?? null));
    themes.replaceChildren(...PRESETS.map(([name, p]) => {
      const c = { ...NO_COLOURS, ...p }, on = JSON.stringify(FIELDS.map(([k]) => c[k])) === now;
      return el("button", { type: "button", class: "theme", "aria-pressed": String(on), onclick: () => { set(c); showColours(); } },
        el("i", { style: `background:${c.base || "#14161b"}` }, el("i", { style: `background:${c.water || "#21405f"}` }, el("i", { style: `background:${c.bar || c.accent || "#84abff"}` })), el("i", { style: `background:${c.accent || "#3a63cc"}` })), el("span", {}, name));
    }), el("button", { type: "button", class: "theme", "data-tip": "Four random colours", onclick: () => { const r = () => `#${Array.from({ length: 3 }, () => Math.floor(40 + Math.random() * 216).toString(16).padStart(2, "0")).join("")}`; set({ accent: r(), base: r(), water: r(), bar: r() }); showColours(); } }, el("i", { class: "dice" }, ico("shuffle")), el("span", {}, "Surprise me")));
    fields.replaceChildren(...FIELDS.map(([k, label, usual]) => {
      const value = look()[k], css = getComputedStyle(document.documentElement).getPropertyValue(k === "base" ? "--bg" : "--accent").trim();
      const note = el("small", { class: "num" }, value ? value.toUpperCase() : usual);
      const input = el("input", { type: "color", "aria-label": label, value: value || (k === "water" ? "#21405f" : css) });
      const clear = button("", "reset", () => { set({ [k]: null }); showColours(); }, { class: "quiet", "aria-label": `Reset ${label.toLowerCase()}`, "data-tip": "Back to the usual colour", disabled: !value });
      input.addEventListener("input", () => { set({ [k]: input.value }, true); note.textContent = input.value.toUpperCase(); clear.disabled = false; });
      input.addEventListener("change", showColours);
      return el("div", { class: "colour" }, input, el("div", {}, el("b", {}, label), note), clear);
    }));
  }

  // --- fish in the water ---
  const tank = el("ul", { class: "rows tank" }), line = el("select", { "aria-label": "Fish on your line", onchange: (e) => set({ hooked: e.target.value || null }) });
  function showTank() {
    const fish = look().fish;
    tank.replaceChildren(...(fish.length ? fish.map((f, i) => {
      const name = fishName(f.id, own()), mine = f.id.startsWith("pic:"), drawing = FISH.find((x) => x.id === f.id);
      const count = el("b", { class: "num", "aria-live": "polite" }, String(f.count)), step = (by) => { if (by > 0 && full()) return; const n = Math.min(10, Math.max(1, look().fish[i].count + by)); setFish(i, { count: n }); count.textContent = n; less.disabled = n < 2; more.disabled = n > 9; };
      const less = button("", "minus", () => step(-1), { class: "quiet", "aria-label": `Fewer: ${name}`, disabled: f.count < 2 }), more = button("", "plus", () => step(1), { class: "quiet", "aria-label": `More: ${name}`, disabled: f.count > 9 });
      const size = el("input", { type: "range", min: 0.4, max: 3, step: 0.05, value: f.size, "aria-label": `Size of ${name}`, "data-tip": "Size" }), fill = () => size.style.setProperty("--fill", `${((size.value - 0.4) / 2.6) * 100}%`);
      size.addEventListener("input", () => { fill(); setFish(i, { size: Number(size.value) }, true); }); fill();
      const picture = el("div", { class: "thumb" }, thumb(f.id, { colour: f.colour, flip: f.flip, w: 74, h: 47 })), redraw = () => picture.replaceChildren(thumb(f.id, { colour: look().fish[i].colour, flip: look().fish[i].flip, w: 74, h: 47 }));
      const extra = mine ? button("", "flip", () => { setFish(i, { flip: !look().fish[i].flip }); redraw(); }, { class: "quiet", "aria-label": `Turn ${name} round`, "data-tip": "Swims backwards? Turn it round" })
        : el("input", { type: "color", value: f.colour || drawing.colour, "aria-label": `Colour of ${name}`, "data-tip": "Give it another colour", oninput: (e) => { setFish(i, { colour: e.target.value === drawing.colour ? null : e.target.value }, true); redraw(); } });
      return el("li", {}, picture, el("span", { class: "who" }, name), el("div", { class: "step" }, less, count, more), size, extra, button("", "close", () => { set({ fish: look().fish.filter((_, n) => n !== i) }); showTank(); }, { class: "quiet", "aria-label": `Take out ${name}`, "data-tip": "Take it out" }));
    }) : [el("li", { class: "soft" }, "No fish yet. Pick some below and they swim in the water at once.")]));
    line.replaceChildren(el("option", { value: "" }, "White fish"), ...(own().length ? [el("optgroup", { label: "Your pictures" }, own().map((p) => el("option", { value: `pic:${p.id}` }, p.name)))] : []), el("optgroup", { label: "Fish" }, [...FISH].sort((a, b) => a.name.localeCompare(b.name)).map((f) => el("option", { value: f.id }, f.name))));
    line.value = look().hooked || "";
  }
  const full = () => { const yes = look().fish.reduce((n, f) => n + f.count, 0) >= SWIMMERS; if (yes) app.notify("warning", `${SWIMMERS} fish is the most, so the game stays fast. Take some out first.`); return yes; };
  function add(id) {
    if (full()) return;
    const i = look().fish.findIndex((f) => f.id === id);
    if (i >= 0) { if (look().fish[i].count < 10) setFish(i, { count: look().fish[i].count + 1 }); }
    else if (look().fish.length >= MOST) return app.notify("warning", `There is room for ${MOST} kinds of fish. Take one out first.`);
    else set({ fish: [...look().fish, { id, count: 1, size: naturalSize(id), colour: null, flip: false }] });
    showTank();
  }

  // --- all fish ---
  const grid = el("div", { class: "fishes" }), search = el("input", { class: "text", type: "search", placeholder: "Find a fish", "aria-label": "Find a fish", value: query });
  const picker = el("input", { type: "file", accept: "image/*", hidden: true, onchange: () => { if (picker.files[0]) addPicture(picker.files[0]); picker.value = ""; } });
  function showFishes() {
    query = search.value;
    const q = query.trim().toLowerCase(), hit = (n) => n.toLowerCase().includes(q), mine = own().filter((p) => hit(p.name)), drawn = FISH.filter((f) => hit(f.name));
    const tile = (id, name, extra) => el("div", { class: "fishtile" }, el("button", { type: "button", "aria-label": `Add ${name}`, "data-tip": "Click to add. Click again for one more.", onclick: () => add(id) }, thumb(id), el("span", {}, name)), extra);
    grid.replaceChildren(...mine.map((p) => tile(`pic:${p.id}`, p.name, button("", "trash", async () => {
      if (!(await ask({ title: `Delete “${p.name}”?`, text: "The picture is removed from the app and from the water.", confirm: "Delete", danger: true }))) return;
      const config = await app.run("delete_fish_picture", { picture: p.id });
      if (config) { app.config = config; applyLook(look()); app.refreshLook(); showAll(); }
    }, { class: "quiet", "aria-label": `Delete ${p.name}`, "data-tip": "Delete this picture" }))), ...drawn.map((f) => tile(f.id, f.name)),
      el("button", { type: "button", class: "fishadd", onclick: () => picker.click() }, ico("image"), el("b", {}, q && !drawn.length && !mine.length ? `Add a picture of “${query.trim()}”` : "Any other fish"), el("small", {}, "Choose a picture, drop one here, or paste it with Ctrl+V")));
  }
  search.addEventListener("input", showFishes);

  async function addPicture(file) {
    let source;
    try { source = await createImageBitmap(file); } catch { return app.notify("error", "That file isn't a picture the app can open."); }
    const chosen = await pictureDialog(source, query.trim() || file.name?.replace(/\.\w+$/, "").replace(/[_-]+/g, " ").slice(0, 40) || "My fish");
    if (!chosen) return;
    const answer = await app.run("add_fish_picture", { name: chosen.name, data: chosen.data });
    if (!answer) return;
    app.config = answer.config; search.value = ""; showFishes();
    add(`pic:${answer.id}`);
    if (chosen.flip) { setFish(look().fish.length - 1, { flip: true }); showTank(); }
    app.notify("success", `${chosen.name} is in the water.`);
  }
  const toggle = (label, help, k) => { const b = el("button", { class: "switch", type: "button", role: "switch", "aria-checked": String(look()[k]), "aria-label": label, onclick: () => { set({ [k]: !look()[k] }); b.setAttribute("aria-checked", String(look()[k])); } }); return el("div", { class: "set" }, el("div", {}, el("h3", {}, label), el("p", {}, help)), el("div", { class: "control" }, b)); };
  const showAll = () => { showColours(); showTank(); showFishes(); };

  const node = el("div", { class: "lookpage" }, el("div", { class: "sea small" }, canvas, el("div", { class: "sea-head" }, el("div", {}, el("h1", {}, "Look")))),
    el("div", { class: "fishing" },
      el("section", { class: "group first" }, el("h2", {}, "Colours"), el("div", { class: "stack", style: "gap:20px" }, themes, fields, el("p", { class: "faint", style: "font-size:13.5px" }, "Backgrounds are kept dark so that text always stays readable."))),
      el("section", { class: "group" }, el("h2", {}, "Your fish"), el("div", {}, tank, el("div", { style: "margin-top:12px" },
        el("div", { class: "set" }, el("div", {}, el("h3", {}, "Fish on your line"), el("p", {}, "The one you see while the macro reels.")), el("div", { class: "control" }, line)),
        toggle("Fish on every page", "They also swim behind the other pages.", "everywhere"), toggle("Shadow fish", "The small dark fish in the distance.", "shadows")))),
      el("section", { class: "group" }, el("h2", {}, "Add fish"), el("div", {}, el("div", { class: "searchbox" }, ico("search"), search), grid, picker))));
  showAll();
  return { node, tick() { stage.source = pretend; stage.update(pretend(), { kind: "plain", calm: app.calm }); }, drop: addPicture };
}

// --- your own picture -----------------------------------------------------------------
/** Scales a picture down and, if asked, removes everything around the fish that has the colour of the picture's edge. */
function prepare(source, cut, reach) {
  const k = Math.min(1, 420 / Math.max(source.width, source.height)), w = Math.max(1, Math.round(source.width * k)), h = Math.max(1, Math.round(source.height * k));
  const canvas = new OffscreenCanvas(w, h), c = canvas.getContext("2d", { willReadFrequently: true });
  c.imageSmoothingQuality = "high"; c.drawImage(source, 0, 0, w, h);
  const image = c.getImageData(0, 0, w, h), d = image.data;
  if (cut) {
    const edge = [];
    for (let x = 0; x < w; x++) edge.push(x, (h - 1) * w + x);
    for (let y = 0; y < h; y++) edge.push(y * w, y * w + w - 1);
    const groups = [];                              // the few colours that make up the edge
    for (const p of edge) { const v = [d[p * 4], d[p * 4 + 1], d[p * 4 + 2]], g = groups.find((q) => Math.hypot(q[0] - v[0], q[1] - v[1], q[2] - v[2]) < 26); if (g) g[3]++; else groups.push([...v, 1]); }
    const back = groups.filter((g) => g[3] > edge.length * 0.03).slice(0, 14), like = (p) => d[p * 4 + 3] < 24 || back.some((g) => Math.hypot(g[0] - d[p * 4], g[1] - d[p * 4 + 1], g[2] - d[p * 4 + 2]) < reach);
    const gone = new Uint8Array(w * h), todo = edge.filter((p) => like(p));
    for (const p of todo) gone[p] = 1;
    while (todo.length) { const p = todo.pop(), x = p % w; for (const n of [x > 0 ? p - 1 : -1, x < w - 1 ? p + 1 : -1, p - w, p + w]) if (n >= 0 && n < w * h && !gone[n] && like(n)) { gone[n] = 1; todo.push(n); } }
    for (let p = 0; p < w * h; p++) { if (gone[p]) d[p * 4 + 3] = 0; else if (gone[p - 1] || gone[p + 1] || gone[p - w] || gone[p + w]) d[p * 4 + 3] *= 0.55; }
    c.putImageData(image, 0, 0);
  }
  let x0 = w, y0 = h, x1 = 0, y1 = 0;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (d[(y * w + x) * 4 + 3] > 30) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  if (x1 - x0 < 8 || y1 - y0 < 5) return null;      // nothing left
  const out = new OffscreenCanvas(x1 - x0 + 1, y1 - y0 + 1); out.getContext("2d").drawImage(canvas, -x0, -y0);
  return out;
}
const seeThrough = (source) => { const c = new OffscreenCanvas(40, 40).getContext("2d"); c.drawImage(source, 0, 0, 40, 40); const d = c.getImageData(0, 0, 40, 40).data; let n = 0; for (let i = 3; i < d.length; i += 4) n += d[i] < 20; return n > 60; };

function pictureDialog(source, name) {
  const dialog = document.getElementById("dialog");
  return new Promise((resolve) => {
    let answer = null, cut = !seeThrough(source), reach = 46, flip = false, result = null;
    const view = el("canvas", { width: 760, height: 380, class: "cutview" }), field = el("input", { class: "text", maxlength: 40, value: name, "aria-label": "Name" });
    const range = el("input", { type: "range", min: 10, max: 140, step: 2, value: reach, "aria-label": "How much to cut away" }), warn = el("p", { class: "cutnote", "aria-live": "polite" });
    const cutter = el("button", { class: "switch", type: "button", role: "switch", "aria-label": "Cut out the background", "aria-checked": String(cut), onclick: () => { cut = !cut; cutter.setAttribute("aria-checked", String(cut)); show(); } });
    const go = el("button", { class: "btn main", type: "submit" }, "Put it in the water");
    function show() {
      range.disabled = !cut; range.style.setProperty("--fill", `${((reach - 10) / 130) * 100}%`);
      result = prepare(source, cut, reach);
      const c = view.getContext("2d"), W = 760, H = 380; c.fillStyle = scene.mid; c.fillRect(0, 0, W, H);
      go.disabled = !result; warn.textContent = result ? "The fish should look to the right." : "Nothing is left of the picture. Cut away less.";
      if (!result) return;
      const k = Math.min((W - 60) / result.width, (H - 50) / result.height); c.save(); c.translate(W / 2, H / 2); c.scale(flip ? -k : k, k); c.drawImage(result, -result.width / 2, -result.height / 2); c.restore();
    }
    range.addEventListener("input", () => { reach = Number(range.value); show(); });
    dialog.classList.add("wide");
    dialog.replaceChildren(el("form", { onsubmit: async (e) => {
      e.preventDefault();
      if (!field.value.trim()) return field.focus();
      go.disabled = true;
      const bytes = new Uint8Array(await (await result.convertToBlob({ type: "image/png" })).arrayBuffer());
      let text = ""; for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192));
      answer = { name: field.value.trim(), data: btoa(text), flip }; dialog.close();
    } }, el("h2", {}, "Add your fish"), view, warn, el("div", { class: "cutrow" }, cutter, el("span", {}, "Cut out the background"), range, button("Turn round", "flip", () => { flip = !flip; show(); })), field,
      el("footer", {}, button("Cancel", null, () => dialog.close()), go)));
    dialog.addEventListener("close", () => { dialog.classList.remove("wide"); resolve(answer); }, { once: true });
    dialog.showModal(); show(); field.select();
  });
}
