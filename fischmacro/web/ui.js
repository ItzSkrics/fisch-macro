// Reusable pieces: element builder, toasts, dialogs, tooltips and setting controls.
import { icon } from "./icons.js";

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "class") node.className = v;
    else if (k === "value" || k === "disabled") node[k] = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.flat().filter((c) => c != null && c !== false));
  return node;
}
export const ico = (name) => el("template", {}).content.ownerDocument.createRange().createContextualFragment(icon(name));

export const button = (label, iconName, onclick, props = {}) =>
  el("button", { ...props, class: `btn ${props.class || ""}`, type: "button", onclick }, iconName && ico(iconName), label);

const LEVEL_ICON = { success: "check", warning: "warn", error: "error", info: "info" };
export const levelIcon = (level) => ico(LEVEL_ICON[level] || "info");

export function toast(level, text) {
  const box = document.getElementById("toasts");
  const node = el("div", { class: `toast ${level}`, role: level === "error" ? "alert" : null }, levelIcon(level), el("p", {}, text),
    el("button", { type: "button", "aria-label": "Dismiss", onclick: () => node.remove() }, ico("close")));
  box.append(node);
  while (box.children.length > 4) box.firstChild.remove();
  setTimeout(() => node.remove(), level === "error" ? 9000 : 4000);
}

/** Resolves to true/false, or to the typed text when `input` is given. */
export function ask({ title, text, confirm, danger = false, input = null }) {
  const dialog = document.getElementById("dialog");
  return new Promise((resolve) => {
    let answer = input ? null : false;
    const field = input && el("input", { class: "text", maxlength: 40, placeholder: input.placeholder, value: input.value || "", "aria-label": title });
    const form = el("form", { onsubmit: (e) => {
      e.preventDefault();
      if (input && !field.value.trim()) return field.focus();
      answer = input ? field.value : true;
      dialog.close();
    } }, el("h2", {}, title), el("p", {}, text), field, el("footer", {},
      button("Cancel", null, () => dialog.close()),
      el("button", { class: `btn ${danger ? "danger solid" : "main"}`, type: "submit" }, confirm)));
    dialog.replaceChildren(form);
    dialog.addEventListener("close", () => resolve(answer), { once: true });
    dialog.showModal();
    (field || form.querySelector("[type=submit]")).focus();
  });
}

export function initTooltips() {
  const tip = document.getElementById("tip");
  let quiet = 0;                      // no tooltip right after a click
  const show = (e) => {
    if (Date.now() < quiet) return;
    const target = e.target.closest?.("[data-tip]");
    if (!target) { tip.hidden = true; return; }
    tip.textContent = target.dataset.tip;
    tip.hidden = false;
    const r = target.getBoundingClientRect(), t = tip.getBoundingClientRect();
    tip.style.left = `${Math.max(8, Math.min(innerWidth - t.width - 8, r.left + r.width / 2 - t.width / 2))}px`;
    tip.style.top = `${r.bottom + t.height + 12 > innerHeight ? r.top - t.height - 7 : r.bottom + 7}px`;
  };
  document.addEventListener("pointerover", show);
  document.addEventListener("focusin", (e) => { if (e.target.matches?.(":focus-visible")) show(e); });
  for (const type of ["pointerdown", "keydown", "focusout"]) document.addEventListener(type, () => { tip.hidden = true; if (type === "pointerdown") quiet = Date.now() + 700; });
}

export function keyName(e) {
  const c = e.code;
  if (/^Key[A-Z]$/.test(c)) return c.slice(3);
  if (/^Digit\d$/.test(c)) return c.slice(5);
  return c;
}

/** Button that waits for a key press. With `clearable`, Backspace removes the key. */
export function keyButton(value, onpick, { clearable = false, label }) {
  const node = el("button", { class: "btn keybtn", type: "button", "aria-label": `${label}: ${value || "no key"}`,
    "data-tip": clearable ? "Click, then press a key. Backspace removes it, Escape cancels." : "Click, then press a key. Escape cancels." }, value || "No key");
  const stop = () => { node.classList.remove("listening"); node.textContent = value || "No key"; removeEventListener("keydown", listen, true); node.removeEventListener("blur", stop); };
  const listen = (e) => {
    e.preventDefault(); e.stopPropagation();
    if (["Shift", "Control", "Alt", "Meta"].includes(e.key)) return;
    stop();
    if (e.code === "Escape") return;
    if (e.code === "Backspace") { if (clearable) onpick(null); return; }
    onpick(keyName(e));
  };
  node.addEventListener("click", () => {
    if (node.classList.contains("listening")) return;
    node.classList.add("listening"); node.textContent = "Press a key";
    addEventListener("keydown", listen, true); node.addEventListener("blur", stop);
  });
  return node;
}

