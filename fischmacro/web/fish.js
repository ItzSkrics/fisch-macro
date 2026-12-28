// The fish you can put in the app. All drawn here from simple shapes; each looks to the right and is about 110 wide.
import { lighter, tone } from "./colour.js";

const TAU = Math.PI * 2;
const noise = (i) => { const v = Math.sin(i * 127.1) * 43758.5453; return v - Math.floor(v); };
const path = (c, d, fill, stroke, width = 1.6) => { const p = new Path2D(d); if (fill) { c.fillStyle = fill; c.fill(p); } if (stroke) { c.strokeStyle = stroke; c.lineWidth = width; c.lineCap = c.lineJoin = "round"; c.stroke(p); } return p; };
const dot = (c, x, y, r, fill, ry = r) => { c.fillStyle = fill; c.beginPath(); c.ellipse(x, y, r, ry, 0, 0, TAU); c.fill(); };
const eye = (c, x, y, r = 3.2) => { dot(c, x, y, r, "#fbfdff"); dot(c, x + r * 0.18, y, r * 0.62, "#10151f"); dot(c, x + r * 0.4, y - r * 0.32, r * 0.22, "#fff"); };
const inside = (c, shape, draw) => { c.save(); c.clip(shape); draw(); c.restore(); };
const shades = (k) => ({ back: lighter(k, -0.13), belly: lighter(k, 0.17), fin: lighter(k, -0.07), dark: lighter(k, -0.22) });

const TAIL = {
  fork: (h) => `M-24 -3.500C-32 -5 -42 ${-h * 0.8} -54 ${-h * 1.05}Q-46 0 -54 ${h * 1.05}C-42 ${h * 0.8} -32 5 -24 3.500Z`,
  moon: (h) => `M-24 -2.500C-34 -3 -44 ${-h * 0.9} -52 ${-h * 1.35}Q-44 0 -52 ${h * 1.35}C-44 ${h * 0.9} -34 3 -24 2.500Z`,
  round: (h) => `M-24 -4C-34 ${-h * 0.75} -48 ${-h * 0.85} -51 0C-48 ${h * 0.85} -34 ${h * 0.75} -24 4Z`,
  fan: (h) => `M-22 -4C-34 ${-h * 0.8} -46 ${-h * 1.5} -58 ${-h * 1.2}Q-50 ${-h * 0.4} -57 0Q-50 ${h * 0.5} -60 ${h * 1.4}C-46 ${h * 1.5} -34 ${h * 0.9} -22 4Z`,
};
const DORSAL = {
  spike: (h) => `M16 ${-h * 0.8}C8 ${-h - 8} -4 ${-h - 13} -12 ${-h - 9}Q-9 ${-h * 0.8} -14 ${-h * 0.4}Z`,
  long: (h) => `M24 ${-h * 0.65}C14 ${-h - 9} -10 ${-h - 10} -22 ${-h * 0.5 - 7}Q-19 ${-h * 0.4} -22 0Z`,
  sail: (h) => `M28 ${-h * 0.5}C24 ${Math.max(-h - 26, -41)} 4 ${Math.max(-h - 28, -43)} -18 ${-h - 10}Q-12 ${-h * 0.6} -20 0Z`,
  split: (h) => `M20 ${-h * 0.7}Q10 ${-h - 13} 4 ${-h - 11}L1 ${-h * 0.7}ZM-4 ${-h * 0.7}Q-13 ${-h - 7} -18 ${-h - 5}L-19 ${-h * 0.2}Z`,
  hook: (h) => `M8 ${-h * 0.8}Q0 ${-h - 13} -8 ${-h - 14}Q-4 ${-h - 4} -8 ${-h * 0.6}Z`,
};

