// The water on the Fish page. Everything that moves here comes from the macro: where the fish and your bar are,
// how far the catch is (the fish rises to the surface), and what the rod's minigame is doing.
import { drawFish, scene, seaSchool } from "./look.js";

const mix = (a, b, k) => a + (b - a) * k;

export class Stage {
  constructor(canvas, { mini = false } = {}) {
    this.canvas = canvas; this.ctx = canvas.getContext("2d"); this.mini = mini;
    this.s = null; this.calm = false; this.kind = "plain"; this.last = 0; this.rise = 0; this.face = 1; this.splash = -9e9; this.hits = [0, 0, 0, 0];
    this.school = Array.from({ length: mini ? 0 : 7 }, (_, i) => ({ x: (i * 0.37) % 1, y: 0.38 + ((i * 0.29) % 0.42), v: (i % 2 ? 1 : -1) * (0.006 + 0.004 * (i % 3)), size: 0.5 + 0.13 * (i % 4), p: i * 2 }));
  }
  update(state, { kind, calm }) {
    this.s = state; this.kind = kind; this.calm = calm;
    if (!this.timer) this.loop();
  }
  caught() { this.splash = performance.now(); }

  loop() {
    this.timer = null;
    if (!this.canvas.isConnected) return;
    const t = performance.now();
    if (this.source) this.s = this.source();
    if (!document.hidden) this.draw(t, Math.min(0.1, (t - this.last) / 1000));
    this.last = t;
    // The game needs the computer more than this picture does.
    if (this.calm) return;
    this.timer = setTimeout(() => requestAnimationFrame(() => this.loop()), this.s?.live ? 26 : 60);
  }

  backdrop(W, H, surface, dpr) {
    const P = scene, key = `${W}x${H}x${dpr}${P.sky}${P.top}`;
    if (this.key === key) return this.back;
    this.key = key;
    const back = this.back = new OffscreenCanvas(Math.round(W * dpr), Math.round(H * dpr)), c = back.getContext("2d");
    c.scale(dpr, dpr);
    c.fillStyle = P.sky; c.fillRect(0, 0, W, H);
    const deep = c.createLinearGradient(0, surface, 0, H);
    deep.addColorStop(0, P.top); deep.addColorStop(0.45, P.mid); deep.addColorStop(1, P.deep);
    c.fillStyle = deep; c.fillRect(0, surface, W, H - surface);
    if (this.mini) return back;
    // sea floor: two ridges and some weed
    const ridge = (base, a, f, p, fill) => { c.fillStyle = fill; c.beginPath(); c.moveTo(0, H); for (let x = 0; x <= W; x += 12) c.lineTo(x, H - base - a * (Math.sin(x * f + p) + 0.6 * Math.sin(x * f * 2.3 + p * 2))); c.lineTo(W, H); c.fill(); };
    ridge(58, 20, 0.0062, 1.2, P.ridge);
    c.strokeStyle = P.weed; c.lineCap = "round"; c.lineWidth = 5;
    for (const [x, h] of [[0.045, 92], [0.06, 66], [0.075, 104], [0.925, 84], [0.94, 112], [0.955, 62]]) { c.beginPath(); c.moveTo(x * W, H); c.bezierCurveTo(x * W + 14, H - h * 0.4, x * W - 14, H - h * 0.65, x * W + 6, H - h); c.stroke(); }
    ridge(22, 13, 0.0091, 4.1, P.floor);
    return back;
  }

  fish(x, y, size, face, wag, fill, eye) {
    const c = this.ctx;
    c.save(); c.translate(x, y); c.scale(face * size, size);
    c.fillStyle = fill; c.beginPath();
    c.moveTo(34, 0); c.bezierCurveTo(22, -17, -8, -17, -24, -3 + wag * 2);
    c.lineTo(-42, -13 + wag * 9); c.quadraticCurveTo(-35, wag * 7, -42, 13 + wag * 9); c.lineTo(-24, 4 + wag * 2);
    c.bezierCurveTo(-8, 17, 22, 17, 34, 0); c.fill();
    c.beginPath(); c.moveTo(12, -11); c.quadraticCurveTo(-2, -24, -13, -23); c.quadraticCurveTo(-9, -15, -12, -8); c.closePath(); c.fill(); c.beginPath(); c.moveTo(4, 10); c.quadraticCurveTo(-4, 20, -11, 20); c.quadraticCurveTo(-7, 13, -8, 8); c.closePath(); c.fill();
    if (eye) { c.fillStyle = eye; c.beginPath(); c.arc(21, -3.500, 2.400, 0, 7); c.fill(); }
    c.restore();
  }

