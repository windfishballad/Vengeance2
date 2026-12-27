// The board, drawn on a canvas. Units: those of the pygame version (ring from 500 to 700), origin
// at the centre, y down. Square i goes from angle i to i + 1 (in 28ths), clockwise from 3 o'clock.
import { FAMILIES } from "./families.js";

export const HALF = 930, SMALL = 500, LARGE = 700, STEP = 2 * Math.PI / 28;
export const HOLE = 535;                                  // distance of the hostages
export const middle = i => (i + 0.5) * STEP;
const INK = "#17171a", PAPER = "#f4f1e8";
const TYPES = ["danger", "neutral", "shoot", "base", "safe", "shoot", "neutral"];

function random(seed) {                                   // always the same drawing
  return () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

// Everything inside is drawn with "down" pointing away from the centre, as on the real board
function facing(c, angle, radius, draw) {
  c.save(); c.rotate(angle - Math.PI / 2); c.translate(0, radius); draw(c); c.restore();
}
const poly = (c, pts) => { c.beginPath(); pts.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); c.closePath(); };

function sector(c, i, r0, r1) { c.beginPath(); c.arc(0, 0, r1, i * STEP, (i + 1) * STEP); c.arc(0, 0, r0, (i + 1) * STEP, i * STEP, true); c.closePath(); }

function gangster(c, x, y, k, gun) {                      // standing, hat and long coat
  c.save(); c.translate(x, y); c.scale(k, k);
  c.fillStyle = "rgba(0,0,0,.28)"; c.beginPath(); c.ellipse(3, 39, 17, 3.5, 0, 0, 7); c.fill();
  const cloth = c.createLinearGradient(-13, 0, 13, 0); cloth.addColorStop(0, "#3d3d47"); cloth.addColorStop(0.35, "#232329"); cloth.addColorStop(1, "#0d0d10");
  c.fillStyle = cloth; c.strokeStyle = PAPER; c.lineWidth = 0.9;
  poly(c, [[-11, -12], [-6, -17], [6, -17], [11, -12], [13, 12], [10, 13], [12, 38], [2, 38], [0, 20], [-2, 38], [-12, 38], [-10, 13], [-13, 12]]); c.fill();
  c.fillStyle = PAPER; poly(c, [[-3.6, -16.5], [3.6, -16.5], [0, -5]]); c.fill(); c.fillStyle = "#a3241c"; poly(c, [[-1.1, -15], [1.1, -15], [1.5, -8], [0, -5.5], [-1.5, -8]]); c.fill();
  c.beginPath(); c.moveTo(-4, -16); c.lineTo(-6.5, -9); c.lineTo(0, -3); c.lineTo(6.5, -9); c.lineTo(4, -16); c.moveTo(0, -3); c.lineTo(0, 19); c.moveTo(-10, 6); c.lineTo(10, 6); c.moveTo(-8.5, 11); c.lineTo(-4, 12); c.moveTo(4, 12); c.lineTo(8.5, 11); c.stroke();
  c.fillStyle = "#cda17a"; c.beginPath(); c.ellipse(0, -22, 5, 6.5, 0, 0, 7); c.fill();
  c.fillStyle = "rgba(20,10,10,.55)"; c.beginPath(); c.ellipse(1, -24, 5, 4, 0, 0, 7); c.fill(); c.fillStyle = INK; c.fillRect(-2.6, -19.2, 5.2, 0.9);
  c.fillStyle = "#26262d"; c.beginPath(); c.ellipse(0, -26.5, 11.5, 3, -0.12, 0, 7); c.fill(); poly(c, [[-6.8, -27], [-6, -34.5], [-1.5, -36], [1, -34.8], [4, -36], [6.4, -33.5], [6.8, -27]]); c.fill();
  c.fillStyle = PAPER; c.fillRect(-6.6, -29.4, 13.2, 1.5);
  if (gun) { c.strokeStyle = PAPER; c.lineWidth = 5; c.beginPath(); c.moveTo(-12, 6); c.lineTo(18, -4); c.stroke(); c.strokeStyle = "#111114"; c.lineWidth = 3.4; c.beginPath(); c.moveTo(-12, 6); c.lineTo(18, -4); c.stroke();
             c.strokeStyle = "#7a4a22"; c.beginPath(); c.moveTo(-12, 6); c.lineTo(-5, 3.7); c.stroke(); c.fillStyle = "#111114"; c.beginPath(); c.arc(5, 4, 4.4, 0, 7); c.fill(); c.lineWidth = 0.8; c.strokeStyle = PAPER; c.stroke(); }
  c.restore();
}

