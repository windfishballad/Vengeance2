// The men, the cars and what lies on the table, made here piece by piece, or GLB files if models.json names some.
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { FAMILIES } from "./families.js";

const V = (x, y) => new THREE.Vector2(x, y);
function part(g, { at = [0, 0, 0], turn = [0, 0, 0], size = [1, 1, 1] } = {}) {
  g = g.index ? g.toNonIndexed() : g;
  g.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(...at), new THREE.Quaternion().setFromEuler(new THREE.Euler(...turn)), new THREE.Vector3(...size)));
  return g;
}
const lathe = (pts, n = 24, from = 0, length = 2 * Math.PI) => new THREE.LatheGeometry(pts.map(p => V(...p)), n, from, length);
const cyl = (a, b, h, n = 24) => new THREE.CylinderGeometry(a, b, h, n);
const ball = (r, n = 18) => new THREE.SphereGeometry(r, n, Math.ceil(n * 0.7));
const box = (x, y, z) => new THREE.BoxGeometry(x, y, z);
const ringOf = (r, tube, n = 32, arc = 2 * Math.PI) => new THREE.TorusGeometry(r, tube, 8, n, arc);
// A profile turned on a lathe, its corners made round
const turned = (pts, n = 32, k = 28, from, length) => lathe(new THREE.SplineCurve(pts.map(p => V(...p))).getPoints(Math.ceil(0.55 * k)).map(p => [Math.max(0, p.x), p.y]), Math.ceil(0.75 * n), from, length);
// Moves each point of a shape, before the light on it is worked out again
function bend(g, f) { const a = g.attributes.position, v = new THREE.Vector3(); for (let i = 0; i < a.count; i++) { v.fromBufferAttribute(a, i); f(v); a.setXYZ(i, v.x, v.y, v.z); } g.computeVertexNormals(); return g; }
// A box with round edges; keeps the six faces apart, for the dice
function rounded(x, y, z, r, n = 2) {
  const g = new THREE.BoxGeometry(x, y, z, 2 * n + 1, 2 * n + 1, 2 * n + 1), a = g.attributes.position, m = g.attributes.normal, uv = g.attributes.uv, size = [x / 2, y / 2, z / 2], v = [0, 0, 0], w = 2 * n + 1;
  r = Math.min(r, ...size);
  for (let i = 0; i < a.count; i++) {
    const d = [0, 0, 0];
    for (let k = 0; k < 3; k++) {                         // the lines of the grid all go to the edges
      const u = [a.getX(i), a.getY(i), a.getZ(i)][k] / size[k], s = Math.sign(u), q = Math.round((1 - Math.abs(u)) / 2 * w), inner = size[k] - r;
      const angle = q > n ? 0 : Math.PI / 4 * (1 - q / n); v[k] = q > n ? u * inner : s * inner; d[k] = q > n ? 0 : s * Math.tan(angle);
    }
    const face = [m.getX(i), m.getY(i), m.getZ(i)].findIndex(q => Math.abs(q) > 0.5); d[face] = Math.sign([m.getX(i), m.getY(i), m.getZ(i)][face]);
    // The picture of a face stays where it was, though the lines of the grid have moved (for a cube)
    for (const k of [0, 1]) { const at = 2 * (k ? uv.getY(i) : uv.getX(i)) - 1, q = Math.round((1 - Math.abs(at)) / 2 * w), e = Math.sin(Math.PI / 4 * (1 - q / n)), to = 0.5 + 0.5 * Math.sign(at) * (1 - r / size[0] + r / size[0] * e / Math.SQRT1_2); k ? uv.setY(i, to) : uv.setX(i, to); }
    const l = Math.hypot(...d); a.setXYZ(i, ...v.map((c, k) => c + r * d[k] / l)); m.setXYZ(i, ...d.map(c => c / l));
  }
  return g;
}
// A round bar from a to b (points), with round ends; between: any shape along the y axis put there
function between(g, a, b) {
  const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), B.clone().sub(A).normalize());
  g = g.index ? g.toNonIndexed() : g; g.applyMatrix4(new THREE.Matrix4().compose(A.add(B).multiplyScalar(0.5), q, new THREE.Vector3(1, 1, 1))); return g;
}
const bar = (a, b, r, n = 10) => between(new THREE.CapsuleGeometry(r, Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]), 3, n), a, b);