function plain(c, s, k) {
  const h = s.h, q = shades(k), fin = s.fin || q.fin, nose = s.nose ?? 0, blunt = s.blunt ?? 0;
  if (s.lure) { path(c, `M30 ${-h * 0.8}Q36 ${-h - 18} 54 ${-h - 8}`, null, q.dark, 2); dot(c, 55, -h - 6, 8, "#fff3a840"); dot(c, 55, -h - 6, 4, "#fff1a0"); }
  path(c, TAIL[s.tail || "fork"](s.tailSize || Math.max(h, 11)), fin);
  if (s.dorsal !== "none") path(c, DORSAL[s.dorsal || "spike"](h), fin);
  path(c, `M4 ${h * 0.7}Q-2 ${h + 10} -10 ${h + 9}Q-9 ${h * 0.7} -14 ${h * 0.4}ZM20 ${h * 0.7}Q14 ${h + 9} 7 ${h + 8}L9 ${h * 0.6}Z`, fin);
  if (s.bill) path(c, `M36 ${nose - 2.500}L${46 + s.bill} ${nose - 1}L36 ${nose + 2}Z`, q.belly);
  const body = new Path2D(`M47 ${nose - blunt}C${42 - blunt} ${-h * 0.95} 24 ${-h * 1.18} 8 ${-h * 1.08}C-8 ${-h} -20 -6 -28 -3.800L-28 3.800C-20 6 -8 ${h} 8 ${h * 1.08}C24 ${h * 1.15} ${42 - blunt} ${h * 0.85} 47 ${nose + blunt}Q49 ${nose} 47 ${nose - blunt}Z`);
  c.fillStyle = k; c.fill(body);
  inside(c, body, () => {
    path(c, `M50 ${-h * 0.3}C20 ${-h * 0.35} -10 ${-h * 0.3} -30 -1L-30 -60L60 -60Z`, s.back || q.back);
    path(c, `M50 ${h * 0.25}C24 ${h * 0.55} -6 ${h * 0.5} -30 1.500L-30 60L60 60Z`, s.belly || q.belly);
    for (const p of s.marks || []) PATTERN[p[0]](c, h, p, q);
    if (s.scales) { c.strokeStyle = `${q.dark}55`; c.lineWidth = 1; for (let x = -22; x < 24; x += 6) for (let y = -h; y < h; y += 5) { c.beginPath(); c.arc(x + (Math.round((y + h) / 5) % 2) * 3, y, 3.400, -1.200, 1.200); c.stroke(); } }
  });
  path(c, `M29 ${-h * 0.62}Q23.500 0 29 ${h * 0.62}`, null, `${q.dark}aa`, 1.500);
  path(c, `M20 ${h * 0.12}Q10 ${h * 0.1} 5 ${h * 0.5}Q13 ${h * 0.85} 21 ${h * 0.42}Z`, fin);
  path(c, s.teeth ? `M47 ${nose + 1}L42 ${nose + 5}L39 ${nose + 2}L36 ${nose + 6}L33 ${nose + 3}` : `M47 ${nose + 1.500}Q43 ${nose + 4} 39 ${nose + 3}`, null, s.teeth ? "#fff" : q.dark, 1.700);
  if (s.whiskers) path(c, `M45 ${nose + 3}Q48 ${nose + 11} 42 ${nose + 16}M42 ${nose + 4}Q42 ${nose + 11} 35 ${nose + 15}`, null, q.dark, 1.500);
  eye(c, s.eyeAt?.[0] ?? 36.500, s.eyeAt?.[1] ?? nose - h * 0.26, s.eye || 3.200);
}
const PATTERN = {
  bars: (c, h, [, colour, xs, w = 4]) => { for (const x of xs) path(c, `M${x} ${-h - 4}Q${x - 5} 0 ${x} ${h * 0.75}`, null, colour, w); },
  bands: (c, h, [, colour, edge, xs, w = 8]) => { for (const x of xs) { path(c, `M${x} ${-h - 6}Q${x + 5} 0 ${x} ${h + 6}`, null, edge, w + 3.500); path(c, `M${x} ${-h - 6}Q${x + 5} 0 ${x} ${h + 6}`, null, colour, w); } },
  spots: (c, h, [, colour, n = 22, r = 1.700, low = -1, high = 0.2]) => { for (let i = 0; i < n; i++) dot(c, -24 + 54 * noise(i + 1), h * (low + (high - low) * noise(i + 51)), r * (0.7 + 0.6 * noise(i + 99)), colour); },
  line: (c, h, [, colour, w = 3, y = 0]) => path(c, `M44 ${y}Q10 ${y - 2.500} -30 0`, null, colour, w),
  face: (c, h, [, colour, x = 28]) => path(c, `M${x} -60Q${x - 7} 0 ${x} 60L70 60L70 -60Z`, colour),
  rear: (c, h, [, colour, x = -10]) => path(c, `M${x} -60Q${x + 8} 0 ${x} 60L-70 60L-70 -60Z`, colour),
  patches: (c, h, [, colour, at]) => { for (const [x, y, rx, ry] of at) dot(c, x, y * h, rx, colour, ry); },
};

function shark(c, s, k) {
  const q = shades(k), white = s.belly || "#eef3f7";
  path(c, "M-36 -2L-58 -24Q-50 -6 -47 2Q-49 9 -55 17Q-43 12 -34 4Z", q.fin);
  path(c, "M12 -11Q4 -26 -5 -31Q-3 -18 -7 -9Z", q.fin); path(c, "M-24 -6L-32 -12L-31 -4ZM-22 6L-31 12L-29 4Z", q.fin);
  path(c, "M16 9Q6 24 -8 29Q-1 17 1 8Z", q.back);
  const body = new Path2D("M55 -1C48 -11 28 -15 10 -14C-10 -12 -26 -6 -38 -2.500L-38 3C-24 7 -8 12 12 12C32 12 47 9 51 4Q56 2 55 -1Z");
  c.fillStyle = k; c.fill(body);
  inside(c, body, () => {
    path(c, "M60 2C36 3 6 5 -40 2L-40 40L60 40Z", white);
    if (s.spots) for (let i = 0; i < 46; i++) dot(c, -34 + 78 * noise(i + 3), -13 + 15 * noise(i + 40), 1.300 + noise(i), "#f4f8fbdd");
    if (s.stripes) for (const x of [-22, -12, -2, 8]) path(c, `M${x} -16Q${x - 3} -6 ${x + 2} 1`, null, q.dark, 3);
  });
  for (const x of [20, 24, 28]) path(c, `M${x} -5Q${x - 3} 0 ${x} 5`, null, q.dark, 1.300);
  if (s.head === "hammer") { path(c, "M46 -5Q50 -19 57 -18Q61 -16 58 -8L57 6Q58 13 54 14Q48 13 46 4Z", q.fin); eye(c, 56, -13.500, 2.400); path(c, "M42 6Q46 8 49 6", null, q.dark); return; }
  if (s.big) path(c, "M50 5L46 3.500L45 7L41.500 4.500L40 8L36.500 5.500L35 8.500", "#fff", q.dark, 1); else path(c, "M50 5Q44 8.500 37 7", null, q.dark, 1.700);
  eye(c, 41, -4, s.big ? 2.900 : 2.700);
  if (s.scar) path(c, "M34 -12L30 -4M29 -12L26 -5", null, "#f4c9c4", 1.500);
}