function jail(c) {                                        // the window of a cell in a brick wall
  c.save(); c.beginPath(); c.arc(0, 0, 31, 0, 7); c.clip(); c.fillStyle = "#4c3a36"; c.fillRect(-32, -32, 64, 64);
  for (let y = -32, k = 0; y < 32; y += 6.4, k++) for (let x = -40 + (k % 2) * 7; x < 34; x += 14) { c.fillStyle = `rgba(${150 + 30 * ((k * 7 + x) % 3)},90,75,.28)`; c.fillRect(x + 0.6, y + 0.6, 12.8, 5.2); }
  c.restore(); c.fillStyle = "#b9b4a6"; c.fillRect(-23, -18, 46, 36);
  const g = c.createLinearGradient(0, -15, 0, 15); g.addColorStop(0, "#f7edcf"); g.addColorStop(1, "#c9b88e"); c.fillStyle = g; c.fillRect(-20, -15, 40, 30);
  c.fillStyle = INK; poly(c, [[-13, 15], [-10, 6], [-4, 3], [4, 3], [10, 6], [13, 15]]); c.fill();
  c.beginPath(); c.arc(0, -2, 5.5, 0, 7); c.fill(); c.beginPath(); c.ellipse(0, -6, 10, 2.5, 0, 0, 7); c.fill(); c.fillRect(-6, -12, 12, 6);
  c.lineWidth = 2.6; for (const x of [-20, -10, 0, 10, 20]) { c.strokeStyle = "#23242a"; c.beginPath(); c.moveTo(x, -16); c.lineTo(x, 16); c.stroke(); c.strokeStyle = "rgba(255,255,255,.35)"; c.lineWidth = 0.7; c.beginPath(); c.moveTo(x - 0.7, -16); c.lineTo(x - 0.7, 16); c.stroke(); c.lineWidth = 2.6; }
  c.strokeStyle = INK; c.lineWidth = 3; c.beginPath(); c.arc(0, 0, 31, 0, 7); c.stroke();
}

function car(c) {                                         // three quarter view of an old open car
  c.save(); c.rotate(-0.28);
  c.fillStyle = INK; c.strokeStyle = PAPER; c.lineWidth = 1.6;
  poly(c, [[-50, 6], [-46, -10], [-14, -14], [-8, -28], [4, -28], [8, -14], [34, -16], [46, -4], [48, 12], [-48, 14]]); c.fill();
  for (const [x, r] of [[-31, 14], [29, 14]]) {
    c.beginPath(); c.arc(x, 14, r + 4, Math.PI, 0); c.fill();
    c.beginPath(); c.arc(x, 14, r, 0, 7); c.fill(); c.stroke();
    c.beginPath(); c.arc(x, 14, r * 0.45, 0, 7); c.stroke();
    for (let k = 0; k < 6; k++) { c.beginPath(); c.moveTo(x, 14); c.lineTo(x + r * Math.cos(k * 1.047), 14 + r * Math.sin(k * 1.047)); c.stroke(); }
  }
  c.beginPath(); c.moveTo(-46, -4); c.lineTo(-14, -8); c.moveTo(-12, 12); c.lineTo(10, 12); c.moveTo(-9, -12); c.lineTo(-4, -26);
  for (let k = 0; k < 4; k++) { c.moveTo(-40 + 6 * k, -8 + k * -0.6); c.lineTo(-40 + 6 * k, 0); } c.stroke();
  const shine = c.createLinearGradient(0, -28, 0, 14); shine.addColorStop(0, "rgba(255,255,255,.42)"); shine.addColorStop(0.5, "rgba(255,255,255,.08)"); shine.addColorStop(1, "rgba(255,255,255,0)");
  c.fillStyle = shine; poly(c, [[-46, -8], [-14, -12], [-8, -26], [3, -26], [7, -12], [33, -14], [44, -3], [44, 4], [-46, 4]]); c.fill();
  const beam = c.createRadialGradient(-50, 0, 2, -50, 0, 34); beam.addColorStop(0, "rgba(255,240,170,.95)"); beam.addColorStop(1, "rgba(255,240,170,0)"); c.fillStyle = beam; poly(c, [[-50, 0], [-84, -15], [-84, 13]]); c.fill();
  c.fillStyle = "#fff6cf"; c.beginPath(); c.arc(-50, 0, 4.5, 0, 7); c.fill();
  c.restore(); gangster(c, 14, -20, 0.5, true);
}

