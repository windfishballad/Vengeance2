import * as THREE from "three";
import { drawBoard, drawLinen, drawTable, HALF, HOLE, STEP, middle } from "./board.js";
import { dieUp, loadModels, makeCage, makeDie, makeFrame, makeGlass, makeLamp, makeMan, makeWheel } from "./models.js";
import { laugh } from "./dog.js";
import { FAMILIES } from "./families.js";
import { click, diceSound, gunfire, setSound, tick } from "./sound.js";

const $ = id => document.getElementById(id), BASE = 28, NONE = 4, U = 0.01;   // U: board units -> 3D units
const wait = ms => new Promise(r => setTimeout(r, ms));

// ---------------------------------------------------------------- scene
const host = $("scene"), renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; host.prepend(renderer.domElement);
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(30, 1, 1, 120); scene.background = new THREE.Color(0x0d0a07); camera.up.set(0, 0, -1);
// The light of the old lamp on the left. It comes from higher than the lamp itself, or the shadows of
// the men would be too long to see who is where
renderer.toneMapping = THREE.NeutralToneMapping; renderer.toneMappingExposure = 1;
const FLOOR = -0.16, fill = new THREE.HemisphereLight(0xdfe4f2, 0x5a4634, 1.25); scene.add(fill);
const lamp = new THREE.SpotLight(0xffe3bd, 74, 0, 0.92, 0.85, 1); lamp.position.set(-10.5, 13.5, -3); lamp.castShadow = true; lamp.shadow.mapSize.set(4096, 4096);
Object.assign(lamp.shadow.camera, { near: 5, far: 40 }); lamp.shadow.bias = -0.0004; lamp.shadow.normalBias = 0.02; lamp.shadow.radius = 4; lamp.shadow.autoUpdate = false; scene.add(lamp, lamp.target);
const glow = new THREE.PointLight(0xffc27a, 9, 14, 1.6); glow.position.set(-9.5, 3.2, 0); scene.add(glow);
{ // What shines in metal and varnish: a dark room, the lamp, and a window at night
  const room = new THREE.Scene(), add = (color, k, size, at) => { const m = new THREE.Mesh(new THREE.BoxGeometry(...size), new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(k), side: THREE.DoubleSide })); m.position.set(...at); room.add(m); };
  add(0x2a1d14, 1, [40, 20, 40], [0, 6, 0]); add(0xffc67e, 14, [5, 0.4, 7], [-11, 9, -2]); add(0x6f86c8, 2.2, [0.3, 7, 8], [18, 8, 4]); add(0xffb870, 2.5, [9, 5, 0.3], [6, 9, -18]);
  const p = new THREE.PMREMGenerator(renderer); scene.environment = p.fromScene(room, 0.03).texture; scene.environmentIntensity = 0.55; p.dispose();
}

const texture = (canvas, repeat, colour = true) => { const t = new THREE.CanvasTexture(canvas); if (colour) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(repeat, repeat); } return t; };
const flat = (w, more) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, w), new THREE.MeshStandardMaterial(more)); m.rotation.x = -Math.PI / 2; m.receiveShadow = true; scene.add(m); return m; };
const board = flat(2 * HALF * U, { map: texture(drawBoard(Math.min(4096, renderer.capabilities.maxTextureSize))), roughness: 0.72, bumpMap: texture(drawLinen(), 26, false), bumpScale: 0.6 });
const wood = drawTable(); flat(90, { map: texture(wood.colour, 4), bumpMap: texture(wood.height, 4, false), bumpScale: 2.5, roughness: 0.58 }).position.y = FLOOR;
const lampModel = makeLamp(); lampModel.position.set(-10.55, FLOOR, 0); scene.add(lampModel);
const drink = makeGlass(); drink.position.set(10.45, FLOOR, -1.2); scene.add(drink);
scene.add(makeFrame(HALF * U, FLOOR));

let drawn = 0, rest = false;                             // see frame()
const squares = Array.from({ length: 28 }, (_, i) => {
  const m = new THREE.Mesh(new THREE.RingGeometry(5.04, 6.96, 14, 1, -(i + 1) * STEP + 0.006, STEP - 0.012), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false }));
  m.rotation.x = -Math.PI / 2; m.position.y = 0.012; m.visible = false; scene.add(m); return m;
});
function light(list, colour, opacity) { drawn = -1e9; squares.forEach((m, i) => { m.visible = list.includes(i); m.material.color.set(colour); m.material.opacity = opacity; }); }

let tilt = +(localStorage.getItem("tilt") ?? 25);         // degrees from straight above
$("tilt").value = tilt;
function resize() {
  const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return;
  renderer.setSize(w, h); camera.aspect = w / h;
  // As near as possible with the whole board in sight: its near and far edges give, for a distance d,
  // how far up or down (s) the camera may be moved without cutting them off
  const t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)), a = THREE.MathUtils.degToRad(tilt), n = new THREE.Vector3(0, Math.cos(a), Math.sin(a)), up = new THREE.Vector3(0, Math.sin(a), -Math.cos(a));
  const side = innerWidth <= 800 ? 10.15 : 11;                // on a phone, no room for the lamp
  const room = d => { let low = -1e9, high = 1e9; for (const z of [-9.75, 9.75]) { const deep = d - z * n.z, v = z * up.z; if (deep * t * camera.aspect < side) return null; low = Math.max(low, v - t * deep); high = Math.min(high, v + t * deep); } return low <= high ? (low + high) / 2 : null; };
  let near = 10, far = 200; for (let k = 0; k < 30; k++) { const d = (near + far) / 2; if (room(d) === null) near = d; else far = d; }
  const target = up.multiplyScalar(room(far)); camera.position.copy(target).addScaledVector(n, far); camera.lookAt(target); camera.updateProjectionMatrix(); drawn = -1e9;
}
new ResizeObserver(resize).observe(host);

// ---------------------------------------------------------------- animations
const tweens = new Set();
let speed = 1;
function tween(ms, step, ease = x => x * x * (3 - 2 * x)) {
  return new Promise(done => { const t = { start: performance.now(), ms: Math.max(1, ms / speed), run(now) { const x = Math.min(1, Math.max(0, (now - t.start) / t.ms)); step(ease(x)); if (x === 1) { tweens.delete(t); done(); } } }; tweens.add(t); });
}