function ray(c, s, k) {
  const q = shades(k);
  path(c, s.sting ? "M-20 0Q-42 6 -60 -3" : "M-18 0Q-38 4 -56 0", null, q.dark, 2.600);
  if (s.sting) path(c, "M-40 3L-47 -3", null, "#f3ead2", 2);
  const wing = s.round ? "M42 0C38 -22 16 -30 -4 -27C-16 -22 -22 -8 -24 0C-22 8 -16 22 -4 27C16 30 38 22 42 0Z" : "M34 -7C22 -14 10 -26 -12 -36C-10 -20 -18 -10 -24 0C-18 10 -10 20 -12 36C10 26 22 14 34 7Z";
  if (!s.round) path(c, "M30 -9Q42 -12 48 -7Q42 -6 36 -3ZM30 9Q42 12 48 7Q42 6 36 3Z", q.dark);
  const body = path(c, wing, k);
  inside(c, body, () => { path(c, s.round ? "M42 0C26 -9 -8 -9 -24 0C-8 9 26 9 42 0Z" : "M36 0C22 -9 -10 -8 -24 0C-10 8 22 9 36 0Z", q.back); if (s.dots) for (let i = 0; i < 16; i++) dot(c, -14 + 42 * noise(i + 4), -20 + 40 * noise(i + 70), 2.200, s.dots); if (!s.round) path(c, "M18 -14Q8 -12 2 -20M18 14Q8 12 2 20", null, q.belly, 4); });
  eye(c, s.round ? 27 : 28, -6.500, 2.500); eye(c, s.round ? 27 : 28, 6.500, 2.500);
}

function eel(c, s, k) {
  const q = shades(k), at = (u) => [46 - 100 * u, 9 * Math.sin(u * 6.300 + 0.500) * (0.35 + u * 0.8)], wide = (u) => (s.w || 7) * (u < 0.1 ? 0.8 + 2 * u : 1 - Math.max(0, u - 0.45) * 1.550);
  const ribbon = (up, down) => { let d = ""; for (let i = 0; i <= 40; i++) { const [x, y] = at(i / 40); d += `${i ? "L" : "M"}${x} ${y - up(i / 40)}`; } for (let i = 40; i >= 0; i--) { const [x, y] = at(i / 40); d += `L${x} ${y + down(i / 40)}`; } return `${d}Z`; };
  path(c, ribbon((u) => wide(u) + (u > 0.08 ? s.crest || 4 : 0), (u) => wide(u) + (u > 0.4 ? 2.500 : 0)), s.fin || q.fin);
  if (s.crown) path(c, "M40 -6Q34 -24 26 -27M37 -6Q28 -20 19 -20M43 -6Q42 -22 37 -31", null, s.fin, 2.200);
  const body = path(c, ribbon(wide, wide), k); dot(c, 45, 2, (s.w || 7) + 1.500, k, (s.w || 7) * 0.9);
  inside(c, body, () => { path(c, ribbon((u) => -wide(u) * 0.35, (u) => wide(u) + 2), s.belly || q.belly); if (s.spots) for (let i = 0; i < 40; i++) { const u = noise(i + 9), [x, y] = at(u); dot(c, x, y - 5 + 9 * noise(i + 33), 1.800, s.spots); } if (s.bars) for (let u = 0.08; u < 0.95; u += 0.075) { const [x, y] = at(u); path(c, `M${x} ${y - 12}L${x - 1} ${y + 2}`, null, s.bars, 2.600); } });
  path(c, "M54 5Q49 7.500 43 6", null, q.dark, 1.600); eye(c, 47.500, -1, 2.600);
  if (s.sparks) path(c, "M14 -20l-4 6h5l-4 6M-22 14l-4 6h5l-4 6", null, "#ffe66b", 2);
}