function doorway(c) {                                     // a lit door, two lanterns, steps
  const stone = c.createLinearGradient(-27, 0, 27, 0); stone.addColorStop(0, "#d9d2c0"); stone.addColorStop(0.5, "#f7f2e4"); stone.addColorStop(1, "#b9b19c");
  c.fillStyle = stone; c.fillRect(-27, -42, 54, 84); c.strokeStyle = "rgba(40,34,26,.55)"; c.lineWidth = 0.9;
  for (let y = -34; y < 40; y += 9) for (const s of [-1, 1]) { c.beginPath(); c.moveTo(s * 15, y); c.lineTo(s * 27, y); c.stroke(); }
  c.fillStyle = "#3a2a1c"; c.fillRect(-16.5, -37.5, 33, 79.5); const light = c.createRadialGradient(0, -20, 3, 0, 0, 52); light.addColorStop(0, "#ffdf8f"); light.addColorStop(0.55, "#a8662a"); light.addColorStop(1, "#2b1a12"); c.fillStyle = light; c.fillRect(-14.5, -35.5, 29, 73);
  gangster(c, 0, 0, 0.9, false);
  for (const s of [-1, 1]) { const g = c.createRadialGradient(21 * s, -20, 1, 21 * s, -20, 11); g.addColorStop(0, "rgba(255,226,130,1)"); g.addColorStop(1, "rgba(255,210,100,0)"); c.fillStyle = g; c.beginPath(); c.arc(21 * s, -20, 11, 0, 7); c.fill(); c.fillStyle = INK; c.fillRect(21 * s - 2.6, -26, 5.2, 2); c.fillRect(21 * s - 1, -15, 2, 6); }
  for (const [y, w] of [[37, 31], [41, 27]]) { c.fillStyle = "#8f8876"; c.fillRect(-w, y, 2 * w, 4); c.fillStyle = "#e9e2cf"; c.fillRect(-w, y, 2 * w, 1.2); }
  c.strokeStyle = INK; c.lineWidth = 1.4; c.strokeRect(-27, -42, 54, 79);
}

function arrows(c) {
  c.strokeStyle = PAPER; c.fillStyle = PAPER; c.lineWidth = 8; c.lineJoin = "round";
  for (const [k, dx, colour] of [[1, 2.5, "rgba(0,0,0,.35)"], [-1, 2.5, "rgba(0,0,0,.35)"], [1, 0, PAPER], [-1, 0, PAPER]]) {
    c.save(); c.translate(dx, dx); c.scale(k, k); c.translate(13, 2); c.strokeStyle = c.fillStyle = colour;
    c.beginPath(); c.moveTo(0, 34); c.lineTo(0, 2); c.quadraticCurveTo(0, -14, 14, -20); c.stroke();
    poly(c, [[10, -32], [30, -26], [17, -9]]); c.fill(); c.restore();
  }
}