// ---------------------------------------------------------------- men
// A place is a string: base, dead, sq:12, host:12 (hostage), win
const men = [], LOW = 635, HIGH = 586;
const polar = (r, a) => [r * U * Math.cos(a), r * U * Math.sin(a)];
function placeOf(m) {
  const [kind, n] = m.place.split(":"), sq = +n, q = new THREE.Quaternion();
  const yaw = a => q.setFromEuler(new THREE.Euler(0, a, 0));
  let x, z, y = 0;
  if (kind === "win") { const a = middle(7 * m.player + 3); [x, z] = polar(HIGH, a); yaw(-a); }
  else if (kind === "sq") {
    // The first man in the middle of the low line, near the edge; the second above him; when a third
    // comes, the first goes a bit forward and the third stands behind him
    const crowd = men.filter(o => o.place === m.place).length, side = crowd > 2 ? [1, 0, -1][m.slot] : 0;
    [x, z] = polar(m.slot === 1 ? HIGH : crowd === 2 ? LOW + 10 : LOW, middle(sq) + side * STEP / 3.4); yaw(-middle(sq));
  } else if (kind === "host") { [x, z] = polar(HOLE, middle(sq)); yaw(Math.PI / 2 - middle(sq)); }
  else if (kind === "base") {
    const a = middle(7 * m.player + 3), k = m.slot - 1, along = m.slot ? 838 + 82 * Math.floor(k / 4) : 752, side = m.slot ? (k % 4 - 1.5) * 108 : 0;
    x = (along * Math.cos(a) - side * Math.sin(a)) * U; z = (along * Math.sin(a) + side * Math.cos(a)) * U; yaw(Math.PI / 2 - a);
  } else {                                                // dead: lying on the table beside the board
    const right = m.player === 0 || m.player === 3, low = m.player < 2;
    x = right ? 9.75 : -9.75; z = (low ? 1 : -1) * (8.9 - 0.6 * m.slot); y = 0.1; q.setFromEuler(new THREE.Euler(0, 0, right ? -Math.PI / 2 : Math.PI / 2));
  }
  return { x, y, z, q };
}
function glide(m, ms = 380, arc = 0.8) {
  const a = m.body.position.clone(), qa = m.body.quaternion.clone(), t = placeOf(m), b = new THREE.Vector3(t.x, t.y, t.z), far = a.distanceTo(b);
  m.body.userData.material.color.set(FAMILIES[m.player].man).multiplyScalar(m.place === "dead" ? 0.45 : 1);
  m.body.scale.setScalar(m.gf && m.place.startsWith("host") ? 0.78 : 1);   // to fit in the cage
  if (far < 0.001) { m.body.quaternion.copy(t.q); return Promise.resolve(); }
  return tween(ms + 25 * far, x => { m.body.position.lerpVectors(a, b, x); m.body.position.y += arc * Math.min(1.6, 0.4 + far / 4) * 4 * x * (1 - x); m.body.quaternion.slerpQuaternions(qa, t.q, x); });
}
const slots = { base: [1, 2, 3, 4, 5, 6, 7, 8], dead: [0, 1, 2, 3, 4, 5, 6, 7], sq: [0, 1, 2], host: [0], win: [0] };
function seat(m, place) {                                 // first free slot of a place
  const taken = men.filter(o => o !== m && o.place === place && (place.length > 4 || o.player === m.player || place.startsWith("sq"))).map(o => o.slot);
  m.place = place; m.slot = place === "base" && m.gf ? 0 : slots[place.split(":")[0]].find(k => !taken.includes(k)) ?? 0;
}
// When men have left a square, the others close up: one stands low, two stand low and high
function closeUp() {
  for (let i = 0; i < 28; i++) {
    const here = men.filter(m => m.place === `sq:${i}`), high = here.find(m => m.slot === 1);
    if (here.length === 1) here[0].slot = 0;
    else if (here.length === 2) { if (high) here.find(m => m !== high).slot = 0; else here.find(m => m.slot === 2).slot = 1; }
  }
}
// The men who only make room, or close up, slide along the board
const slide = (except, ms) => men.filter(m => m !== except && m !== held && m.place.startsWith("sq")).map(m => glide(m, ms, 0));
// Puts the men where the position says, moving as few of them as possible
function settle(s, ms) {
  const moved = [];
  for (let p = 0; p < 4; p++) {
    const wanted = [], g = s.gf[p];
    const father = men.find(m => m.player === p && m.gf);
    const place = g === BASE ? "base" : s.phase === 4 && s.winner === p ? "win" : s.owner[g] === p && s.men[g] & 4 ? `sq:${g}` : `host:${g}`;
    if (father.place !== place) moved.push([father, place]);
    for (let i = 0; i < 28; i++) { if (s.owner[i] === p) for (let k = 0; k < (s.men[i] & 3); k++) wanted.push(`sq:${i}`); if (s.host[i] === p && !s.host_gf[i]) wanted.push(`host:${i}`); }
    for (let k = 0; k < s.base[p]; k++) wanted.push("base");
    for (let k = 0; k < s.dead[p]; k++) wanted.push("dead");
    const free = [];
    for (const m of men.filter(m => m.player === p && !m.gf)) { const k = wanted.indexOf(m.place); if (k >= 0) wanted.splice(k, 1); else free.push(m); }
    for (const w of wanted) { const n = w.split(":")[1]; let k = n ? free.findIndex(m => m.place.split(":")[1] === n) : -1; moved.push([free.splice(Math.max(0, k), 1)[0], w]); }
  }
  for (const [m] of moved) m.place = "moving";
  for (const [m, w] of moved) seat(m, w);
  closeUp();
  cages.forEach((c, i) => { c.visible = s.host[i] !== NONE; });
  const far = new Set(moved.map(([m]) => m));
  return Promise.all(men.filter(m => m !== held).map(m => glide(m, ms, far.has(m) || !m.place.startsWith("sq") ? 0.8 : 0)));
}

let wheel, theta = 0.35, dice = [], cages = [], halos = [], held = null;
function build() {
  for (let p = 0; p < 4; p++) for (let k = 0; k < 9; k++) {
    const m = { player: p, gf: k === 0, place: "base", slot: k, body: makeMan(p, k === 0) }; m.body.userData.man = m;
    const grip = new THREE.Mesh(new THREE.CylinderGeometry(0.31, 0.31, m.gf ? 1.45 : 1.0, 12), new THREE.MeshBasicMaterial({ visible: false })); grip.position.y = m.gf ? 0.725 : 0.5; grip.userData.man = m; m.body.add(grip); m.grip = grip;
    const t = placeOf(m); m.body.position.set(t.x, t.y, t.z); m.body.quaternion.copy(t.q); scene.add(m.body); men.push(m);
    const halo = new THREE.Mesh(new THREE.RingGeometry(0.31, 0.38, 40), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.9, depthWrite: false })); halo.rotation.x = -Math.PI / 2; halo.visible = false; scene.add(halo); m.halo = halo; halos.push(halo);
  }
  cages = Array.from({ length: 28 }, (_, i) => { const c = makeCage(), [x, z] = polar(HOLE, middle(i)); c.position.set(x, 0, z); c.visible = false; scene.add(c); return c; });
  wheel = makeWheel(); wheel.rotation.y = -theta; scene.add(wheel);
  dice = [0, 1].map(k => { const d = makeDie(); d.position.set(k ? 0.6 : -0.6, 0.31, 8.2); d.visible = false; scene.add(d); return d; });
}