function jelly(c, s, k) {
  const q = shades(k);
  for (let i = 0; i < 7; i++) { const x = -21 + i * 7; path(c, `M${x} 0C${x - 8} 12 ${x + 8} 22 ${x - 2} ${34 - Math.abs(i - 3) * 3}`, null, i % 2 ? `${q.belly}cc` : `${k}bb`, i % 2 ? 2 : 3.400); }
  const dome = path(c, "M-28 0C-30 -42 30 -42 28 0Q21 6 14 0Q7 6 0 0Q-7 6 -14 0Q-21 6 -28 0Z", `${k}e6`);
  inside(c, dome, () => { dot(c, -9, -22, 9, "#ffffff40", 6); path(c, "M-30 -4Q0 4 30 -4L30 10L-30 10Z", `${q.back}aa`); });
  dot(c, -7, -9, 2.300, "#10151f"); dot(c, 9, -9, 2.300, "#10151f"); path(c, "M-2 -6Q1 -3.500 4 -6", null, "#10151f", 1.500);
}

function squid(c, s, k) {
  const q = shades(k);
  for (let i = 0; i < 6; i++) path(c, `M18 ${-6 + i * 2.400}C32 ${-14 + i * 5.500} 40 ${-3 + i * 1.500} 54 ${-15 + i * 6.200}`, null, i % 2 ? k : q.fin, 3.600);
  path(c, "M20 -3C38 -14 46 -26 58 -23M20 4C38 15 46 26 58 24", null, q.dark, 2);
  path(c, "M-34 0Q-42 -22 -26 -21Q-16 -14 -14 -8L-14 8Q-16 14 -26 21Q-42 22 -34 0Z", q.fin);
  const body = path(c, "M-54 0C-42 -10 -8 -14 12 -9Q24 -7 24 0Q24 7 12 9C-8 14 -42 10 -54 0Z", k);
  inside(c, body, () => { path(c, "M-56 -14L30 -14L30 -4Q-10 -7 -56 -1Z", q.back); for (let i = 0; i < 12; i++) dot(c, -40 + 48 * noise(i + 5), -7 + 14 * noise(i + 60), 1.500, `${q.dark}99`); });
  eye(c, 15, -1, s.giant ? 5.500 : 4.200);
}

function octopus(c, s, k) {
  const q = shades(k), arms = s.kraken ? 4 : 3.500;
  for (let i = 0; i < 8; i++) { const x = -24 + i * 6.900, side = i < 4 ? -1 : 1; path(c, `M${x * 0.75} 4C${x * 1.200} 18 ${x + side * 20} 14 ${x + side * 12} ${30 - (i % 2) * 5}q${side * 3} 5 ${side * 9} 1`, null, i % 2 ? k : q.fin, arms * 1.500); }
  const head = path(c, "M-22 8C-34 -10 -26 -38 0 -38C26 -38 34 -10 22 8Q0 16 -22 8Z", k);
  inside(c, head, () => { path(c, "M-34 -40L34 -40L34 -22Q0 -30 -34 -18Z", q.back); for (let i = 0; i < 9; i++) dot(c, -18 + 36 * noise(i + 12), -34 + 18 * noise(i + 45), 2.400, `${q.belly}88`); });
  if (s.kraken) { path(c, "M-15 -13L-3 -8M15 -13L3 -8", null, q.dark, 3); dot(c, -9, -4, 4.500, "#ffd84d"); dot(c, 9, -4, 4.500, "#ffd84d"); path(c, "M-9 -8V0M9 -8V0", null, "#10151f", 2.200); } else { eye(c, -9, -5, 4.600); eye(c, 9, -5, 4.600); path(c, "M-4 4Q0 7 4 4", null, q.dark, 1.700); }
}

function whale(c, s, k) {
  const q = shades(k), white = s.belly || q.belly;
  path(c, "M-38 -3C-44 -4 -50 -14 -60 -14Q-56 -5 -50 0Q-57 5 -58 13C-49 12 -43 5 -37 3Z", q.fin);
  if (s.tusk) path(c, "M50 -5L72 -11L50 -1.500Z", "#f3ead2", "#cbbf9c", 1);
  if (s.dorsal !== 0) path(c, `M6 -14Q0 ${-14 - (s.dorsal || 8)} -10 ${-15 - (s.dorsal || 8)}Q-7 -14 -12 -10Z`, q.fin);
  const body = new Path2D(s.beak ? "M58 4Q56 0 49 -1C45 -12 28 -16 10 -15C-10 -13 -28 -6 -40 -3L-40 3C-26 8 -8 13 12 13C30 13 44 9 50 6Q56 7 58 4Z" : "M53 0C52 -14 32 -18 12 -17C-10 -15 -28 -6 -40 -3L-40 3C-28 9 -10 16 14 16C36 16 53 12 53 0Z");
  c.fillStyle = k; c.fill(body);
  inside(c, body, () => {
    if (s.orca) { path(c, "M58 5C36 4 20 6 2 5C-6 9 -20 4 -26 7L-10 30L60 30Z", white); dot(c, 33, -7, 7, white, 3.400); path(c, "M4 -10Q-6 -6 -16 -10", null, "#7d8794", 4); }
    else { path(c, "M58 4C30 5 4 8 -40 2L-40 40L58 40Z", white); if (s.grooves) for (let i = 0; i < 5; i++) path(c, `M50 ${7 + i * 2.200}Q30 ${9 + i * 2.200} 8 ${9 + i * 1.800}`, null, `${q.back}88`, 1); if (s.mottle) for (let i = 0; i < 26; i++) dot(c, -32 + 70 * noise(i + 2), -14 + 13 * noise(i + 66), 2, `${q.dark}77`); }
  });
  path(c, "M16 9Q8 24 -6 24Q-2 15 2 8Z", q.back);
  path(c, s.beak ? "M57 4Q49 6 42 4" : "M52 3Q44 7 35 5", null, s.orca ? "#10151f88" : q.dark, 1.600);
  if (s.orca) dot(c, 40, -3.500, 1.900, "#e9eef4"); eye(c, 40, -2.500, 2.200);
}

