// Small drawings of each rod's minigame. Every one is the same reel bar plus the thing that makes the rod special.
export function kindOf(m) {
  const has = (k) => m.settings.some((s) => s.key === k);
  return m.id === "normal" ? "plain" : m.music ? "lanes" : m.id === "pinions_aria" ? "notes" : has("parry_button") ? "spot" : has("beat_button") ? "beat"
    : m.id === "black_fairy" ? "knife" : m.id === "halibut_harpoon" ? "marks" : m.id === "meteoric" ? "dodge" : has("press_every") ? "burst" : has("hold_time") ? "charge" : has("reach") ? "items" : "clicks";
}

const note = (x, y, c = "") => `<g class="fall ${c}" transform="translate(${x} ${y})"><g><ellipse cx="0" cy="0" rx="6" ry="4.5" transform="rotate(-20)"/><path d="M5 -1V-17" class="ln"/></g></g>`;
const EXTRA = {
  plain: `<g class="follow"><path d="M142 42C134 28 110 28 100 39L84 30Q90 42 84 54L100 45C110 56 134 56 142 42Z"/><path class="ln" d="M142 42Q150 24 146 2"/></g>`,
  notes: note(62, 30) + note(118, 42, "b") + note(172, 22, "c"),
  spot: `<path class="ln dash" d="M196 14Q176 40 151 66"/><circle class="fly" cx="196" cy="14" r="6"/><rect class="glow" x="139" y="73" width="24" height="24" rx="6"/>`,
  marks: [78, 104, 131, 190].map((x, i) => `<g class="${i < 3 ? "" : "dim"}"><rect x="${x - 2}" y="36" width="4" height="16" rx="2"/><circle cx="${x}" cy="58" r="2.4"/></g>`).join(""),
  beat: `<path class="arc" d="M66 40Q120 74 174 40"/><path class="arc on" d="M68 41.500Q78 47.500 88 51M108 56Q120 58 132 56M152 51Q162 47.500 172 41.500"/><g class="swing"><path class="ln" d="M120 4V50"/><circle cx="120" cy="52" r="5.500"/></g>`,
  lanes: "",
  knife: `<path class="tray" d="M58 48Q70 30 92 30H158V48Z"/><path class="tray" d="M158 32h32v9h-20v6h-12z"/><circle class="ring" cx="120" cy="39" r="5"/><g class="slide"><path class="ln" d="M78 24V54"/></g>`,
  items: `<g class="fall"><g><rect x="92" y="20" width="13" height="13" rx="4"/></g></g><g class="fall b"><g><rect x="132" y="34" width="13" height="13" rx="4"/></g></g><g class="fall c"><g><rect x="112" y="6" width="13" height="13" rx="4"/></g></g>`,
  dodge: `<g class="fall"><g><path d="M184 22l9 3 5 8-3 9-10 3-8-6-1-9z"/></g></g><path class="ln dash" d="M187 52V68"/>`,
  burst: `<path class="bolt" d="M126 16l-17 23h12l-4 17 18-24h-13z"/>`,
  charge: `<rect class="tray" x="70" y="34" width="100" height="12" rx="6"/><rect class="fill" x="70" y="34" width="82" height="12" rx="6"/><path class="ln" d="M150 28v24"/>`,
  clicks: `<circle class="ring" cx="120" cy="40" r="8"/><circle class="ring b" cx="120" cy="40" r="8"/><circle cx="120" cy="40" r="5"/>`,
};

export const LABEL = { plain: "", notes: "Falling notes", spot: "Projectiles to parry", marks: "Incoming harpoons", beat: "A metronome to click to", lanes: "Four music lanes", knife: "A knife to time", items: "Things to catch", dodge: "Rocks to dodge", burst: "An ability to fire", charge: "Holds to charge", clicks: "Fast clicking" };

export function diagram(kind) {
  const base = kind === "lanes"
    ? [0, 1, 2, 3].map((i) => `<rect class="tray" x="${46 + i * 38}" y="8" width="34" height="92" rx="7"/><rect class="key" x="${50 + i * 38}" y="80" width="26" height="14" rx="4"/>`).join("") + `<g class="fall"><g><rect x="50" y="24" width="26" height="10" rx="4"/></g></g><g class="fall b"><g><rect x="126" y="38" width="26" height="10" rx="4"/></g></g><g class="fall c"><g><rect x="88" y="14" width="26" height="10" rx="4"/></g></g>`
    : `<rect class="tray" x="16" y="74" width="208" height="22" rx="8"/><g class="${kind === "dodge" ? "shift" : "follow"}"><rect class="bar" x="76" y="74" width="${kind === "beat" ? 104 : 84}" height="22" rx="7"/><rect class="line" x="116" y="70" width="4" height="30" rx="2"/></g>`;
  const holder = document.createElement("div");
  holder.className = `diagram k-${kind}`;
  holder.setAttribute("aria-hidden", "true");
  holder.innerHTML = `<svg viewBox="0 0 240 108" preserveAspectRatio="xMidYMid meet">${base}${EXTRA[kind]}</svg>`;
  return holder;
}