const standard = (color, roughness, metalness = 0, more = {}) => new THREE.MeshStandardMaterial({ color, roughness, metalness, ...more });
const M = {
  black: standard(0x101013, 0.42), paint: new THREE.MeshPhysicalMaterial({ color: 0x0b0c10, roughness: 0.32, clearcoat: 1, clearcoatRoughness: 0.12 }),
  steel: standard(0x565b63, 0.32, 0.9), chrome: standard(0xd9dde2, 0.14, 1), brass: standard(0xc8973f, 0.28, 1), rubber: standard(0x17171a, 0.85), white: standard(0xe8e2d2, 0.6),
  wood: standard(0x6b3a1c, 0.5), leather: standard(0x6d2c1c, 0.55), skin: standard(0xe0ac86, 0.6), shirt: standard(0xf4f0e6, 0.7), cloth: standard(0x24252d, 0.85), coat: standard(0xd8cfb8, 0.75),
  ivory: standard(0xfffaf0, 0.55, 0, { emissive: 0xfff4e0, emissiveIntensity: 0.22 }), gold: standard(0xf2b632, 0.25, 0.85, { emissive: 0x8a5a00, emissiveIntensity: 0.35 }),
  red: standard(0xb3202a, 0.5), fur: standard(0x5a4332, 1), ember: standard(0xff5a1e, 0.8, 0, { emissive: 0xff3c00, emissiveIntensity: 2 }),
  lens: standard(0xfff1c4, 0.2, 0, { emissive: 0xffd98a, emissiveIntensity: 1.1 }), tail: standard(0xa01010, 0.3, 0, { emissive: 0x700808 }),
  glass: new THREE.MeshPhysicalMaterial({ color: 0xcfe4ea, roughness: 0.05, transparent: true, opacity: 0.22, side: THREE.DoubleSide }),
};
const shapes = {};
const shape = (name, make) => shapes[name] ??= make();
// parts: { material: [shapes] }. The same material gives one mesh. "player" is the colour of the family
function assemble(name, make, player) {
  const g = new THREE.Group(), all = shape(name, () => Object.entries(make()).map(([k, list]) => [k, mergeGeometries(list.map(x => { x = x.index ? x.toNonIndexed() : x; x.deleteAttribute("uv"); return x; }))]));
  for (const [k, geometry] of all) { const m = mesh(geometry, k === "player" ? player : M[k]); if (k === "glass") m.castShadow = false; g.add(m); }
  return g;
}

// A fedora: the brim down in front and up behind, the crown pinched in front, with a crease along the top
function fedora(x, y, z, k = 1) {
  const brim = bend(turned([[0.07, 0.012], [0.12, 0.006], [0.166, 0.008], [0.172, 0.014], [0.165, 0.02], [0.12, 0.016], [0.07, 0.022]], 44, 24), v => { const r = Math.hypot(v.x, v.z), e = Math.max(0, r - 0.08) / 0.09; v.y += e * e * (0.03 * (v.x / r) ** 2 - 0.022 * v.z / r); });
  const crown = bend(turned([[0.094, 0.01], [0.093, 0.045], [0.088, 0.085], [0.078, 0.108], [0.05, 0.116], [0.02, 0.114], [0, 0.113]], 44, 30), v => {
    const h = Math.max(0, v.y - 0.03) / 0.085, front = Math.max(0, v.z / 0.09);
    v.y -= 0.032 * h * h * Math.exp(-((v.x / 0.024) ** 2)) - 0.012 * h * front; v.x *= 1 - 0.34 * h * front; });
  const band = turned([[0.0945, 0.012], [0.0965, 0.014], [0.0955, 0.04], [0.0925, 0.042]], 40, 10), put = { at: [x, y, z], size: [k * 0.94, k, k * 1.1] };
  return { hat: [part(brim, put), part(crown, put)], band: [part(band, put)] };
}
// Head without a hat, chin at y, looking towards +z
function face(y, k = 1) {
  const at = (a, b, c) => [a * k, y + b * k, c * k];
  return { skin: [part(bend(ball(0.072, 24), v => { v.y *= 1.18; if (v.y < 0) { v.x *= 1 + 1.6 * v.y; v.z *= 1 + 0.6 * v.y; } }), { at: at(0, 0.08, 0), size: [k, k, k] }), part(new THREE.ConeGeometry(0.014, 0.034, 8), { at: at(0, 0.078, 0.074), turn: [-0.35, 0, 0], size: [k, k, k] }),
      ...[-1, 1].map(s => part(ball(0.018, 10), { at: at(0.07 * s, 0.078, 0), size: [0.5 * k, k, 0.8 * k] })), part(cyl(0.036, 0.042, 0.07, 14), { at: at(0, 0, -0.005), size: [k, k, k] })],
    eyes: [...[-1, 1].map(s => part(ball(0.0085, 8), { at: at(0.026 * s, 0.095, 0.064), size: [k, k, k] })), ...[-1, 1].map(s => part(rounded(0.03, 0.007, 0.01, 0.003, 1), { at: at(0.027 * s, 0.112, 0.064), turn: [0, 0.3 * s, 0.14 * s], size: [k, k, k] }))] };
}
// The gun with its round magazine, from the shoulder to the muzzle
function tommy(a, b) {
  const at = t => a.map((x, i) => x + (b[i] - x) * t), low = (p, d) => [p[0], p[1] - d, p[2]];
  return { steel: [bar(at(0.55), at(1), 0.0115), bar(at(0.92), at(0.99), 0.017), bar(at(0.3), at(0.62), 0.021), between(cyl(0.052, 0.052, 0.036, 26), low(at(0.55), 0.055), low(at(0.59), 0.055))],
    wood: [bar(at(0), at(0.26), 0.021), bar(low(at(0), 0.02), at(0.24), 0.017), bar(at(0.33), low(at(0.3), 0.07), 0.013), bar(low(at(0.68), 0.012), low(at(0.8), 0.012), 0.018)] };
}
const FOOT = r => part(turned([[0, 0], [r * 0.9, 0], [r, 0.012], [r, 0.034], [r * 0.97, 0.046], [r * 0.9, 0.05], [0, 0.05]], 48, 30));