function crab(c, s, k) {
  const q = shades(k);
  for (const d of [-1, 1]) { for (let i = 0; i < 3; i++) path(c, `M${d * 16} ${6 + i * 3}Q${d * (32 + i)} ${2 + i * 7} ${d * (36 - i * 4)} ${17 + i * 5}`, null, q.fin, 3.400); path(c, `M${d * 18} -4Q${d * 32} -6 ${d * 34} -16`, null, q.fin, 5); path(c, `M${d * 34} -13C${d * 22} -20 ${d * 24} -36 ${d * 36} -37L${d * 34} -27L${d * 44} -33C${d * 50} -24 ${d * 44} -14 ${d * 34} -13Z`, k); path(c, `M${d * 7} -10V-19`, null, q.dark, 2.400); eye(c, d * 7, -21, 4); }
  const body = path(c, "M-26 2C-26 -16 26 -16 26 2C26 16 -26 16 -26 2Z", k); inside(c, body, () => path(c, "M-30 5Q0 12 30 5L30 20L-30 20Z", q.belly)); path(c, "M-6 4Q0 8 6 4", null, q.dark, 1.900);
}
function turtle(c, s, k) {
  const skin = "#8fb573", q = shades(k);
  path(c, "M22 6C30 22 22 34 8 34Q10 20 8 8ZM-14 8C-18 18 -30 24 -38 20Q-30 12 -26 4Z", lighter(skin, -0.08)); path(c, "M-34 2L-46 7L-34 8Z", skin);
  path(c, "M26 -3C32 -14 52 -14 53 -3C54 7 38 9 26 7Z", skin); eye(c, 45, -4.500, 2.800); path(c, "M53 0Q48 3 43 2", null, lighter(skin, -0.25), 1.500);
  path(c, "M-37 6C-34 14 24 15 33 5L33 1L-37 1Z", "#e9d9a4");
  const shell = path(c, "M-38 4C-34 -30 26 -32 34 4Q0 11 -38 4Z", k); inside(c, shell, () => { path(c, "M-14 -30L-8 -12L-22 -2L-24 10M-8 -12L12 -12L18 -28M12 -12L24 0L22 12M-22 -2L-40 -4M24 0L38 -4M-3 -12L-3 10", null, q.dark, 2.200); path(c, "M-36 -8C-26 -26 14 -30 26 -16Q0 -26 -36 -8Z", "#ffffff2b"); });
}
function puffer(c, s, k) {
  const q = shades(k);
  path(c, "M-24 -5Q-40 -14 -46 -9Q-40 0 -46 9Q-40 14 -24 5Z", q.fin); path(c, "M-4 -24Q-14 -36 -20 -30L-14 -20ZM-6 24Q-16 34 -20 28L-14 20Z", q.fin);
  for (let i = 0; i < 26; i++) { const a = (i / 26) * TAU, x = 6 + 32 * Math.cos(a), y = 27 * Math.sin(a), u = Math.cos(a), v = Math.sin(a); path(c, `M${x - v * 2} ${y + u * 2}L${x + u * 7} ${y + v * 7}L${x + v * 2} ${y - u * 2}Z`, q.back); }
  const body = new Path2D(); body.ellipse(6, 0, 33, 27, 0, 0, TAU); c.fillStyle = k; c.fill(body);
  inside(c, body, () => { path(c, "M-30 5Q6 14 44 5L44 40L-30 40Z", s.belly || "#fff6e0"); for (let i = 0; i < 18; i++) dot(c, -20 + 46 * noise(i + 8), -24 + 26 * noise(i + 31), 2.600, `${q.dark}aa`); });
  path(c, "M4 4Q-8 2 -10 10Q-2 18 6 11Z", q.fin); dot(c, 38.500, 3, 3, q.dark, 3.600); eye(c, 25, -8, 5.600);
}
function flat(c, s, k) {
  const q = shades(k);
  path(c, "M-30 -5Q-46 -15 -53 -12Q-48 0 -53 12Q-46 15 -30 5Z", q.fin); const frill = path(c, "M42 -8C24 -36 -14 -36 -32 -5L-32 5C-14 36 24 36 42 8Z", q.fin);
  c.save(); c.clip(frill); c.strokeStyle = `${q.dark}66`; c.lineWidth = 1; for (let x = -20; x < 34; x += 5) { c.beginPath(); c.moveTo(x, -30); c.lineTo(x + 1, 30); c.stroke(); } c.restore();
  const body = path(c, "M49 0C40 -22 0 -28 -34 -3.500L-34 3.500C0 28 40 22 49 0Z", k); inside(c, body, () => { for (let i = 0; i < 26; i++) dot(c, -24 + 54 * noise(i + 6), -19 + 38 * noise(i + 83), 1.500 + 2 * noise(i), i % 3 ? `${q.back}bb` : `${q.belly}bb`); path(c, "M28 0Q4 -4 -34 0", null, `${q.dark}88`, 1.500); });
  eye(c, 34, -7, 3.400); eye(c, 38, 1.500, 3.400); path(c, "M48 3Q43 7 38 8", null, q.dark, 1.700);
}
function reptile(c, s, k) {
  const q = shades(k);
  path(c, "M-28 -3Q-46 -6 -58 -17Q-55 -2 -60 10Q-46 6 -28 4Z", q.fin); path(c, "M18 9Q14 24 2 30Q3 18 5 9ZM-10 8Q-16 19 -26 22Q-22 12 -21 6Z", q.back);
  for (let x = -24; x < 22; x += 6) path(c, `M${x} -9L${x + 1} -16L${x + 6} -10Z`, q.dark);
  const body = path(c, "M58 1C52 -6 38 -7 30 -9C10 -14 -10 -9 -30 -4L-30 4C-8 13 12 13 28 9C40 9 54 8 58 1Z", k); inside(c, body, () => { path(c, "M60 3C30 4 0 7 -34 2L-34 30L60 30Z", q.belly); for (const x of [-18, -8, 2, 12]) path(c, `M${x} -16Q${x - 2} -6 ${x + 3} 0`, null, q.back, 4); });
  path(c, "M57 3L52 3L51 6L47 3L46 6.500L42 3L41 6.500L36 3.500", "#fff", q.dark, 1); eye(c, 39, -3, 2.700);
}
function axolotl(c, s, k) {
  const q = shades(k), gill = "#e0567f";
  path(c, "M-14 -6Q-40 -20 -56 -8Q-46 0 -56 10Q-38 10 -14 6Z", q.fin); path(c, "M6 9L2 20L8 18L10 21L14 10ZM-14 8L-20 18L-14 17L-11 20L-7 9Z", q.fin);
  path(c, "M-20 -5C-4 -14 14 -14 26 -12L26 12C12 14 -6 12 -20 6Z", k); path(c, "M22 -11Q12 -22 4 -21M24 -13Q18 -28 10 -30M28 -14Q28 -28 22 -33", null, gill, 4);
  dot(c, 36, 0, 18, k, 15); dot(c, 31, 6, 3, "#ff9db888", 2); dot(c, 47, 6, 3, "#ff9db888", 2); dot(c, 34, -2, 2.300, "#10151f"); dot(c, 48, -2, 2.300, "#10151f"); path(c, "M37 5Q41 8.500 45 5", null, q.dark, 1.700);
}