function skyline(c) {                                     // looking up between the towers
  const r = random(7), R = SMALL;
  c.save(); c.beginPath(); c.arc(0, 0, R, 0, 7); c.clip();
  const sky = c.createRadialGradient(0, 0, 20, 0, 0, R); sky.addColorStop(0, "#6a6fd6"); sky.addColorStop(0.5, "#4247a8"); sky.addColorStop(1, "#23255e");
  c.fillStyle = sky; c.fillRect(-R, -R, 2 * R, 2 * R);
  const at = (a, d) => [d * Math.cos(a), d * Math.sin(a)];
  for (const [n, near, far, dark] of [[23, 215, 330, 0.75], [15, 105, 250, 1]]) {
    let a = r() * 6;
    for (let k = 0; k < n; k++) {
      const w = (0.55 + 0.4 * r()) * Math.PI / n, top = near + (far - near) * r(), g = 34 + 34 * r();
      const tone = `rgb(${g * dark + 8},${g * dark + 4},${g * dark + 20})`;
      c.fillStyle = tone; poly(c, [at(a - w, top), at(a + w, top), at(a + w, R + 40), at(a - w, R + 40)]); c.fill();
      if (r() < 0.5) { c.fillStyle = tone; poly(c, [at(a - w * 0.6, top + 1), at(a, top - 40 - 40 * r()), at(a + w * 0.6, top + 1)]); c.fill(); }
      c.strokeStyle = "rgba(10,10,25,.7)"; c.lineWidth = 2; c.beginPath(); c.moveTo(...at(a + w, top)); c.lineTo(...at(a + w, R)); c.stroke();
      const side = c.createLinearGradient(...at(a - w, (top + R) / 2), ...at(a + w, (top + R) / 2)); side.addColorStop(0, "rgba(150,140,210,.28)"); side.addColorStop(0.45, "rgba(0,0,0,0)"); side.addColorStop(1, "rgba(0,0,10,.5)");
      c.fillStyle = side; poly(c, [at(a - w, top), at(a + w, top), at(a + w, R + 40), at(a - w, R + 40)]); c.fill();
      c.strokeStyle = "rgba(190,185,240,.55)"; c.lineWidth = 2.2; c.beginPath(); c.moveTo(...at(a - w, top)); c.lineTo(...at(a + w, top)); c.stroke();
      for (const h of [0.35, 0.7]) { const d = top + (R - top) * h; c.strokeStyle = "rgba(0,0,0,.45)"; c.lineWidth = 3; c.beginPath(); c.moveTo(...at(a - w, d)); c.lineTo(...at(a + w, d)); c.stroke(); }
      if (r() < 0.5) { c.strokeStyle = "rgba(20,20,45,.9)"; c.lineWidth = 2; c.beginPath(); c.moveTo(...at(a, top)); c.lineTo(...at(a, Math.max(30, top - 70))); c.stroke(); c.fillStyle = "#ff5a3c"; c.beginPath(); c.arc(...at(a, Math.max(30, top - 70)), 2.6, 0, 7); c.fill(); }
      const cols = 4 + Math.floor(3 * r()), warm = r() < 0.75;
      for (let d = top + 14; d < R; d += 9 + d * 0.022) for (let j = 0; j < cols; j++) {
        if (r() < 0.46) continue;
        const u = a - w + 2 * w * (j + 0.22) / cols, v = u + 2 * w * 0.56 / cols, e = d + 4 + d * 0.011;
        c.fillStyle = warm ? `rgba(${235 + 20 * r()},${205 + 40 * r()},${80 + 60 * r()},${0.35 + 0.6 * d / R})` : `rgba(190,170,150,${0.2 + 0.35 * r()})`;
        poly(c, [at(u, d), at(v, d), at(v, e), at(u, e)]); c.fill();
      }
      a += 2 * Math.PI / n;
    }
  }
  const haze = c.createRadialGradient(0, 0, 60, 0, 0, R); haze.addColorStop(0, "rgba(150,150,255,.20)"); haze.addColorStop(0.55, "rgba(40,30,90,0)"); haze.addColorStop(0.86, "rgba(255,170,70,.05)"); haze.addColorStop(1, "rgba(255,180,80,.28)"); c.fillStyle = haze; c.fillRect(-R, -R, 2 * R, 2 * R);
  c.restore();
}