function soldierShape() {                                // trench coat, fedora, gun
  const f = face(0.775), h = fedora(0, 0.878, 0, 1.02), gun = tommy([0.2, 0.46, 0.05], [-0.23, 0.56, 0.27]);
  const coat = bend(turned([[0.0, 0.15], [0.168, 0.15], [0.158, 0.24], [0.13, 0.38], [0.112, 0.465], [0.132, 0.56], [0.152, 0.655], [0.142, 0.71], [0.09, 0.752], [0.045, 0.775]], 64, 44), v => {
    const low = Math.max(0, 0.46 - v.y) / 0.31, a = Math.atan2(v.x, v.z), k = 1 + 0.07 * low * Math.cos(9 * a); v.x *= k; v.z *= 0.76 * k; });
  return { player: [FOOT(0.235), coat, ...h.hat,
      bar([-0.13, 0.69, 0], [-0.19, 0.55, 0.03], 0.042, 14), bar([-0.19, 0.55, 0.03], [-0.1, 0.52, 0.17], 0.036, 14), bar([0.13, 0.69, 0], [0.2, 0.54, -0.01], 0.042, 14), bar([0.2, 0.54, -0.01], [0.13, 0.475, 0.11], 0.036, 14),
      ...[-1, 1].map(s => part(rounded(0.05, 0.16, 0.014, 0.006, 2), { at: [0.045 * s, 0.665, 0.108], turn: [-0.18, 0.25 * s, -0.34 * s] })),              // lapels
      ...[-1, 1].map(s => part(rounded(0.06, 0.05, 0.05, 0.018, 2), { at: [0.05 * s, 0.77, 0.03], turn: [0, 0.6 * s, 0.3 * s] })),                          // collar turned up
      ...[-1, 1].map(s => part(rounded(0.075, 0.022, 0.07, 0.01, 2), { at: [0.115 * s, 0.735, 0], turn: [0, 0, -0.5 * s] }))],                               // shoulder straps
    skin: [...f.skin, part(ball(0.033, 12), { at: [-0.085, 0.522, 0.19] }), part(ball(0.033, 12), { at: [0.105, 0.468, 0.12] })],
    black: [...f.eyes, ...h.band, part(ringOf(0.115, 0.013, 44), { at: [0, 0.462, 0], turn: [Math.PI / 2, 0, 0], size: [1, 0.8, 1.4] }), part(rounded(0.02, 0.12, 0.012, 0.005, 1), { at: [0, 0.67, 0.112], turn: [-0.2, 0, 0] }),
      ...[-1, 1].map(s => part(rounded(0.066, 0.05, 0.13, 0.022, 3), { at: [0.06 * s, 0.072, 0.05], turn: [0, 0.15 * s, 0] })), ...[0.4, 0.33, 0.26].map((y, i) => part(ball(0.0085, 8), { at: [0.028, y, 0.1 + 0.011 * i] }))],
    cloth: [-1, 1].map(s => bar([0.06 * s, 0.09, 0.0], [0.055 * s, 0.24, 0], 0.045)),
    shirt: [part(new THREE.ConeGeometry(0.045, 0.12, 4), { at: [0, 0.695, 0.095], turn: [Math.PI, Math.PI / 4, 0], size: [1, 1, 0.45] })],
    brass: [part(rounded(0.034, 0.03, 0.01, 0.004, 1), { at: [0, 0.462, 0.1] })], ...gun };
}
function godfatherShape() {                              // a wide ivory hat, his coat on his shoulders, a cane and a cigar
  const f = face(0.9, 1.12), h = fedora(0, 1.03, 0, 1.42);
  const suit = bend(turned([[0, 0.36], [0.122, 0.36], [0.115, 0.46], [0.122, 0.58], [0.14, 0.72], [0.12, 0.8], [0.04, 0.86]], 40, 30), v => { v.z *= 0.8; });
  const coat = bend(turned([[0.192, 0.1], [0.186, 0.24], [0.17, 0.42], [0.168, 0.6], [0.192, 0.75], [0.17, 0.825], [0.1, 0.868], [0.06, 0.88]], 72, 44, 0.62, 2 * Math.PI - 1.24), v => {
    const low = Math.max(0, 0.7 - v.y) / 0.6, a = Math.atan2(v.x, v.z), k = 1 + 0.045 * low * Math.cos(10 * a); v.x *= k; v.z *= 0.84 * k; });
  return { player: [FOOT(0.215), coat, ...[-1, 1].map(s => bar([0.165 * s, 0.77, 0], [0.19 * s, 0.5, 0.045], 0.045, 14)),
      part(turned([[0.09, 0.012], [0.122, 0.014], [0.124, 0.03], [0.108, 0.052], [0.092, 0.056]], 48, 14), { at: [0, 1.03, 0], size: [1.33, 1.42, 1.56] })],   // the hat band, wide enough to be seen from above
    cloth: [suit, ...[-1, 1].map(s => bar([0.056 * s, 0.09, 0], [0.056 * s, 0.38, 0], 0.052, 14)), ...[-1, 1].map(s => part(rounded(0.045, 0.2, 0.014, 0.006, 2), { at: [0.05 * s, 0.72, 0.105], turn: [-0.08, 0.3 * s, -0.24 * s] }))],
    fur: [part(bend(ringOf(0.088, 0.034, 40, Math.PI * 1.5), v => { const k = 1 + 0.1 * Math.sin(37 * v.x + 51 * v.y) * Math.cos(43 * v.z + 29 * v.y); v.multiplyScalar(k); }), { at: [0, 0.865, -0.005], turn: [Math.PI / 2, 0, Math.PI * 0.75 + Math.PI] })],
    skin: [...f.skin, part(ball(0.036, 12), { at: [0.195, 0.475, 0.075] }), part(ball(0.036, 12), { at: [-0.19, 0.465, 0.06] })],
    black: [...f.eyes, part(rounded(0.05, 0.012, 0.014, 0.005, 1), { at: [0, 0.957, 0.082] }), bar([0.205, 0.06, 0.12], [0.205, 0.5, 0.09], 0.012),
      ...[-1, 1].map(s => part(rounded(0.07, 0.05, 0.14, 0.022, 3), { at: [0.056 * s, 0.072, 0.04] }))],
    ivory: h.hat,
    shirt: [part(new THREE.ConeGeometry(0.05, 0.2, 4), { at: [0, 0.755, 0.082], turn: [Math.PI, Math.PI / 4, 0], size: [1, 1, 0.5] }), part(rounded(0.034, 0.016, 0.008, 0.003, 1), { at: [0.072, 0.7, 0.108], turn: [0, 0.4, 0.1] })],
    red: [part(rounded(0.02, 0.17, 0.012, 0.005, 1), { at: [0, 0.74, 0.112] }), part(ball(0.017, 10), { at: [-0.075, 0.755, 0.107] })],
    brass: [part(ball(0.024, 14), { at: [0.205, 0.525, 0.088] }), ...[0, 1].flatMap(k => [-1, 1].map(s => part(ball(0.0085, 8), { at: [0.027 * s, 0.5 + 0.08 * k, 0.101] })))],
    wood: [bar([0.022, 0.938, 0.085], [0.05, 0.935, 0.16], 0.0115)], ember: [part(ball(0.0135, 10), { at: [0.053, 0.935, 0.167] })] };
}
function ringShape() {
  return { gold: [part(turned([[0.226, 0], [0.30, 0], [0.308, 0.04], [0.295, 0.09], [0.262, 0.1], [0.236, 0.09], [0.226, 0.04], [0.226, 0]], 64, 40))], black: [part(ringOf(0.264, 0.012, 64), { at: [0, 0.099, 0], turn: [Math.PI / 2, 0, 0] })] };
}
function gunmanShape() {                                 // sitting, shooting towards +x
  const f = face(0.8), h = fedora(0, 0.9, 0, 1.12), aside = list => list.map(g => part(g, { at: [0.01, 0, 0], turn: [0, Math.PI / 2, 0] })), gun = tommy([0.12, 0.66, 0.05], [0.72, 0.665, 0.01]);
  return { coat: [part(turned([[0, 0.3], [0.17, 0.3], [0.15, 0.42], [0.132, 0.52], [0.158, 0.67], [0.14, 0.74], [0.05, 0.8]], 40, 30), { size: [0.8, 1, 1] }), ...aside(h.hat),
      bar([0.02, 0.71, 0.15], [0.16, 0.58, 0.17], 0.042, 14), bar([0.16, 0.58, 0.17], [0.42, 0.62, 0.04], 0.036, 14), bar([0.02, 0.71, -0.13], [0.12, 0.57, -0.16], 0.042, 14), bar([0.12, 0.57, -0.16], [0.28, 0.6, 0.0], 0.036, 14)],
    skin: [...aside(f.skin), part(ball(0.036, 12), { at: [0.5, 0.635, 0.03] }), part(ball(0.036, 12), { at: [0.31, 0.605, 0.02] })], black: [...aside(f.eyes), ...aside(h.band)], shirt: [part(ball(0.05, 12), { at: [0.09, 0.73, 0.01], size: [0.7, 1.2, 0.8] })], red: [part(rounded(0.012, 0.13, 0.022, 0.005, 1), { at: [0.122, 0.68, 0.01], turn: [0, 0, 0.1] })], ...gun };
}

