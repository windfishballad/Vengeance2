// Short sounds made by the browser: no files
let ctx, on = true;
export const setSound = v => { on = v; };
function start() { if (!on) return null; try { ctx ??= new AudioContext(); if (ctx.state === "suspended") ctx.resume(); return ctx.state === "running" ? ctx : null; } catch { return null; } }
addEventListener("pointerdown", start, { once: true });
function noise(when, length, gain, tone, q = 0.8) {
  const c = start(); if (!c) return;
  const b = c.createBuffer(1, c.sampleRate * length, c.sampleRate), d = b.getChannelData(0);
  for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / d.length) ** 3;
  const s = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain(); s.buffer = b; f.type = "bandpass"; f.frequency.value = tone; f.Q.value = q; g.gain.value = gain;
  s.connect(f).connect(g).connect(c.destination); s.start(c.currentTime + when);
}
export const click = () => noise(0, 0.06, 0.5, 900);
export const diceSound = () => { for (let k = 0; k < 6; k++) noise(0.08 * k + 0.03 * Math.random(), 0.05, 0.4, 1800 + 900 * Math.random(), 2); };
export const gunfire = () => { for (let k = 0; k < 7; k++) noise(0.075 * k, 0.12, 0.9, 420 + 200 * Math.random(), 0.5); };
export const tick = () => noise(0, 0.03, 0.12, 2600, 3);
// A hoarse laugh, falling: the time of one mouth movement is 0.26 s (dog.js)
export const snicker = () => {
  const c = start(); if (!c) return;
  for (let k = 0; k < 9; k++) {
    const t = c.currentTime + 0.26 * k, o = c.createOscillator(), f = c.createBiquadFilter(), g = c.createGain(), high = 300 - 14 * (k % 5);
    o.type = "sawtooth"; o.frequency.setValueAtTime(high, t); o.frequency.exponentialRampToValueAtTime(high * 0.6, t + 0.14);
    f.type = "bandpass"; f.frequency.value = 850; f.Q.value = 1.5; g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.35, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.16);
    o.connect(f).connect(g).connect(c.destination); o.start(t); o.stop(t + 0.18); noise(0.26 * k, 0.09, 0.15, 1100, 1);
  }
};