// The city from above, faint, under the names: streets, blocks, a river
function streets(c) {
  const r = random(21);
  c.save(); c.beginPath(); c.rect(-HALF, -HALF, 2 * HALF, 2 * HALF); c.arc(0, 0, LARGE, 0, 7, true); c.clip();
  for (let x = -HALF; x < HALF; x += 58) for (let y = -HALF; y < HALF; y += 40) { if (r() < 0.12) continue; c.fillStyle = `rgba(${150 + 60 * r()},${165 + 40 * r()},255,${0.03 + 0.07 * r()})`; c.fillRect(x + 4, y + 4, 50, 32); if (r() < 0.5) { c.fillStyle = "rgba(8,12,45,.22)"; c.fillRect(x + 8 + 20 * r(), y + 8, 10 + 14 * r(), 12 + 10 * r()); } }
  c.strokeStyle = "rgba(180,195,255,.13)"; c.lineWidth = 9; for (const k of [-1, 0.25]) { c.beginPath(); c.moveTo(-HALF, k * HALF); c.lineTo(HALF, (k + 0.9) * HALF); c.stroke(); }
  c.strokeStyle = "rgba(12,18,62,.6)"; c.lineWidth = 34; c.beginPath(); c.moveTo(-HALF, -640); c.bezierCurveTo(-300, -900, 300, -640, HALF, -780); c.stroke(); c.beginPath(); c.moveTo(-HALF, 790); c.bezierCurveTo(-300, 640, 300, 900, HALF, 700); c.stroke();
  c.restore();
}
// Old gold lines along the edge, with fans in the style of the time
function ornament(c) {
  const gold = "#d9ab4c";
  c.strokeStyle = gold; c.lineWidth = 4; c.strokeRect(-HALF + 22, -HALF + 22, 2 * HALF - 44, 2 * HALF - 44); c.lineWidth = 1.6; c.strokeRect(-HALF + 31, -HALF + 31, 2 * HALF - 62, 2 * HALF - 62);
  for (let s = 0; s < 4; s++) facing(c, s * Math.PI / 2, 0, c => {
    for (const x of [-330, 330]) { c.save(); c.translate(x, HALF - 34); for (let k = 0; k <= 8; k++) { const a = Math.PI + k * Math.PI / 8; c.lineWidth = 2; c.beginPath(); c.moveTo(14 * Math.cos(a), 14 * Math.sin(a)); c.lineTo(46 * Math.cos(a), 46 * Math.sin(a)); c.stroke(); } for (const q of [12, 48]) { c.lineWidth = 2.6; c.beginPath(); c.arc(0, 0, q, Math.PI, 0); c.stroke(); } c.restore(); }
  });
  c.lineWidth = 3; for (const q of [LARGE + 11, LARGE + 17]) { c.beginPath(); c.arc(0, 0, q, 0, 7); c.stroke(); }
}
// Years of use: stains, rubbed edges, fine scratches
function wear(c) {
  const r = random(99);
  for (let k = 0; k < 70; k++) { const x = (2 * r() - 1) * HALF, y = (2 * r() - 1) * HALF, q = 40 + 170 * r(), g = c.createRadialGradient(x, y, 0, x, y, q), dark = r() < 0.6; g.addColorStop(0, dark ? "rgba(45,25,8,.10)" : "rgba(255,236,190,.07)"); g.addColorStop(1, "rgba(0,0,0,0)"); c.fillStyle = g; c.fillRect(x - q, y - q, 2 * q, 2 * q); }
  for (let k = 0; k < 260; k++) { const x = (2 * r() - 1) * HALF, y = (2 * r() - 1) * HALF, a = 7 * r(), l = 8 + 50 * r(); c.strokeStyle = `rgba(255,250,235,${0.05 + 0.1 * r()})`; c.lineWidth = 0.5 + 0.7 * r(); c.beginPath(); c.moveTo(x, y); c.lineTo(x + l * Math.cos(a), y + l * Math.sin(a)); c.stroke(); }
}

const FONT = "Impact, Haettenschweiler, 'Bebas Neue', 'Arial Narrow', sans-serif";

