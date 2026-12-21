// Ashfall leaders in 3D: every leader is its own one-of-a-kind model, built from primitives in code and
// drawn in the comic style: three-step cel shading and a thick ink outline (an inverted hull).
// One shared WebGL canvas renders a leader into a slot, then the game copies it onto its own 2D canvas,
// so the rest of the game stays 2D. If WebGL is missing, window.Ashfall3D never sets ok and the game
// keeps drawing its flat figures.
import * as THREE from './vendor/three.module.min.js';

const MAXW = 1024, MAXH = 1024;
let R = null;
try {
  R = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true, powerPreference: 'low-power' });
  R.setPixelRatio(1); R.setSize(MAXW, MAXH, false); R.setScissorTest(true); R.autoClear = false;
  R.outputColorSpace = THREE.SRGBColorSpace;
} catch (e) { R = null; }

// ---- materials -------------------------------------------------------------------------------
const ramp = new THREE.DataTexture(new Uint8Array([80, 80, 80, 255, 170, 170, 170, 255, 255, 255, 255, 255]), 3, 1);
ramp.minFilter = ramp.magFilter = THREE.NearestFilter; ramp.needsUpdate = true;
const cache = new Map();
const memo = (k, f) => (cache.has(k) ? cache.get(k) : (cache.set(k, f()), cache.get(k)));
const toon = (c, e = 0) => memo(`t${c}/${e}`, () => new THREE.MeshToonMaterial({ color: c, gradientMap: ramp, emissive: e ? c : 0, emissiveIntensity: e }));
const glow = c => memo(`g${c}`, () => new THREE.MeshBasicMaterial({ color: c }));
const glass = (c, o = 0.4) => memo(`a${c}/${o}`, () => new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: o, depthWrite: false }));
const wire = c => memo(`w${c}`, () => new THREE.MeshBasicMaterial({ color: c, wireframe: true }));
const ink = w => memo(`i${w}`, () => {
  const m = new THREE.MeshBasicMaterial({ color: 0x17110d, side: THREE.BackSide });
  m.onBeforeCompile = s => { s.vertexShader = s.vertexShader.replace('#include <begin_vertex>', `vec3 transformed = position + normal * ${w.toFixed(4)};`); };
  return m;
});

// ---- geometry shortcuts ----------------------------------------------------------------------
const Sph = (r, a = 16, b = 12) => new THREE.SphereGeometry(r, a, b);
const Cyl = (rt, rb, h, n = 12) => new THREE.CylinderGeometry(rt, rb, h, n);
const Cone = (r, h, n = 10) => new THREE.ConeGeometry(r, h, n);
const Box = (w, h, d) => new THREE.BoxGeometry(w, h, d);
const Cap = (r, l, n = 10) => new THREE.CapsuleGeometry(r, l, 4, n);
const Tor = (r, t, arc = Math.PI * 2, n = 16) => new THREE.TorusGeometry(r, t, 6, n, arc);

// add a part with its ink hull; scl may be a number or [x, y, z]
function add(parent, geo, mat, pos = [0, 0, 0], rot = [0, 0, 0], scl = 1, w = 0.03) {
  const g = new THREE.Group(), m = new THREE.Mesh(geo, mat);
  g.add(m);
  if (w && !mat.transparent && !mat.wireframe) g.add(new THREE.Mesh(geo, ink(w)));
  g.position.set(...pos); g.rotation.set(...rot);
  if (typeof scl === 'number') g.scale.setScalar(scl); else g.scale.set(...scl);
  parent.add(g); return g;
}
const UP = new THREE.Vector3(0, 1, 0);
// a capsule limb from point a to point b
function limb(parent, a, b, r, mat, w = 0.028) {
  const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), d = B.clone().sub(A), len = d.length();
  const g = add(parent, Cap(r, Math.max(0.01, len - r * 0.4)), mat, [0, 0, 0], [0, 0, 0], 1, w);
  g.position.copy(A).add(B).multiplyScalar(0.5);
  g.quaternion.setFromUnitVectors(UP, d.normalize());
  return g;
}
function grp(parent, pos = [0, 0, 0], rot = [0, 0, 0]) { const g = new THREE.Group(); g.position.set(...pos); g.rotation.set(...rot); parent.add(g); return g; }
const rnd = (() => { let s = 7; return () => ((s = (s * 16807) % 2147483647) / 2147483647); })();
const TAU = Math.PI * 2;

