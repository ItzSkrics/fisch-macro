// Colour maths in OKLCH, so "a bit darker" looks the same for every colour, and text stays readable whatever you pick.
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const toLinear = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4), toGamma = (v) => (v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055);
const channels = (hex) => [1, 3, 5].map((i) => toLinear(parseInt(hex.slice(i, i + 2), 16) / 255));

export function lch(hex) {
  const [r, g, b] = channels(hex);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b), s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return { l: 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, c: Math.hypot(A, B), h: Math.atan2(B, A) };
}
export function hex({ l, c, h }) {
  for (let chroma = c; ; chroma *= 0.92) {             // less colourful until the screen can show it
    const A = chroma * Math.cos(h), B = chroma * Math.sin(h);
    const L = (l + 0.3963377774 * A + 0.2158037573 * B) ** 3, M = (l - 0.1055613458 * A - 0.0638541728 * B) ** 3, S = (l - 0.0894841775 * A - 1.291485548 * B) ** 3;
    const rgb = [4.0767416621 * L - 3.3077115913 * M + 0.2309699292 * S, -1.2684380046 * L + 2.6097574011 * M - 0.3413193965 * S, -0.0041960863 * L - 0.7034186147 * M + 1.707614701 * S];
    if (chroma < 0.002 || rgb.every((v) => v > -0.0005 && v < 1.0005)) return `#${rgb.map((v) => Math.round(toGamma(clamp(v, 0, 1)) * 255).toString(16).padStart(2, "0")).join("")}`;
  }
}
/** The same colour with another lightness, and optionally another strength. */
export const tone = (colour, l, c = 1) => { const k = lch(colour); return hex({ l: typeof l === "function" ? l(k.l) : l, c: k.c * c, h: k.h }); };
export const lighter = (colour, by) => tone(colour, (l) => clamp(l + by, 0, 1));
const luminance = (colour) => { const [r, g, b] = channels(colour); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
export const contrast = (a, b) => { const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
export { clamp };