function boss(c, f) {                                     // the head of the family, seen from the front
  c.fillStyle = "#1b1a20"; poly(c, [[-120, 150], [-104, 78], [-46, 48], [46, 48], [104, 78], [120, 150]]); c.fill();
  c.fillStyle = "#efe9dc"; poly(c, [[-22, 48], [22, 48], [0, 112]]); c.fill();
  c.fillStyle = f.css; poly(c, [[-7, 52], [7, 52], [9, 100], [0, 112], [-9, 100]]); c.fill();
  c.fillStyle = "#d9a47e"; c.beginPath(); c.ellipse(0, 10, 36, 46, 0, 0, 7); c.fill();
  c.fillStyle = "rgba(90,45,30,.45)"; c.beginPath(); c.ellipse(17, 14, 18, 40, 0, 0, 7); c.fill();
  c.fillStyle = INK; c.fillRect(-22, 2, 14, 4); c.fillRect(8, 2, 14, 4); c.beginPath(); c.arc(-15, 11, 3, 0, 7); c.arc(15, 11, 3, 0, 7); c.fill();
  c.strokeStyle = "#7a3b2d"; c.lineWidth = 3; c.beginPath(); c.moveTo(-10, 36); c.lineTo(11, 34); c.stroke();
  c.fillStyle = "#24222a"; c.beginPath(); c.ellipse(0, -14, 66, 13, -0.06, 0, 7); c.fill();
  poly(c, [[-40, -16], [-36, -58], [-8, -64], [2, -58], [12, -64], [36, -56], [40, -16]]); c.fill();
  c.fillStyle = f.css; c.globalAlpha = 0.8; c.fillRect(-39, -27, 78, 8); c.globalAlpha = 1;
}

function panel(c, p) {
  const f = FAMILIES[p], r = random(50 + p);
  facing(c, middle(7 * p + 3), 0, c => {
    c.fillStyle = f.band; poly(c, [[-236, 980], [-168, 1062], [168, 1062], [236, 980]]); c.fill(); c.lineWidth = 6; c.strokeStyle = INK; c.stroke();
    c.save(); c.beginPath(); c.rect(-240, 660, 480, 322); c.clip();
    const g = c.createLinearGradient(0, 690, 0, 980); g.addColorStop(0, f.wall[0]); g.addColorStop(1, f.wall[1]); c.fillStyle = g; c.fillRect(-240, 660, 480, 322);
    c.strokeStyle = "rgba(0,0,0,.28)"; c.lineWidth = 2;
    if (p === 1) for (let y = 670, k = 0; y < 990; y += 16, k++) { c.beginPath(); c.moveTo(-240, y); c.lineTo(240, y); for (let x = -240 + (k % 2) * 20; x < 240; x += 40) { c.moveTo(x, y); c.lineTo(x, y + 16); } c.stroke(); }
    else for (let x = -240; x < 240; x += p === 2 ? 32 : 24) { if (p === 2) { c.fillStyle = "rgba(255,255,255,.22)"; c.fillRect(x, 660, 16, 330); } else { c.beginPath(); c.moveTo(x, 660); c.lineTo(x, 990); c.stroke(); } }
    c.save(); c.translate(0, 836); c.globalAlpha = 0.92; boss(c, f); c.restore();
    for (const [x, s] of [[-190, 1], [185, 0.9]]) {        // crates of whisky
      c.save(); c.translate(x, 945); c.scale(s, s); c.rotate(0.06 * (r() - 0.5));
      c.fillStyle = "#a8763b"; c.fillRect(-44, -30, 88, 62); c.strokeStyle = "#5e3c18"; c.lineWidth = 4; c.strokeRect(-44, -30, 88, 62); c.strokeRect(-44, -10, 88, 22);
      c.fillStyle = "#3b240d"; c.font = `17px ${FONT}`; c.textAlign = "center"; c.fillText("WHISKY", 0, 8); c.restore();
    }
    const v = c.createRadialGradient(0, 830, 90, 0, 830, 300); v.addColorStop(0, "rgba(0,0,0,0)"); v.addColorStop(1, "rgba(0,0,0,.45)"); c.fillStyle = v; c.fillRect(-240, 660, 480, 322);
    c.restore();
    c.lineWidth = 6; c.strokeStyle = INK; c.strokeRect(-240, 660, 480, 322);
    c.fillStyle = "#1c1814"; c.font = `44px ${FONT}`; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(f.panel, 0, 1021, 380);
  });
}