// ---------------------------------------------------------------- what happened, one step at a time
const place = i => `square ${i}`;
// The lines of each move which can still be taken back
let drafts = [];
function untell() { for (const li of drafts.pop() ?? []) li.remove(); }
function tell(step) {
  const lines = []; if (step.jump) untell(); if (step.kind === "move") drafts.push(lines); else drafts = [];
  for (const e of step.events ?? []) {
    const who = e.player < 4 ? FAMILIES[e.player].name : "", man = e.gf ? "godfather" : "soldier";
    const text = { "move": `${who}: ${man} from ${e.square === BASE ? "the base" : e.square} to ${e.to}`, "hostage taken": `${who}’s ${man} is taken hostage on ${place(e.square)}`, "freed": `${who}’s ${man} is free on ${place(e.square)}`,
      "killed": `${who} loses a soldier on ${place(e.square)}`, "back": `One of ${who}’s dead soldiers comes back`, "wheel": `${who} shoots at squares ${e.square} and ${e.to}`,
      "godfather killed": `${who}’s godfather is dead!`, "win": `${who} wins!`, "draw": "Nobody can move any more: a draw", "skipped": `${who} can’t move: turn skipped` }[e.type];
    const li = document.createElement("li"), dot = document.createElement("i"); dot.style.background = FAMILIES[e.player]?.css ?? "#888"; li.append(dot, text); $("log").append(li); lines.push(li);
  }
  while ($("log").children.length > 200) $("log").firstChild.remove();
  $("log").scrollTop = 1e6;
}
function showDice(values, used = []) { dice.forEach((d, k) => { d.visible = k < values.length; for (const m of d.material) m.opacity = used.includes(k) ? 0.3 : 1; }); }
function poseDice(values) { values.forEach((v, k) => { dice[k].quaternion.copy(dieUp(v, 0)); dice[k].position.set(values.length === 1 ? 0 : k ? 0.6 : -0.6, 0.31, 8.2); }); }
async function roll(values) {
  diceSound(); showDice(values);
  await Promise.all(values.map((v, k) => {
    const d = dice[k], end = dieUp(v, 0.5 * (Math.random() - 0.5)), axis = new THREE.Vector3(Math.random() - 0.5, Math.random() - 0.5, 1).normalize(), turns = 9 + 4 * Math.random(), x1 = values.length === 1 ? 0 : k ? 0.6 : -0.6, x0 = x1 + 4 + Math.random();
    return tween(800, x => { d.quaternion.setFromAxisAngle(axis, turns * (1 - x)).multiply(end); d.position.set(x0 + (x1 - x0) * x, 0.31 + 1.1 * Math.abs(Math.cos(7 * x)) * (1 - x), 8.2 + 0.8 * (1 - x)); }, x => 1 - (1 - x) ** 2);
  }));
}
async function shot(step) {
  // The pointer stops inside one of the two squares; the other car is on the opposite one
  const target = (step.wheel + 14 * step.half + 0.12 + 0.76 * step.within) * STEP, full = 2 * Math.PI, turns = full * (1 + Math.floor(3 * Math.random()));
  const way = step.backward ? -1 : 1, left = ((way * (target - theta)) % full + full) % full + turns, from = theta; let last = 0;
  await tween(1500 + 260 * left, x => { theta = from + way * left * x; wheel.rotation.y = -theta; const n = Math.floor(left * x / STEP); if (n !== last) { last = n; tick(); } }, x => 1 - (1 - x) ** 3);
  theta = target % full;
  const hit = [step.wheel, step.wheel + 14]; gunfire();
  const flames = [0, Math.PI].map(s => { const f = new THREE.Mesh(new THREE.ConeGeometry(0.17, 0.75, 10), new THREE.MeshBasicMaterial({ color: 0xffd24a, transparent: true })); f.rotation.z = -Math.PI / 2; const g = new THREE.Group(); f.position.set(4.75, 0.95, -0.12); g.add(f); g.rotation.y = s; wheel.add(g); return g; });
  await tween(620, x => { const on = Math.floor(x * 14) % 2 === 0; flames.forEach(f => { f.visible = on; f.scale.setScalar(0.96 + 0.08 * Math.random()); }); light(hit, "#ff2a12", on ? 0.62 : 0.32); }, x => x);
  flames.forEach(f => wheel.remove(f));
}
async function carry(step, byHand) {
  const from = step.origin === BASE ? "base" : `sq:${step.origin}`, m = byHand ?? men.find(m => m.player === step.player && m.gf === !!step.gf && m.place === from); if (!m) return;
  seat(m, `sq:${step.to}`); closeUp(); if (!byHand) light([step.to], FAMILIES[step.player].css, 0.45);
  await Promise.all([glide(m, byHand ? 140 : 650, byHand ? 0.2 : 1.1), ...slide(m, byHand ? 140 : 400)]); click();
}
async function play(step) {
  if (step.kind === "throw") { await roll(step.dice); return; }
  if (step.kind === "shot") { await shot(step); tell(step); await settle(step.state, 700); await wait(250 / speed); light([], "#fff", 0); return; }
  if (step.kind === "move") {
    const m = dropped; dropped = null; await carry(step, m);
    tell(step); await settle(step.state); light([], "#fff", 0); return;
  }
  // A man put somewhere by hand: he stays under the hand, not another of his family
  if (step.kind === "put") { const m = dropped; dropped = null; if (m) { seat(m, step.to); closeUp(); } await settle(step.state, 220); click(); return; }
  tell(step); if (step.state) await settle(step.state);
}