// ---- the leaders -----------------------------------------------------------------------------
// Each builder returns { root, tick(t, o), accent, yaw }: root faces +z with its feet at y 0.
// o: { hp: 0..1, powered } for leaders whose look follows the duel.
const MODELS = {
  // Warlord Kett: a mutant warlord with tyre pauldrons, a horned helm, a cleaver and a war banner.
  kett() {
    const root = new THREE.Group(), skin = toon(0xc98a5a), leather = toon(0x6b3a22), rust = toon(0xa83d1f), tyre = toon(0x2a2626), steel = toon(0xb8b8b0), mut = toon(0x8fe33a, 0.25);
    limb(root, [-0.3, 0.1, 0], [-0.32, 1.05, 0], 0.2, leather); limb(root, [0.3, 0.1, 0], [0.32, 1.05, 0], 0.2, leather);
    add(root, Box(0.42, 0.22, 0.6), tyre, [-0.32, 0.1, 0.08]); add(root, Box(0.42, 0.22, 0.6), tyre, [0.32, 0.1, 0.08]);
    add(root, Cyl(0.5, 0.42, 0.45), rust, [0, 1.15, 0]);
    const chest = add(root, Sph(0.62), skin, [0, 1.75, 0], [0, 0, 0], [1.25, 1, 0.8]);
    add(root, Tor(0.5, 0.06), leather, [0, 1.4, 0], [Math.PI / 2, 0, 0], [1.25, 0.8, 1]);
    add(root, Box(0.12, 1.2, 0.08), leather, [0.05, 1.75, 0.48], [0, 0, 0.7]);
    // tyre pauldrons with spikes
    [-1, 1].forEach(s => {
      add(root, Tor(0.26, 0.12), tyre, [s * 0.78, 2.15, 0], [0, Math.PI / 2, s * 0.3]);
      for (let i = 0; i < 3; i++) add(root, Cone(0.06, 0.28, 6), steel, [s * (0.78 + 0.1 * i), 2.42 - i * 0.04, -0.1 + i * 0.1], [0, 0, -s * (0.4 + i * 0.25)], 1, 0.016);
    });
    // right arm: cleaver
    const armR = grp(root, [0.82, 2.0, 0]);
    limb(armR, [0, 0, 0], [0.25, -0.7, 0.2], 0.17, skin); limb(armR, [0.25, -0.7, 0.2], [0.2, -1.1, 0.55], 0.15, skin);
    const cleaver = grp(armR, [0.2, -1.15, 0.6], [0.4, 0, 0]);
    add(cleaver, Cyl(0.05, 0.05, 0.5, 6), leather, [0, 0, 0], [Math.PI / 2, 0, 0], 1, 0.016);
    add(cleaver, Box(0.06, 0.55, 1.0), steel, [0, -0.2, 0.7]);
    add(cleaver, Box(0.07, 0.12, 1.0), toon(0x8a2a1a), [0, 0.06, 0.7], [0, 0, 0], 1, 0.012);
    // left arm: the mutated arm, swollen and clawed
    const armL = grp(root, [-0.82, 2.0, 0]);
    add(armL, Sph(0.32), mut, [-0.2, -0.35, 0.05], [0, 0, 0.3], [1, 1.4, 1]);
    add(armL, Sph(0.26), mut, [-0.32, -0.95, 0.15], [0, 0, 0], [1, 1.3, 1]);
    for (let i = 0; i < 3; i++) add(armL, Cone(0.05, 0.3, 6), toon(0xf2eedd), [-0.4 + i * 0.08, -1.3, 0.22 + i * 0.04], [Math.PI, 0, 0], 1, 0.014);
    for (let i = 0; i < 5; i++) add(armL, Sph(0.06, 8, 6), glow(0xc8ff6a), [-0.15 - rnd() * 0.3, -0.3 - rnd() * 0.7, 0.28], [0, 0, 0], 1, 0);
    // head: horned helm with a skull face-plate and burning eyes
    const head = grp(root, [0, 2.55, 0.05]);
    add(head, Sph(0.34), skin, [0, 0, 0]);
    add(head, Sph(0.38, 16, 8), steel, [0, 0.06, -0.02], [-0.2, 0, 0], [1, 0.75, 1]);
    add(head, Box(0.42, 0.22, 0.1), toon(0xf2eedd), [0, -0.12, 0.3]);
    [-1, 1].forEach(s => {
      add(head, Sph(0.06, 8, 6), glow(0xffb02a), [s * 0.13, 0.0, 0.32], [0, 0, 0], 1, 0);
      const horn = grp(head, [s * 0.3, 0.18, 0], [0, 0, -s * 0.9]);
      add(horn, Cone(0.1, 0.5, 8), toon(0xe8dcc0), [0, 0.25, 0], [0, 0, 0], 1, 0.02);
      add(horn, Cone(0.06, 0.35, 8), toon(0xe8dcc0), [-s * 0.12, 0.58, 0], [0, 0, s * 0.9], 1, 0.016);
    });
    for (let i = 0; i < 4; i++) add(head, Cone(0.03, 0.12, 5), toon(0xf2eedd), [-0.12 + i * 0.08, -0.26, 0.33], [Math.PI, 0, 0], 1, 0.01);
    // banner on his back
    add(root, Cyl(0.035, 0.035, 2.6, 6), leather, [-0.3, 2.2, -0.45], [0, 0, 0.08], 1, 0.016);
    const flag = add(root, Box(0.9, 0.7, 0.03), rust, [-0.73, 3.15, -0.45], [0, 0, 0.08]);
    add(flag, Sph(0.16, 10, 8), toon(0xf2eedd), [0, 0.05, 0.03], [0, 0, 0], [1, 1, 0.3], 0.014);
    for (let i = 0; i < 3; i++) add(root, Cone(0.12, 0.3, 4), rust, [-0.43 - i * 0.3, 2.7, -0.45], [Math.PI, 0, 0], [1, 1, 0.2], 0.012);
    return { root, accent: 0xff7a2a, yaw: 0.45, tick(t) { chest.scale.y = 1 + Math.sin(t * 2) * 0.025; head.rotation.y = Math.sin(t * 0.7) * 0.15; flag.rotation.y = Math.sin(t * 3) * 0.2; armR.rotation.x = Math.sin(t * 1.4) * 0.06; } };
  },

  // Scrapmother Ilse: a hooded scavenger with goggles and a scrap backpack that walks on four spider arms.
  ilse() {
    const root = new THREE.Group(), robe = toon(0x8f4a2a), dark = toon(0x4a2a1a), skin = toon(0xd9a878), brass = toon(0xc8a040), iron = toon(0x6a6a70);
    add(root, Cone(0.62, 1.7, 9), robe, [0, 0.85, 0]);
    for (let i = 0; i < 9; i++) { const a = (i / 9) * TAU; add(root, Cone(0.12, 0.4, 4), dark, [Math.cos(a) * 0.55, 0.1, Math.sin(a) * 0.55], [Math.PI, 0, 0], 1, 0.014); }
    add(root, Cyl(0.24, 0.34, 0.7), robe, [0, 1.85, 0]);
    add(root, Box(0.1, 0.8, 0.06), dark, [0.12, 1.8, 0.3], [0, 0, -0.5]);
    const head = grp(root, [0, 2.45, 0.05]);
    add(head, Sph(0.27), skin);
    add(head, Sph(0.36, 16, 10, 0, TAU, 0, Math.PI * 0.62), robe, [0, 0.04, -0.05], [-0.35, 0, 0]);
    [-1, 1].forEach(s => { add(head, Tor(0.085, 0.03), brass, [s * 0.11, 0.04, 0.24], [0, 0, 0], 1, 0.012); add(head, Sph(0.075, 10, 8), glass(0xffe14a, 0.75), [s * 0.11, 0.04, 0.25], [0, 0, 0], [1, 1, 0.4], 0); });
    add(head, Box(0.36, 0.04, 0.05), dark, [0, 0.05, 0.22], [0, 0, 0], 1, 0.008);
    add(head, Box(0.22, 0.12, 0.12), toon(0x5a4a3a), [0, -0.14, 0.2], [0, 0, 0], 1, 0.012);
    // arms and her magnet staff
    limb(root, [0.28, 2.1, 0], [0.55, 1.55, 0.25], 0.08, robe); limb(root, [-0.28, 2.1, 0], [-0.5, 1.6, 0.2], 0.08, robe);
    add(root, Cyl(0.035, 0.04, 2.6, 6), iron, [0.6, 1.3, 0.28], [0, 0, -0.04], 1, 0.014);
    add(root, Tor(0.18, 0.06, Math.PI, 12), toon(0xd8322b), [0.65, 2.68, 0.28], [0, 0, Math.PI], 1, 0.02);
    // the backpack: crate, pipes, a pot and an aerial
    const pack = grp(root, [0, 2.0, -0.45]);
    add(pack, Box(0.8, 0.85, 0.5), toon(0x7a5a3a), [0, 0, 0]);
    add(pack, Box(0.84, 0.08, 0.54), iron, [0, 0.2, 0], [0, 0, 0], 1, 0.012);
    add(pack, Cyl(0.08, 0.08, 0.9, 8), brass, [0.32, 0.35, -0.1], [0, 0, 0.15]);
    add(pack, Cyl(0.16, 0.13, 0.22, 10), iron, [-0.22, 0.55, 0], [0.2, 0, 0.2]);
    add(pack, Cyl(0.015, 0.015, 0.8, 4), iron, [-0.3, 0.9, -0.1], [0, 0, 0.2], 1, 0.008);
    const bulb = add(pack, Sph(0.05, 8, 6), glow(0xff3a1a), [-0.38, 1.3, -0.1], [0, 0, 0], 1, 0);
    // four spider arms rising out of the pack
    const legs = [];
    [[-1, 0.15], [1, 0.15], [-1, -0.2], [1, -0.2]].forEach(([s, z], i) => {
      const leg = grp(pack, [s * 0.38, 0.15, z], [0, 0, 0]);
      const k1 = [s * 0.55, 0.55, z * 0.6], k2 = [s * 1.0, -0.15, 0.25 + z];
      limb(leg, [0, 0, 0], k1, 0.05, iron, 0.016); limb(leg, k1, k2, 0.04, iron, 0.016);
      add(leg, Sph(0.07, 8, 6), brass, k1, [0, 0, 0], 1, 0.014);
      add(leg, Cone(0.05, 0.22, 6), toon(0xc8c8c0), [k2[0], k2[1] - 0.1, k2[2]], [Math.PI, 0, 0], 1, 0.012);
      legs.push(leg);
    });
    return { root, accent: 0xffb02a, yaw: 0.5, tick(t) { legs.forEach((l, i) => { l.rotation.z = Math.sin(t * 2.2 + i * 1.7) * 0.12; l.rotation.x = Math.cos(t * 1.8 + i) * 0.08; }); head.rotation.y = Math.sin(t * 0.9) * 0.25; bulb.visible = Math.sin(t * 4) > -0.3; } };
  },

  // Overseer Hale: a stocky vault officer in a greatcoat, peaked cap, tower shield and shock baton.
  hale() {
    const root = new THREE.Group(), coat = toon(0x1d4f5a), gold = toon(0xf2d24a), boot = toon(0x1a1a1a), skin = toon(0xe0b088), steel = toon(0x9aa0a2);
    add(root, Box(0.3, 0.25, 0.45), boot, [-0.22, 0.12, 0.05]); add(root, Box(0.3, 0.25, 0.45), boot, [0.22, 0.12, 0.05]);
    limb(root, [-0.22, 0.25, 0], [-0.22, 0.8, 0], 0.14, toon(0x22303a)); limb(root, [0.22, 0.25, 0], [0.22, 0.8, 0], 0.14, toon(0x22303a));
    const body = add(root, Cyl(0.52, 0.66, 1.25, 12), coat, [0, 1.25, 0]);
    add(root, Box(0.9, 0.7, 0.75), coat, [0, 1.9, 0]);
    for (let i = 0; i < 4; i++) add(root, Sph(0.05, 8, 6), gold, [0, 1.55 + i * 0.16, 0.38], [0, 0, 0], 1, 0.01);
    add(root, Tor(0.6, 0.06), toon(0x3a2a1a), [0, 1.0, 0], [Math.PI / 2, 0, 0], [1, 0.75, 1]);
    [-1, 1].forEach(s => { add(root, Box(0.32, 0.08, 0.4), gold, [s * 0.5, 2.27, 0], [0, 0, -s * 0.15]); for (let i = 0; i < 3; i++) add(root, Cyl(0.015, 0.015, 0.14, 4), gold, [s * (0.4 + i * 0.08), 2.17, 0.18], [0, 0, 0], 1, 0); });
    // shoulder lamp
    add(root, Cyl(0.1, 0.12, 0.2, 10), steel, [0.45, 2.42, 0.05], [Math.PI / 2, 0, 0]);
    const lamp = add(root, Sph(0.08, 10, 8), glow(0xfff2b0), [0.45, 2.42, 0.15], [0, 0, 0], [1, 1, 0.4], 0);
    // head with peaked cap and moustache
    const head = grp(root, [0, 2.55, 0.02]);
    add(head, Sph(0.3), skin, [0, 0, 0], [0, 0, 0], [1, 1.05, 1]);
    add(head, Box(0.36, 0.2, 0.2), skin, [0, -0.2, 0.08]);
    add(head, Box(0.3, 0.07, 0.08), toon(0x5a4030), [0, -0.1, 0.3], [0, 0, 0], 1, 0.012);
    add(head, Cyl(0.36, 0.32, 0.22, 16), coat, [0, 0.28, 0]);
    add(head, Cyl(0.33, 0.33, 0.07, 16), gold, [0, 0.2, 0], [0, 0, 0], 1, 0.012);
    add(head, Box(0.5, 0.04, 0.28), boot, [0, 0.18, 0.28], [0.15, 0, 0], 1, 0.012);
    add(head, Sph(0.05, 8, 6), gold, [0, 0.3, 0.34], [0, 0, 0], 1, 0.01);
    [-1, 1].forEach(s => add(head, Box(0.08, 0.03, 0.03), boot, [s * 0.11, 0.02, 0.29], [0, 0, s * 0.2], 1, 0));
    // tower shield with the vault cog
    const shield = grp(root, [-0.62, 1.5, 0.45], [0, 0.35, 0]);
    add(shield, Box(0.9, 1.7, 0.1), toon(0x2f8f9d));
    add(shield, Box(0.96, 0.1, 0.14), steel, [0, 0.82, 0], [0, 0, 0], 1, 0.014); add(shield, Box(0.96, 0.1, 0.14), steel, [0, -0.82, 0], [0, 0, 0], 1, 0.014);
    add(shield, Tor(0.25, 0.07, TAU, 8), gold, [0, 0.15, 0.07], [0, 0, 0], 1, 0.016);
    add(shield, Sph(0.12, 10, 8), gold, [0, 0.15, 0.07], [0, 0, 0], [1, 1, 0.4], 0.014);
    add(shield, Box(0.5, 0.1, 0.04), glass(0x9aeaff, 0.6), [0, 0.6, 0.06], [0, 0, 0], 1, 0);
    // baton arm
    const arm = grp(root, [0.52, 2.15, 0]);
    limb(arm, [0, 0, 0], [0.25, -0.55, 0.2], 0.13, coat); limb(arm, [0.25, -0.55, 0.2], [0.3, -0.75, 0.55], 0.11, coat);
    add(arm, Cyl(0.05, 0.05, 0.9, 8), boot, [0.32, -0.6, 0.95], [1.3, 0, 0], 1, 0.016);
    const tip = add(arm, Sph(0.08, 10, 8), glow(0x7ff0ff), [0.33, -0.48, 1.4], [0, 0, 0], 1, 0);
    return { root, accent: 0x7ff0ff, yaw: 0.35, tick(t) { body.scale.x = 1 + Math.sin(t * 1.6) * 0.015; head.rotation.y = Math.sin(t * 0.5) * 0.2; tip.scale.setScalar(0.8 + Math.abs(Math.sin(t * 11)) * 0.6); lamp.scale.z = 0.4 + Math.sin(t * 3) * 0.05; arm.rotation.x = Math.sin(t * 1.2) * 0.05; } };
  },

  // Engineer Sato: welding mask up, a heavy hydraulic claw arm, a coil generator and a drone buddy.
  sato() {
    const root = new THREE.Group(), suit = toon(0x2f8f9d), yel = toon(0xf2d24a), skin = toon(0xe8b890), iron = toon(0x5a5a60), dark = toon(0x22303a);
    limb(root, [-0.2, 0.1, 0], [-0.2, 0.9, 0], 0.13, suit); limb(root, [0.2, 0.1, 0], [0.2, 0.9, 0], 0.13, suit);
    add(root, Box(0.26, 0.18, 0.4), dark, [-0.2, 0.08, 0.06]); add(root, Box(0.26, 0.18, 0.4), dark, [0.2, 0.08, 0.06]);
    const body = add(root, Cap(0.34, 0.6), suit, [0, 1.35, 0]);
    add(root, Tor(0.36, 0.07), toon(0x6a4a2a), [0, 1.0, 0], [Math.PI / 2, 0, 0]);
    for (let i = 0; i < 4; i++) add(root, Box(0.08, 0.16, 0.08), [iron, yel, toon(0xd8322b), iron][i], [-0.24 + i * 0.16, 0.95, 0.34], [0, 0, 0], 1, 0.01);
    // coil generator on the back
    add(root, Box(0.6, 0.7, 0.35), iron, [0, 1.5, -0.4]);
    const coils = [0, 1, 2].map(i => add(root, Tor(0.12, 0.035, TAU, 12), glow(0x7ff0ff), [0, 1.3 + i * 0.16, -0.62], [0, 0, 0], 1, 0));
    // head: welding mask flipped up, goggles
    const head = grp(root, [0, 2.15, 0]);
    add(head, Sph(0.27), skin);
    add(head, Sph(0.29, 14, 8, 0, TAU, 0, Math.PI * 0.45), dark, [0, 0.03, -0.02]);
    add(head, Box(0.5, 0.42, 0.14), yel, [0, 0.36, -0.05], [-1.0, 0, 0]);
    add(head, Box(0.3, 0.1, 0.04), glass(0x1a3a3a, 0.9), [0, 0.42, 0.03], [-1.0, 0, 0], 1, 0);
    [-1, 1].forEach(s => add(head, Cyl(0.07, 0.07, 0.06, 10), glass(0x7ff0ff, 0.8), [s * 0.1, 0.03, 0.25], [Math.PI / 2, 0, 0], 1, 0));
    add(head, Box(0.32, 0.04, 0.04), dark, [0, 0.03, 0.24], [0, 0, 0], 1, 0.008);
    // left arm with a wrench
    limb(root, [-0.36, 1.75, 0], [-0.5, 1.2, 0.2], 0.08, suit);
    add(root, Box(0.06, 0.6, 0.04), iron, [-0.55, 1.0, 0.3], [0.3, 0, 0.2], 1, 0.014);
    add(root, Tor(0.08, 0.03, Math.PI * 1.4, 8), iron, [-0.62, 0.72, 0.38], [0.3, 0, 0.2], 1, 0.012);
    // the claw arm
    const arm = grp(root, [0.42, 1.8, 0]);
    add(arm, Sph(0.2, 12, 10), yel, [0, 0, 0]);
    limb(arm, [0, 0, 0], [0.45, -0.35, 0.2], 0.12, yel); add(arm, Sph(0.15, 10, 8), iron, [0.45, -0.35, 0.2]);
    limb(arm, [0.45, -0.35, 0.2], [0.55, -0.6, 0.65], 0.1, yel);
    add(arm, Cyl(0.03, 0.03, 0.5, 6), iron, [0.25, -0.15, 0.3], [0.5, 0, -0.9], 1, 0.01);
    const claw = grp(arm, [0.57, -0.65, 0.75]);
    add(claw, Cyl(0.16, 0.12, 0.16, 10), iron, [0, 0, 0], [Math.PI / 2, 0, 0]);
    const fingers = [0, 1, 2].map(i => { const f = grp(claw, [0, 0, 0.08], [0, 0, (i / 3) * TAU]); add(f, Box(0.05, 0.05, 0.3), iron, [0, 0.12, 0.15], [-0.4, 0, 0], 1, 0.012); add(f, Cone(0.04, 0.12, 6), toon(0xc8c8c0), [0, 0.06, 0.32], [Math.PI / 2 + 0.6, 0, 0], 1, 0.01); return f; });
    // drone buddy
    const drone = grp(root, [-0.75, 2.5, 0.2]);
    add(drone, Sph(0.16, 12, 10), toon(0xefe8d8));
    add(drone, Sph(0.07, 10, 8), glow(0x7ff0ff), [0, 0, 0.13], [0, 0, 0], [1, 1, 0.5], 0);
    const rotors = [-1, 1].map(s => { add(drone, Cyl(0.015, 0.015, 0.12, 4), iron, [s * 0.18, 0.12, 0], [0, 0, 0], 1, 0); return add(drone, Box(0.26, 0.01, 0.03), iron, [s * 0.18, 0.18, 0], [0, 0, 0], 1, 0); });
    return { root, accent: 0x7ff0ff, yaw: 0.4, tick(t) {
      body.scale.y = 1 + Math.sin(t * 2) * 0.02; drone.position.y = 2.5 + Math.sin(t * 2.5) * 0.08; drone.rotation.y = Math.sin(t) * 0.5;
      rotors.forEach(r => { r.rotation.y = t * 30; }); coils.forEach((c, i) => c.scale.setScalar(0.9 + Math.abs(Math.sin(t * 6 + i)) * 0.25));
      fingers.forEach(f => { f.children[0].rotation.x = -0.4 + Math.sin(t * 1.5) * 0.2; }); arm.rotation.z = Math.sin(t * 0.8) * 0.06; head.rotation.y = Math.sin(t * 0.6) * 0.2;
    } };
  },

  // Black Shuck: the huge one-eyed hound of the North Coast, chain-collared, with smoke at his paws.
  blackshuck() {
    const root = new THREE.Group(), d = grp(root, [0, 0, 0], [0, -Math.PI / 2, 0]), fur = toon(0x26232c), dark = toon(0x141218), bone = toon(0xd8d0b8), chain = toon(0x8a8a90);
    const body = add(d, Sph(1, 20, 14), fur, [0, 1.35, 0], [0, 0, 0], [1.25, 0.62, 0.55]);
    add(d, Sph(0.62, 18, 12), fur, [0.85, 1.45, 0]);
    [[0.8, 0.28], [0.8, -0.28], [-0.8, 0.28], [-0.8, -0.28]].forEach(([x, z], i) => {
      limb(d, [x, 1.2, z], [x + (i < 2 ? 0.15 : -0.1), 0.15, z], 0.13, dark);
      add(d, Sph(0.17, 10, 8), dark, [x + (i < 2 ? 0.2 : -0.05), 0.1, z], [0, 0, 0], [1.5, 0.6, 1]);
    });
    const head = grp(d, [1.45, 1.95, 0]);
    add(head, Sph(0.45, 16, 12), fur);
    add(head, Cyl(0.16, 0.3, 0.75, 12), fur, [0.5, -0.12, 0], [0, 0, -Math.PI / 2 + 0.15]);
    add(head, Sph(0.1, 10, 8), dark, [0.88, -0.07, 0]);
    const jaw = add(head, Box(0.6, 0.1, 0.3), toon(0x5a1010), [0.5, -0.32, 0], [0, 0, -0.25]);
    for (let i = 0; i < 5; i++) [-0.11, 0.11].forEach(z => add(head, Cone(0.03, 0.12, 5), toon(0xf2eedd), [0.3 + i * 0.1, -0.26, z], [Math.PI, 0, 0], 1, 0.01));
    [-1, 1].forEach(s => add(head, Cone(0.13, 0.5, 8), fur, [-0.15, 0.45, s * 0.2], [s * 0.35, 0, 0.35]));
    // one eye, burning, the size of a saucer
    add(head, Sph(0.2, 14, 10), glow(0xff3a1a), [0.22, 0.12, 0.36], [0, 0, 0], [1, 1, 0.5], 0.028);
    const pupil = add(head, Sph(0.07, 10, 8), glow(0xffe14a), [0.27, 0.13, 0.45], [0, 0, 0], 1, 0);
    add(head, Sph(0.12, 10, 8), fur, [0.22, 0.12, -0.36], [0, 0, 0], [1, 0.3, 0.5]);
    for (let i = 0; i < 7; i++) add(d, Cone(0.07, 0.35 + Math.sin((i / 6) * Math.PI) * 0.25, 6), bone, [0.9 - i * 0.3, 1.95 - Math.abs(i - 2) * 0.05, 0], [0, 0, 0.35], 1, 0.016);
    for (let i = 0; i < 9; i++) { const a = (i / 9) * TAU; add(d, Tor(0.09, 0.03, TAU, 10), chain, [1.05 + Math.cos(a) * 0.08, 1.65 + Math.sin(a) * 0.45, Math.cos(a) * 0.45], [0, a, i % 2 ? Math.PI / 2 : 0], 1, 0.012); }
    const trail = grp(d, [0.95, 1.25, 0.5]);
    for (let i = 0; i < 6; i++) add(trail, Tor(0.08, 0.025, TAU, 10), chain, [-i * 0.12, -i * 0.18, i * 0.03], [0, 0, i % 2 ? Math.PI / 2 : 0], 1, 0.012);
    const tail = limb(d, [-1.15, 1.55, 0], [-1.75, 2.05, 0], 0.08, fur);
    const smoke = [];
    for (let i = 0; i < 12; i++) smoke.push(add(root, Sph(0.18 + rnd() * 0.15, 8, 6), toon(0x3a3640), [(rnd() - 0.5) * 1.6, 0.2, (rnd() - 0.5) * 3], [0, 0, 0], 1, 0.02));
    return { root, accent: 0xff3a1a, yaw: 0.75, side: true, tick(t) {
      head.rotation.z = Math.sin(t * 1.3) * 0.05; body.scale.y = 0.62 + Math.sin(t * 2) * 0.015; jaw.rotation.z = -0.25 - Math.abs(Math.sin(t * 0.9)) * 0.15;
      pupil.scale.setScalar(0.8 + Math.abs(Math.sin(t * 9)) * 0.4); tail.rotation.z = Math.sin(t * 3) * 0.15; trail.rotation.x = Math.sin(t * 1.7) * 0.15;
      smoke.forEach((p, i) => { const k = (t * 0.25 + i * 0.13) % 0.8; p.position.y = 0.2 + k; p.scale.setScalar(1 - k); });
    } };
  },

  // The Lantern Man: a stilt-walker of the Broads whose head is a caged lantern, with marsh lights.
  lanternman() {
    const root = new THREE.Group(), coat = toon(0x2a3a3a), cloth = toon(0x1a2424), wood = toon(0x6a4a2a), metal = toon(0x4a4a50);
    const d = grp(root);
    [-1, 1].forEach(s => { add(d, Cyl(0.05, 0.07, 1.8, 8), wood, [s * 0.22, 0.9, 0], [0, 0, s * 0.05]); add(d, Tor(0.09, 0.025, TAU, 10), toon(0x3a2a1a), [s * 0.24, 1.5, 0], [Math.PI / 2, 0, 0], 1, 0.012); });
    add(d, Cone(0.6, 1.5, 7, 1), coat, [0, 2.25, 0]);
    add(d, Cyl(0.2, 0.32, 0.8, 10), coat, [0, 3.15, 0]);
    for (let i = 0; i < 7; i++) { const a = (i / 7) * TAU; add(d, Cone(0.12, 0.45, 4), cloth, [Math.cos(a) * 0.55, 1.35, Math.sin(a) * 0.55], [Math.PI, 0, 0], 1, 0.015); }
    limb(d, [-0.3, 3.4, 0.05], [-0.65, 2.2, 0.05], 0.06, coat);
    add(d, Sph(0.08, 8, 6), toon(0xc8b89a), [-0.67, 2.15, 0.05], [0, 0, 0], 1, 0.02);
    limb(d, [0.3, 3.4, 0.1], [0.95, 3.0, 0.15], 0.06, coat);
    add(d, Cyl(0.035, 0.04, 3.4, 6), wood, [0.95, 2.0, 0.15], [0, 0, -0.05]);
    add(d, Tor(0.2, 0.035, Math.PI * 1.3, 14), wood, [1.12, 3.7, 0.15], [0, 0, 0.2]);
    const head = grp(d, [0, 3.85, 0]);
    add(head, Cone(0.34, 0.3, 6), metal, [0, 0.42, 0]);
    add(head, Cyl(0.3, 0.26, 0.1, 6), metal, [0, -0.27, 0]);
    for (let i = 0; i < 6; i++) { const a = (i / 6) * TAU; add(head, Box(0.04, 0.6, 0.04), metal, [Math.cos(a) * 0.27, 0, Math.sin(a) * 0.27], [0, 0, 0], 1, 0.012); }
    add(head, Cyl(0.25, 0.25, 0.55, 6), glass(0xffd27a, 0.35), [0, 0, 0], [0, 0, 0], 1, 0);
    const flame = add(head, Cone(0.12, 0.38, 8), glow(0xffb02a), [0, 0, 0], [0, 0, 0], 1, 0);
    add(head, Cone(0.06, 0.22, 8), glow(0xfff2b0), [0, -0.05, 0.02], [0, 0, 0], 1, 0);
    add(head, Tor(0.1, 0.025, TAU, 10), metal, [0, 0.62, 0], [0, 0, 0], 1, 0.012);
    const light = new THREE.PointLight(0xffa030, 6, 5); head.add(light);
    for (let i = 0; i < 14; i++) { const a = rnd() * TAU, r = 0.9 + rnd() * 1.0; add(root, Cone(0.03, 0.6 + rnd() * 0.6, 4), toon(0x5a6a2a), [Math.cos(a) * r, 0.4, Math.sin(a) * r], [0, 0, (rnd() - 0.5) * 0.3], 1, 0.012); }
    const wisps = [0, 1, 2, 3].map(() => add(root, Sph(0.07, 8, 6), glow(0x9affd0), [0, 0, 0], [0, 0, 0], 1, 0));
    return { root, accent: 0xffb02a, yaw: 0.3, tick(t) {
      d.position.y = Math.sin(t * 1.6) * 0.06; d.rotation.z = Math.sin(t * 0.8) * 0.03;
      flame.scale.set(1 + Math.sin(t * 13) * 0.12, 1 + Math.sin(t * 9) * 0.2, 1); light.intensity = 5 + Math.sin(t * 11) * 1.5;
      wisps.forEach((w, i) => w.position.set(Math.cos(t * 0.7 + i * 1.6) * 1.5, 1.0 + Math.sin(t * 1.3 + i) * 0.5, Math.sin(t * 0.7 + i * 1.6) * 1.0));
    } };
  },

  // The Green Children of Woolpit: twin leaders, green-skinned, joined by a bean vine; bean pods orbit them.
  greenchildren() {
    const root = new THREE.Group(), skin = toon(0x6ac24a), tunic = [toon(0x8a6a3a), toon(0x5a4a7a)], vineM = toon(0x3a8a2a);
    const kids = [-1, 1].map((s, k) => {
      const c = grp(root, [s * 0.62, 0, 0], [0, -s * 0.25, 0]); c.scale.setScalar(k ? 0.88 : 1);
      add(c, Cyl(0.28, 0.42, 1.0, 10), tunic[k], [0, 0.95, 0]);
      [-1, 1].forEach(l => limb(c, [l * 0.14, 0.1, 0], [l * 0.14, 0.5, 0], 0.09, skin));
      const head = grp(c, [0, 1.78, 0]);
      add(head, Sph(0.42, 18, 12), skin);
      [-1, 1].forEach(e => { add(head, Sph(0.11, 12, 8), toon(0x0a0a0a), [e * 0.15, 0.02, 0.34], [0, 0, 0], [1, 1.3, 0.5], 0.015); add(head, Sph(0.03, 6, 4), glow(0xc8ff6a), [e * 0.15 + 0.03, 0.07, 0.4], [0, 0, 0], 1, 0); });
      add(head, Sph(0.5, 16, 10, 0, TAU, 0, Math.PI * 0.55), tunic[k], [0, 0.08, -0.12], [-0.55, 0, 0]);
      add(head, Cone(0.08, 0.2, 6), skin, [s * 0.4, 0.05, 0], [0, 0, -s * 1.2], 1, 0.016);
      limb(c, [-s * 0.3, 1.3, 0.05], [-s * 0.62, 0.95, 0.22], 0.07, skin);
      limb(c, [s * 0.3, 1.3, 0], [s * 0.42, 0.75, 0.05], 0.07, skin);
      return { c, head };
    });
    const pts = []; for (let i = 0; i <= 20; i++) { const u = i / 20; pts.push(new THREE.Vector3(-0.5 + u * 1.0, 0.95 + Math.sin(u * Math.PI) * 0.2 + Math.sin(u * 14) * 0.04, 0.25 + Math.cos(u * 12) * 0.06)); }
    add(root, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 40, 0.035, 6), vineM, [0, 0, 0], [0, 0, 0], 1, 0.012);
    for (let i = 0; i < 4; i++) add(root, Sph(0.07, 8, 6), toon(0x5ab83a), [-0.35 + i * 0.23, 1.1 + Math.sin(i) * 0.05, 0.27], [0, 0, i], [1.4, 0.5, 1], 0.01);
    const pods = []; for (let i = 0; i < 9; i++) pods.push([add(root, Cap(0.05, 0.22, 6), toon(0x9aff5a, 0.15), [0, 0, 0], [0, 0, 0], 1, 0.015), (i / 9) * TAU]);
    const light = new THREE.PointLight(0x9aff5a, 3, 4); light.position.set(0, 1.2, 0.8); root.add(light);
    return { root, accent: 0x9aff5a, yaw: 0.15, tick(t, o) {
      kids.forEach((k, i) => { k.c.position.y = Math.abs(Math.sin(t * 2 + i * Math.PI)) * 0.05; k.head.rotation.z = Math.sin(t * 1.5 + i) * 0.1; });
      // as the leader's HP falls, the younger child fades
      const hurt = o && o.hp < 0.5; kids[1].c.visible = !(o && o.hp <= 0.25 && Math.sin(t * 6) > 0); kids[1].head.rotation.x = hurt ? 0.35 : 0;
      pods.forEach(([p, a]) => { p.position.set(Math.cos(a + t * 0.6) * 1.5, 1.6 + Math.sin(a * 3 + t) * 0.25, Math.sin(a + t * 0.6) * 0.9); p.rotation.set(0, 0, a + t); });
    } };
  },

  // The Iron Bishop: a cathedral walking. Belfry shoulders, a rose window chest, a mitre spire, a crozier and a censer.
  ironbishop() {
    const root = new THREE.Group(), stone = toon(0x8a7a6a), dark = toon(0x5a4a40), iron = toon(0x6a3a2a), gold = toon(0xf2c33a), cream = toon(0xefe3c6);
    [-1, 1].forEach(s => { add(root, Box(0.55, 0.2, 0.55), dark, [s * 0.42, 0.1, 0]); add(root, Cyl(0.2, 0.24, 1.0, 8), stone, [s * 0.42, 0.7, 0]); add(root, Box(0.5, 0.14, 0.5), dark, [s * 0.42, 1.25, 0]); });
    const body = grp(root, [0, 2.1, 0]);
    add(body, Box(1.5, 1.5, 0.9), stone);
    for (let i = 0; i < 4; i++) add(body, Box(1.52, 0.03, 0.92), dark, [0, -0.6 + i * 0.4, 0], [0, 0, 0], 1, 0);
    add(body, Box(1.56, 0.12, 0.96), iron, [0, 0.45, 0], [0, 0, 0], 1, 0.014); add(body, Box(1.56, 0.12, 0.96), iron, [0, -0.5, 0], [0, 0, 0], 1, 0.014);
    // rose window
    const panes = [0xd8322b, 0x2f6fd0, 0xf2c33a, 0x3aa040];
    const win = grp(body, [0, 0.0, 0.46]);
    add(win, Cyl(0.5, 0.5, 0.06, 20), dark, [0, 0, 0], [Math.PI / 2, 0, 0], 1, 0.02);
    for (let i = 0; i < 8; i++) { const g = new THREE.CylinderGeometry(0.42, 0.42, 0.04, 6, 1, false, (i / 8) * TAU, TAU / 8 - 0.06); add(win, g, glow(panes[i % 4]), [0, 0, 0.02], [Math.PI / 2, 0, 0], 1, 0); }
    add(win, Cyl(0.12, 0.12, 0.08, 12), gold, [0, 0, 0.04], [Math.PI / 2, 0, 0], 1, 0.012);
    const winLight = new THREE.PointLight(0xffd27a, 3, 3); winLight.position.set(0, 0, 0.9); win.add(winLight);
    // belfry towers on the shoulders, a bell swinging in one
    let bell = null;
    [-1, 1].forEach(s => {
      const tw = grp(body, [s * 0.95, 0.75, 0]);
      add(tw, Box(0.5, 0.6, 0.5), stone, [0, 0.3, 0]);
      add(tw, Box(0.3, 0.32, 0.52), dark, [0, 0.32, 0], [0, 0, 0], 1, 0);
      add(tw, Cone(0.38, 0.6, 4), toon(0x4a5a6a), [0, 0.9, 0], [0, Math.PI / 4, 0]);
      add(tw, Cyl(0.015, 0.015, 0.25, 4), gold, [0, 1.3, 0], [0, 0, 0], 1, 0); add(tw, Box(0.14, 0.02, 0.02), gold, [0, 1.34, 0], [0, 0, 0], 1, 0);
      if (s < 0) { bell = grp(tw, [0, 0.48, 0]); add(bell, Cyl(0.06, 0.14, 0.18, 10), gold, [0, -0.1, 0], [0, 0, 0], 1, 0.014); }
    });
    // head: a mitre spire with a slit of light
    const head = grp(body, [0, 1.0, 0.05]);
    add(head, Box(0.5, 0.45, 0.45), stone, [0, 0.1, 0]);
    add(head, Box(0.34, 0.06, 0.05), glow(0xffd27a), [0, 0.12, 0.23], [0, 0, 0], 1, 0);
    add(head, Cone(0.32, 1.0, 4), cream, [0, 0.82, 0], [0, Math.PI / 4, 0]);
    add(head, Box(0.06, 0.4, 0.04), gold, [0, 0.75, 0.2], [0.15, 0, 0], 1, 0.01); add(head, Box(0.24, 0.06, 0.04), gold, [0, 0.85, 0.2], [0.15, 0, 0], 1, 0.01);
    // right arm: crozier
    const armR = grp(body, [0.85, 0.3, 0]);
    add(armR, Box(0.35, 0.5, 0.35), stone, [0.05, -0.25, 0.05]); add(armR, Box(0.3, 0.45, 0.3), stone, [0.1, -0.75, 0.2], [0.4, 0, 0]);
    const cro = grp(armR, [0.12, -1.0, 0.45]);
    add(cro, Cyl(0.04, 0.04, 3.2, 6), gold, [0, 0.4, 0], [0, 0, 0], 1, 0.014);
    add(cro, Tor(0.22, 0.045, Math.PI * 1.5, 14), gold, [0.18, 2.05, 0], [0, 0, 0.3], 1, 0.016);
    // left arm: censer on a chain, smoking
    const armL = grp(body, [-0.85, 0.3, 0]);
    add(armL, Box(0.35, 0.5, 0.35), stone, [-0.05, -0.25, 0.05]); add(armL, Box(0.3, 0.45, 0.3), stone, [-0.1, -0.75, 0.25], [0.6, 0, 0]);
    const cens = grp(armL, [-0.12, -1.0, 0.45]);
    add(cens, Cyl(0.01, 0.01, 0.8, 4), toon(0x8a8a90), [0, -0.4, 0], [0, 0, 0], 1, 0);
    add(cens, Sph(0.13, 10, 8), gold, [0, -0.85, 0], [0, 0, 0], [1, 0.8, 1], 0.014);
    add(cens, Cone(0.08, 0.12, 8), gold, [0, -0.72, 0], [0, 0, 0], 1, 0.01);
    const puffs = [0, 1, 2, 3, 4].map(() => add(root, Sph(0.08, 8, 6), glass(0xcfc8b8, 0.7), [0, 0, 0], [0, 0, 0], 1, 0));
    return { root, accent: 0xffd27a, yaw: 0.35, tick(t) {
      body.position.y = 2.1 + Math.sin(t * 1.2) * 0.03; cens.rotation.z = Math.sin(t * 1.8) * 0.35; if (bell) bell.rotation.z = Math.sin(t * 2.6) * 0.5;
      head.rotation.y = Math.sin(t * 0.5) * 0.12; winLight.intensity = 2.5 + Math.sin(t * 2) * 0.6;
      const c = new THREE.Vector3(); cens.children[1].getWorldPosition(c); root.worldToLocal(c);
      puffs.forEach((p, i) => { const k = (t * 0.35 + i * 0.2) % 1; p.position.set(c.x + Math.sin(k * 5 + i) * 0.1, c.y + k * 0.9, c.z); p.scale.setScalar(0.5 + k * 1.4); p.visible = k < 0.95; });
    } };
  },

  // The Hytersprites: Norfolk's fairy folk. No body to strike: a swarm of five over a fairy ring.
  hytersprites() {
    const root = new THREE.Group(), cap = toon(0xc8322b), stem = toon(0xefe3c6), moss = toon(0x4a6a2a);
    add(root, Cyl(1.6, 1.7, 0.08, 24), moss, [0, 0.04, 0], [0, 0, 0], 1, 0.02);
    for (let i = 0; i < 12; i++) { const a = (i / 12) * TAU, s = 0.7 + rnd() * 0.6; const m = grp(root, [Math.cos(a) * 1.3, 0, Math.sin(a) * 1.3], [0, 0, (rnd() - 0.5) * 0.3]); m.scale.setScalar(s);
      add(m, Cyl(0.06, 0.08, 0.35, 8), stem, [0, 0.18, 0], [0, 0, 0], 1, 0.014); add(m, Sph(0.2, 12, 8, 0, TAU, 0, Math.PI / 2), cap, [0, 0.33, 0], [0, 0, 0], 1, 0.016);
      for (let k = 0; k < 3; k++) add(m, Sph(0.03, 6, 4), stem, [Math.cos(k * 2) * 0.12, 0.47, Math.sin(k * 2) * 0.12], [0, 0, 0], 1, 0); }
    add(root, Sph(0.35, 10, 8), toon(0x7a7a70), [0, 0.15, 0], [0, 0, 0], [1.3, 0.6, 1]);
    const sprites = [0, 1, 2, 3, 4].map(i => {
      const g = grp(root);
      add(g, Sph(0.13, 12, 10), toon(0xbff0ff, 0.6), [0, 0, 0], [0, 0, 0], 1, 0.018);
      add(g, Sph(0.08, 10, 8), toon(0xd8f8ff, 0.5), [0, 0.16, 0.02], [0, 0, 0], 1, 0.016);
      [-1, 1].forEach(s => add(g, Cone(0.025, 0.1, 5), toon(0xd8f8ff, 0.5), [s * 0.06, 0.25, 0.02], [0, 0, -s * 0.4], 1, 0.008));
      [-1, 1].forEach(s => add(g, Sph(0.012, 6, 4), toon(0x0a0a0a), [s * 0.03, 0.17, 0.09], [0, 0, 0], 1, 0));
      const wings = [-1, 1].map(s => add(g, Sph(0.22, 10, 6), glass(0xe8ffff, 0.45), [s * 0.2, 0.08, -0.05], [0, 0, -s * 0.5], [1, 0.45, 0.08], 0));
      add(g, Cone(0.05, 0.25, 6), toon(0xbff0ff, 0.6), [0, -0.18, -0.02], [Math.PI, 0, 0], 1, 0.012);
      const tr = [0, 1, 2].map(() => add(root, Sph(0.03, 6, 4), glow(0xffffff), [0, 0, 0], [0, 0, 0], 1, 0));
      return { g, wings, tr, i };
    });
    const light = new THREE.PointLight(0xbff0ff, 3, 4); light.position.set(0, 1.4, 0.5); root.add(light);
    return { root, accent: 0xbff0ff, yaw: 0, tick(t, o) {
      const alive = o ? Math.max(1, Math.ceil(o.hp * 5)) : 5;
      sprites.forEach(s => {
        const a = t * 0.9 + s.i * (TAU / 5), r = 0.9 + Math.sin(t * 1.3 + s.i) * 0.25;
        s.g.position.set(Math.cos(a) * r, 1.3 + Math.sin(t * 2.1 + s.i * 2) * 0.35, Math.sin(a) * r * 0.8);
        s.g.rotation.y = -a; s.wings.forEach((w, k) => { w.rotation.y = (k ? 1 : -1) * Math.sin(t * 40 + s.i) * 0.6; });
        s.g.visible = s.i < alive;
        s.tr.forEach((p, k) => { const b = a - (k + 1) * 0.18; p.position.set(Math.cos(b) * r, s.g.position.y - (k + 1) * 0.04, Math.sin(b) * r * 0.8); p.scale.setScalar(1 - k * 0.3); p.visible = s.g.visible; });
      });
    } };
  },

  // The Hollow Reeve: the tithe-taker of Mid Norfolk. A ram's skull, a ledger, brass scales and his coins.
  hollowreeve() {
    const root = new THREE.Group(), robe = toon(0x3a2a22), trim = toon(0xc8743a), bone = toon(0xe8dcc0), brass = toon(0xc8a040), coin = toon(0xf2c33a, 0.2);
    add(root, Cone(0.7, 2.3, 8), robe, [0, 1.15, 0]);
    for (let i = 0; i < 10; i++) { const a = (i / 10) * TAU; add(root, Cone(0.1, 0.35 + rnd() * 0.2, 4), robe, [Math.cos(a) * 0.62, 0.08, Math.sin(a) * 0.62], [Math.PI, 0, 0], 1, 0.014); }
    add(root, Cyl(0.24, 0.45, 0.9, 10), robe, [0, 2.4, 0]);
    add(root, Box(0.1, 1.6, 0.06), trim, [0, 1.8, 0.42], [-0.15, 0, 0], 1, 0.012);
    add(root, Cyl(0.45, 0.3, 0.35, 10, 1), trim, [0, 2.85, -0.05], [0, 0, 0], 1, 0.016);
    // the ram's skull
    const head = grp(root, [0, 3.2, 0.05]);
    add(head, Sph(0.28, 14, 10), bone, [0, 0, 0], [0, 0, 0], [1, 1, 1.1]);
    add(head, Box(0.22, 0.3, 0.3), bone, [0, -0.15, 0.25], [0.3, 0, 0]);
    [-1, 1].forEach(s => {
      add(head, Sph(0.08, 8, 6), toon(0x0a0806), [s * 0.12, 0.02, 0.24], [0, 0, 0], [1, 1.2, 0.5], 0);
      add(head, Sph(0.025, 6, 4), glow(0xff6a1a), [s * 0.12, 0.02, 0.28], [0, 0, 0], 1, 0);
      add(head, Tor(0.17, 0.06, Math.PI * 1.6, 14), bone, [s * 0.28, 0.06, -0.05], [0, s * 1.3, 0], 1, 0.016);
    });
    for (let i = 0; i < 4; i++) add(head, Box(0.03, 0.06, 0.02), bone, [-0.06 + i * 0.04, -0.3, 0.38], [0.3, 0, 0], 1, 0.006);
    // left hand: the ledger
    limb(root, [-0.35, 2.7, 0], [-0.55, 2.1, 0.35], 0.07, robe);
    const book = grp(root, [-0.62, 2.0, 0.5], [-0.5, 0.4, 0]);
    add(book, Box(0.6, 0.06, 0.45), toon(0x5a1a1a), [0, 0, 0]);
    add(book, Box(0.27, 0.04, 0.42), toon(0xefe3c6), [-0.14, 0.05, 0], [0, 0, 0.12], 1, 0.008); add(book, Box(0.27, 0.04, 0.42), toon(0xefe3c6), [0.14, 0.05, 0], [0, 0, -0.12], 1, 0.008);
    // right hand: brass scales
    limb(root, [0.35, 2.7, 0], [0.7, 2.6, 0.3], 0.07, robe);
    const sc = grp(root, [0.75, 2.55, 0.35]);
    add(sc, Cyl(0.02, 0.02, 0.3, 4), brass, [0, -0.15, 0], [0, 0, 0], 1, 0);
    const beam = grp(sc, [0, -0.3, 0]);
    add(beam, Box(0.8, 0.03, 0.03), brass, [0, 0, 0], [0, 0, 0], 1, 0.008);
    const pans = [-1, 1].map(s => { const p = grp(beam, [s * 0.38, 0, 0]); add(p, Cyl(0.006, 0.006, 0.35, 3), brass, [0, -0.17, 0], [0, 0, 0], 1, 0); add(p, Cyl(0.14, 0.08, 0.05, 12), brass, [0, -0.36, 0], [0, 0, 0], 1, 0.01); return p; });
    const coins = [0, 1, 2, 3, 4, 5].map(i => add(root, Cyl(0.08, 0.08, 0.02, 12), coin, [0, 0, 0], [Math.PI / 2, 0, 0], 1, 0.01));
    return { root, accent: 0xff6a1a, yaw: 0.3, tick(t) {
      beam.rotation.z = Math.sin(t * 1.1) * 0.25; pans.forEach(p => { p.rotation.z = -beam.rotation.z; });
      head.rotation.y = Math.sin(t * 0.6) * 0.2; head.rotation.x = Math.sin(t * 0.9) * 0.05; root.children[0].scale.x = 1 + Math.sin(t * 1.4) * 0.02;
      coins.forEach((c, i) => { const a = t * 0.8 + (i / 6) * TAU; c.position.set(Math.cos(a) * 1.0, 1.6 + Math.sin(a * 2) * 0.3, Math.sin(a) * 0.8); c.rotation.z = t * 3 + i; });
    } };
  },

  // The Warren Beast: a giant rat bursting from its burrow mound; small eyes watch from every hole.
  warrenbeast() {
    const root = new THREE.Group(), earth = toon(0x6a4a2a), fur = toon(0x6a5a4a), pink = toon(0xd88a8a), tooth = toon(0xf2d84a);
    add(root, Sph(1.6, 24, 12, 0, TAU, 0, Math.PI / 2), earth, [0, 0, -0.3], [0, 0, 0], [1, 0.55, 0.9]);
    const holes = [[-1.0, 0.45, 0.3], [0.9, 0.5, 0.2], [-0.4, 0.8, -0.7], [0.6, 0.75, -0.8], [1.25, 0.25, -0.6]];
    const eyes = holes.map(([x, y, z]) => { add(root, Cyl(0.2, 0.2, 0.05, 12), toon(0x140c08), [x, y, z], [-0.5, 0, 0], 1, 0); return [-1, 1].map(s => add(root, Sph(0.035, 6, 4), glow(0x9aff5a), [x + s * 0.06, y + 0.03, z + 0.06], [0, 0, 0], 1, 0)); });
    for (let i = 0; i < 8; i++) add(root, Sph(0.12 + rnd() * 0.1, 8, 6), toon(0x7a5a3a), [(rnd() - 0.5) * 2.8, 0.1, 0.6 + rnd() * 0.4], [0, 0, 0], 1, 0.016);
    // the rat: front half out of the burrow
    const rat = grp(root, [0, 0.55, 0.5]); rat.scale.setScalar(1.55);
    add(rat, Sph(0.7, 16, 12), fur, [0, 0.2, -0.2], [0.4, 0, 0], [1, 0.9, 1.3]);
    for (let i = 0; i < 9; i++) add(rat, Cone(0.07, 0.3, 5), toon(0x4a3a2a), [(rnd() - 0.5) * 0.8, 0.75 + rnd() * 0.1, -0.5 + rnd() * 0.5], [-0.5 - rnd() * 0.4, 0, (rnd() - 0.5) * 0.6], 1, 0.012);
    const head = grp(rat, [0, 0.55, 0.55]);
    add(head, Sph(0.38, 14, 10), fur, [0, 0, 0], [0, 0, 0], [1, 0.9, 1.1]);
    add(head, Cone(0.26, 0.7, 12), fur, [0, -0.06, 0.5], [Math.PI / 2, 0, 0]);
    add(head, Sph(0.08, 8, 6), pink, [0, -0.04, 0.85], [0, 0, 0], 1, 0.014);
    [-1, 1].forEach(s => {
      add(head, Sph(0.22, 12, 8), pink, [s * 0.32, 0.32, -0.05], [0, s * 0.4, 0], [1, 1, 0.25], 0.016);
      add(head, Sph(0.08, 10, 8), glow(0xff3a1a), [s * 0.17, 0.12, 0.3], [0, 0, 0], 1, 0.014);
      for (let k = 0; k < 3; k++) add(head, Cyl(0.006, 0.006, 0.5, 3), toon(0x1a1a1a), [s * 0.26, -0.06 + k * 0.04, 0.72], [0, 0, s * (Math.PI / 2 - 0.1 + k * 0.1)], 1, 0);
    });
    const teeth = grp(head, [0, -0.22, 0.72]);
    [-1, 1].forEach(s => add(teeth, Box(0.07, 0.22, 0.05), tooth, [s * 0.04, -0.06, 0], [0.2, 0, 0], 1, 0.012));
    [-1, 1].forEach(s => { limb(rat, [s * 0.45, 0.1, 0.25], [s * 0.6, -0.4, 0.65], 0.1, fur); for (let k = 0; k < 3; k++) add(rat, Cone(0.03, 0.16, 5), toon(0xd8d0b8), [s * (0.52 + k * 0.07), -0.52, 0.78], [Math.PI / 2 + 0.5, 0, 0], 1, 0.01); });
    // tail coiling out of another hole
    const pts = []; for (let i = 0; i <= 24; i++) { const u = i / 24; pts.push(new THREE.Vector3(1.25 + Math.sin(u * 4) * 0.5 * u, 0.25 + u * 1.2, -0.6 + Math.cos(u * 4) * 0.4 * u)); }
    const tail = add(root, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 40, 0.06, 6), pink, [0, 0, 0], [0, 0, 0], 1, 0.016);
    return { root, accent: 0x9aff5a, yaw: 0.35, tick(t) {
      rat.position.y = 0.55 + Math.sin(t * 1.8) * 0.08; head.rotation.y = Math.sin(t * 0.9) * 0.3; head.rotation.x = Math.sin(t * 4.5) * 0.04; teeth.rotation.x = Math.max(0, Math.sin(t * 5)) * 0.15;
      eyes.forEach((pr, i) => pr.forEach(e => { e.visible = Math.sin(t * 1.3 + i * 2.1) > -0.6; })); tail.rotation.y = Math.sin(t * 1.2) * 0.15;
    } };
  },

  // The Fen Tiger: a striped cat of fen mud and moss, crouched low in the reeds by black water.
  fentiger() {
    const root = new THREE.Group(), d = grp(root, [0, 0, 0], [0, -Math.PI / 2, 0]), coat = toon(0xc8742a), stripe = toon(0x2a1a10), moss = toon(0x4a7a2a), belly = toon(0xe8c890);
    add(root, Cyl(1.8, 1.8, 0.04, 24), glass(0x2a3a3a, 0.8), [0, 0.03, 0], [0, 0, 0], [1, 1, 0.7], 0);
    const body = add(d, Cap(0.42, 1.5, 12), coat, [0, 0.75, 0], [0, 0, Math.PI / 2 + 0.08]);
    add(d, Sph(0.38, 12, 8), belly, [0.1, 0.55, 0], [0, 0, 0], [2.0, 0.5, 0.9]);
    for (let i = 0; i < 6; i++) add(d, Box(0.08, 0.5, 0.9), stripe, [-0.75 + i * 0.28, 0.95, 0], [0, 0, 0.15], [1, 1, 0.98], 0);
    for (let i = 0; i < 5; i++) add(d, Sph(0.1 + rnd() * 0.06, 8, 6), moss, [-0.6 + rnd() * 1.2, 1.15, (rnd() - 0.5) * 0.4], [0, 0, 0], [1.4, 0.7, 1], 0.012);
    [[0.75, 0.25], [0.75, -0.25], [-0.75, 0.25], [-0.75, -0.25]].forEach(([x, z], i) => { limb(d, [x, 0.6, z], [x + (i < 2 ? 0.35 : -0.1), 0.1, z], 0.13, coat); add(d, Sph(0.15, 10, 8), coat, [x + (i < 2 ? 0.42 : -0.1), 0.08, z], [0, 0, 0], [1.4, 0.6, 1]); });
    const head = grp(d, [1.35, 0.85, 0]);
    add(head, Sph(0.42, 16, 12), coat, [0, 0, 0], [0, 0, 0], [1.1, 0.95, 1]);
    add(head, Sph(0.24, 12, 10), belly, [0.32, -0.12, 0], [0, 0, 0], [0.9, 0.7, 1.1]);
    add(head, Sph(0.06, 8, 6), toon(0x3a1a1a), [0.52, -0.02, 0], [0, 0, 0], 1, 0.012);
    [-1, 1].forEach(s => {
      add(head, Cone(0.13, 0.22, 6), coat, [-0.05, 0.38, s * 0.22], [s * 0.3, 0, 0]);
      add(head, Sph(0.075, 10, 8), glow(0xffe14a), [0.3, 0.1, s * 0.18], [0, 0, 0], [0.6, 1, 1], 0.012);
      add(head, Box(0.02, 0.09, 0.02), toon(0x0a0a0a), [0.35, 0.1, s * 0.18], [0, 0, 0], 1, 0);
      for (let k = 0; k < 3; k++) add(head, Cyl(0.005, 0.005, 0.5, 3), toon(0xf2eedd), [0.45, -0.12 + k * 0.03, s * 0.25], [s * (Math.PI / 2 - 0.2 + k * 0.15), 0, 0], 1, 0);
      add(head, Box(0.18, 0.04, 0.04), stripe, [0, 0.22, s * 0.18], [0, 0, 0.3], 1, 0);
    });
    const jaw = add(head, Box(0.3, 0.06, 0.25), toon(0x7a1a1a), [0.35, -0.28, 0], [0, 0, -0.1], 1, 0.01);
    const tail = grp(d, [-1.15, 0.85, 0]);
    const tp = []; for (let i = 0; i <= 16; i++) { const u = i / 16; tp.push(new THREE.Vector3(-u * 0.9, u * 0.9 + Math.sin(u * 3) * 0.2, 0)); }
    add(tail, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(tp), 24, 0.07, 6), coat, [0, 0, 0], [0, 0, 0], 1, 0.016);
    const reeds = [];
    for (let i = 0; i < 22; i++) { const x = (rnd() - 0.5) * 3.2, z = 0.6 + rnd() * 0.9; reeds.push(add(root, Cone(0.03, 0.9 + rnd() * 0.8, 4), toon(rnd() < 0.5 ? 0x6a7a2a : 0x8a8a3a), [x, 0.5, z], [(rnd() - 0.5) * 0.2, 0, (rnd() - 0.5) * 0.3], 1, 0.01)); }
    return { root, accent: 0xffe14a, yaw: 0.55, side: true, tick(t) {
      body.scale.x = 1 + Math.sin(t * 2.2) * 0.04; head.rotation.y = Math.sin(t * 0.7) * 0.15; tail.rotation.z = Math.sin(t * 1.6) * 0.25; jaw.rotation.z = -0.1 - Math.max(0, Math.sin(t * 0.8)) * 0.3;
      reeds.forEach((r, i) => { r.rotation.z = Math.sin(t * 1.5 + i) * 0.08; });
    } };
  },

  // The Wild Man of Orford: the hairy sea-man caught in fishermen's nets, standing in the surf.
  wildman() {
    const root = new THREE.Group(), hair = toon(0x4a3a2a), skin = toon(0x8a9a88), weed = toon(0x3a6a3a), sea = glass(0x3a7a9a, 0.7), foam = toon(0xefffff);
    add(root, Cyl(1.9, 1.9, 0.3, 28), sea, [0, 0.15, 0], [0, 0, 0], 1, 0);
    const waves = [];
    for (let i = 0; i < 14; i++) { const a = (i / 14) * TAU; waves.push(add(root, Cone(0.2, 0.35, 6), foam, [Math.cos(a) * 1.55, 0.3, Math.sin(a) * 1.55], [0, 0, 0], [1, 1, 0.5], 0.014)); }
    limb(root, [-0.35, 0.1, 0], [-0.35, 1.0, 0], 0.22, hair); limb(root, [0.35, 0.1, 0], [0.35, 1.0, 0], 0.22, hair);
    const body = add(root, Sph(0.85, 16, 12), hair, [0, 1.65, 0], [0, 0, 0], [1.05, 1, 0.75]);
    add(root, Sph(0.5, 14, 10), skin, [0, 1.75, 0.4], [0, 0, 0], [1.1, 0.9, 0.5]);
    for (let i = 0; i < 18; i++) { const a = rnd() * TAU, b = rnd() * 1.2 - 0.3; add(root, Cone(0.07, 0.3, 5), hair, [Math.cos(a) * 0.85, 1.65 + b * 0.6, Math.sin(a) * 0.65], [b, a, 0.6], 1, 0.012); }
    for (let i = 0; i < 6; i++) add(root, Sph(0.05, 6, 4), toon(0xe8e0d0), [(rnd() - 0.5) * 1.2, 1.3 + rnd() * 0.8, 0.55], [0, 0, 0], 1, 0.01);
    const head = grp(root, [0, 2.55, 0.1]);
    add(head, Sph(0.38, 14, 10), hair);
    add(head, Sph(0.26, 12, 10), skin, [0, -0.05, 0.2], [0, 0, 0], [1, 1, 0.7]);
    [-1, 1].forEach(s => { add(head, Sph(0.06, 8, 6), glow(0x8fffe0), [s * 0.1, 0.0, 0.36], [0, 0, 0], 1, 0.01); add(head, Box(0.12, 0.03, 0.03), hair, [s * 0.1, 0.08, 0.36], [0, 0, -s * 0.3], 1, 0); });
    const beard = []; for (let i = 0; i < 9; i++) beard.push(add(head, Cone(0.05, 0.6 + rnd() * 0.4, 4), weed, [-0.22 + i * 0.055, -0.45, 0.3], [Math.PI, 0, 0], 1, 0.01));
    // arms: a net over one shoulder, a fish in the other hand
    const armL = grp(root, [-0.8, 2.05, 0]);
    limb(armL, [0, 0, 0], [-0.15, -0.6, 0.2], 0.17, hair); limb(armL, [-0.15, -0.6, 0.2], [0.05, -1.0, 0.45], 0.15, skin);
    const fish = grp(armL, [0.1, -1.1, 0.55], [0, 0, 0.9]);
    add(fish, Sph(0.2, 12, 8), toon(0xc8d8e0), [0, 0, 0], [0, 0, 0], [1.6, 0.6, 0.4]); add(fish, Cone(0.12, 0.2, 4), toon(0xa8b8c0), [-0.38, 0, 0], [0, 0, Math.PI / 2], [1, 1, 0.3]); add(fish, Sph(0.025, 6, 4), toon(0x0a0a0a), [0.22, 0.04, 0.07], [0, 0, 0], 1, 0);
    const armR = grp(root, [0.8, 2.05, 0]);
    limb(armR, [0, 0, 0], [0.35, 0.4, -0.1], 0.17, hair); limb(armR, [0.35, 0.4, -0.1], [0.2, 0.8, -0.35], 0.15, skin);
    add(armR, Sph(0.75, 10, 8), wire(0x2a2a1a), [-0.1, 0.0, -0.6], [0, 0, 0], [0.9, 1.1, 0.4], 0);
    for (let i = 0; i < 4; i++) add(armR, Sph(0.06, 6, 4), toon(0xe0a040), [-0.4 + i * 0.22, -0.65 - (i % 2) * 0.12, -0.6], [0, 0, 0], 1, 0.01);
    return { root, accent: 0x8fffe0, yaw: 0.35, tick(t) {
      body.scale.y = 1 + Math.sin(t * 1.7) * 0.03; head.rotation.y = Math.sin(t * 0.6) * 0.25; fish.rotation.y = Math.sin(t * 7) * 0.4;
      beard.forEach((b, i) => { b.rotation.z = Math.sin(t * 1.5 + i * 0.5) * 0.12; });
      waves.forEach((w, i) => { w.position.y = 0.3 + Math.sin(t * 2 + i * 0.9) * 0.1; w.scale.y = 0.8 + Math.sin(t * 2 + i * 0.9) * 0.4; });
    } };
  },

  // The Dockside King: a portly harbour king on a throne of shipping containers, under his own crane.
  docksideking() {
    const root = new THREE.Group(), viz = toon(0xff7a1a), navy = toon(0x2a3a5a), gold = toon(0xf2c33a), skin = toon(0xd8a080), steel = toon(0x5a6a70);
    const boxes = [[0, 0.35, -0.2, 0xb8322b, 2.2], [-0.7, 1.05, -0.5, 0x2a6ab0, 1.4], [0.75, 1.05, -0.5, 0x3a8a3a, 1.4]];
    boxes.forEach(([x, y, z, c, w]) => { add(root, Box(w, 0.7, 0.9), toon(c), [x, y, z]); for (let i = 0; i < 8; i++) add(root, Box(0.03, 0.66, 0.92), toon(c - 0x101010), [x - w / 2 + 0.15 + (i * (w - 0.3)) / 7, y, z], [0, 0, 0], 1, 0); });
    add(root, Box(1.2, 1.1, 0.35), toon(0xc8a040), [0, 1.4, -0.75]);
    // the king
    const k = grp(root, [0, 0.7, 0.1]);
    [-1, 1].forEach(s => { limb(k, [s * 0.3, 0.1, 0.1], [s * 0.35, 0.1, 0.7], 0.15, navy); limb(k, [s * 0.35, 0.1, 0.7], [s * 0.35, -0.5, 0.75], 0.13, navy); add(k, Box(0.28, 0.16, 0.4), toon(0x1a1a1a), [s * 0.35, -0.6, 0.85]); });
    const belly = add(k, Sph(0.62, 16, 12), viz, [0, 0.7, 0.05], [0, 0, 0], [1.1, 1, 0.9]);
    [-0.15, 0.15].forEach(y => add(k, Tor(0.6, 0.03, TAU, 20), toon(0xe8e8e0), [0, 0.7 + y, 0.05], [Math.PI / 2, 0, 0], [1.1, 0.9, 1], 0));
    const chain = []; for (let i = 0; i < 11; i++) { const a = Math.PI * 0.15 + (i / 10) * Math.PI * 0.7; chain.push(add(k, Tor(0.05, 0.018, TAU, 8), gold, [Math.cos(a) * 0.42, 1.12 - Math.sin(a) * 0.32, 0.45], [0, i % 2 ? Math.PI / 2 : 0, 0], 1, 0.008)); }
    add(k, Cyl(0.12, 0.12, 0.03, 12), gold, [0, 0.78, 0.6], [Math.PI / 2, 0, 0], 1, 0.01);
    const head = grp(k, [0, 1.45, 0.08]);
    add(head, Sph(0.32, 14, 10), skin, [0, 0, 0], [0, 0, 0], [1.1, 1, 1]);
    add(head, Sph(0.2, 12, 8), skin, [0, -0.18, 0.12], [0, 0, 0], [1.2, 0.7, 1]);
    add(head, Box(0.32, 0.05, 0.06), toon(0x3a2a1a), [0, -0.06, 0.3], [0, 0, 0], 1, 0.008);
    [-1, 1].forEach(s => add(head, Sph(0.04, 6, 4), toon(0x0a0a0a), [s * 0.11, 0.06, 0.3], [0, 0, 0], 1, 0));
    const cigar = grp(head, [0.12, -0.14, 0.33], [0, -0.4, -0.2]);
    add(cigar, Cyl(0.025, 0.025, 0.25, 6), toon(0x6a3a1a), [0, 0, 0.12], [Math.PI / 2, 0, 0], 1, 0.008);
    const ember = add(cigar, Sph(0.03, 6, 4), glow(0xff5a1a), [0, 0, 0.26], [0, 0, 0], 1, 0);
    add(head, Cyl(0.34, 0.36, 0.22, 14), toon(0xf2d24a), [0, 0.27, 0]); add(head, Cyl(0.45, 0.45, 0.03, 16), toon(0xf2d24a), [0, 0.18, 0.05], [0, 0, 0], 1, 0.012);
    for (let i = 0; i < 6; i++) { const a = (i / 6) * TAU; add(head, Cyl(0.025, 0.025, 0.35, 5), toon(0x8a5a3a), [Math.cos(a) * 0.3, 0.52, Math.sin(a) * 0.3], [0, 0, 0], 1, 0.01); add(head, Sph(0.04, 6, 4), gold, [Math.cos(a) * 0.3, 0.7, Math.sin(a) * 0.3], [0, 0, 0], 1, 0.008); }
    // anchor sceptre
    limb(k, [0.6, 1.0, 0.05], [0.8, 0.55, 0.45], 0.11, viz);
    const anchor = grp(k, [0.85, 0.5, 0.55]);
    add(anchor, Cyl(0.04, 0.04, 1.4, 6), steel, [0, 0.2, 0], [0, 0, 0], 1, 0.012); add(anchor, Tor(0.35, 0.05, Math.PI, 14), steel, [0, -0.35, 0], [0, 0, Math.PI], 1, 0.014);
    add(anchor, Tor(0.1, 0.03, TAU, 10), steel, [0, 0.95, 0], [0, 0, 0], 1, 0.01); add(anchor, Box(0.4, 0.05, 0.05), steel, [0, 0.65, 0], [0, 0, 0], 1, 0.01);
    limb(k, [-0.6, 1.0, 0.05], [-0.7, 0.4, 0.35], 0.11, viz);
    // the crane
    const crane = grp(root, [-1.25, 0, -0.9]);
    add(crane, Box(0.25, 3.4, 0.25), toon(0xf2d24a), [0, 1.7, 0]);
    for (let i = 0; i < 6; i++) add(crane, Box(0.04, 0.5, 0.27), toon(0x1a1a1a), [0, 0.4 + i * 0.5, 0], [0, 0, 0.7], 1, 0);
    const boom = grp(crane, [0, 3.35, 0]);
    add(boom, Box(2.6, 0.2, 0.2), toon(0xf2d24a), [1.1, 0, 0]); add(boom, Box(0.5, 0.35, 0.35), toon(0x3a3a3a), [-0.35, 0, 0]);
    const hook = grp(boom, [2.2, 0, 0]);
    add(hook, Cyl(0.008, 0.008, 1.4, 3), steel, [0, -0.7, 0], [0, 0, 0], 1, 0); add(hook, Tor(0.1, 0.035, Math.PI * 1.4, 10), steel, [0, -1.45, 0], [0, 0, 0.6], 1, 0.01);
    return { root, accent: 0xf2c33a, yaw: 0.3, tick(t) {
      belly.scale.y = 1 + Math.sin(t * 1.5) * 0.03; head.rotation.y = Math.sin(t * 0.5) * 0.2; ember.scale.setScalar(0.8 + Math.abs(Math.sin(t * 2)) * 0.6);
      boom.rotation.y = Math.sin(t * 0.3) * 0.25; hook.rotation.z = Math.sin(t * 1.4) * 0.12;
    } };
  },

  // The Scrap King: a colossus of cars. Tyre-stack legs, an engine-block waist, headlight eyes, a steering-wheel crown.
  scrapking() {
    const root = new THREE.Group(), tyre = toon(0x222020), paint = toon(0xb8322b), paint2 = toon(0x2a6ab0), chrome = toon(0xd8d8d0), rust = toon(0x8a5a3a);
    [-1, 1].forEach(s => { for (let i = 0; i < 3; i++) add(root, Tor(0.32, 0.14, TAU, 14), tyre, [s * 0.5, 0.15 + i * 0.3, 0], [Math.PI / 2, 0, i * 0.4]); add(root, Cyl(0.18, 0.18, 0.9, 10), chrome, [s * 0.5, 0.45, 0], [0, 0, 0], 1, 0.012); });
    add(root, Box(1.4, 0.55, 0.8), toon(0x5a5a60), [0, 1.15, 0]);
    for (let i = 0; i < 4; i++) add(root, Cyl(0.08, 0.08, 0.3, 8), chrome, [-0.45 + i * 0.3, 1.5, 0], [0, 0, 0], 1, 0.012);
    const torso = grp(root, [0, 2.15, 0]);
    add(torso, Box(1.7, 1.2, 1.0), paint);
    add(torso, Box(1.72, 0.35, 0.6), glass(0x9adaff, 0.7), [0, 0.45, 0.25], [0.5, 0, 0], 1, 0);
    add(torso, Box(1.0, 0.35, 0.08), chrome, [0, -0.25, 0.52], [0, 0, 0], 1, 0.012);
    for (let i = 0; i < 7; i++) add(torso, Box(0.03, 0.3, 0.1), toon(0x1a1a1a), [-0.45 + i * 0.15, -0.25, 0.55], [0, 0, 0], 1, 0);
    add(torso, Box(1.6, 0.12, 0.1), chrome, [0, -0.55, 0.55], [0, 0, 0], 1, 0.012);
    for (let i = 0; i < 6; i++) add(torso, Sph(0.08, 6, 4), rust, [(rnd() - 0.5) * 1.5, (rnd() - 0.5) * 0.8, 0.5], [0, 0, 0], [1, 1, 0.3], 0);
    // car-door shoulders and exhaust-pipe arms
    [-1, 1].forEach(s => {
      const sh = grp(torso, [s * 1.05, 0.35, 0], [0, 0, -s * 0.25]);
      add(sh, Box(0.15, 0.7, 1.0), paint2); add(sh, Box(0.16, 0.25, 0.6), glass(0x9adaff, 0.7), [0, 0.15, 0], [0, 0, 0], 1, 0); add(sh, Box(0.05, 0.05, 0.2), chrome, [s * 0.1, -0.1, 0.3], [0, 0, 0], 1, 0);
      const arm = grp(torso, [s * 1.05, 0, 0]);
      limb(arm, [0, 0, 0], [s * 0.3, -0.9, 0.2], 0.12, chrome);
      add(arm, Box(0.45, 0.4, 0.45), toon(0x4a4a50), [s * 0.35, -1.15, 0.25]);
      for (let k = 0; k < 3; k++) add(arm, Cyl(0.05, 0.05, 0.2, 6), toon(0x4a4a50), [s * 0.35 - 0.15 + k * 0.15, -1.4, 0.4], [0.3, 0, 0], 1, 0.01);
    });
    // head: two headlight eyes in a bonnet, steering-wheel crown with spark-plug spikes
    const head = grp(torso, [0, 0.95, 0.1]);
    add(head, Box(0.8, 0.5, 0.6), paint2);
    [-1, 1].forEach(s => { add(head, Cyl(0.13, 0.13, 0.06, 14), chrome, [s * 0.22, 0, 0.3], [Math.PI / 2, 0, 0], 1, 0.012); add(head, Cyl(0.1, 0.1, 0.07, 14), glow(0xfff2b0), [s * 0.22, 0, 0.31], [Math.PI / 2, 0, 0], 1, 0); });
    add(head, Box(0.5, 0.05, 0.05), chrome, [0, -0.18, 0.31], [0, 0, 0], 1, 0.008);
    const crown = grp(head, [0, 0.4, 0]);
    add(crown, Tor(0.35, 0.05, TAU, 20), toon(0x1a1a1a), [0, 0, 0], [Math.PI / 2, 0, 0], 1, 0.014);
    for (let i = 0; i < 3; i++) add(crown, Box(0.6, 0.04, 0.04), toon(0x1a1a1a), [0, 0, 0], [0, (i / 3) * Math.PI, 0], 1, 0);
    for (let i = 0; i < 7; i++) { const a = (i / 7) * TAU; add(crown, Cyl(0.03, 0.05, 0.3, 6), toon(0xf2eedd), [Math.cos(a) * 0.35, 0.18, Math.sin(a) * 0.35], [0, 0, 0], 1, 0.008); add(crown, Sph(0.035, 6, 4), gold(), [Math.cos(a) * 0.35, 0.36, Math.sin(a) * 0.35], [0, 0, 0], 1, 0); }
    // exhausts on the back, smoking
    [-1, 1].forEach(s => add(torso, Cyl(0.07, 0.07, 1.2, 8), chrome, [s * 0.5, 0.9, -0.5], [0, 0, 0], 1, 0.012));
    const smoke = [0, 1, 2, 3, 4, 5].map(() => add(root, Sph(0.1, 8, 6), toon(0x4a4a4a), [0, 0, 0], [0, 0, 0], 1, 0.012));
    return { root, accent: 0xfff2b0, yaw: 0.3, tick(t) {
      torso.rotation.z = Math.sin(t * 1.0) * 0.03; torso.position.y = 2.15 + Math.sin(t * 2) * 0.02; crown.rotation.y = t * 0.6; head.rotation.y = Math.sin(t * 0.6) * 0.15;
      smoke.forEach((p, i) => { const k = (t * 0.4 + i / 6) % 1, s = i % 2 ? 1 : -1; p.position.set(s * 0.5 + Math.sin(k * 4) * 0.1, 3.7 + k * 1.0, -0.5 - k * 0.2); p.scale.setScalar(0.6 + k * 2); p.visible = k < 0.95; });
    } };
  },

  // Mother Rust: a rusting water tower on six spider legs, a cluster of amber eyes, egg sacs hanging under her.
  motherrust() {
    const root = new THREE.Group(), rust = toon(0x8a4a2a), rust2 = toon(0xb8642a), dark = toon(0x4a2a1a), eggM = toon(0xffb02a, 0.35);
    const body = grp(root, [0, 2.3, 0]);
    add(body, Cyl(0.85, 0.85, 1.1, 18), rust);
    for (let i = 0; i < 3; i++) add(body, Tor(0.86, 0.04, TAU, 24), dark, [0, -0.4 + i * 0.4, 0], [Math.PI / 2, 0, 0], 1, 0);
    add(body, Cone(0.95, 0.6, 18), rust2, [0, 0.85, 0]);
    add(body, Cyl(0.06, 0.06, 0.4, 6), dark, [0, 1.3, 0], [0, 0, 0], 1, 0.012);
    for (let i = 0; i < 10; i++) { const a = rnd() * TAU; add(body, Sph(0.12, 6, 4), rust2, [Math.cos(a) * 0.82, (rnd() - 0.5) * 0.9, Math.sin(a) * 0.82], [0, 0, 0], [1, 1, 0.3], 0); }
    const drips = []; for (let i = 0; i < 8; i++) { const a = (i / 8) * TAU + 0.3; drips.push(add(body, Cone(0.04, 0.25, 5), toon(0xd8742a), [Math.cos(a) * 0.8, -0.65, Math.sin(a) * 0.8], [Math.PI, 0, 0], 1, 0.008)); }
    const eyes = [];
    [[0, 0.15], [-0.2, 0.05], [0.2, 0.05], [-0.12, -0.15], [0.12, -0.15], [0, -0.3]].forEach(([x, y], i) => eyes.push(add(body, Sph(i ? 0.08 : 0.12, 10, 8), glow(0xffb02a), [x, y, 0.84], [0, 0, 0], [1, 1, 0.6], 0.014)));
    const legs = [];
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * TAU + Math.PI / 6, L = grp(body, [Math.cos(a) * 0.75, -0.3, Math.sin(a) * 0.75], [0, -a, 0]);
      const k1 = [0.9, 0.6, 0], k2 = [1.5, -2.0, 0];
      limb(L, [0, 0, 0], k1, 0.07, rust, 0.016); limb(L, k1, k2, 0.05, rust, 0.016); add(L, Sph(0.1, 8, 6), dark, k1, [0, 0, 0], 1, 0.014);
      legs.push(L);
    }
    const eggs = [0, 1, 2, 3].map(i => add(body, Sph(0.16, 10, 8), eggM, [-0.35 + i * 0.23, -0.85 - (i % 2) * 0.12, 0.15], [0, 0, 0], [1, 1.3, 1], 0.012));
    const mites = [0, 1, 2, 3, 4, 5].map(i => { const m = grp(root); add(m, Sph(0.08, 8, 6), rust2, [0, 0.08, 0], [0, 0, 0], [1.3, 0.7, 1], 0.012); return m; });
    return { root, accent: 0xffb02a, yaw: 0.2, tick(t) {
      body.position.y = 2.3 + Math.sin(t * 1.3) * 0.06; body.rotation.y = Math.sin(t * 0.4) * 0.15;
      legs.forEach((l, i) => { l.rotation.z = Math.sin(t * 2 + i * 1.1) * 0.06; });
      eyes.forEach((e, i) => { e.visible = Math.sin(t * 0.9 + i * 1.7) > -0.85; });
      eggs.forEach((e, i) => e.scale.set(1, 1.3 + Math.sin(t * 3 + i) * 0.12, 1));
      drips.forEach((d2, i) => { d2.position.y = -0.65 - ((t * 0.5 + i * 0.3) % 1) * 0.6; });
      mites.forEach((m, i) => { const a = t * 0.6 + i; m.position.set(Math.cos(a) * (1.4 + i * 0.05), 0, Math.sin(a) * 1.1); m.rotation.y = -a; });
    } };
  },

  // The Warmonger: an armoured giant whose lower half is a tank, with a cannon arm, war drums and a banner.
  warmonger() {
    const root = new THREE.Group(), hull = toon(0x5a2a1a), armour = toon(0x3a3a3a), tread = toon(0x1a1a1a), fire = toon(0xff6a2a), brass = toon(0xc8a040);
    add(root, Box(1.8, 0.6, 1.4), hull, [0, 0.65, 0]);
    add(root, Box(1.4, 0.3, 1.2), armour, [0, 1.05, 0]);
    const wheels = [];
    [-1, 1].forEach(s => { add(root, Cap(0.3, 1.6, 10), tread, [0, 0.35, s * 0.8], [0, 0, Math.PI / 2], [1, 1, 0.7]); for (let i = 0; i < 4; i++) wheels.push(add(root, Cyl(0.2, 0.2, 0.12, 10), toon(0x5a5a5a), [-0.75 + i * 0.5, 0.35, s * 0.88], [Math.PI / 2, 0, 0], 1, 0.012)); });
    // war drums on the hull
    const drums = [-1, 1].map(s => { const d = grp(root, [s * 0.65, 1.0, 0.75]); add(d, Cyl(0.25, 0.25, 0.3, 14), toon(0x8a2a1a), [0, 0, 0], [Math.PI / 2, 0, 0]); add(d, Cyl(0.24, 0.24, 0.02, 14), toon(0xe8dcc0), [0, 0, 0.16], [Math.PI / 2, 0, 0], 1, 0); return d; });
    const sticks = [-1, 1].map(s => add(root, Cyl(0.02, 0.02, 0.4, 4), toon(0x6a4a2a), [s * 0.65, 1.35, 0.95], [0.6, 0, 0], 1, 0.008));
    // the giant
    const top = grp(root, [0, 1.25, 0]);
    add(top, Sph(0.7, 16, 12), armour, [0, 0.8, 0], [0, 0, 0], [1.1, 1, 0.8]);
    add(top, Box(0.9, 0.6, 0.15), hull, [0, 0.85, 0.5]);
    for (let i = 0; i < 4; i++) add(top, Cone(0.06, 0.25, 5), toon(0xd8d0b8), [-0.3 + i * 0.2, 1.4, 0.2], [0.3, 0, 0], 1, 0.01);
    const head = grp(top, [0, 1.65, 0.05]);
    add(head, Sph(0.32, 14, 10), armour, [0, 0, 0], [0, 0, 0], [1, 1.1, 1]);
    add(head, Box(0.4, 0.06, 0.05), glow(0xff6a2a), [0, 0.0, 0.3], [0, 0, 0], 1, 0);
    add(head, Cone(0.07, 0.45, 6), toon(0xd8d0b8), [0, 0.5, 0], [0, 0, 0], 1, 0.012);
    [-1, 1].forEach(s => add(head, Cone(0.06, 0.3, 6), toon(0xd8d0b8), [s * 0.3, 0.2, 0], [0, 0, -s * 1.0], 1, 0.012));
    // cannon arm
    const can = grp(top, [0.85, 1.0, 0]);
    add(can, Sph(0.28, 12, 8), hull);
    add(can, Cyl(0.16, 0.2, 1.6, 12), armour, [0.25, -0.2, 0.7], [Math.PI / 2 - 0.2, 0, 0]);
    add(can, Cyl(0.2, 0.2, 0.15, 12), brass, [0.25, -0.05, 1.5], [Math.PI / 2 - 0.2, 0, 0], 1, 0.012);
    const flash = add(can, Sph(0.2, 10, 8), glow(0xffb02a), [0.25, 0.0, 1.7], [0, 0, 0], 1, 0);
    // banner arm
    const arm = grp(top, [-0.85, 1.0, 0]);
    limb(arm, [0, 0, 0], [-0.25, -0.45, 0.25], 0.14, armour);
    add(arm, Cyl(0.035, 0.035, 2.4, 6), toon(0x6a4a2a), [-0.3, 0.2, 0.3], [0, 0, 0], 1, 0.012);
    const flag = add(arm, Box(0.03, 0.8, 0.7), fire, [-0.3, 1.0, 0.68]);
    add(flag, Sph(0.12, 8, 6), toon(0x1a1a1a), [0.02, 0.05, 0], [0, 0, 0], [0.3, 1, 1], 0);
    const smoke = [0, 1, 2, 3].map(() => add(root, Sph(0.12, 8, 6), toon(0x3a3a3a), [0, 0, 0], [0, 0, 0], 1, 0.012));
    return { root, accent: 0xff6a2a, yaw: 0.45, tick(t) {
      const beat = Math.max(0, Math.sin(t * 6)); drums.forEach(d => d.scale.setScalar(1 + beat * 0.06)); sticks.forEach((s, i) => { s.rotation.x = 0.6 - Math.max(0, Math.sin(t * 6 + i * Math.PI)) * 0.6; });
      top.rotation.y = Math.sin(t * 0.5) * 0.2; flag.rotation.y = Math.sin(t * 2.5) * 0.25; wheels.forEach(w => { w.rotation.y = t * 2; });
      flash.visible = (t % 3) < 0.15; flash.scale.setScalar(1 + ((t % 3) / 0.15) * 0.6);
      smoke.forEach((p, i) => { const k = (t * 0.4 + i / 4) % 1; p.position.set(-0.85 - k * 0.3, 1.2 + k * 1.2, -0.5); p.scale.setScalar(0.6 + k * 2); });
    } };
  },

  // The Gauntlet: race day, built from the gym floor. A wall-ball head, a race-clock chest, kettlebell fists,
  // weight-plate shoulders and sled legs, on a running track.
  gauntlet() {
    const root = new THREE.Group(), black = toon(0x2a2a2a), yel = toon(0xffe14a), steel = toon(0x9aa0a2), red = toon(0xd8322b);
    add(root, Tor(1.6, 0.1, TAU, 40), toon(0xd8642a), [0, 0.04, 0], [Math.PI / 2, 0, 0], [1, 0.7, 1], 0.014);
    add(root, Tor(1.35, 0.03, TAU, 40), toon(0xefefef), [0, 0.06, 0], [Math.PI / 2, 0, 0], [1, 0.7, 1], 0);
    // sled legs
    [-1, 1].forEach(s => {
      add(root, Box(0.25, 0.1, 1.2), steel, [s * 0.45, 0.08, 0.1]); add(root, Cyl(0.06, 0.06, 1.1, 8), steel, [s * 0.45, 0.6, -0.35], [0, 0, 0], 1, 0.012);
      add(root, Cyl(0.06, 0.06, 0.9, 8), steel, [s * 0.45, 0.55, 0.25], [0.5, 0, 0], 1, 0.012);
      add(root, Cyl(0.3, 0.3, 0.08, 16), black, [s * 0.68, 0.35, 0.1], [0, 0, Math.PI / 2], 1, 0.014); add(root, Cyl(0.08, 0.08, 0.1, 8), yel, [s * 0.7, 0.35, 0.1], [0, 0, Math.PI / 2], 1, 0);
    });
    const torso = grp(root, [0, 1.75, 0]);
    add(torso, Box(1.2, 1.1, 0.7), black);
    add(torso, Box(1.24, 0.12, 0.74), yel, [0, -0.5, 0], [0, 0, 0], 1, 0.012);
    // race clock
    add(torso, Box(0.9, 0.38, 0.06), toon(0x0a0a0a), [0, 0.15, 0.36], [0, 0, 0], 1, 0.012);
    const digits = [];
    for (let i = 0; i < 4; i++) { const d = grp(torso, [-0.3 + i * 0.2 + (i > 1 ? 0.04 : 0), 0.15, 0.4]); [[0, 0.11, 0.12, 0.025], [0, 0, 0.12, 0.025], [0, -0.11, 0.12, 0.025], [-0.06, 0.055, 0.025, 0.1], [0.06, 0.055, 0.025, 0.1], [-0.06, -0.055, 0.025, 0.1], [0.06, -0.055, 0.025, 0.1]].forEach(([x, y, w, h]) => add(d, Box(w, h, 0.02), glow(0xff3a1a), [x, y, 0], [0, 0, 0], 1, 0)); digits.push(d); }
    add(torso, Sph(0.025, 6, 4), glow(0xff3a1a), [0.02, 0.2, 0.4], [0, 0, 0], 1, 0); add(torso, Sph(0.025, 6, 4), glow(0xff3a1a), [0.02, 0.1, 0.4], [0, 0, 0], 1, 0);
    add(torso, Box(0.5, 0.12, 0.05), red, [0, -0.2, 0.36], [0, 0, 0], 1, 0.01);
    // weight-plate shoulders, rower-rail arms, kettlebell fists
    const fists = [];
    [-1, 1].forEach(s => {
      add(torso, Cyl(0.42, 0.42, 0.12, 20), black, [s * 0.72, 0.45, 0], [0, 0, Math.PI / 2], 1, 0.016);
      add(torso, Tor(0.42, 0.03, TAU, 20), yel, [s * 0.79, 0.45, 0], [0, Math.PI / 2, 0], 1, 0);
      add(torso, Cyl(0.07, 0.07, 0.2, 10), steel, [s * 0.85, 0.45, 0], [0, 0, Math.PI / 2], 1, 0.01);
      const arm = grp(torso, [s * 0.8, 0.3, 0]);
      add(arm, Box(0.16, 1.0, 0.16), steel, [s * 0.12, -0.5, 0.1], [0.2, 0, -s * 0.15]);
      const f = grp(arm, [s * 0.2, -1.1, 0.25]);
      add(f, Sph(0.26, 14, 10), black, [0, -0.08, 0]); add(f, Tor(0.15, 0.05, Math.PI, 12), black, [0, 0.12, 0], [0, 0, 0], 1, 0.012); add(f, Cyl(0.27, 0.22, 0.08, 14), yel, [0, -0.3, 0], [0, 0, 0], 1, 0.01);
      fists.push(f);
    });
    // wall-ball head with a visor
    const head = grp(torso, [0, 0.9, 0]);
    add(head, Sph(0.38, 18, 14), red);
    add(head, Tor(0.38, 0.03, TAU, 24), black, [0, 0, 0], [0, 0, 0], 1, 0); add(head, Tor(0.38, 0.03, TAU, 24), black, [0, 0, 0], [0, Math.PI / 2, 0], 1, 0);
    add(head, Box(0.5, 0.12, 0.12), toon(0x1a1a1a), [0, 0.02, 0.32], [0, 0, 0], 1, 0.012);
    const visor = add(head, Box(0.44, 0.06, 0.06), glow(0xffe14a), [0, 0.02, 0.39], [0, 0, 0], 1, 0);
    // a SkiErg pull on the back
    add(torso, Box(0.15, 1.6, 0.15), black, [0, 0.6, -0.45]); add(torso, Tor(0.12, 0.03, TAU, 10), yel, [-0.15, 1.35, -0.45], [0, 0, 0], 1, 0.01); add(torso, Tor(0.12, 0.03, TAU, 10), yel, [0.15, 1.35, -0.45], [0, 0, 0], 1, 0.01);
    return { root, accent: 0xffe14a, yaw: 0.35, tick(t) {
      torso.position.y = 1.75 + Math.abs(Math.sin(t * 3)) * 0.05; head.rotation.y = Math.sin(t * 0.8) * 0.2;
      fists.forEach((f, i) => { f.position.y = -1.1 + Math.sin(t * 3 + i * Math.PI) * 0.12; });
      digits.forEach((d, i) => { d.visible = i < 3 || Math.sin(t * 6) > 0; });
      visor.scale.x = 0.8 + Math.abs(Math.sin(t * 1.5)) * 0.25;
    } };
  },
};
function gold() { return toon(0xf2c33a); }