export function drawBoard(size = 4096) {
  const canvas = document.createElement("canvas"); canvas.width = canvas.height = size;
  const c = canvas.getContext("2d"), k = size / (2 * HALF);
  c.setTransform(k, 0, 0, k, size / 2, size / 2);
  const blue = c.createRadialGradient(0, 0, 500, 0, 0, 1300); blue.addColorStop(0, "#36479a"); blue.addColorStop(1, "#27336f");
  c.fillStyle = blue; c.fillRect(-HALF, -HALF, 2 * HALF, 2 * HALF);
  streets(c); ornament(c);
  for (let p = 0; p < 4; p++) panel(c, p);
  for (let i = 0; i < 28; i++) {
    const t = TYPES[i % 7];
    c.fillStyle = { danger: "#f6e41f", neutral: "#a9c4e2", shoot: "#5fb2ea", safe: "#74b83a", base: FAMILIES[Math.floor(i / 7)].square }[t];
    sector(c, i, SMALL, LARGE); c.fill();
    const depth = c.createRadialGradient(0, 0, SMALL, 0, 0, LARGE); depth.addColorStop(0, "rgba(0,0,0,.30)"); depth.addColorStop(0.22, "rgba(0,0,0,.05)"); depth.addColorStop(0.6, "rgba(255,255,255,.16)"); depth.addColorStop(1, "rgba(0,0,0,.20)"); c.fillStyle = depth; c.fill();
    c.save(); c.clip(); facing(c, middle(i), 0, c => {        // paving stones, faint
      c.strokeStyle = "rgba(0,0,0,.10)"; c.lineWidth = 1.2; for (let y = 512, k = 0; y < 700; y += 17, k++) { c.beginPath(); c.moveTo(-90, y); c.lineTo(90, y); for (let x = -90 + (k % 2) * 13; x < 90; x += 26) { c.moveTo(x, y); c.lineTo(x, y + 17); } c.stroke(); }
    });
    sector(c, i, SMALL, LARGE); c.strokeStyle = "rgba(255,248,220,.55)"; c.lineWidth = 13; c.stroke(); c.restore();
    facing(c, middle(i), HOLE, jail);
    facing(c, middle(i), 636, c => {
      if (t === "danger") { for (const [x, y] of [[-34, -6], [-12, -10], [12, -10], [34, -6]]) gangster(c, x, y, 0.95, false); for (const x of [-23, 1, 25]) gangster(c, x, 6, 1, x === 1); }
      if (t === "shoot") { c.scale(1.12, 1.12); car(c); }
      if (t === "safe") doorway(c);
      if (t === "base") arrows(c);
    });
  }
  skyline(c);
  c.strokeStyle = INK; c.lineWidth = 7;
  for (let i = 0; i < 28; i++) { c.beginPath(); c.moveTo(SMALL * Math.cos(i * STEP), SMALL * Math.sin(i * STEP)); c.lineTo(LARGE * Math.cos(i * STEP), LARGE * Math.sin(i * STEP)); c.stroke(); }
  for (const r of [SMALL, LARGE]) { c.lineWidth = r === SMALL ? 9 : 8; c.beginPath(); c.arc(0, 0, r, 0, 7); c.stroke(); }
  for (let s = 0; s < 4; s++) facing(c, s * Math.PI / 2, 822, c => {
    c.font = `112px ${FONT}`; c.textAlign = "center"; c.textBaseline = "middle"; c.lineJoin = "round";
    c.fillStyle = c.strokeStyle = "#cf2f22"; c.lineWidth = 10; c.strokeText("VENGEANCE", 5, 9, 500); c.fillText("VENGEANCE", 5, 9, 500);
    const y = c.createLinearGradient(0, -50, 0, 50); y.addColorStop(0, "#ffe646"); y.addColorStop(1, "#f7b51c"); c.fillStyle = y; c.fillText("VENGEANCE", 0, 4, 500);
  });
  wear(c);
  c.lineWidth = 16; c.strokeStyle = "#101014"; c.strokeRect(-HALF + 6, -HALF + 6, 2 * HALF - 12, 2 * HALF - 12);
  c.lineWidth = 3; c.strokeStyle = "rgba(0,0,0,.35)"; for (const s of [-1, 1]) { c.beginPath(); c.moveTo(0, s * LARGE); c.lineTo(0, s * HALF); c.stroke(); }
  return canvas;
}