function numberControl(def, value, save) {
  const fill = (v) => slider.style.setProperty("--fill", `${((v - def.min) / (def.max - def.min)) * 100}%`);
  const slider = el("input", { type: "range", min: def.min, max: def.max, step: def.step, "aria-label": def.label });
  const field = el("input", { type: "number", min: def.min, max: def.max, step: def.step, "aria-label": `${def.label}, exact value` });
  const set = (v) => { slider.value = field.value = v; fill(v); };
  set(value);
  slider.addEventListener("input", () => { field.value = slider.value; fill(slider.value); });
  slider.addEventListener("change", () => save(Number(slider.value)));
  field.addEventListener("change", async () => {
    if (field.value === "" || !(await save(Number(field.value)))) set(value);
  });
  return [slider, el("label", { class: "field num" }, field, def.unit && el("span", {}, def.unit))];
}

const opened = new Set();             // explanations that are open, so saving a value doesn't close them

/** The tab under a setting that says what it does, in plain words. */
export function aboutTab(key, label, about, normal) {
  if (!about) return null;
  const id = `about-${key}`, open = opened.has(key);
  const panel = el("div", { class: "about", id, hidden: !open }, el("p", {}, about.what),
    about.rows.length > 0 && el("dl", {}, about.rows.map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v)))),
    about.tip && el("p", { class: "advice" }, about.tip), normal != null && el("p", { class: "faint" }, `Normal value: ${normal}`));
  const tab = el("button", { class: "abouttab", type: "button", "aria-expanded": String(open), "aria-controls": id, "aria-label": `What does ${label} do?`, onclick: () => {
    const now = panel.hidden; panel.hidden = !now; tab.setAttribute("aria-expanded", String(now)); if (now) opened.add(key); else opened.delete(key);
  } }, ico("chevron"), "What does this do?");
  return el("div", { class: "aboutrow" }, tab, panel);
}

/** Opens or closes every explanation on the page. */
export function explainAll() {
  const tabs = [...document.querySelectorAll(".abouttab")], show = tabs.some((t) => t.getAttribute("aria-expanded") === "false");
  for (const t of tabs) if (t.getAttribute("aria-expanded") !== String(show)) t.click();
}

/** One row drawn from a setting definition. `save` returns true when the value was accepted. */
export function settingRow(def, value, save) {
  let control;
  if (def.type === "toggle") {
    control = el("button", { class: "switch", type: "button", role: "switch", "aria-checked": String(value), "aria-label": def.label,
      onclick: () => save(!value) });
  } else if (def.type === "choice") {
    control = el("select", { "aria-label": def.label, onchange: (e) => save(e.target.value) },
      def.options.map(([v, label]) => el("option", { value: v, selected: v === value }, label)));
  } else if (def.type === "key") control = keyButton(value, save, { label: def.label });
  else control = numberControl(def, value, save);
  const changed = value !== def.default;
  return el("div", { class: "set", "data-key": def.key },
    el("div", {}, el("h3", { class: changed ? "changed" : null, "data-tip": changed ? `Changed. Default: ${describe(def, def.default)}` : null }, def.label), el("p", {}, def.help)),
    el("div", { class: "control" }, control), aboutTab(def.key, def.label, def.about, describe(def, def.default)));
}

export function describe(def, value) {
  if (def.type === "toggle") return value ? "On" : "Off";
  if (def.type === "choice") return def.options.find((o) => o[0] === value)?.[1] ?? value;
  return `${value}${def.unit ? ` ${def.unit}` : ""}`;
}

/** Settings grouped into panels, hiding ones that don't apply right now. */
export function settingGroups(defs, values, save) {
  const groups = Map.groupBy ? Map.groupBy(defs, (d) => d.group) : defs.reduce((m, d) => m.set(d.group, [...(m.get(d.group) || []), d]), new Map());
  return [...groups].map(([name, items]) => el("section", { class: "group" }, el("h2", {}, name),
    el("div", {}, items.filter((d) => !d.when || values[d.when[0]] === d.when[1]).map((d) => settingRow(d, values[d.key], (v) => save(d.key, v))))));
}