function carShape() {                                    // an open tourer, 3 long, front towards +z
  const sides = f => [-1, 1].flatMap(f), g = { paint: [], chrome: [], rubber: [], white: [], leather: [], black: [], lens: [], tail: [], glass: [], wood: [], brass: [] };
  g.paint.push(part(rounded(0.72, 0.1, 2.5, 0.04), { at: [0, 0.29, 0] }), part(bend(rounded(0.56, 0.36, 1.1, 0.15, 6), v => { v.x *= 1 - 0.13 * (v.z + 0.55); }), { at: [0, 0.54, 0.74] }),   // the bonnet gets narrower
    part(rounded(0.74, 0.4, 0.3, 0.13, 5), { at: [0, 0.55, 0.18] }), part(bend(rounded(0.84, 0.5, 0.62, 0.2, 6), v => { if (v.z < 0) v.y -= 0.35 * v.z * v.z * Math.sign(v.y); }), { at: [0, 0.53, -1.05] }),
    ...sides(s => [part(rounded(0.07, 0.36, 1.16, 0.034), { at: [0.39 * s, 0.53, -0.36] }), part(rounded(0.2, 0.035, 1.25, 0.015), { at: [0.5 * s, 0.24, 0.05] })]));
  g.leather.push(part(rounded(0.7, 0.1, 0.34, 0.05), { at: [0, 0.42, -0.62] }), part(rounded(0.7, 0.34, 0.12, 0.055), { at: [0, 0.6, -0.8], turn: [-0.15, 0, 0] }), part(rounded(0.7, 0.28, 0.1, 0.045), { at: [0, 0.58, -0.33], turn: [-0.1, 0, 0] }),
    ...sides(s => [part(rounded(0.09, 0.035, 1.1, 0.016), { at: [0.385 * s, 0.715, -0.36] })]));
  g.black.push(part(box(0.7, 0.02, 1.1), { at: [0, 0.345, -0.35] }), part(rounded(0.37, 0.38, 0.03, 0.01), { at: [0, 0.55, 1.325] }), ...sides(s => Array.from({ length: 9 }, (_, k) => part(box(0.012, 0.15, 0.022), { at: [s * (0.262 - 0.009 * k), 0.53, 0.42 + 0.075 * k], turn: [0, 0, 0] }))),
    ...sides(s => [-0.05, -0.62].map(z => part(box(0.006, 0.3, 0.012), { at: [0.427 * s, 0.53, z] }))));
  g.chrome.push(part(rounded(0.46, 0.5, 0.08, 0.035), { at: [0, 0.55, 1.29] }), ...Array.from({ length: 11 }, (_, k) => part(cyl(0.006, 0.006, 0.37, 6), { at: [-0.16 + 0.032 * k, 0.55, 1.343] })), part(ball(0.035, 12), { at: [0, 0.825, 1.29] }), bar([0, 0.84, 1.29], [0, 0.89, 1.25], 0.01),
    bar([-0.5, 0.31, 1.47], [0.5, 0.31, 1.47], 0.026), bar([-0.5, 0.39, 1.47], [0.5, 0.39, 1.47], 0.018), bar([-0.48, 0.34, -1.47], [0.48, 0.34, -1.47], 0.026), bar([-0.36, 0.66, 1.3], [0.36, 0.66, 1.3], 0.016),
    ...sides(s => [part(bend(ball(0.105, 22), v => { if (v.z > 0) v.z *= 0.25; }), { at: [0.33 * s, 0.67, 1.35] }), bar([0.37 * s, 0.72, 0.22], [0.36 * s, 1.0, 0.12], 0.013), bar([0.2 * s, 0.3, 1.3], [0.2 * s, 0.31, 1.46], 0.018), part(rounded(0.012, 0.018, 0.09, 0.005, 1), { at: [0.432 * s, 0.6, -0.16] }), part(rounded(0.012, 0.012, 1.0, 0.004, 1), { at: [0.27 * s, 0.6, 0.76], turn: [0, 0.075 * -s, 0] })]),
    bar([-0.36, 1.0, 0.12], [0.36, 1.0, 0.12], 0.013), bar([-0.37, 0.74, 0.215], [0.37, 0.74, 0.215], 0.013));
  g.glass.push(part(box(0.71, 0.27, 0.008), { at: [0, 0.87, 0.168], turn: [-0.355, 0, 0] }));
  g.black.push(part(ringOf(0.095, 0.011, 26), { at: [-0.18, 0.77, 0.0], turn: [-0.7, 0, 0] }), bar([-0.18, 0.77, 0.0], [-0.18, 0.68, 0.12], 0.011));
  for (const s of [-1, 1]) {
    g.lens.push(part(ball(0.088, 20), { at: [0.33 * s, 0.67, 1.36], size: [1, 1, 0.38] })); g.tail.push(part(ball(0.035, 12), { at: [0.4 * s, 0.52, -1.35] }));
    for (const z of [0.98, -0.9]) {
      const at = [0.5 * s, 0.27, z], turn = [0, Math.PI / 2, 0], out = 0.05 * s;
      g.rubber.push(part(ringOf(0.215, 0.058, 40), { at, turn, size: [1, 1, 1.05] })); g.white.push(part(ringOf(0.19, 0.022, 40), { at: [at[0] + out * 0.72, 0.27, z], turn, size: [1, 1, 0.6] }));
      for (let k = 0; k < 12; k++) { const a = k * Math.PI / 6; g.wood.push(bar([at[0], 0.27 + 0.05 * Math.cos(a), z + 0.05 * Math.sin(a)], [at[0], 0.27 + 0.16 * Math.cos(a), z + 0.16 * Math.sin(a)], 0.011, 6)); }
      g.chrome.push(part(cyl(0.05, 0.056, 0.1, 18), { at: [at[0] + out * 0.5, 0.27, z], turn: [0, 0, Math.PI / 2] }));
      g.paint.push(part(bend(new THREE.TorusGeometry(0.315, 0.1, 12, 34, Math.PI * 1.06), v => { const r = Math.hypot(v.x, v.y); if (r < 0.315) { const k = 0.315 / r; v.x *= k; v.y *= k; } v.z *= 1.25; const a = Math.atan2(v.y, v.x); if (z > 0 && a > 2) v.x -= 0.25 * (a - 2) ** 2; }), { at: [0.5 * s, 0.27, z], turn }));
    }
  }
  g.rubber.push(part(ringOf(0.19, 0.05, 36), { at: [0, 0.56, -1.41], turn: [0.14, 0, 0] })); g.paint.push(part(ball(0.17, 26), { at: [0, 0.56, -1.4], turn: [0.14, 0, 0], size: [1, 1, 0.25] })); g.chrome.push(part(ball(0.035, 12), { at: [0, 0.565, -1.445] }));
  g.white.push(part(rounded(0.24, 0.09, 0.012, 0.004, 1), { at: [0, 0.35, -1.5] })); g.brass.push(part(rounded(0.09, 0.05, 0.01, 0.004, 1), { at: [0, 0.73, 1.335] }));
  return g;
}
function hubShape() {
  const g = { paint: [part(rounded(6.4, 0.12, 0.62, 0.05), { at: [0, 0.16, 0] }), part(turned([[0, 0.08], [1.0, 0.08], [1.02, 0.14], [0.99, 0.26], [0.9, 0.29], [0.5, 0.3], [0, 0.3]], 72, 40))],
    brass: [part(ringOf(0.93, 0.022, 80), { at: [0, 0.285, 0], turn: [Math.PI / 2, 0, 0] }), part(ringOf(0.55, 0.014, 60), { at: [0, 0.305, 0], turn: [Math.PI / 2, 0, 0] }), part(turned([[0, 0.3], [0.36, 0.3], [0.37, 0.34], [0.28, 0.4], [0.2, 0.5], [0.24, 0.58], [0.22, 0.68], [0.12, 0.74], [0, 0.75]], 48, 40)),
      ...[-1, 1].map(s => part(rounded(5.9, 0.012, 0.022, 0.005, 1), { at: [0, 0.223, 0.25 * s] }))] };
  for (let k = 0; k < 16; k++) { const a = k * Math.PI / 8; g.brass.push(part(rounded(0.2, 0.012, 0.03, 0.005, 1), { at: [0.74 * Math.cos(a), 0.303, 0.74 * Math.sin(a)], turn: [0, -a, 0] })); }
  for (const s of [-1, 1]) for (let k = 0; k < 5; k++) g.brass.push(part(ball(0.032, 12), { at: [s * (1.25 + 0.36 * k), 0.222, 0], size: [1, 0.5, 1] }));
  return g;
}
function cageShape() {                                   // open above, to see who is inside
  const g = { steel: [], brass: [part(rounded(0.09, 0.08, 0.035, 0.01, 2), { at: [0, 0.3, 0.3] })] };
  for (const [y, r] of [[0.035, 0.026], [0.33, 0.015], [0.62, 0.024]]) g.steel.push(part(ringOf(0.27, r, 48), { at: [0, y, 0], turn: [Math.PI / 2, 0, 0] }));
  for (let k = 0; k < 14; k++) { const a = k * Math.PI / 7; g.steel.push(part(cyl(0.012, 0.012, 0.62, 8), { at: [0.27 * Math.cos(a), 0.32, 0.27 * Math.sin(a)] }), part(new THREE.ConeGeometry(0.02, 0.06, 8), { at: [0.27 * Math.cos(a), 0.66, 0.27 * Math.sin(a)] })); }
  g.steel.push(part(ringOf(0.026, 0.008, 16, Math.PI), { at: [0, 0.34, 0.3] }));
  return g;
}