  draw(t, dt) {
    const { canvas, ctx: c } = this, dpr = devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight, s = this.s;
    if (!W || !H) return;
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
    const css = getComputedStyle(canvas), accent = css.getPropertyValue("--accent").trim(), live = s?.live, mini = this.mini;
    const surface = mini ? 16 : Math.round(Math.max(104, H * 0.27)), time = this.calm ? 0 : t / 1000;
    const wave = (x) => surface + (mini ? 1.200 : 2.600) * Math.sin(x * 0.021 + time * 1.300) + (mini ? 0 : 1.500) * Math.sin(x * 0.047 - time * 0.900);
    c.setTransform(1, 0, 0, 1, 0, 0); c.drawImage(this.backdrop(W, H, surface, dpr), 0, 0); c.setTransform(dpr, 0, 0, dpr, 0, 0);
    // surface: cover the still edge with the moving one
    c.beginPath(); c.moveTo(0, surface - 5); for (let x = 0; x <= W + 8; x += 8) c.lineTo(x, wave(x)); c.lineTo(W, surface - 5); c.fillStyle = scene.sky; c.fill();
    c.beginPath(); for (let x = 0; x <= W + 8; x += 8) c.lineTo(x, wave(x)); c.strokeStyle = scene.wave; c.lineWidth = 1.500; c.stroke();

    const L = mini ? 12 : Math.max(36, W * 0.12), R = W - L, B = H - (mini ? 12 : 34), T = B - (mini ? 14 : 22), at = (v) => L + v * (R - L);
    const box = (x0, y0, x1, y1, r, fill) => { c.fillStyle = fill; c.beginPath(); c.roundRect(x0, y0, Math.max(0, x1 - x0), y1 - y0, r); c.fill(); };

    const look = scene.look, mine = look?.fish ?? [];
    for (const f of look?.shadows === false ? [] : this.school) {
      if (!this.calm) f.x += f.v * dt;
      if (f.x > 1.08) f.x = -0.08; if (f.x < -0.08) f.x = 1.08;
      this.fish(f.x * W, f.y * H + 5 * Math.sin(time * 0.700 + f.p), f.size * 0.62, Math.sign(f.v), Math.sin(time * 5 + f.p) * 0.700, scene.shadow);
    }
    if (!mini && mine.length) {
      const faded = live && !this.source;      // while reeling, the fish on the line should stand out
      if (!faded) seaSchool.draw(c, mine, W, surface, H - 6, time, dt, this.calm);
      else {                                   // faded as one layer, or the seams inside each fish would show
        const layer = (this.layer ??= new OffscreenCanvas(1, 1)), l = layer.getContext("2d");
        if (layer.width !== canvas.width || layer.height !== canvas.height) { layer.width = canvas.width; layer.height = canvas.height; }
        l.setTransform(dpr, 0, 0, dpr, 0, 0); l.clearRect(0, 0, W, H);
        seaSchool.draw(l, mine, W, surface, H - 6, time, dt, this.calm);
        c.globalAlpha = 0.45; c.drawImage(layer, 0, 0, W, H); c.globalAlpha = 1;
      }
    }

    if (live?.lanes) return this.lanes(live, t, L, R, surface, B, accent, box);

    // glide between readings, so the picture is smooth without changing what it says
    if (!live) this.shown = null;
    const g = live && (this.shown ??= { fish: live.fish, l: live.bar[0], r: live.bar[1] }), k = this.calm ? 1 : 1 - Math.exp(-dt * 16);
    if (live) {
      const before = g.fish;
      g.fish = mix(g.fish, live.fish, k); g.l = mix(g.l, live.bar[0], k); g.r = mix(g.r, live.bar[1], k);
      if (Math.abs(g.fish - before) > 0.0012) this.face = Math.sign(g.fish - before);
      this.rise = mix(this.rise, live.progress ?? 0.35, this.calm ? 1 : Math.min(1, dt * 4));
    } else this.rise = 0.2;

    const phase = s?.active ? s.phase : "", bob = { x: mix(W * 0.5, live ? at(g.fish) : W * 0.5, 0.35), y: 0 };
    bob.y = wave(bob.x) + (phase === "Shaking" ? 3 * Math.sin(time * 16) : 0);
    const cast = phase === "Casting" ? (time * 0.900) % 1 : 1;
    if (!mini && s?.active) {              // rod tip, line and bobber
      const tip = [W * 0.985, 8], bx = mix(tip[0], bob.x, cast), by = mix(tip[1], bob.y, cast) - Math.sin(cast * Math.PI) * 40;
      c.strokeStyle = "#c9d3e2"; c.lineWidth = 1; c.beginPath(); c.moveTo(...tip); if (!live?.metronome) c.quadraticCurveTo(mix(tip[0], bx, 0.5), mix(tip[1], by, 0.5) + (live ? 0 : 26), bx, by - 7); c.stroke();
      if (live) { c.beginPath(); c.moveTo(bob.x, bob.y); c.lineTo(at(g.fish) + this.face * (look?.hooked ? 40 : 27), this.depth(surface, T)); c.stroke(); }
      if (phase === "Shaking") for (let i = 0; i < 3; i++) { const p = (time * 0.900 + i / 3) % 1; c.strokeStyle = `rgba(127,178,221,${0.7 * (1 - p)})`; c.beginPath(); c.ellipse(bx, surface + 3, 10 + p * 56, 2 + p * 9, 0, 0, 7); c.stroke(); }
      box(bx - 4, by - 8, bx + 4, by, [4, 4, 0, 0], accent); box(bx - 4, by, bx + 4, by + 6, [0, 0, 4, 4], "#f0f1f5");
    }
    const alone = !mini && !s?.active && (look?.hooked || !mine.length), ix = W * (0.5 + 0.28 * Math.sin(time * 0.160)), iy = H * 0.62 + 7 * Math.sin(time * 0.800), turn = Math.cos(time * 0.160) >= 0 ? 1 : -1;
    if (alone && !this.caughtFish(ix, iy, turn, time)) this.fish(ix, iy, 1.050, turn, Math.sin(time * 4.500), "#86a9cc", "#101a2b");

    if (!live) { if (mini) box(L, T, R, B, 6, "#0b1220b0"); this.rings(t, W * 0.5, surface); return; }
    const inside = g.fish >= g.l && g.fish <= g.r, x0 = at(g.l), x1 = at(g.r), y = this.depth(surface, T);
    if (!mini) { const beam = c.createLinearGradient(0, surface, 0, T); beam.addColorStop(0, "transparent"); beam.addColorStop(1, scene.bar || accent); c.globalAlpha = inside ? 0.2 : 0.07; c.fillStyle = beam; c.fillRect(x0, surface + 4, x1 - x0, T - surface - 4); c.globalAlpha = 1; }
    if (!mini) this.extras(live, g, at, surface, T, B, W, accent, box, c);
    box(L - 4, T - 4, R + 4, B + 4, mini ? 8 : 11, "#0b1220d9");
    box(x0, T, x1, B, mini ? 5 : 8, inside ? scene.bar || accent : "#6b7280");
    if (live.knife != null) { const y = T - 46; box(at(0.22), y - 9, at(0.72), y + 9, 5, "#101a2bb0"); c.beginPath(); c.arc(at(0.5), y, 6, 0, 7); c.strokeStyle = "#ffffff90"; c.stroke(); box(at(live.knife) - 2, y - 17, at(live.knife) + 2, y + 17, 2, "#fff"); }
    if (live.spot) { const h = Math.max(live.spot.w / 2, 0.012); box(at(live.spot.x - h), T, at(live.spot.x + h), B, 5, live.spot.glow ? "#fff" : "#101a2bb0"); }
    if (!mini && !this.caughtFish(at(g.fish), y, this.face, time)) this.fish(at(g.fish), y, 1, this.face, Math.sin(time * 11), "#eaf1fa", "#101a2b");
    box(at(g.fish) - 2, T - 5, at(g.fish) + 2, B + 5, 2, "#0b1220"); box(at(g.fish) - 1, T - 5, at(g.fish) + 1, B + 5, 1, "#fff");
    this.rings(t, bob.x, surface);
  }