const DRAW = { plain, shark, ray, eel, jelly, squid, octopus, whale, crab, turtle, puffer, flat, reptile, axolotl };
// name, colour, shape, details. Sorted into groups only for browsing.
export const FISH = [
  ["Trout", "#a98f5f", "plain", { h: 13, marks: [["line", "#e08a7a", 4], ["spots", "#4c3d26", 30, 1.500]] }],
  ["Goldfish", "#ff9b33", "plain", { h: 17, tail: "fan", dorsal: "long", scales: true, eye: 4.200 }],
  ["Koi", "#f6f1e8", "plain", { h: 15, tail: "fan", dorsal: "long", fin: "#f3dccb", back: "#f6f1e8", whiskers: true, marks: [["patches", "#ee5a2a", [[30, -0.6, 11, 9], [4, -0.5, 13, 10], [-20, -0.1, 8, 7]]], ["patches", "#23242b", [[14, -0.9, 5, 4], [-10, 0.1, 4, 3]]]] }],
  ["Largemouth bass", "#7d9a4c", "plain", { h: 17, dorsal: "split", blunt: 3, marks: [["line", "#33441f", 6]] }],
  ["Sockeye salmon", "#d9423a", "plain", { h: 14, nose: 1, belly: "#e8695c", marks: [["face", "#5f8a55", 27]], fin: "#a82f2b" }],
  ["Carp", "#b48a4a", "plain", { h: 18, dorsal: "long", scales: true, whiskers: true }],
  ["Bream", "#a9b4b0", "plain", { h: 21, dorsal: "long", scales: true, fin: "#7d6d6d" }],
  ["Perch", "#a5a94a", "plain", { h: 16, dorsal: "split", fin: "#e4703a", marks: [["bars", "#3f4a22", [22, 11, 0, -11, -20]]] }],
  ["Pike", "#6f8f56", "plain", { h: 10.500, nose: 1, dorsal: "none", teeth: true, tailSize: 13, marks: [["spots", "#d6dc9a", 34, 1.900, -1, 0.6]] }],
  ["Catfish", "#6b7280", "plain", { h: 14, blunt: 4, dorsal: "hook", tail: "round", whiskers: true, belly: "#d9d6cf", eye: 2.600 }],
  ["Alligator gar", "#8b8a5a", "plain", { h: 9.500, bill: 14, dorsal: "none", tail: "round", tailSize: 12, scales: true, marks: [["spots", "#3b3a22", 18, 1.800]] }],
  ["Arapaima", "#5d7f7c", "plain", { h: 14, tail: "round", dorsal: "none", scales: true, marks: [["rear", "#c8433c", -2]] }],
  ["Piranha", "#7d8796", "plain", { h: 20, blunt: 4, teeth: true, belly: "#e04c3c", eye: 3.800, eyeAt: [34, -6] }],
  ["Minnow", "#9fb7c4", "plain", { h: 9, tailSize: 10, marks: [["line", "#3e5a72", 2.600]], eye: 3.400 }],
  ["Sardine", "#6d9cc4", "plain", { h: 10, tailSize: 12, belly: "#eef4f8", marks: [["spots", "#274a6d", 9, 1.500, -0.35, -0.05]] }],
  ["Mackerel", "#4f93a8", "plain", { h: 11, dorsal: "split", tail: "moon", belly: "#eef4f5", marks: [["bars", "#173f50", [26, 19, 12, 5, -2, -9, -16], 2.600]] }],
  ["Cod", "#a08e63", "plain", { h: 15, dorsal: "split", whiskers: true, marks: [["spots", "#5b4c2c", 26, 1.700], ["line", "#efe6c9", 1.800]] }],
  ["Red snapper", "#ec5b52", "plain", { h: 18, dorsal: "long", scales: true, belly: "#ffd9d0" }],
  ["Barracuda", "#8da4b3", "plain", { h: 9.500, dorsal: "hook", teeth: true, tailSize: 15, marks: [["bars", "#4c6272", [24, 15, 6, -3, -12, -20], 2.600]] }],
  ["Clownfish", "#ff7a26", "plain", { h: 17, tail: "round", dorsal: "long", back: "#ff7a26", belly: "#ff9142", fin: "#f0661a", marks: [["bands", "#ffffff", "#1d1f27", [27, 3, -21], 7]], eye: 3.800, eyeAt: [38, -4] }],
  ["Blue tang", "#2f6fea", "plain", { h: 21, dorsal: "long", fin: "#ffd23b", back: "#2a62d4", belly: "#3f7ef2", marks: [["bands", "#141a33", "#141a33", [2], 7], ["line", "#141a33", 7, -8]] }],
  ["Angelfish", "#ffd84a", "plain", { h: 23, dorsal: "sail", marks: [["bars", "#22315c", [27, 9, -10], 5]] }],
  ["Betta", "#7b3ff2", "plain", { h: 12, tail: "fan", tailSize: 24, dorsal: "sail", fin: "#e0418f" }],
  ["Lionfish", "#c8553d", "plain", { h: 16, dorsal: "sail", tail: "round", fin: "#f0b48f", marks: [["bars", "#fff3e6", [27, 18, 9, 0, -9, -18], 3.200]] }],
  ["Pufferfish", "#f2c14b", "puffer", {}],
  ["Bluefin tuna", "#2f5f94", "plain", { h: 16, tail: "moon", dorsal: "split", belly: "#e6edf3", fin: "#e0b53c" }],
  ["Swordfish", "#4a6a8c", "plain", { h: 12, bill: 27, tail: "moon", tailSize: 15, dorsal: "hook", belly: "#e8eef2" }],
  ["Sailfish", "#3b63b5", "plain", { h: 11, bill: 22, tail: "moon", tailSize: 15, dorsal: "sail", belly: "#e6edf5", fin: "#27448f" }],
  ["Halibut", "#8d7a55", "flat", {}],
  ["Flounder", "#b89a6a", "flat", {}],
  ["Anglerfish", "#5a4a63", "plain", { h: 22, blunt: 6, tail: "round", tailSize: 13, lure: true, teeth: true, eye: 3, eyeAt: [34, -8] }],
  ["Coelacanth", "#3f618c", "plain", { h: 15, tail: "round", tailSize: 17, dorsal: "split", scales: true, marks: [["spots", "#d8e6f2", 20, 2, -1, 0.8]] }],
  ["Moray eel", "#7f9a3a", "eel", { w: 8, spots: "#3a4a17" }],
  ["Electric eel", "#55606e", "eel", { w: 7.500, belly: "#e59a4a", sparks: true }],
  ["Ribbon eel", "#2f6fe0", "eel", { w: 5, fin: "#ffd83b", crest: 4 }],
  ["Oarfish", "#cfd8e2", "eel", { w: 6, fin: "#ef4a4a", crest: 5, crown: true, bars: "#7f8ea088" }],
  ["Great white shark", "#7e8d9b", "shark", {}],
  ["Hammerhead shark", "#7c8471", "shark", { head: "hammer" }],
  ["Nurse shark", "#a4835f", "shark", { belly: "#ead9c2" }],
  ["Tiger shark", "#7d8f8d", "shark", { stripes: true }],
  ["Whale shark", "#3f6a8c", "shark", { spots: true }],
  ["Megalodon", "#4a5566", "shark", { big: true, scar: true, belly: "#d6dce2" }],
  ["Stingray", "#b79a6c", "ray", { round: true, sting: true, dots: "#4aa3e0" }],
  ["Manta ray", "#35445c", "ray", {}],
  ["Jellyfish", "#f08bd0", "jelly", {}],
  ["Squid", "#e8806a", "squid", {}],
  ["Colossal squid", "#b23a4a", "squid", { giant: true }],
  ["Octopus", "#e4664f", "octopus", {}],
  ["Kraken", "#5b3a8c", "octopus", { kraken: true }],
  ["Orca", "#1c212b", "whale", { orca: true, dorsal: 17, belly: "#f4f7fa" }],
  ["Dolphin", "#6f93b5", "whale", { beak: true, dorsal: 9, belly: "#e3ecf3" }],
  ["Narwhal", "#8fa0ae", "whale", { tusk: true, dorsal: 0, mottle: true, belly: "#eef2f5" }],
  ["Blue whale", "#4478a8", "whale", { dorsal: 3, grooves: true, belly: "#b9d2e4" }],
  ["Mosasaurus", "#4f7a5f", "reptile", {}],
  ["Sea turtle", "#5f7f3e", "turtle", {}],
  ["Crab", "#e8553a", "crab", {}],
  ["Axolotl", "#f7b6c6", "axolotl", {}],
].map(([name, colour, shape, details]) => ({ id: name.toLowerCase().replaceAll(" ", "_"), name, colour, shape, details }));
const BY_ID = new Map(FISH.map((f) => [f.id, f]));
export const fishById = (id) => BY_ID.get(id);
/** Creatures seen from the front float up and down instead of swishing a tail. */
export const floats = (id) => ["jelly", "octopus", "crab"].includes(BY_ID.get(id)?.shape);

