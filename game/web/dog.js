// Knuckles, the alley bulldog: comes out of his trash can to laugh at a bad move. Drawn here, no files
import { snicker } from "./sound.js";
const W = 72, H = 72, CAN = 50;           // the can hides what is below its rim
const C = { line: "#17141c", fur: "#8c93a8", dark: "#646b82", light: "#d9dce6", hat: "#2c2f45", band: "#c4302b", nose: "#231d29", mouth: "#6d1626", tongue: "#e8707c", tooth: "#fffdf2", tie: "#f2b52e", suit: "#3b3550", can: "#8a9a94", rib: "#66756f", rim: "#b4c2bc", tear: "#8fd6ff" };

// Shapes without smoothing: an ellipse or a box, with a dark outline one pixel wide
function pen(g) {
  const dot = (x, y, c) => { g.fillStyle = c; g.fillRect(x, y, 1, 1); };
  const shape = (inside, x0, y0, x1, y1, c, line = true) => {
    for (let y = Math.floor(y0) - 1; y <= y1 + 1; y++) for (let x = Math.floor(x0) - 1; x <= x1 + 1; x++) {
      if (inside(x, y)) dot(x, y, c); else if (line && (inside(x - 1, y) || inside(x + 1, y) || inside(x, y - 1) || inside(x, y + 1))) dot(x, y, C.line);
    }
  };
  return {
    oval: (x, y, a, b, c, line) => shape((u, v) => ((u - x) / a) ** 2 + ((v - y) / b) ** 2 <= 1, x - a, y - b, x + a, y + b, c, line),
    box: (x, y, w, h, c, line) => shape((u, v) => u >= x && u < x + w && v >= y && v < y + h, x, y, x + w, y + h, c, line),
    dot,
  };
}
// open: the mouth, laughing. up: how far he is out of the can, 0 to 1
function draw(g, open, up) {
  g.clearRect(0, 0, W, H);
  const p = pen(g), y = Math.round((1 - up) * 46) + (open ? 0 : 2), x = 36;
  g.save(); g.beginPath(); g.rect(0, 0, W, CAN); g.clip();
  p.oval(x, y + 52, 19, 14, C.suit); p.box(x - 2, y + 42, 4, 12, C.tie);                       // shoulders and tie
  p.oval(x - 17, y + 21, 4, 6, C.dark); p.oval(x + 17, y + 21, 4, 6, C.dark);                   // small ears
  p.oval(x, y + 26, 17, 14, C.fur); p.oval(x + 7, y + 22, 5, 5, C.dark, false);                 // head, a patch on one eye
  for (const s of [-1, 1]) for (let k = -3; k <= 3; k++) { p.dot(x + s * 7 + k, y + 22 + Math.abs(k) - 2, C.line); p.dot(x + s * 7 + k, y + 23 + Math.abs(k) - 2, C.line); }   // eyes shut with laughter
  if (open) { p.oval(x, y + 38, 10, 7, C.mouth); p.oval(x, y + 42, 6, 3, C.tongue, false); }
  p.oval(x - 8, y + 32, 9, 6, C.light); p.oval(x + 8, y + 32, 9, 6, C.light);                  // the jowls
  p.box(x - 1, y + 29, 2, 8, C.light, false);
  p.box(x - 9, y + (open ? 36 : 35), 3, 3, C.tooth); p.box(x + 6, y + (open ? 36 : 35), 3, 3, C.tooth);
  p.oval(x, y + 28, 4, 2.4, C.nose);
  for (const s of [-1, 1]) { p.dot(x + s * 8, y + 32, C.dark); p.dot(x + s * 11, y + 33, C.dark); p.dot(x + s * 9, y + 35, C.dark); }
  if (open) for (const s of [-1, 1]) { p.dot(x + s * 19, y + 28, C.tear); p.dot(x + s * 21, y + 31, C.tear); p.dot(x + s * 21, y + 32, C.tear); }
  p.box(x - 11, y + 4, 22, 9, C.hat); p.box(x - 1, y + 4, 2, 2, C.line, false); p.box(x - 11, y + 10, 22, 3, C.band, false); p.box(x - 19, y + 13, 38, 3, C.hat);
  g.restore();
  for (const s of [-1, 1]) if (up > 0.8) p.oval(x + s * 21, CAN - 1 + (open ? 0 : 1), 4, 3, C.fur);          // paws on the rim
  p.box(x - 25, CAN + 5, 50, 17, C.can); for (let k = -20; k <= 20; k += 8) p.box(x + k - 1, CAN + 7, 2, 15, C.rib, false);
  p.box(x - 28, CAN + 1, 56, 4, C.rim);
}

let running = null;
const calm = matchMedia("(prefers-reduced-motion: reduce)");
export function laugh() {
  if (running) return;
  const box = document.createElement("div"), canvas = document.createElement("canvas"), words = document.createElement("span"); box.id = "dog"; box.setAttribute("aria-hidden", "true"); canvas.width = W; canvas.height = H; words.textContent = "HA HA HA!"; box.append(words, canvas);
  document.getElementById("scene").append(box);
  const g = canvas.getContext("2d"), start = performance.now(); let heard = false;
  running = setInterval(() => {
    const t = (performance.now() - start) / 1000, up = Math.min(1, t / 0.35, Math.max(0, (3.1 - t) / 0.3));
    if (t > 3.1) { clearInterval(running); running = null; box.remove(); return; }
    const laughing = t > 0.45 && t < 2.8; if (laughing && !heard) { heard = true; snicker(); }
    words.classList.toggle("on", laughing);
    draw(g, laughing && (calm.matches || Math.floor((t - 0.45) / 0.13) % 2 === 0), Math.round(up * 12) / 12);
  }, 33);
}