// ---------------------------------------------------------------- beside the board
// An old desk lamp: brass foot and arm, green glass. Its middle is at the foot; the shade hangs towards +x
export function makeLamp() {
  const g = assemble("lamp", () => ({ brass: [part(turned([[0, 0], [0.95, 0], [1.0, 0.06], [0.93, 0.16], [0.6, 0.22], [0.3, 0.32], [0.16, 0.5], [0.1, 0.7]], 64, 44)), bar([0, 0.6, 0], [0, 3.6, 0], 0.075, 18), part(ball(0.15, 20), { at: [0, 2.0, 0] }), part(ball(0.13, 20), { at: [0, 3.65, 0] }),
      part(ringOf(1.15, 0.06, 40, Math.PI / 2), { at: [1.15, 3.65, 0], turn: [0, 0, Math.PI / 2] }), part(ball(0.17, 20), { at: [1.2, 4.83, 0] }), part(turned([[0, 5.02], [0.06, 5.0], [0.09, 4.94], [0.05, 4.88], [0.14, 4.8], [0.2, 4.76]], 24, 20), { at: [1.2, 0, 0] }),
      ...Array.from({ length: 16 }, (_, k) => part(ball(0.026, 8), { at: [0.72, 3.95 - 0.065 * k, 0.55] })), part(ball(0.06, 12), { at: [0.72, 2.9, 0.55] })] }));
  const dome = () => new THREE.SphereGeometry(1, 64, 24, 0, 2 * Math.PI, 0, Math.PI / 2), shade = new THREE.Mesh(dome(), new THREE.MeshPhysicalMaterial({ color: 0x0c6b43, roughness: 0.18, clearcoat: 1, clearcoatRoughness: 0.08, emissive: 0x0d7a48, emissiveIntensity: 0.5 }));
  shade.scale.set(0.92, 0.82, 1.9); shade.position.set(1.2, 4.0, 0); g.add(shade);
  const inside = new THREE.Mesh(dome(), new THREE.MeshStandardMaterial({ color: 0xfff6e0, emissive: 0xffd48a, emissiveIntensity: 1.6, side: THREE.BackSide })); inside.scale.set(0.89, 0.78, 1.86); inside.position.copy(shade.position); g.add(inside);
  const rim = new THREE.Mesh(ringOf(1, 0.03, 80), M.brass); rim.rotation.x = Math.PI / 2; rim.scale.set(0.92, 1.9, 1); rim.position.copy(shade.position); g.add(rim);
  const bulb = new THREE.Mesh(ball(0.26, 24), new THREE.MeshBasicMaterial({ color: 0xfff0c8 })); bulb.scale.z = 2; bulb.position.set(1.2, 4.12, 0); g.add(bulb);
  g.traverse(m => { m.castShadow = false; });              // the light of the scene comes from further up: see main.js
  return g;
}
// The wooden frame of the board, with brass corners. half: from the middle to the edge of the drawing
export function makeFrame(half, floor) {
  const h = 0.05 - floor, y = floor + h / 2, w = 0.17, g = new THREE.Group(), dark = new THREE.MeshPhysicalMaterial({ color: 0x24130b, roughness: 0.45, clearcoat: 0.6, clearcoatRoughness: 0.3 });
  for (const s of [-1, 1]) { const a = mesh(rounded(2 * half + 2 * w, h, w, 0.04), dark), b = mesh(rounded(w, h, 2 * half + 2 * w, 0.04), dark); a.position.set(0, y, s * (half + w / 2)); b.position.set(s * (half + w / 2), y, 0); g.add(a, b); }
  for (const a of [-1, 1]) for (const b of [-1, 1]) for (const [x, z] of [[0.75, w + 0.03], [w + 0.03, 0.75]]) { const m = mesh(rounded(x, h + 0.03, z, 0.03), M.brass); m.position.set(a * (half + w + 0.015 - x / 2), y, b * (half + w + 0.015 - z / 2)); g.add(m); }
  return g;
}
// A glass of whisky and a few cartridges
export function makeGlass() {
  const g = assemble("cartridges", () => { const p = { brass: [], steel: [] }; for (const [x, z, a] of [[0.2, 1.35, 0.4], [-0.25, 1.6, 2.1], [0.35, 1.85, -0.5]]) {
    const d = [Math.cos(a), 0, Math.sin(a)], at = t => [x + d[0] * t, 0.075, z + d[2] * t]; p.brass.push(between(cyl(0.07, 0.075, 0.3, 18), at(0), at(0.3)), between(cyl(0.085, 0.085, 0.025, 18), at(-0.02), at(0.0))); p.steel.push(between(new THREE.CapsuleGeometry(0.058, 0.09, 6, 14), at(0.28), at(0.37))); } return p; });
  const clear = new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.04, transparent: true, opacity: 0.2, side: THREE.DoubleSide, depthWrite: false }), wall = lathe([[0, 0.02], [0.5, 0.02], [0.53, 0.1], [0.56, 1.1], [0.52, 1.1], [0.49, 0.2], [0, 0.18]], 48);
  const drink = mesh(lathe([[0, 0.19], [0.485, 0.2], [0.505, 0.6], [0, 0.6]], 48), new THREE.MeshPhysicalMaterial({ color: 0xc46a12, roughness: 0.05, transparent: true, opacity: 0.82, emissive: 0x5a2400, emissiveIntensity: 0.5 }));
  g.add(drink); const outer = new THREE.Mesh(wall, clear); outer.castShadow = true; g.add(outer);
  const ice = new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.15, transparent: true, opacity: 0.4 });
  for (const [x, z, a] of [[-0.16, 0.08, 0.4], [0.17, -0.12, 1.1]]) { const m = new THREE.Mesh(rounded(0.27, 0.27, 0.27, 0.05), ice); m.position.set(x, 0.55, z); m.rotation.set(0.2, a, 0.15); g.add(m); }
  return g;
}

