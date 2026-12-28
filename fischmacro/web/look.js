// Turns your colours into a complete look, and lets your fish swim.
import { clamp, contrast, hex, lch } from "./colour.js";
import { fishById, floats, sprite, swim } from "./fish.js";

/** A picture of a skin's reel bar. */
export function skinImage(id) {
  const c = document.createElement("canvas");
  c.width = 420; c.height = 30; c.setAttribute("aria-hidden", "true");
  fetch(`/skin/${id}`, { headers: { "X-Key": key } }).then((r) => (r.ok ? r.blob() : Promise.reject(new Error("gone")))).then(createImageBitmap)
    .then((b) => c.getContext("2d").drawImage(b, 0, 0, c.width, c.height)).catch(() => c.classList.add("gone"));
  return c;
}

export const PRESETS = [
  ["Midnight", {}],
  ["Deep sea", { accent: "#3fd0ff", base: "#07131f", water: "#0b4a80", bar: "#7fe3ff" }],
  ["Coral reef", { accent: "#ff8a6b", base: "#1d1a22", water: "#0f7f8c", bar: "#ffb38a" }],
  ["Kelp forest", { accent: "#7ed67a", base: "#121a14", water: "#1f6b4a", bar: "#c3ec6e" }],
  ["Sunset", { accent: "#ffb13d", base: "#221618", water: "#8a3566", bar: "#ffcf5c" }],
  ["Blood moon", { accent: "#ff4d5e", base: "#190f12", water: "#701c2a", bar: "#ff7a7a" }],
  ["Candy", { accent: "#ff7ad1", base: "#211827", water: "#6a4bc4", bar: "#ffd1f0" }],
  ["Arctic", { accent: "#a8dcff", base: "#161c22", water: "#4d83a8", bar: "#ffffff" }],
  ["Gold rush", { accent: "#f2c53d", base: "#191712", water: "#2c4a5e", bar: "#f2c53d" }],
];
export const NO_COLOURS = { accent: null, base: null, water: null, bar: null };

const USUAL = { sky: "#171a22", top: "#21405f", mid: "#172b44", deep: "#101a2b", ridge: "#13233a", floor: "#0e1829", weed: "#1d3a50", wave: "#7fb2dd", shadow: "#2b4a6b", bar: null, look: null };
export let scene = USUAL;
const NAMES = ["--bg", "--side", "--panel", "--raised", "--line", "--line-strong", "--text", "--soft", "--faint", "--accent", "--accent-deep", "--accent-wash", "--on-accent", "--diagram"];

/** Your background colour, kept dark enough that all text on it stays easy to read. */
export function baseVars(colour) {
  const k = lch(colour), l = clamp(k.l, 0.13, 0.27), at = (dl, c = 1) => hex({ l: l + dl, c: Math.min(k.c, 0.075) * c, h: k.h });
  return { "--bg": at(0), "--side": at(-0.025), "--panel": at(0.035), "--raised": at(0.09), "--line": at(0.1), "--line-strong": at(0.21),
    "--text": hex({ l: 0.965, c: Math.min(k.c, 0.01), h: k.h }), "--soft": hex({ l: 0.8, c: Math.min(k.c, 0.022), h: k.h }), "--faint": hex({ l: 0.71, c: Math.min(k.c, 0.022), h: k.h }) };
}
export function accentVars(colour, bg = "#14161b") {
  const k = lch(colour), deep = hex({ l: clamp(k.l, 0.36, 0.82), c: k.c, h: k.h });
  return { "--accent": hex({ l: Math.max(k.l, 0.74), c: k.c, h: k.h }), "--accent-deep": deep, "--accent-wash": hex({ l: lch(bg).l + 0.1, c: Math.min(k.c * 0.4, 0.06), h: k.h }), "--on-accent": contrast("#ffffff", deep) >= 4.5 ? "#ffffff" : "#05070b" };
}
function waterScene(colour) {
  const k = lch(colour), l = clamp(k.l, 0.28, 0.6), at = (part, c = 1) => hex({ l: l * part, c: Math.min(k.c, 0.15) * c, h: k.h });
  return { top: at(1), mid: at(0.74, 0.9), deep: at(0.5, 0.7), ridge: at(0.6, 0.75), floor: at(0.42, 0.65), weed: at(0.86, 0.9), wave: hex({ l: 0.76, c: Math.min(k.c, 0.1), h: k.h }), shadow: at(1.14, 0.8) };
}
export function applyLook(look) {
  const root = document.documentElement.style, vars = { ...(look.base ? baseVars(look.base) : {}), ...(look.accent ? accentVars(look.accent, look.base ? baseVars(look.base)["--bg"] : undefined) : {}) };
  scene = { ...USUAL, ...(look.water ? waterScene(look.water) : {}), bar: look.bar, look };
  if (look.base) scene.sky = vars["--panel"];
  if (look.water) vars["--diagram"] = scene.ridge;
  for (const n of NAMES) if (vars[n]) root.setProperty(n, vars[n]); else root.removeProperty(n);
}