// The grain of the paper, as heights
export function drawLinen(size = 256) {
  const canvas = document.createElement("canvas"); canvas.width = canvas.height = size;
  const c = canvas.getContext("2d"), r = random(5), d = c.createImageData(size, size);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) { const v = 128 + 26 * Math.sin(x * Math.PI / 4) + 26 * Math.sin(y * Math.PI / 4) + 50 * (r() - 0.5), k = 4 * (y * size + x); d.data[k] = d.data[k + 1] = d.data[k + 2] = v; d.data[k + 3] = 255; }
  c.putImageData(d, 0, 0); return canvas;
}

// An old table: planks with veins and knots. The colours, and the heights for the light
export function drawTable(size = 2048) {
  const make = () => { const canvas = document.createElement("canvas"); canvas.width = canvas.height = size; return [canvas, canvas.getContext("2d")]; };
  const [colour, c] = make(), [height, h] = make(), r = random(3), PLANKS = 7, w = size / PLANKS;
  h.fillStyle = "#909090"; h.fillRect(0, 0, size, size);
  for (let k = 0; k < PLANKS; k++) {
    const y = k * w, tone = 0.8 + 0.4 * r(); c.fillStyle = `rgb(${92 * tone},${52 * tone},${28 * tone})`; c.fillRect(0, y, size, w + 1);
    const knots = Array.from({ length: Math.floor(3 * r()) }, () => [size * (0.15 + 0.7 * r()), y + w * (0.25 + 0.5 * r()), 10 + 16 * r()]);
    for (const g of [c, h]) { g.save(); g.beginPath(); g.rect(0, y, size, w); g.clip(); }
    // The veins go around the knots; both ends of a line are at the same height, for the table repeats
    for (let j = 0; j < 95; j++) {
      const z = y + r() * w, wave = 3 + 9 * r(), phase = 7 * r(), dark = r() < 0.72, alpha = 0.06 + 0.22 * r(), line = 0.7 + 2.6 * r() ** 3;
      for (const [g, style] of [[c, dark ? `rgba(28,11,3,${alpha})` : `rgba(196,128,72,${alpha * 0.8})`], [h, `rgba(${dark ? "0,0,0" : "255,255,255"},${alpha})`]]) {
        g.strokeStyle = style; g.lineWidth = line; g.beginPath();
        for (let x = 0; x <= size; x += 16) { let v = z + wave * Math.sin(phase + 2 * Math.PI * x / size); for (const [a, b, q] of knots) v += Math.sign(v - b || 1) * q * 1.5 * Math.exp(-(((x - a) / (3.2 * q)) ** 2) - ((v - b) / (2.4 * q)) ** 2); x ? g.lineTo(x, v) : g.moveTo(x, v); }
        g.stroke();
      }
    }
    for (const [a, b, q] of knots) for (let e = q; e > 1; e -= 2.4) { c.strokeStyle = `rgba(24,9,3,${0.75 - 0.35 * e / q})`; c.lineWidth = 1.7; c.beginPath(); c.ellipse(a, b, e * 1.4, e * 0.85, 0.1, 0, 7); c.stroke(); }
    for (const g of [c, h]) g.restore();
    c.fillStyle = "rgba(6,2,0,.85)"; c.fillRect(0, y, size, 4); c.fillStyle = "rgba(230,165,100,.18)"; c.fillRect(0, y + 4, size, 2); h.fillStyle = "#101010"; h.fillRect(0, y, size, 5);
  }
  for (let k = 0; k < 5; k++) { const x = size * (0.2 + 0.6 * r()), y = size * (0.2 + 0.6 * r()), q = 45 + 20 * r(); c.strokeStyle = "rgba(20,7,0,.20)"; c.lineWidth = 5; c.beginPath(); c.arc(x, y, q, 0.4, 5.6); c.stroke(); }     // left by glasses
  return { colour, height };
}