let table = {}; const files = {};
export async function loadModels() {
  table = await (await fetch("models.json")).json();
  const loader = new GLTFLoader();
  await Promise.all(["soldier", "godfather", "car"].filter(k => table[k]?.file).map(async k => {
    try { files[k] = (await loader.loadAsync("models/" + table[k].file)).scene; } catch (e) { console.error(`model ${table[k].file}: ${e}`); }
  }));
}
function fromFile(name, material) {
  if (!files[name]) return null;
  const o = files[name].clone(true), t = table[name], g = new THREE.Group();
  o.scale.setScalar(t.scale ?? 1); o.rotation.set(...(t.rotation ?? [0, 0, 0]).map(THREE.MathUtils.degToRad));
  o.traverse(m => { if (!m.isMesh) return; m.castShadow = m.receiveShadow = true; if (material && m.material.name === "player") m.material = material; });
  g.add(o); return g;
}
function mesh(geometry, material) { const m = new THREE.Mesh(geometry, material); m.castShadow = m.receiveShadow = true; return m; }

export function makeMan(player, godfather) {
  const material = new THREE.MeshPhysicalMaterial({ color: FAMILIES[player].man, roughness: 0.5, clearcoat: 0.25, clearcoatRoughness: 0.45, side: THREE.DoubleSide });
  const body = fromFile(godfather ? "godfather" : "soldier", material) ?? (godfather ? assemble("godfather", godfatherShape, material) : assemble("soldier", soldierShape, material));
  const g = new THREE.Group(); g.add(body);
  if (godfather) { body.scale.set(1.2, 1.25, 1.2); g.add(assemble("ring", ringShape)); }
  g.userData.material = material;
  return g;
}