// --- pictures you added ---------------------------------------------------------------
const pictures = new Map(), key = location.hash.slice(1);
export function loadPicture(id) {
  if (!pictures.has(id)) pictures.set(id, { ready: null, wait: fetch(`/fish/${id}`, { headers: { "X-Key": key } }).then((r) => (r.ok ? r.blob() : Promise.reject(new Error("gone")))).then(createImageBitmap).then((b) => (pictures.get(id).ready = b)).catch(() => null) });
  return pictures.get(id).wait;
}
const isPicture = (id) => id.startsWith("pic:");
/** What to draw for a fish: one of the drawings, or your own picture once it has loaded. */
export function imageOf(id, colour, px) {
  if (!isPicture(id)) return sprite(id, colour, px);
  loadPicture(id.slice(4));
  return pictures.get(id.slice(4)).ready;
}
export function drawFish(c, id, { x, y, width, face, time, colour = null, flip = false, still = false }) {
  const image = imageOf(id, colour, width * (devicePixelRatio || 1) * 1.3);
  // Your own pictures come in any shape, so they are sized by area to look as big as the drawings.
  if (image) swim(c, image, x, y, isPicture(id) ? width * 0.92 * Math.min(1, Math.sqrt((0.55 * image.width) / image.height)) : width, face, time, { still, floating: floats(id), flip });
  return !!image;
}
export const fishName = (id, own) => (isPicture(id) ? own.find((p) => p.id === id.slice(4))?.name : fishById(id)?.name) ?? "Fish";

/** Your fish, each on its own way through the water. */
export class School {
  constructor() { this.swimmers = []; this.made = ""; }
  follow(list) {
    const wanted = JSON.stringify(list.map((f) => [f.id, f.count]));
    if (wanted === this.made) return;
    this.made = wanted;
    const old = this.swimmers;
    this.swimmers = list.flatMap((f, i) => Array.from({ length: f.count }, (_, n) => old.find((s) => s.name === `${f.id}/${n}`) ?? { name: `${f.id}/${n}`, id: f.id, x: 0.08 + 0.84 * Math.random(), y: Math.random(), dir: Math.random() < 0.5 ? -1 : 1, pace: 0.7 + 0.6 * Math.random(), phase: Math.random() * 9 }).map((s) => Object.assign(s, { item: i })));
  }
  draw(c, list, W, top, H, time, dt, still) {
    this.follow(list);
    for (const s of this.swimmers) {
      const f = list[s.item];
      if (!f) continue;
      const width = 88 * f.size, tall = width * 0.6, reach = width / 2 / W, crab = f.id === "crab", slow = floats(f.id) ? 0.35 : 1;
      if (!still) s.x += (s.dir * s.pace * slow * dt * 34) / W / Math.max(0.6, f.size ** 0.4);
      if (s.x > 1 + reach) { s.x = -reach; s.y = Math.random(); } else if (s.x < -reach) { s.x = 1 + reach; s.y = Math.random(); }
      const room = Math.max(0, H - top - tall - 16), y = crab ? H - tall * 0.45 : top + 8 + tall / 2 + room * s.y + (still ? 0 : Math.sin(time * 0.8 + s.phase) * Math.min(6, room / 4));
      drawFish(c, f.id, { x: s.x * W, y, width, face: s.dir, time: time + s.phase, colour: f.colour, flip: f.flip, still });
    }
  }
}
export const seaSchool = new School();

/** Fish behind every page, when that is switched on. */
export class Aquarium {
  constructor(canvas) { this.canvas = canvas; this.school = new School(); this.last = 0; }
  refresh(on, calm) { this.on = on; this.calm = calm; this.canvas.hidden = !on; if (on && !this.timer) this.loop(); }
  loop() {
    this.timer = null;
    if (!this.on) return;
    const { canvas } = this, t = performance.now(), dpr = devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
    if (!document.hidden && W && H) {
      if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
      const c = canvas.getContext("2d");
      c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, W, H);
      this.school.draw(c, scene.look?.fish ?? [], W, 0, H, t / 1000, Math.min(0.1, (t - this.last) / 1000), this.calm);
    }
    this.last = t;
    this.timer = setTimeout(() => requestAnimationFrame(() => this.loop()), this.calm ? 600 : 40);
  }
}