// ---- slots: one live scene per place a leader is drawn ----------------------------------------
const slots = new Map();
const now = () => performance.now() / 1000;
function build(id) {
  const f = MODELS[id]; if (!f) return null;
  const sc = new THREE.Scene(), M = f();
  sc.add(new THREE.HemisphereLight(0xffe6c0, 0x40302a, 1.3));
  const key = new THREE.DirectionalLight(0xffffff, 2.2); key.position.set(-3, 5, 4); sc.add(key);
  const rim = new THREE.DirectionalLight(M.accent, 2.4); rim.position.set(3, 2, -4); sc.add(rim);
  const flash = new THREE.PointLight(0xff2a1a, 0, 6); sc.add(flash);
  const holder = new THREE.Group(); holder.add(M.root); sc.add(holder);
  const shadow = new THREE.Mesh(new THREE.CircleGeometry(1, 28), glass(0x17110d, 0.28)); shadow.rotation.x = -Math.PI / 2; shadow.position.y = 0.005; holder.add(shadow);
  // the aura ring shown while powered
  const aura = new THREE.Mesh(new THREE.TorusGeometry(1, 0.035, 6, 48), glow(M.accent)); aura.rotation.x = Math.PI / 2; aura.position.y = 0.03; aura.visible = false; holder.add(aura);
  M.tick(0, { hp: 1 });
  const box = new THREE.Box3().setFromObject(M.root), size = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3());
  const foot = Math.max(size.x, size.z) * 0.5;
  shadow.scale.set(foot * 0.9, foot * 0.7, 1); aura.scale.setScalar(foot * 0.95);
  const cam = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
  return { id, sc, M, holder, cam, flash, aura, size, c, foot, hit: -9, pow: -9, def: -9, defeated: false, spin: 0, aspect: 0 };
}
function frame(s, aspect, zoom) {
  if (s.aspect === aspect && s.zoom === zoom) return;
  s.aspect = aspect; s.zoom = zoom;
  const { cam, size, c } = s, v = (cam.fov * Math.PI) / 180, w = Math.max(size.x, size.z) * 0.92, h = size.y;
  cam.aspect = aspect; cam.updateProjectionMatrix();
  const dh = (h / 2) / Math.tan(v / 2), dw = (w / 2) / (Math.tan(v / 2) * aspect);
  const d = Math.max(dh, dw) * 1.12 * (zoom || 1) + Math.max(size.x, size.z) * 0.35;
  cam.position.set(c.x, c.y + h * 0.1, c.z + d); cam.lookAt(c.x, c.y - h * 0.02, c.z);
}
function slot(key, id) {
  let s = slots.get(key);
  if (!s || s.id !== id) { s = build(id); if (!s) return null; slots.set(key, s); }
  return s;
}