// The arm with its two cars. At rotation 0, one of them shoots towards +x. Forward is clockwise.
export function makeWheel() {
  const wheel = assemble("hub", hubShape);
  for (const s of [0, Math.PI]) {
    const side = new THREE.Group(), car = fromFile("car") ?? assemble("car", carShape);
    car.position.set(3.55, 0.12, 0); side.add(car);
    const man = assemble("gunman", gunmanShape); man.position.set(3.62, 0.3, -0.12); side.add(man);
    const tip = new THREE.Shape([V(0, -0.2), V(0.62, 0), V(0, 0.2)]);
    const point = mesh(new THREE.ExtrudeGeometry(tip, { depth: 0.04, bevelEnabled: true, bevelSize: 0.015, bevelThickness: 0.015 }), M.brass); point.rotation.x = -Math.PI / 2; point.position.set(4.12, 0.2, 0); side.add(point);
    side.rotation.y = s; wheel.add(side);
  }
  return wheel;
}

export const makeCage = () => assemble("cage", cageShape);

// Dice: opposite faces add up to 7
const FACES = [2, 5, 1, 6, 3, 4], PIPS = { 1: [[0, 0]], 2: [[-1, -1], [1, 1]], 3: [[-1, -1], [0, 0], [1, 1]], 4: [[-1, -1], [1, 1], [-1, 1], [1, -1]],
  5: [[-1, -1], [1, 1], [-1, 1], [1, -1], [0, 0]], 6: [[-1, -1], [1, 1], [-1, 1], [1, -1], [-1, 0], [1, 0]] };
export function makeDie() {
  const m = FACES.map(n => {
    const c = document.createElement("canvas"); c.width = c.height = 128; const x = c.getContext("2d");
    x.fillStyle = "#1a1a1e"; x.fillRect(0, 0, 128, 128); x.strokeStyle = "#3c3c44"; x.lineWidth = 6; x.strokeRect(2, 2, 124, 124); x.fillStyle = "#f6f2e6";
    for (const [i, j] of PIPS[n]) { x.beginPath(); x.arc(64 + 33 * i, 64 + 33 * j, 13, 0, 7); x.fill(); }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
    return new THREE.MeshStandardMaterial({ map: t, roughness: 0.35, transparent: true });
  });
  const d = new THREE.Mesh(shape("die", () => rounded(0.62, 0.62, 0.62, 0.085, 4)), m); d.castShadow = true; return d;
}
const H = Math.PI / 2, UP = { 1: [0, 0, 0], 6: [Math.PI, 0, 0], 2: [0, 0, H], 5: [0, 0, -H], 3: [-H, 0, 0], 4: [H, 0, 0] };
export const dieUp = (n, yaw) => new THREE.Quaternion().setFromEuler(new THREE.Euler(0, yaw, 0)).multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(...UP[n])));
