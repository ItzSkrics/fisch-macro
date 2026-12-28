// Calibration: draw areas and pick colours on a picture of the game, then check them with the real detection.
import { picture } from "./api.js";
import { ask, button, el, ico } from "./ui.js";

let image = null, imageId = 0, tool = null, found = null, delay = "3";

export function calibratePage(app) {
  const mode = app.mode, found_values = () => app.slot.effective, root = el("div", { class: "stack", style: "gap:22px" });
  const others = app.boot.modes.filter((m) => m.id !== mode.id);
  const regions = Object.fromEntries(mode.regions.map((r) => [r.key, r])), colours = Object.fromEntries(mode.colours.map((c) => [c.key, c]));
  if (tool && !regions[tool] && !colours[tool]) tool = null;
  const canvas = el("canvas", { "aria-label": "Picture of the game" });
  const side = el("div", { class: "stack" }), stage = el("div", { class: "shot" });
  let drag = null;

  const choose = (key) => { tool = tool === key ? null : key; renderSide(); draw(); };

  function draw() {
    if (!image) return;
    canvas.width = image.width; canvas.height = image.height;
    const c = canvas.getContext("2d"), W = image.width, H = image.height, px = W / 900;
    c.drawImage(image, 0, 0);
    const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent");
    for (const r of mode.regions) {
      const b = drag && tool === r.key ? drag : found_values()[r.key], on = tool === r.key;
      c.strokeStyle = on ? accent : "#ffffffa0"; c.lineWidth = (on ? 3 : 1.5) * px; c.setLineDash(on ? [] : [6 * px, 5 * px]);
      c.strokeRect(b[0] * W, b[1] * H, (b[2] - b[0]) * W, (b[3] - b[1]) * H); c.setLineDash([]);
      c.font = `600 ${13 * px}px Hanken, sans-serif`;
      const w = c.measureText(r.label).width + 12 * px, y = b[1] * H - 20 * px;
      c.fillStyle = on ? accent : "#000000a8"; c.fillRect(b[0] * W, y, w, 19 * px); c.fillStyle = on ? "#15161a" : "#fff"; c.fillText(r.label, b[0] * W + 6 * px, y + 14 * px);
    }
    if (!found) return;
    const at = (key, x, y) => { const b = found_values()[key]; return [(b[0] + x * (b[2] - b[0])) * W, (b[1] + y * (b[3] - b[1])) * H]; };
    c.strokeStyle = "#58c98b"; c.lineWidth = 3 * px;
    if (found.bar) { const [l, t] = at("reel", found.bar[0], 0), [r, b] = at("reel", found.bar[1], 1); c.strokeRect(l, t, r - l, b - t); }
    if (found.fish != null) { const [x, t] = at("reel", found.fish, 0), [, b] = at("reel", 0, 1); c.beginPath(); c.moveTo(x, t - 12 * px); c.lineTo(x, b + 12 * px); c.stroke(); }
    if (found.shake) { const [x, y] = at("shake", ...found.shake); c.beginPath(); c.arc(x, y, 26 * px, 0, 7); c.stroke(); }
    for (const x of found.marks || []) { const [l, t] = at("marks_area", x, 0), [, b] = at("marks_area", x, 1); c.beginPath(); c.moveTo(l, t); c.lineTo(l, b); c.stroke(); }
    if (found.metronome) {
      for (const [a, z] of found.metronome.sections) { const [l, t] = at("metronome_area", a, 0), [r, b] = at("metronome_area", z, 1); c.strokeRect(l, t, r - l, b - t); }
      if (found.metronome.x != null) { const [l, t] = at("metronome_area", found.metronome.x, 0), [, b] = at("metronome_area", 0, 1); c.beginPath(); c.moveTo(l, t - 14 * px); c.lineTo(l, b + 14 * px); c.stroke(); }
    }
    for (const n of found.notes || []) { const [x, y] = at("notes_area", n.x, n.y); c.beginPath(); c.arc(x, y, 16 * px, 0, 7); c.stroke(); }
  }

  const point = (e) => { const r = canvas.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))]; };
  function pickColour([x, y]) {
    const clean = new OffscreenCanvas(3, 3), c = clean.getContext("2d");
    const X = Math.min(image.width - 2, Math.max(1, Math.floor(x * image.width))), Y = Math.min(image.height - 2, Math.max(1, Math.floor(y * image.height)));
    c.drawImage(image, X - 1, Y - 1, 3, 3, 0, 0, 3, 3);
    const d = c.getImageData(0, 0, 3, 3).data, mid = (o) => [0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) => d[i * 4 + o]).sort((a, b) => a - b)[4];
    return `#${[0, 1, 2].map((o) => mid(o).toString(16).padStart(2, "0")).join("")}`.toUpperCase();
  }
  canvas.addEventListener("pointerdown", async (e) => {
    if (colours[tool]) { const key = tool; tool = null; found = null; await app.saveValue(key, pickColour(point(e))); return; }
    if (!regions[tool]) return;
    canvas.setPointerCapture(e.pointerId);
    const p = point(e); drag = [...p, ...p]; drag.from = p;
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const p = point(e), f = drag.from; drag = [Math.min(p[0], f[0]), Math.min(p[1], f[1]), Math.max(p[0], f[0]), Math.max(p[1], f[1])]; drag.from = f; draw();
  });
  canvas.addEventListener("pointerup", async () => {
    if (!drag) return;
    const box = drag.slice(0, 4), key = tool; drag = null;
    if (box[2] - box[0] < 0.005) return draw();
    tool = null; found = null;
    if (!(await app.saveValue(key, box))) draw();
  });
  canvas.addEventListener("pointercancel", () => { drag = null; draw(); });

  function renderSide() {
    const row = (def, look) => el("button", { class: "pick", type: "button", "aria-pressed": String(tool === def.key), "data-tip": def.help, disabled: !image, onclick: () => choose(def.key) },
      look, el("span", {}, def.label, def.required === false ? el("small", {}, " (optional)") : null));
    const v = found_values();
    side.replaceChildren(...[
      el("p", { class: "hint" }, !image ? "Take a picture first, then pick areas and colours on it." : regions[tool] ? `Drag a box on the picture. ${regions[tool].help}` : colours[tool] ? `Click its colour on the picture. ${colours[tool].help}` : "Choose something below, then mark it on the picture."),
      el("section", { class: "panel pad" }, el("h2", {}, "Areas"), mode.regions.map((r) => row(r, ico("box")))),
      el("section", { class: "panel pad" }, el("h2", {}, "Colours"), mode.colours.map((c) => {
        const line = row(c, el("i", { class: `sw ${v[c.key] ? "" : "none"}`, style: v[c.key] ? `background:${v[c.key]}` : null }));
        if (c.required || !v[c.key]) return line;
        return el("div", { style: "display:flex" }, line, el("button", { class: "btn quiet", type: "button", "aria-label": `Clear ${c.label}`, "data-tip": "Clear this colour", onclick: () => app.saveValue(c.key, null) }, ico("close")));
      })),
      found && el("section", { class: "panel pad" }, el("h2", {}, "Detection check"), el("ul", { class: "results", style: "margin-top:9px" },
        [["Fish marker", found.fish != null], ["Your bar", !!found.bar], ...(found.fish != null && found.bar ? [] : [["Shake prompt", !!found.shake]]), ...(found.notes ? [[`Notes: ${found.notes.length}`, found.notes.length > 0]] : []),
          ...(found.marks ? [[`Exclamation marks: ${found.marks.length}`, found.marks.length > 0]] : []),
          ...(found.metronome ? [["Pendulum", found.metronome.x != null], [`Lit sections: ${found.metronome.sections.length}`, found.metronome.sections.length > 0]] : [])]
          .map(([name, ok]) => el("li", { class: ok ? "good" : "miss" }, ico(ok ? "check" : "close"), el("span", {}, `${name}${ok ? "" : " not in this picture"}`)))),
        el("p", { class: "faint", style: "margin-top:9px" }, "The reel bar and the shake prompt never show at the same time, so check them with separate pictures.")),
    ].filter(Boolean));
  }

  function renderStage() {
    stage.replaceChildren(image ? canvas : el("div", { class: "empty" }, el("h2", {}, "No picture yet"),
      el("p", {}, `Hook a fish in the game, and press ${app.config.keybinds.capture || "the capture hotkey"} while the reel bar is on screen. Roblox must be in front.`)));
    draw();
  }

  async function capture() {
    if (await app.run("capture", { delay: Number(delay) })) app.notify("info", delay === "0" ? "Taking a picture." : `Picture in ${delay} seconds. Switch to Roblox now.`);
  }
  const picker = el("select", { style: "width:auto", "aria-label": "Delay before the picture", onchange: (e) => { delay = e.target.value; } },
    [["3", "In 3 seconds"], ["5", "In 5 seconds"], ["10", "In 10 seconds"], ["20", "In 20 seconds"]].map(([v, t]) => el("option", { value: v, selected: v === delay }, t)));

  root.append(
    el("div", { class: "head" }, el("div", {}, el("p", { style: "margin:0" }, `Show the macro where things are and what colour they have. These values belong to ${mode.name} mode.`)),
      el("div", { class: "tools" }, el("select", { style: "width:auto", "aria-label": "Copy calibration from another mode", onchange: async (e) => {
        const o = others.find((m) => m.id === e.target.value);
        e.target.value = "";
        if (await ask({ title: `Copy calibration from ${o.name}?`, text: `Areas and colours both modes use will replace the ones in ${mode.name}.`, confirm: "Copy" })) { found = null; await app.change("copy_calibration", { source: o.id, target: mode.id }); }
      } }, el("option", { value: "", selected: true, disabled: true }, "Copy from another mode"), others.map((o) => el("option", { value: o.id }, o.name))), button("Reset", "reset", async () => {
        if (await ask({ title: "Reset calibration?", text: `Areas and colours in ${mode.name} go back to their defaults.`, confirm: "Reset", danger: true })) { found = null; await app.change("reset", { scope: "calibration", mode: mode.id }); }
      }, { class: "danger" }))),
    app.values.auto_find
      ? el("div", { class: "note info" }, ico("check"), el("div", {}, el("h3", {}, "You don't need this page"), el("p", { class: "soft" }, "The macro finds your reel bar and learns the colours by itself. If you mark something here, this mode uses your own calibration instead.")),
        button("Forget what it learned", "reset", async () => {
          if (await ask({ title: "Forget what it learned?", text: `The macro finds your reel bar again, and learns the colours and tuning for ${mode.name} again from the next catch.`, confirm: "Forget", danger: true })) app.change("reset", { scope: "learned", mode: mode.id });
        }))
      : el("div", { class: "note info" }, ico("info"), el("div", {}, "This mode uses your own calibration."), button("Find everything by itself", null, () => app.saveValue("auto_find", true))),
    el("div", { class: "cal" }, el("div", { class: "stack" }, stage, el("div", { class: "profiles" }, picker, button("Take picture", "camera", capture, { class: "main" }),
      button("Check detection", "scan", async () => { const r = await app.run("check_picture", { mode: mode.id }); if (r) { found = r; renderSide(); draw(); } }, { disabled: !image, id: "check" }),
      button("Record a reel", "record", () => app.run("record"), { id: "record", "data-tip": "Films the reel bar during your next catch, up to 25 seconds, and notes when you press right click or Shift. Saved only on this PC." }))), side));
  renderSide(); renderStage();

  const refresh = async (id) => {
    if (!id || id === imageId) return;
    imageId = id;
    try { image = await picture(); found = null; } catch (e) { return app.notify("error", e.message); }
    if (root.isConnected) { renderSide(); renderStage(); root.querySelector("#check").disabled = false; }
  };
  return { node: root, tick: (state) => {
    refresh(state.picture);
    const b = root.querySelector("#record"), text = state.recording ? "Stop recording" : "Record a reel";
    if (b.lastChild.data !== text) b.lastChild.data = text;
  } };
}