// ---------------------------------------------------------------- talking to the server
let view = null, busy = true, paused = false, dropped = null, round = 0, review = null;
// Only one thing at a time moves the men: what happens in the game, or the best move being shown
let stage = Promise.resolve();
function takeStage() { let free; const before = stage; stage = new Promise(r => free = r); return before.then(() => free); }
async function post(name, body = {}) {
  const r = await fetch(`api/${name}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ game: view?.game, ...body }) });
  const d = await r.json(); if (!r.ok) throw new Error(d.error); return d;
}
async function act(name, body) {
  if (busy || review && name !== "ai") return; busy = true; const mine = round; buttons(); if (!review) clearHints();
  let free = () => {};
  try {
    const thinking = name === "ai" ? setTimeout(() => say(`${FAMILIES[view.state.player].name} is thinking…`), 400) : 0;
    let v; try { v = await post(name, body); } finally { clearTimeout(thinking); }
    free = await takeStage();
    if (mine !== round) return;
    // Who plays, what they have: shown when the men have moved, not before
    if (name === "undo") { untell(); await settle(v.state, 220); }
    for (const s of v.steps) if (s.kind !== "undo") { await play(s); if (mine !== round) return; }
    view = v;
  } catch (e) { dropped = null; if (e.message === "stopped" && mine === round) { busy = false; view = { ...await post("state"), steps: [] }; show(); if (!view.human) schedule(); return; } if (mine === round) { free(); free = await takeStage(); if (mine !== round) return; if (view) await settle(view.state, 200); show(); say(e.message, true); busy = false; buttons(); hints(); } return; }
  finally { free(); }
  busy = false; show();
  if (!view.human && view.phase !== "over") schedule();
}
// What the analysis AI would have played, from the position before the move, until the button is pressed again
function showBest() {
  if (review) { review.close(); return; }
  let close, closed = false; const pressed = new Promise(r => close = () => { closed = true; r(); }); review = { close }; clearHints(); buttons();
  review.done = (async () => {
    const free = await takeStage(), kept = dice.map(d => [d.visible, d.material[0].opacity, d.quaternion.clone(), d.position.clone()]);
    try {
      const { best: b } = await post("best"); if (!b || closed) return;
      const where = i => i === BASE ? "the base" : i;
      $("advice").textContent = `${FAMILIES[b.moves[0].player].name}, best move: ` + b.moves.map(m => `${m.gf ? "godfather" : "soldier"} from ${where(m.origin)} to ${m.to}`).join(", then ") + (b.simulations ? ` (after ${short(b.simulations)} simulations).` : ".");
      await settle(b.before, 300); poseDice(b.dice); showDice(b.dice); await wait(350 / speed);
      for (const m of b.moves) { if (closed) return; await carry(m); await settle(m.state); }
      light(b.moves.map(m => m.to), FAMILIES[b.moves[0].player].css, 0.45);
      await pressed;
    } catch (e) { say(e.message, true); }
    finally {
      $("advice").textContent = ""; light([], "#fff", 0); dice.forEach((d, k) => { [d.visible] = kept[k]; for (const m of d.material) m.opacity = kept[k][1]; d.quaternion.copy(kept[k][2]); d.position.copy(kept[k][3]); });
      await settle(view.state, 300); review = null; free(); if (busy) buttons(); else show();
    }
  })();
}
function schedule() { const mine = round; setTimeout(() => { if (mine === round && !busy && !paused && !view.human && view.phase !== "over") act("ai"); }, 420 / speed); }

// ---------------------------------------------------------------- menu
function say(text, bad = false) { $("say").textContent = text[0].toUpperCase() + text.slice(1); $("say").classList.toggle("bad", bad); }
const PIPS = { 1: "4", 2: "08", 3: "048", 4: "0268", 5: "02468", 6: "023568" };
function show() {
  const s = view.state, me = FAMILIES[s.player];
  document.body.classList.toggle("real", !!view.real);
  view.order.forEach(p => {
    const e = $("players").children[view.order.indexOf(p)], f = FAMILIES[p]; e.style.setProperty("--c", f.css); e.classList.toggle("on", p === s.player && view.phase !== "over");
    e.querySelector("b").textContent = f.name; pickers[p].set(view.seats[p]); e.dataset.player = p; const slot = e.querySelector(".slot"); if (slot.firstChild !== pickers[p].element) slot.replaceChildren(pickers[p].element);
    const g = s.gf[p]; e.querySelector(".info").textContent = `${8 - s.dead[p]} soldiers · ` + (g === BASE ? "godfather in base" : s.phase === 4 && s.winner === p ? "godfather home" : `godfather ${(7 * p + 3 - g + 28) % 28 || 28} from home`);
  });
  const showing = view.phase === "play" ? view.dice : []; $("dice").replaceChildren(...showing.map((v, k) => { const d = document.createElement("div"); d.className = "die" + (view.used.includes(k) ? " used" : ""); d.title = v; for (let i = 0; i < 9; i++) { const x = document.createElement("s"); if (PIPS[v].includes(i)) x.className = "p"; d.append(x); } return d; }));
  if (view.real && !review) poseDice(showing);
  if ((view.phase === "play" || view.real) && !review) showDice(showing, view.used);
  const over = view.phase === "over"; $("end").classList.toggle("hide", !over);
  if (over) { const w = s.winner, f = FAMILIES[w]; $("end").style.setProperty("--c", f?.css ?? "#ddd"); $("end").firstElementChild.textContent = f ? `${f.name} wins!` : "A draw"; }
  if (over) say("The game is over.");
  else if (view.real) sayReal(me, s);
  else if (!view.human) say(paused ? "Paused." : `${me.name} is playing.`);
  else if (view.phase === "throw") say(`${me.name}, throw ${s.phase === 1 ? "one more die: it was a double" : "the dice"}.`);
  else if (view.phase === "shoot") say(`${me.name}, you have ${s.shots} shot${s.shots > 1 ? "s" : ""}.`);
  else if (view.complete === 1) say(view.undo ? "Validate, or undo." : "No man can move: validate to go on.");
  else if (view.complete === 2) say("Only this soldier can use the other die: move him on.");
  else say(view.undo ? "Now move with the other die." : `${me.name}, move a man.`);
  buttons(); hints();
}
// ---------------------------------------------------------------- a game on a real board
// The men are put anywhere, or moved by the rules; the turn, the dice and the wheel are given
const free = () => !!view?.real && $("free").checked;
let picked = [0, 0], pickedAt = null, plan = null;       // the dice pressed so far; the position they are for, before the throw
function sayReal(me, s) {
  if (free()) say(view.phase === "play" ? `${me.name} to move.` : `Put the men in place, then choose the turn and the ${view.phase === "shoot" ? "shots" : "dice"}.`);
  else if (view.phase === "throw") say(`${me.name}: which ${s.phase === 1 ? "extra die" : "dice"}?`);
  else if (view.phase === "shoot") say(`${me.name} shoots: click one of the two squares hit.`);
  else if (view.complete === 1) say(view.done ? "Validate, or undo." : "No man can move: validate to go on.");
  else say(view.done ? "Now the other die." : `${me.name}: move a man, or play the best move.`);
}
function turn(more) {
  const s = view.state, now = { player: s.player, phase: "throw", one: s.phase === 1 || s.phase === 2 && !s.d2, shots: s.shots || 1, extra: !!s.extra, order: view.order };
  return act("turn", { ...now, ...more });
}
function realPanel(on) {
  $("real").classList.toggle("hide", !view?.real); if (!view?.real) return;
  const s = view.state, over = view.phase === "over", one = s.phase === 1 || s.phase === 2 && !s.d2, off = !on || over || view.done > 0;
  $("turns").replaceChildren(...view.order.map(p => { const b = document.createElement("button"); b.textContent = FAMILIES[p].name.split(" ")[0]; b.style.setProperty("--c", FAMILIES[p].css); b.classList.toggle("on", p === s.player && !over); b.disabled = off; b.onclick = () => turn({ player: p, one: false }); return b; }));
  const k = view.order.indexOf(0), from = [...view.order.slice(k), ...view.order.slice(0, k)]; $("order").value = from.join(); $("order").disabled = off;
  for (const b of $("phases").children) { b.disabled = off; b.classList.toggle("on", !over && b.dataset.phase === (view.phase === "shoot" ? "shoot" : one ? "one" : "two")); }
  // Lit: the dice of this throw, or the first one just pressed. Back to before the dice (undo, another turn...), none is
  const before = view.phase === "throw" ? view.position : null; picked = view.phase === "play" ? [...view.dice, 0].slice(0, 2) : before !== null && before === pickedAt ? picked : [0, 0]; pickedAt = before;
  for (const line of document.querySelectorAll("#real [data-die]")) { const d = +line.dataset.die; line.classList.toggle("hide", view.phase === "shoot" || over || one && d === 1); for (const b of line.lastElementChild.children) { b.disabled = off; b.classList.toggle("on", picked[d] === +b.textContent); } }
  $("shots").classList.toggle("hide", view.phase !== "shoot"); for (const b of document.querySelectorAll("[data-shots]")) { b.disabled = off; b.classList.toggle("on", s.shots === +b.dataset.shots); } $("extra").checked = !!s.extra; $("extra").disabled = off;
  $("follow").classList.toggle("hide", view.phase !== "play"); $("follow").disabled = !on || !ready(); $("reset").disabled = !on || view.done > 0; $("return").classList.toggle("hide", !view.left); $("return").disabled = !on;
  const man = m => `${m.gf ? "godfather" : "soldier"} from ${m.origin === BASE ? "the base" : m.origin} to ${m.to}`;
  $("plan").textContent = view.phase === "throw" ? (picked.some(x => x) ? "Now the other die." : `Before the ${one ? "extra die" : "dice"}: choose ${one ? "it" : "them"} to see the best move.`) : view.phase !== "play" ? "" : ready() ? "Best move: " + (plan.moves.map(man).join(", then ") || "no man can move") : analystPicker?.value.kind === "off" ? "Choose an analysis AI to see the best move." : "Looking for the best move…";
}
const ready = () => plan && view?.phase === "play" && plan.position === view.position;
for (const line of document.querySelectorAll("#real [data-die]")) for (let v = 1; v <= 6; v++) { const b = document.createElement("button"); b.textContent = v; b.setAttribute("aria-label", `Die ${+line.dataset.die + 1}: ${v}`); line.lastElementChild.append(b);
  // The dice count once both are chosen. Then another number changes one die, and the same number again takes the throw back
  b.onclick = () => { const s = view.state, d = +line.dataset.die, one = s.phase === 1 || s.phase === 2 && !s.d2, had = view.phase === "play"; if (had && picked[d] === v) return turn({ phase: "throw" }); picked[d] = picked[d] === v ? 0 : v; const all = picked.slice(0, one ? 1 : 2); if (all.every(x => x)) turn({ phase: "play", dice: all }); else buttons(); }; }
for (const o of ["0,1,2,3", "0,1,3,2", "0,2,1,3", "0,2,3,1", "0,3,1,2", "0,3,2,1"]) $("order").append(new Option(o.split(",").map(p => FAMILIES[p].name.split(" ")[0]).join(" → "), o));
$("order").onchange = e => { const s = view.state; turn({ order: e.target.value.split(",").map(Number), phase: view.phase, dice: view.phase === "play" ? view.dice : [], one: s.phase === 1 || s.phase === 2 && !s.d2 }); };
$("phases").onclick = e => { const p = e.target.dataset.phase; if (!p) return; picked = [0, 0]; if (p === "shoot") turn({ phase: "shoot", shots: 1, extra: false }); else turn({ phase: "throw", one: p === "one" }); };
for (const b of document.querySelectorAll("[data-shots]")) b.onclick = () => turn({ phase: "shoot", shots: +b.dataset.shots });
$("extra").onchange = e => turn({ phase: "shoot", extra: e.target.checked });
$("free").checked = localStorage.getItem("free") !== "no"; $("free").onchange = e => { localStorage.setItem("free", e.target.checked ? "yes" : "no"); if (view && !busy) show(); };
$("follow").onclick = () => { if (ready()) act("follow", { position: view.position }); }; $("reset").onclick = () => { picked = [0, 0]; act("reset"); };
$("return").onclick = async () => { if (busy || review) return; try { await begin(await post("return")); } catch (e) { say(e.message, true); } };
async function real() { if (review || busy && view) return; try { await begin(await post("real")); } catch (e) { say(e.message, true); } }
$("over").onclick = real;
function buttons() {
  $("finish").disabled = !view;
  const h = view?.human && !busy && !review, p = view?.phase, turn = view?.human;
  realPanel(h); $("over").parentElement.classList.toggle("hide", !!view?.real); $("over").disabled = busy || !!review || view?.done > 0;
  $("best").classList.toggle("hide", !better && !review && !ready()); $("best").textContent = review ? view?.real ? "Put the men back" : "Back to the game" : "Show best move";
  $("throw").classList.toggle("hide", view?.real || turn && p !== "throw"); $("undo").classList.toggle("hide", !turn && !view?.real || p !== "play" && !view?.real); $("validate").classList.toggle("hide", !turn || p !== "play" || free() && !view.done);
  $("back").parentElement.classList.toggle("hide", !turn || p !== "shoot" || view?.real);
  $("throw").disabled = !(h && p === "throw"); $("undo").disabled = !((h || view?.real && !busy && !review) && view.undo); $("validate").disabled = !(h && view.complete === 1); $("back").disabled = $("fwd").disabled = !(h && p === "shoot");
}
const movesOf = m => (m.place === "base" || m.place.startsWith("sq")) && m.player === view.state.player ? view.moves.filter(x => !!x.gf === m.gf && (x.origin === BASE ? "base" : `sq:${x.origin}`) === m.place) : [];
function hints() { for (const m of men) { m.halo.visible = !busy && !review && !free() && view.human && view.phase === "play" && movesOf(m).length > 0; m.halo.position.set(m.body.position.x, 0.02, m.body.position.z); } }
function clearHints() { halos.forEach(h => h.visible = false); light([], "#fff", 0); }

// ---------------------------------------------------------------- mouse
const ray = new THREE.Raycaster(), ground = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), lifted = new THREE.Plane(new THREE.Vector3(0, 1, 0), -0.5);
function aim(e) { const r = renderer.domElement.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2), camera); }
function squareUnder() { const p = ray.ray.intersectPlane(ground, new THREE.Vector3()); if (!p) return -1; const d = Math.hypot(p.x, p.z); return d < 4.6 || d > 7.5 ? -1 : Math.floor(((Math.atan2(p.z, p.x) / STEP) % 28 + 28) % 28); }
// The man seen under the mouse; if there is none, the one whose surroundings are touched
function pick(list) {
  const seen = ray.intersectObjects(list.map(m => m.body), true).find(h => !h.object.userData.man); let o = seen?.object;
  while (o && !o.userData.man) o = o.parent;
  return (o ?? ray.intersectObjects(list.map(m => m.grip), false)[0]?.object)?.userData.man;
}
const manUnder = () => pick(free() ? men : men.filter(m => movesOf(m).length));
// Where a man is let go on a real board: a square, its jail towards the centre, a base, or beside the board
function placeUnder() {
  const p = ray.ray.intersectPlane(ground, new THREE.Vector3()); if (!p) return null; const d = Math.hypot(p.x, p.z), i = squareUnder();
  if (Math.max(Math.abs(p.x), Math.abs(p.z)) > HALF * U) return "dead"; if (i >= 0 && d <= 7.1) return (d < 5.6 ? "host:" : "sq:") + i; return d > 7.1 ? "base" : null;
}
let targets = [];
renderer.domElement.addEventListener("pointerdown", e => {
  if (e.button || busy || review) return; aim(e);
  if (view?.real && !free() && view.phase === "shoot") { const s = squareUnder(); if (s >= 0) act("shoot", { wheel: s }); return; }
  if (!free() && (!view?.human || view.phase !== "play")) return; const m = manUnder(); if (!m) return;
  if (free() && view.done) { say("Validate this move or undo it first.", true); return; }
  held = m; held.free = free(); targets = held.free ? [] : movesOf(m); clearHints(); m.halo.visible = false; light(targets.map(x => x.to), "#ffffff", 0.5); renderer.domElement.setPointerCapture(e.pointerId); drag(e);
});
function drag(e) { aim(e); const p = ray.ray.intersectPlane(lifted, new THREE.Vector3()); if (p) held.body.position.set(p.x, 0.5, p.z); const s = squareUnder(); if (held.free) { const to = placeUnder()?.split(":")[1]; light(to ? [+to] : [], "#ffffff", 0.5); return; } squares.forEach((q, i) => { if (q.visible) q.material.opacity = i === s ? 0.8 : 0.5; }); }
renderer.domElement.addEventListener("pointermove", e => { if (held) return drag(e); if (busy || review || !view?.human && !free()) return; aim(e); const aiming = view.real && !free() && view.phase === "shoot"; renderer.domElement.style.cursor = (view.phase === "play" || free()) && manUnder() ? "grab" : "default"; if (aiming) { const s = squareUnder(); light(s >= 0 ? [s, (s + 14) % 28] : [], "#ff2a12", 0.45); } });
function drop(e) {
  if (!held) return; const m = held; held = null; aim(e); light([], "#fff", 0); const s = squareUnder(), move = e.type === "pointerup" && targets.find(x => x.to === s);
  if (m.free) { const to = e.type === "pointerup" ? placeUnder() : null; if (!to || to === m.place) glide(m, 200, 0.2); else { dropped = m; act("put", { player: m.player, gf: m.gf, from: m.place, to }); } return; }
  if (!move) { glide(m, 200, 0.2).then(hints); return; }
  dropped = m; act("move", { origin: move.origin, to: move.to, gf: move.gf });
}
renderer.domElement.addEventListener("pointerup", drop); renderer.domElement.addEventListener("pointercancel", drop);

$("throw").onclick = () => act("throw"); $("undo").onclick = () => act("undo"); $("validate").onclick = () => act("validate");
$("best").onclick = showBest;
$("fwd").onclick = () => act("shoot", { backward: false }); $("back").onclick = () => act("shoot", { backward: true });
$("pause").onclick = () => { paused = !paused; $("pause").textContent = paused ? "Let the AIs play" : "Pause the AIs"; if (!busy) { show(); if (!paused && !view.human) schedule(); } };
$("speed").oninput = e => { speed = [0.5, 0.75, 1, 2, 5][e.target.value]; }; $("tilt").oninput = e => { tilt = +e.target.value; localStorage.setItem("tilt", tilt); resize(); }; $("sound").onchange = e => setSound(e.target.checked);
addEventListener("keydown", e => {
  if ($("setup").open || $("tune").open || /SELECT|INPUT|BUTTON/.test(e.target.tagName)) return;
  if (e.key === " ") { e.preventDefault(); [$("throw"), $("validate"), $("fwd")].find(b => !b.disabled && b.offsetParent)?.click(); } if (e.key === "u" || e.key === "z") $("undo").click();
});

// ---------------------------------------------------------------- choosing and tuning the AIs
let known = null, pickers = [], analystPicker = null;
const tidy = n => n.replace(/^net-/, "").replaceAll("_", " ");
const label = q => ({ off: "Off", human: "Person", analysis: "The analysis AI", net: "Network " + tidy(q.net ?? ""), mcts: `Network ${tidy(q.net ?? "")} + search`, deep: `Network ${tidy(q.net ?? "")} + search + games`, mc: "Monte Carlo, " + tidy(q.heuristic ?? ""), heuristic: "Hand-made, " + tidy(q.heuristic ?? "") })[q.kind];
const defaults = { limit: { type: "time", value: 2 }, threads: 2, memory: 1024 };
// A list of AIs with a button for its settings. what: "seat" or "analysis"
function picker(q, what, onchange) {
  const element = document.createElement("div"), select = document.createElement("select"), gear = document.createElement("button"); element.className = "pick"; gear.type = "button"; gear.textContent = "⚙"; gear.title = "Time or simulations, CPU threads, memory"; gear.setAttribute("aria-label", gear.title);
  let current = q, kept = {};
  const key = x => JSON.stringify([x.kind, x.net ?? x.heuristic ?? ""]), entries = new Map();
  const add = (to, x) => { entries.set(key(x), x); to.append(new Option(label(x), key(x))); };
  const group = (title, list) => { const g = document.createElement("optgroup"); g.label = title; list.forEach(x => add(g, x)); select.append(g); };
  if (what === "analysis") add(select, { kind: "off" }); else { add(select, { kind: "human" }); add(select, { kind: "analysis" }); }
  group("Network alone", known.networks.map(net => ({ kind: "net", net }))); group("Network + search (MCTS)", known.networks.map(net => ({ kind: "mcts", net }))); if (what === "analysis") group("Search, then games played to the end", known.networks.map(net => ({ kind: "deep", net })));
  group("Monte Carlo, games played by", known.heuristics.map(heuristic => ({ kind: "mc", heuristic }))); if (what === "seat") group("Hand-made, no simulation", known.heuristics.map(heuristic => ({ kind: "heuristic", heuristic })));
  const refresh = () => { select.value = key(current); select.title = label(current); gear.classList.toggle("hide", !(current.kind === "analysis" ? analystPicker?.value : current)?.limit); };
  const change = x => { current = x; if (x.limit) kept = { limit: x.limit, threads: x.threads, memory: x.memory }; refresh(); if (what === "analysis") for (const k of [...setup, ...pickers]) k.refresh(); onchange?.(x); };
  select.onchange = () => { const x = entries.get(select.value); change(["mcts", "mc"].includes(x.kind) ? { ...x, ...defaults, ...kept } : { ...x }); };
  // A player given to the analysis AI has its settings: the same button as beside the analysis AI
  const tuning = () => tune(current, what).then(x => x && change(x));
  gear.onclick = () => current.kind === "analysis" ? analystPicker.tuning() : tuning();
  element.append(select, gear); refresh();
  return { element, select, refresh, tuning, get value() { return current; }, set(x) { if (JSON.stringify(x) === JSON.stringify(current) || document.activeElement === select) return; current = x; if (x.limit) kept = { limit: x.limit, threads: x.threads, memory: x.memory }; refresh(); } };
}
function tune(q, what) {
  const d = $("tune"), mc = q.kind === "mc"; $("tune-title").textContent = label(q); $("limit").value = q.limit.value; $("unit").value = q.limit.type; $("threads").max = known.threads; $("threads").value = q.threads; $("threads-out").value = q.threads; $("memory").value = q.memory; $("memory").max = known.memory;
  $("threads").oninput = () => { $("threads-out").value = $("threads").value; }; $("memory-field").classList.toggle("hide", mc);
  $("limit-label").textContent = what === "analysis" ? "When it plays" : "Thinks for";
  $("tune-note").textContent = (what === "analysis" ? "The first line is for the players given to the analysis AI. The analysis of the position itself never stops by time. " : "") + (mc ? "Monte Carlo keeps only totals: it needs no memory to speak of. More threads give more games." : "The search stops when its memory is full. Most of its work is on the graphics card: threads help little.");
  d.returnValue = ""; d.showModal();
  return new Promise(done => { d.onclose = () => done(d.returnValue === "ok" ? { ...q, limit: { type: $("unit").value, value: +$("limit").value }, threads: +$("threads").value, memory: +$("memory").value } : null); });
}

// The estimates arrive all the time; they are shown once the men have finished moving
const short = n => n < 1e4 ? String(n) : n < 1e6 ? `${(n / 1e3).toFixed(n < 1e5 ? 1 : 0)}k` : `${(n / 1e6).toFixed(2)}M`;
let better = false, verdict = null;      // better: the analysis AI would have played something else
// A cost shown in red, and which makes the dog laugh: a tenth of the player's chance before the mistake (after the
// best play), but at least 1% and at most 2.5%
const big = v => Math.min(0.025, Math.max(0.01, (v.before ?? 1) / 10));
// The dog laughs once at each move which costs that much, when the cost has stayed above for a second:
// the first measures jump about
let laughed = null, since = 0;
function mock(v) {
  if (v?.kind !== "other" || v.cost <= big(v) || (v.margin ?? 0) >= v.cost) { since = 0; return; }
  since ||= performance.now();
  if (v.move !== laughed && performance.now() - since > 1000) { laughed = v.move; laugh(); }
}
function judge(v) {
  mock(v);
  const now = JSON.stringify(v ?? null); if (now === verdict) return; verdict = now;
  better = !!v && !["only", "best"].includes(v.kind); const e = $("verdict"), c = v?.cost, none = c < 0.0005;
  e.className = !v || v.kind === "error" ? "hide" : v.kind === "best" || none ? "good" : v.kind === "other" ? (c > big(v) ? "big" : "small") : "";
  e.textContent = !v ? "" : { only: "The only possible move", best: "✓ Best move played", judging: "Another move was preferred: measuring the cost…", error: "", other: none ? "✓ As good as the best move" : `Suboptimal move, cost ${(100 * c).toFixed(1)}%${v.margin ? ` (±${(100 * v.margin).toFixed(1)})` : ""} winning chances` }[v.kind];
  buttons();
}
// A turn here is one of each player's. left: turns of a single player before the end, for the analysis AI
function showLength(left) {
  const n = left / 4; if (view?.real && left != null && view.phase !== "over") { $("length").textContent = n < 1 ? "Less than one turn left" : `About ${Math.round(n)} turn${Math.round(n) > 1 ? "s" : ""} left`; return; }
  if (!view?.turns) { $("length").textContent = ""; return; }
  const now = Math.ceil(view.turns / 4);
  $("length").textContent = view.phase === "over" ? `Game over in ${now} turn${now > 1 ? "s" : ""}` : `Turn ${now}` + (left == null ? "" : n < 1 ? " · less than one turn left" : ` · about ${Math.round(n)} turn${Math.round(n) > 1 ? "s" : ""} left`);
}
async function estimates() {
  try {
    const { estimate: a, analysis, verdict: v, best: p } = await post("estimate"); judge(v); if (JSON.stringify(p) !== JSON.stringify(plan)) { plan = p; if (view?.real) buttons(); } const rows = [...$("players").children];
    if (!busy && (analysis === "off" || !view || view.phase === "over")) showLength(null);
    else if (a && view && !busy && a.position === view.position) showLength(a.left);
    if (analysis === "off") { $("thinking").textContent = "Choose an AI to see each player’s chances."; rows.forEach(e => { e.querySelector(".bar").classList.add("hide"); e.querySelector(".chance").textContent = ""; }); }
    else if (view?.phase === "over") { $("thinking").textContent = ""; rows.forEach(e => put(e, view.state.winner === 4 ? 0.25 : +(view.state.winner === +e.dataset.player))); }
    else if (a && view && !busy && a.position === view.position) {
      if (a.error) $("thinking").textContent = "Stopped: " + a.error;
      else {
        rows.forEach(e => put(e, a.chances[+e.dataset.player]));
        $("thinking").textContent = !a.simulations ? "The network’s first impression" : `${short(a.simulations)} simulations` + (a.games ? ` · ${short(a.games)} games` : "") + (a.margin ? ` · ±${(100 * a.margin).toFixed(1)}` : "") + (a.memory ? ` · ${a.memory < 10 ? a.memory.toFixed(1) : a.memory.toFixed(0)} MB` : "") + (a.stopped === "memory" ? " · memory full" : a.running ? "" : " · finished");
      }
    }
  } catch {}
  setTimeout(estimates, 200);
}
function put(e, c) { const b = e.querySelector(".bar"); b.classList.remove("hide"); b.firstChild.style.width = `${100 * c}%`; e.querySelector(".chance").textContent = `${(100 * c).toFixed(1)}%`; }

async function begin(v) {
  round++; view = v; busy = true; dropped = held = null; judge(null); if (review) { review.close(); await review.done; } busy = false; poseDice(v.dice); $("log").replaceChildren(); showDice([]); light([], "#fff", 0); await settle(v.state, 500); show(); if (!view.human && view.phase !== "over") schedule();
}
const setup = [];
$("new").onclick = () => $("setup").showModal();
// The page starts afresh, with an empty table
async function finish() {
  round++; busy = true;
  try { await post("end"); } catch (e) { if (!["no game", "another game has started"].includes(e.message)) { busy = false; show(); say(e.message, true); if (!view.human) schedule(); return; } }
  sessionStorage.setItem("ended", "1"); location.reload();
}
$("finish").onclick = () => { if (view.phase === "over") finish(); else { $("leave").returnValue = ""; $("leave").showModal(); } };
$("leave").onclose = () => { if ($("leave").returnValue === "ok") finish(); };
$("setup").onclose = async () => {
  if ($("setup").returnValue === "real") { real(); return; }
  if ($("setup").returnValue !== "ok") return; const seats = setup.map(p => p.value); localStorage.setItem("seats", JSON.stringify(seats));
  try { await begin(await post("new", { seats, order: $("shuffle").checked ? null : [0, 1, 2, 3] })); } catch (e) { say(e.message, true); }
};

// At rest, a few pictures a second are enough, and the shadows stay as they are
function frame(now) {
  const moving = tweens.size > 0 || held || dropped, shining = halos.some(h => h.visible);
  if (!moving && rest && now - drawn < (shining ? 40 : 200)) return;
  lamp.shadow.needsUpdate = moving || !rest || now - drawn > 190; rest = !moving; drawn = now;
  for (const t of [...tweens]) t.run(now); const k = 0.55 + 0.35 * Math.sin(now / 260); for (const h of halos) if (h.visible) h.material.opacity = k; renderer.render(scene, camera);
}

async function main() {
  await loadModels(); build(); resize(); renderer.setAnimationLoop(frame);
  known = await post("players");
  const best = known.networks.length ? { kind: "net", net: known.networks[0] } : { kind: "heuristic", heuristic: "careful_tree" };
  const there = q => q && (!q.net || known.networks.includes(q.net)) && (!q.heuristic || known.heuristics.includes(q.heuristic)), stored = k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } };
  let last = stored("seats"); if (!Array.isArray(last) || last.length !== 4 || !last.every(q => q?.kind && there(q))) last = [{ kind: "human" }, best, best, best];
  FAMILIES.forEach((f, p) => { const d = document.createElement("div"), i = document.createElement("i"), n = document.createElement("span"), k = picker(last[p], "seat"); d.className = "seat"; i.style.background = f.css; n.textContent = f.name; k.select.setAttribute("aria-label", f.name); d.append(i, n, k.element); $("seats").append(d); setup.push(k); });
  for (let p = 0; p < 4; p++) {
    const e = document.createElement("div"), bar = document.createElement("div"), info = document.createElement("div"), slot = document.createElement("div"), chance = document.createElement("span"); e.className = "player"; bar.className = "bar hide"; bar.append(document.createElement("span")); info.className = "info"; slot.className = "slot"; slot.style.gridColumn = "1/4"; chance.className = "chance";
    e.append(document.createElement("i"), document.createElement("b"), chance, bar, info, slot); $("players").append(e);
    const k = picker(last[p], "seat", async player => { if (!view) return; try { const v = await post("seat", { seat: p, player }); view.seats = v.seats; if (!busy) { view = { ...v, steps: [] }; show(); if (!view.human) schedule(); } } catch (x) { say(x.message, true); } }); k.select.setAttribute("aria-label", `Who plays ${FAMILIES[p].name}`); pickers.push(k);
  }
  const wanted = known.playing && known.analysis.kind !== "off" ? known.analysis : there(stored("analysis")) ? stored("analysis") : best.kind === "net" ? best : { kind: "off" };
  const analyse = async player => { localStorage.setItem("analysis", JSON.stringify(player)); try { await post("analysis", { player }); } catch (x) { say(x.message, true); } };
  analystPicker = picker(wanted, "analysis", analyse); analystPicker.select.setAttribute("aria-label", "Analysis AI"); $("analyst").append(analystPicker.element); for (const k of [...setup, ...pickers]) k.refresh(); await analyse(wanted); estimates();
  busy = false; buttons(); say("Welcome to Chicago.");
  if (known.playing) await begin(await post("state")); else if (sessionStorage.getItem("ended")) say("The game has ended.");
  else $("setup").showModal();
  sessionStorage.removeItem("ended");
}
main().catch(e => { console.error(e); say(`Something went wrong: ${e.message}`, true); });

// For the tests
window.vengeance = { men, get view() { return view; }, get busy() { return busy; }, squares, act,
  polar, screen(x, y, z) { const v = new THREE.Vector3(x, y, z).project(camera), r = renderer.domElement.getBoundingClientRect(); return [r.left + (v.x + 1) / 2 * r.width, r.top + (1 - v.y) / 2 * r.height]; },
  square(i) { const [x, z] = polar(620, middle(i)); return this.screen(x, 0, z); }, man(m) { const p = m.body.position; return this.screen(p.x, m.gf ? 1.3 : 0.88, p.z); }, movesOf,
  under(x, y, list) { aim({ clientX: x, clientY: y }); return pick(list); }, placeOf };