/** How big it starts out: a megalodon isn't the size of a minnow. You can change it afterwards. */
const SIZE = { megalodon: 2.4, kraken: 2.2, blue_whale: 2.6, whale_shark: 2.2, colossal_squid: 1.9, mosasaurus: 2.1, orca: 1.8, great_white_shark: 1.8, tiger_shark: 1.7, hammerhead_shark: 1.7, narwhal: 1.7, manta_ray: 1.6, nurse_shark: 1.5, dolphin: 1.5, oarfish: 1.6, swordfish: 1.5, sailfish: 1.4, bluefin_tuna: 1.3, arapaima: 1.3, minnow: 0.6, sardine: 0.6, clownfish: 0.7, betta: 0.8, goldfish: 0.8, axolotl: 0.8, crab: 0.8 };
export const naturalSize = (id) => SIZE[id] ?? 1;

const RATIO = 0.64, WIDE = 134;              // the drawing area: 134 by 86 units
const kept = new Map();
/** A ready picture of one kind of fish, drawn once per size and colour. */
export function sprite(id, colour, px) {
  const f = BY_ID.get(id), size = Math.min(700, Math.ceil(px / 40) * 40), key = `${id}|${colour}|${size}`;
  if (!f) return null;
  if (!kept.has(key)) {
    if (kept.size > 160) kept.clear();
    const canvas = new OffscreenCanvas(size, Math.round(size * RATIO)), c = canvas.getContext("2d");
    c.scale(size / WIDE, size / WIDE); c.translate(62, 43);
    const own = colour && colour.toLowerCase() !== f.colour;
    // With your own colour, details that only follow the main colour change along; drawn markings stay.
    DRAW[f.shape](c, own ? { ...f.details, fin: f.details.fin && undefined, back: undefined, belly: f.shape === "plain" || f.shape === "eel" ? undefined : f.details.belly } : f.details, own ? colour : f.colour);
    kept.set(key, canvas);
  }
  return kept.get(key);
}

/** Draws a picture so that it swims: thin upright slices follow a wave that grows towards the tail. */
export function swim(c, picture, x, y, width, face, time, { still = false, floating = false, flip = false } = {}) {
  const ratio = picture.height / picture.width, height = width * ratio, dir = flip ? -face : face;
  c.save(); c.translate(x, y); c.scale(dir, 1);
  if (floating && !still) { const p = Math.sin(time * 3); c.scale(1 - 0.045 * p, 1 + 0.06 * p); }
  if (still || floating) c.drawImage(picture, -width / 2, -height / 2, width, height);
  else {
    const n = Math.max(8, Math.min(26, Math.round(width / 7))), w = picture.width / n, step = width / n;
    for (let i = 0; i < n; i++) {
      const u = flip ? i / (n - 1) : 1 - i / (n - 1);        // 0 at the head, 1 at the tail
      const dy = Math.sin(time * 5 - u * 3.200) * width * 0.045 * u ** 1.500;
      c.drawImage(picture, i * w, 0, Math.min(w + 1, picture.width - i * w), picture.height, -width / 2 + i * step, -height / 2 + dy, step + (i < n - 1 ? step / w : 0), height);
    }
  }
  c.restore();
}