const api = {
  ok: !!R, scale: 1,
  has: id => !!R && !!MODELS[id],
  ids: () => Object.keys(MODELS),
  // Draw leader `id` into the box x, y, w, h of 2D context g. key: the slot ('title0', 'duel1', ...).
  // o: { mirror, hp (0..1), powered, zoom (>1 pulls back), spin (extra yaw) }
  draw(g, id, x, y, w, h, key, o = {}) {
    if (!R || w < 4 || h < 4) return false;
    o = { hp: 1, ...o };
    const s = slot(key, id); if (!s) return false;
    const k = Math.min(api.scale, MAXW / w, MAXH / h), pw = Math.max(2, Math.round(w * k)), ph = Math.max(2, Math.round(h * k));
    frame(s, pw / ph, o.zoom || 1);
    const t = now(), yaw = (s.M.yaw || 0.3) * (o.mirror ? -1 : 1) + (o.mirror && s.M.side ? Math.PI : 0) + (o.spin || 0);
    s.M.tick(t, o);
    // reactions: hit (shake and a red flash), power (a swell, then a turning ring), defeat (falls and sinks)
    const th = t - s.hit, tp = t - s.pow, td = t - s.def;
    s.holder.position.set(0, 0, 0); s.holder.rotation.set(0, yaw, 0); s.holder.scale.setScalar(1);
    if (th < 0.45) { const f = 1 - th / 0.45; s.holder.position.x = Math.sin(th * 55) * 0.08 * f * s.size.y; s.holder.rotation.x = -0.12 * f; s.flash.intensity = 30 * f; s.flash.position.set(s.c.x, s.c.y, s.c.z + s.size.z); } else s.flash.intensity = 0;
    if (tp < 1.2) s.holder.scale.setScalar(1 + Math.sin((tp / 1.2) * Math.PI) * 0.12);
    s.aura.visible = !!o.powered; if (o.powered) { s.aura.rotation.z = t * 1.5; s.aura.scale.setScalar(s.foot * (0.95 + Math.sin(t * 4) * 0.04)); }
    if (s.defeated) { const f = Math.min(1, td / 0.9); s.holder.rotation.z = (o.mirror ? 1 : -1) * f * 1.35; s.holder.position.y = -f * s.size.y * 0.15; s.holder.position.x += (o.mirror ? 1 : -1) * f * s.size.y * 0.2; }
    R.setViewport(0, 0, pw, ph); R.setScissor(0, 0, pw, ph); R.setClearColor(0x000000, 0); R.clear();
    R.render(s.sc, s.cam);
    g.drawImage(R.domElement, 0, MAXH - ph, pw, ph, x, y, w, h);
    return true;
  },
  react(key, kind) {
    const s = slots.get(key); if (!s) return;
    const t = now();
    if (kind === 'hit') s.hit = t; else if (kind === 'power') s.pow = t;
    else if (kind === 'defeat') { if (!s.defeated) { s.defeated = true; s.def = t; } }
    else if (kind === 'reset') { s.defeated = false; s.hit = s.pow = s.def = -9; }
  },
  forget(key) { slots.delete(key); },
};
window.Ashfall3D = api;
window.dispatchEvent(new Event('ashfall3d'));