  /** The fish you chose for the line. False when the usual white one should be drawn. */
  caughtFish(x, y, face, time) { const id = scene.look?.hooked; return !!id && drawFish(this.ctx, id, { x, y, width: 118, face, time: time * 1.7, still: this.calm, flip: scene.look.fish.find((f) => f.id === id)?.flip, colour: scene.look.fish.find((f) => f.id === id)?.colour }); }

  depth(surface, T) { return mix(T - 40, surface + 34, Math.min(1, Math.max(0, this.rise))); }

  rings(t, x, surface) {                   // a fish was landed
    const age = (t - this.splash) / 1100, c = this.ctx;
    if (this.calm || age > 1) return;
    for (const d of [0, 0.18, 0.36]) { const p = age - d; if (p <= 0) continue; c.strokeStyle = `rgba(234,241,250,${0.9 * (1 - age)})`; c.lineWidth = 2; c.beginPath(); c.ellipse(x, surface + 2, p * 190, p * 22, 0, 0, 7); c.stroke(); }
    c.lineWidth = 1;
  }

  extras(live, g, at, surface, T, B, W, accent, box, c) {
    for (const n of live.notes || []) {
      const x = at(n.x), y = surface + 16 + n.y * (T - surface - 28);
      c.fillStyle = c.strokeStyle = n.aim ? accent : "#8ea5c0";
      if (n.aim) { c.setLineDash([2, 6]); c.beginPath(); c.moveTo(x, y + 10); c.lineTo(x, T - 6); c.stroke(); c.setLineDash([]); }
      c.beginPath(); c.ellipse(x, y, 9, 6.500, -0.35, 0, 7); c.fill(); c.fillRect(x + 6, y - 26, 2.500, 25);
    }
    for (const m of live.marks || []) {
      const x = at(m), on = m >= g.l && m <= g.r;
      box(x - 2, T - 32, x + 2, T - 15, 2, on ? accent : "#5f7590"); box(x - 2, T - 12, x + 2, T - 8, 2, on ? accent : "#5f7590");
    }
    if (live.metronome) {                  // drawn as the pendulum it is, hanging above the water line
      const m = live.metronome, reach = Math.min(120, W * 0.16), px = W / 2, len = surface - 12, a = (v) => ((v - 0.5) * 2) * 0.9, tip = (v, r = len) => [px + Math.sin(a(v)) * r * (reach / len), -16 + Math.cos(a(v)) * r];
      const arc = (from, to) => { c.beginPath(); for (let i = 0; i <= 16; i++) c.lineTo(...tip(mix(from, to, i / 16))); c.stroke(); };
      c.lineCap = "round"; c.lineWidth = 7; c.strokeStyle = "#0b1220c0"; arc(0, 1);
      for (const [p, q] of m.sections) { c.strokeStyle = m.x >= p && m.x <= q ? "#fff" : accent; arc(p, q); }
      const [x, y] = tip(m.x, len); c.lineWidth = 2; c.strokeStyle = "#eaf1fa"; c.beginPath(); c.moveTo(px, 0); c.lineTo(x, y); c.stroke();
      c.fillStyle = "#eaf1fa"; c.beginPath(); c.arc(x, y, 7, 0, 7); c.fill(); c.lineWidth = 1;
    }
    if (live.spot?.glow) { const h = Math.max(live.spot.w / 2, 0.012); c.strokeStyle = "#fff"; c.lineWidth = 2; c.strokeRect(at(live.spot.x - h) - 5, T - 12, at(live.spot.x + h) - at(live.spot.x - h) + 10, B - T + 24); c.lineWidth = 1; }
  }

  lanes(live, t, L, R, surface, B, accent, box) {
    const mini = this.mini, wide = mini ? R - L : Math.min(420, R - L), x = (L + R - wide) / 2, w = wide / 4;
    for (const i of live.due || []) this.hits[i] = t;
    for (let i = 0; i < 4; i++) {
      const lit = Math.max(0, 1 - (t - this.hits[i]) / 260), top = mini ? surface + 6 : surface + 22;
      box(x + i * w + 3, top, x + (i + 1) * w - 3, B, 9, "#0b1220a6");
      box(x + i * w + 8, B - (mini ? 14 : 30), x + (i + 1) * w - 8, B - 5, 6, "#33445a");
      if (lit) { this.ctx.globalAlpha = lit; box(x + i * w + 8, B - (mini ? 14 : 30), x + (i + 1) * w - 8, B - 5, 6, accent); this.ctx.globalAlpha = 1; }
    }
  }
}
