// The Ashlands in 3D: the made-up world the km wallet walks you around, seen from above at an angle.
// Low-poly, flat-shaded land built from world.png (height, ground class, water depth) in 750 m chunks around
// the hero, with trees, rocks and reeds by ground type, towns and landmarks you have uncovered, foe camps,
// junk to smash and a hooded scout. The game's own 2D canvas sits on top and draws the controls and panels;
// this canvas sits underneath. Unexplored ground is greyed by the fog of war and hides every place in it.
import * as THREE from './vendor/three.module.min.js';

const AW = { ok: false, ready: false };
window.AshWorld = AW;

let R = null;
try {
  R = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  R.outputColorSpace = THREE.SRGBColorSpace;
  R.domElement.id = 'world3d';
  Object.assign(R.domElement.style, { position: 'fixed', left: '0', top: '0', zIndex: '0', display: 'none', touchAction: 'none' });
  document.body.appendChild(R.domElement);
  AW.ok = true;
} catch (e) { R = null; }

const HAZE = new THREE.Color('#d8b88c');
const scene = new THREE.Scene();
scene.background = HAZE.clone();
scene.fog = new THREE.Fog(HAZE, 300, 1200);
const cam = new THREE.PerspectiveCamera(42, 16 / 9, 1, 6000);
scene.add(new THREE.HemisphereLight(0xfff0d8, 0x5a4632, 1.55));
const sun = new THREE.DirectionalLight(0xffe2b0, 1.9);
sun.position.set(-0.55, 1, 0.35); scene.add(sun);

let G = null;           // the land: cols, rows, cx, cz, hgt, cls, dep, size, palette, effort
const CH = 64;          // cells per chunk side
const chunks = new Map();
const ink = new THREE.MeshBasicMaterial({ color: 0x17110d, side: THREE.BackSide });

// ---- small helpers --------------------------------------------------------------------------------------
const hash = (i, j, s = 0) => { let x = (Math.imul(i, 73856093) ^ Math.imul(j, 19349663) ^ Math.imul(s + 7, 83492791)) >>> 0;
  x ^= x >>> 13; x = Math.imul(x, 0x5bd1e995) >>> 0; x ^= x >>> 15; return (x >>> 0) / 4294967296; };
function rng(seed) { let s = seed >>> 0 || 1; return () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; }; }
const cellH = (i, j) => { i = Math.max(0, Math.min(G.cols - 1, i)); j = Math.max(0, Math.min(G.rows - 1, j)); return G.hgt[j * G.cols + i]; };
const cellC = (i, j) => (i < 0 || j < 0 || i >= G.cols || j >= G.rows) ? 0 : G.cls[j * G.cols + i];
const cellD = (i, j) => (i < 0 || j < 0 || i >= G.cols || j >= G.rows) ? 0 : G.dep[j * G.cols + i] / 2;
// ground height at a point (bilinear between cell centres)
function groundAt(x, z) {
  const fx = x / G.cx - 0.5, fz = z / G.cz - 0.5, i = Math.floor(fx), j = Math.floor(fz), a = fx - i, b = fz - j;
  return (cellH(i, j) * (1 - a) + cellH(i + 1, j) * a) * (1 - b) + (cellH(i, j + 1) * (1 - a) + cellH(i + 1, j + 1) * a) * b;
}
const SEA = 0, GRASS = 1, RUINS = 2, HEATH = 3, FOREST = 4, MARSH = 5, SHALLOWS = 6, DEEP = 7, SAND = 8, ROCK = 9, SNOW = 10, CLIFF = 11, PATH = 12;
// where feet stand: on a bridge over water, else the ground (wading in shallows)
function standAt(x, z) {
  const i = Math.floor(x / G.cx), j = Math.floor(z / G.cz), g = groundAt(x, z);
  if (cellC(i, j) === PATH && cellD(i, j) > 0) return Math.max(g, cellH(i, j) + cellD(i, j) + 0.5);
  return g;
}
AW.groundAt = (x, z) => (G ? standAt(x, z) : 0);

// geometry with per-vertex colour, merged from parts: [geometry, colour, matrix]
function merged(parts) {
  const pos = [], col = [], c = new THREE.Color(), v = new THREE.Vector3();
  for (const [geo0, hex, m] of parts) {
    const geo = geo0.index ? geo0.toNonIndexed() : geo0, p = geo.attributes.position; c.set(hex);
    for (let k = 0; k < p.count; k++) { v.fromBufferAttribute(p, k); if (m) v.applyMatrix4(m); pos.push(v.x, v.y, v.z); col.push(c.r, c.g, c.b); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  g.computeVertexNormals(); return g;
}
const M4 = (x = 0, y = 0, z = 0, sx = 1, sy = 1, sz = 1, ry = 0, rx = 0, rz = 0) => new THREE.Matrix4().compose(
  new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)), new THREE.Vector3(sx, sy, sz));

// ---- fog of war: explored ground, 512 x 512 over the world, kept on the CPU and sent to the GPU ---------------
const FS = 512, mask = new Uint8Array(FS * FS);
const fogTex = new THREE.DataTexture(mask, FS, FS, THREE.RedFormat, THREE.UnsignedByteType);
fogTex.magFilter = fogTex.minFilter = THREE.LinearFilter; fogTex.needsUpdate = true;
const FOGU = { uFog: { value: fogTex }, uFogK: { value: 1 / 12000 } };
let fogDirty = 0, fogVersion = 0;
function stamp(x, z, r) {
  const k = FS / G.size, cx = x * k, cz = z * k, rp = Math.max(2, r * k), fe = rp * 0.45;
  for (let j = Math.max(0, Math.floor(cz - rp)); j <= Math.min(FS - 1, Math.ceil(cz + rp)); j++)
    for (let i = Math.max(0, Math.floor(cx - rp)); i <= Math.min(FS - 1, Math.ceil(cx + rp)); i++) {
      const d = Math.hypot(i + 0.5 - cx, j + 0.5 - cz), v = Math.round(Math.max(0, Math.min(1, (rp - d) / fe)) * 255);
      if (v > mask[j * FS + i]) mask[j * FS + i] = v;
    }
  fogDirty = 1;
}
function stampLine(a, b, r) {
  const d = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(1, Math.ceil(d / (r * 0.35)));
  for (let s = 0; s <= n; s++) stamp(a[0] + (b[0] - a[0]) * s / n, a[1] + (b[1] - a[1]) * s / n, r);
}
// lines: arrays of [x, z]; discs: [x, z, r]
AW.fogReset = (lines, discs, r) => {
  if (!G) return; mask.fill(0);
  for (const L of lines) { if (L.length === 1) stamp(L[0][0], L[0][1], r); for (let k = 1; k < L.length; k++) stampLine(L[k - 1], L[k], r); }
  for (const [x, z, rr] of discs) stamp(x, z, rr);
};
AW.fogAdd = (a, b, r) => { if (G) stampLine(a, b, r); };
const explored = (x, z) => { if (!G) return 0; const i = Math.floor(x / G.size * FS), j = Math.floor(z / G.size * FS); return i < 0 || j < 0 || i >= FS || j >= FS ? 0 : mask[j * FS + i] / 255; };
AW.explored = explored;
// a 2D picture of the fog for the minimap: dark where unexplored
const fogCanvas = document.createElement('canvas'); fogCanvas.width = fogCanvas.height = 256;
let fogCanvasAt = -1;
AW.fogCanvas = () => {
  if (fogCanvasAt !== fogVersion) {
    fogCanvasAt = fogVersion;
    const g = fogCanvas.getContext('2d'), im = g.createImageData(256, 256), d = im.data;
    for (let j = 0; j < 256; j++) for (let i = 0; i < 256; i++) {
      const e = mask[(j * 2) * FS + i * 2] / 255, o = (j * 256 + i) * 4;
      d[o] = 30; d[o + 1] = 22; d[o + 2] = 17; d[o + 3] = Math.round((1 - e) * 220);
    }
    g.putImageData(im, 0, 0);
  }
  return fogCanvas;
};

// grey and dim what lies under the fog
function fogify(m) {
  m.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, FOGU);
    sh.vertexShader = 'varying vec3 vWp;\n' + sh.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
      vec4 wp_ = vec4(transformed, 1.0);
      #ifdef USE_INSTANCING
      wp_ = instanceMatrix * wp_;
      #endif
      vWp = (modelMatrix * wp_).xyz;`);
    sh.fragmentShader = 'uniform sampler2D uFog;\nuniform float uFogK;\nvarying vec3 vWp;\n' + sh.fragmentShader.replace('#include <fog_fragment>', `
      float ex_ = texture2D(uFog, vWp.xz * uFogK).r;
      float gy_ = dot(gl_FragColor.rgb, vec3(0.3, 0.59, 0.11));
      gl_FragColor.rgb = mix(mix(vec3(gy_) * 0.62, vec3(0.36, 0.31, 0.27), 0.5), gl_FragColor.rgb, ex_);
      #include <fog_fragment>`);
  };
  return m;
}
const landMat = fogify(new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true }));
const waterMat = fogify(new THREE.MeshLambertMaterial({ color: 0x3d8db0, transparent: true, opacity: 0.84, flatShading: true }));
const propMat = fogify(new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true }));
const bridgeMat = fogify(new THREE.MeshLambertMaterial({ color: 0x7a5530, flatShading: true }));
const solid = {}; const mat = c => solid[c] || (solid[c] = new THREE.MeshLambertMaterial({ color: c, flatShading: true }));
const glowMat = c => solid['g' + c] || (solid['g' + c] = new THREE.MeshBasicMaterial({ color: c }));

// ---- props: one merged mesh each, drawn instanced per chunk -------------------------------------------------
const PROPS = {
  pine: merged([[new THREE.CylinderGeometry(0.35, 0.5, 3, 5), '#5a4030', M4(0, 1.5)], [new THREE.ConeGeometry(3.2, 6.5, 6, 1, true), '#3f6a3a', M4(0, 5.6)],
    [new THREE.ConeGeometry(2.3, 5, 6, 1, true), '#4c7a40', M4(0, 8.4)]]),
  oak: merged([[new THREE.CylinderGeometry(0.4, 0.6, 3.6, 5), '#5a4030', M4(0, 1.8)], [new THREE.IcosahedronGeometry(3.4, 0), '#6a8a42', M4(0, 5.6, 0, 1, 0.85, 1)]]),
  dead: merged([[new THREE.CylinderGeometry(0.2, 0.45, 6, 4), '#6a5a4a', M4(0, 3)], [new THREE.CylinderGeometry(0.1, 0.2, 3, 3), '#6a5a4a', M4(0.9, 4.6, 0, 1, 1, 1, 0, 0, -0.8)],
    [new THREE.CylinderGeometry(0.1, 0.18, 2.4, 3), '#6a5a4a', M4(-0.7, 3.9, 0, 1, 1, 1, 0, 0, 0.9)]]),
  shrub: merged([[new THREE.IcosahedronGeometry(1.3, 0), '#8a8a4a', M4(0, 0.7, 0, 1, 0.7, 1)], [new THREE.IcosahedronGeometry(0.9, 0), '#9a8a50', M4(1, 0.5, 0.4, 1, 0.7, 1)]]),
  reed: merged([0, 1, 2, 3].map(k => [new THREE.ConeGeometry(0.18, 2.6, 3), '#9aa060', M4(Math.cos(k * 1.7) * 0.8, 1.3, Math.sin(k * 1.7) * 0.8, 1, 1, 1, 0, 0.12 * Math.sin(k), 0.12 * Math.cos(k))])),
  boulder: merged([[new THREE.DodecahedronGeometry(1.8, 0), '#8a8278', M4(0, 0.6, 0, 1.2, 0.8, 1)]]),
  rubble: merged([[new THREE.BoxGeometry(2.4, 1.2, 1.8), '#9a8470', M4(0, 0.4, 0, 1, 1, 1, 0.4)], [new THREE.BoxGeometry(1.4, 0.8, 1.4), '#7a6a5a', M4(1.5, 0.3, 0.8, 1, 1, 1, 1.1, 0.2)]]),
};
// which props grow where: [class, prop, chance per cell, min scale, max scale]
const GROWS = [[FOREST, 'pine', 0.34, 0.8, 1.35], [FOREST, 'oak', 0.08, 0.8, 1.2], [GRASS, 'oak', 0.012, 0.8, 1.3], [GRASS, 'boulder', 0.006, 0.5, 1.2],
  [HEATH, 'shrub', 0.14, 0.7, 1.4], [HEATH, 'dead', 0.015, 0.8, 1.2], [MARSH, 'reed', 0.3, 0.8, 1.3], [ROCK, 'boulder', 0.09, 0.6, 1.8],
  [RUINS, 'rubble', 0.12, 0.7, 1.4], [SAND, 'dead', 0.01, 0.7, 1.1], [SNOW, 'boulder', 0.015, 0.6, 1.4]];

// ---- terrain chunks -------------------------------------------------------------------------------------------
function buildChunk(ci, cj) {
  const n = CH + 1, i0 = ci * CH, j0 = cj * CH, pos = new Float32Array(n * n * 3), col = new Float32Array(n * n * 3);
  const surf = new Float32Array(n * n).fill(NaN), c = new THREE.Color();
  const pal = G.palette;
  for (let b = 0; b < n; b++) for (let a = 0; a < n; a++) {
    const i = Math.min(i0 + a, G.cols - 1), j = Math.min(j0 + b, G.rows - 1), h = cellH(i, j), k = cellC(i, j), v = b * n + a;
    pos[v * 3] = (i0 + a + 0.5) * G.cx; pos[v * 3 + 1] = h; pos[v * 3 + 2] = (j0 + b + 0.5) * G.cz;
    const slope = Math.hypot(cellH(i + 1, j) - cellH(i - 1, j), cellH(i, j + 1) - cellH(i, j - 1)) / (2 * G.cx);
    c.copy(pal[k === SEA ? SAND : k]);
    if (k === SEA) c.multiplyScalar(0.6);
    const n0 = 0.9 + 0.2 * hash(i, j, 3);
    c.multiplyScalar(n0 * (1 - Math.min(0.25, slope * 0.25)));
    col[v * 3] = c.r; col[v * 3 + 1] = c.g; col[v * 3 + 2] = c.b;
    // water surface: the sea at 0, rivers and lakes on their depth; dry cells by the water take the water's level
    let s = k === SEA ? 0 : cellD(i, j) > 0 ? h + cellD(i, j) : NaN;
    if (Number.isNaN(s)) for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
      const kk = cellC(i + di, j + dj), w = kk === SEA ? 0 : cellD(i + di, j + dj) > 0 ? cellH(i + di, j + dj) + cellD(i + di, j + dj) : NaN;
      if (!Number.isNaN(w) && (Number.isNaN(s) || w > s)) s = w;
    }
    surf[v] = s;
  }
  const idx = [], widx = [];
  for (let b = 0; b < CH; b++) for (let a = 0; a < CH; a++) {
    const v = b * n + a, q = [v, v + 1, v + n, v + n + 1];
    idx.push(q[0], q[2], q[1], q[1], q[2], q[3]);
    if (q.every(u => !Number.isNaN(surf[u]))) widx.push(q[0], q[2], q[1], q[1], q[2], q[3]);
  }
  const grp = new THREE.Group();
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  geo.setIndex(idx); geo.computeVertexNormals(); geo.computeBoundingSphere();
  const land = new THREE.Mesh(geo, landMat); land.userData.land = true; grp.add(land);
  if (widx.length) {
    const wp = new Float32Array(n * n * 3);
    for (let v = 0; v < n * n; v++) { wp[v * 3] = pos[v * 3]; wp[v * 3 + 1] = Number.isNaN(surf[v]) ? pos[v * 3 + 1] - 2 : surf[v] - 0.15; wp[v * 3 + 2] = pos[v * 3 + 2]; }
    const wg = new THREE.BufferGeometry(); wg.setAttribute('position', new THREE.BufferAttribute(wp, 3)); wg.setIndex(widx); wg.computeVertexNormals();
    grp.add(new THREE.Mesh(wg, waterMat));
  }
  // bridges: where a path crosses water, planks along its line at the water's surface, with posts
  const planks = [], X0 = i0 * G.cx, Z0 = j0 * G.cz, X1 = (i0 + CH) * G.cx, Z1 = (j0 + CH) * G.cz;
  for (const B of G.bridges) {
    const mx = (B[0] + B[2]) / 2, mz = (B[1] + B[3]) / 2; if (mx < X0 || mx >= X1 || mz < Z0 || mz >= Z1) continue;
    const len = Math.hypot(B[2] - B[0], B[3] - B[1]), rot = Math.atan2(-(B[3] - B[1]), B[2] - B[0]);
    planks.push([new THREE.BoxGeometry(len + 4, 0.7, B[5]), '#7a5530', M4(mx, B[4], mz, 1, 1, 1, rot)]);
    for (const s of [-1, 1]) planks.push([new THREE.BoxGeometry(len + 4, 0.9, 0.4), '#5a3e24', M4(mx - Math.sin(rot) * s * B[5] / 2, B[4] + 0.8, mz - Math.cos(rot) * s * B[5] / 2, 1, 1, 1, rot)]);
    for (let t = 0; t <= len; t += 9) { const px = B[0] + (B[2] - B[0]) * t / Math.max(len, 1), pz = B[1] + (B[3] - B[1]) * t / Math.max(len, 1);
      planks.push([new THREE.CylinderGeometry(0.35, 0.35, 8, 5), '#4a3220', M4(px, B[4] - 3.6, pz)]); }
  }
  if (planks.length) grp.add(new THREE.Mesh(merged(planks), propMat));
  // trees, shrubs, reeds and rocks
  const lists = {};
  for (let b = 0; b < CH; b++) for (let a = 0; a < CH; a++) {
    const i = i0 + a, j = j0 + b, k = cellC(i, j);
    if (cellD(i, j) > 0) continue;
    for (const [cl, prop, p, s0, s1] of GROWS) {
      if (cl !== k || hash(i, j, prop.length) >= p) continue;
      const x = (i + 0.15 + 0.7 * hash(i, j, 11)) * G.cx, z = (j + 0.15 + 0.7 * hash(i, j, 12)) * G.cz, s = s0 + (s1 - s0) * hash(i, j, 13);
      (lists[prop] || (lists[prop] = [])).push([x, groundAt(x, z) - 0.2, z, s, hash(i, j, 14) * 6.28]);
      break;
    }
  }
  const m = new THREE.Matrix4(), tint = new THREE.Color();
  for (const [prop, L] of Object.entries(lists)) {
    const im = new THREE.InstancedMesh(PROPS[prop], propMat, L.length);
    L.forEach(([x, y, z, s, r], k) => { im.setMatrixAt(k, m.copy(M4(x, y, z, s, s, s, r))); const t = 0.85 + 0.3 * hash(k, ci * 999 + cj, 5); im.setColorAt(k, tint.setRGB(t, t, t)); });
    im.computeBoundingSphere(); grp.add(im);
  }
  scene.add(grp);
  return grp;
}
function dropChunk(key) {
  const g = chunks.get(key); if (!g) return;
  scene.remove(g); g.traverse(o => { if (o.geometry && !Object.values(PROPS).includes(o.geometry)) o.geometry.dispose(); if (o.isInstancedMesh) o.dispose(); });
  chunks.delete(key);
}
function streamChunks(x, z, r) {
  const nc = Math.ceil(G.cols / CH), nr = Math.ceil(G.rows / CH), cw = CH * G.cx, chh = CH * G.cz;
  let best = null, bd = Infinity;
  for (let cj = 0; cj < nr; cj++) for (let ci = 0; ci < nc; ci++) {
    const key = ci + ',' + cj, mx = (ci + 0.5) * cw, mz = (cj + 0.5) * chh, d = Math.hypot(mx - x, mz - z) - cw * 0.7;
    if (d < r && !chunks.has(key) && d < bd) { bd = d; best = [ci, cj, key]; }
    if (d > r + 900 && chunks.has(key)) dropChunk(key);
  }
  if (best) chunks.set(best[2], buildChunk(best[0], best[1])); // one a frame, nearest first
  return !!best;
}

// ---- the sea beyond the edge of the world ---------------------------------------------------------------------
function buildOcean() {
  const S = G.size, E = 30000, parts = [[-E, -E, S + 2 * E, E], [-E, S, S + 2 * E, E], [-E, 0, E, S], [S, 0, E, S]];
  const g = new THREE.Group();
  for (const [x, z, w, d] of parts) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d), waterMat); m.rotation.x = -Math.PI / 2; m.position.set(x + w / 2, -0.15, z + d / 2); g.add(m);
  }
  scene.add(g);
}

// ---- places: towns, villages and landmarks, built when their ground is explored -------------------------------
const placeGroups = new Map();
// ---- solids: what the scout can't walk through ------------------------------------------------------------------
// Each built place keeps its walls, houses and towers as boxes (turned by rot) and circles, in world metres.
const solids = new Map();   // place id -> [{x, z, r} | {x, z, hw, hd, c, s}]
let solidList = null;       // the shapes being built for one place
const solidBox = (x, z, hw, hd, rot = 0) => solidList && solidList.push({ x, z, hw, hd, c: Math.cos(rot), s: Math.sin(rot) });
const solidRound = (x, z, r) => solidList && solidList.push({ x, z, r });
// how far a circle of radius rad at (x, z) sinks into a shape, and the way out (null when clear)
function sink(q, x, z, rad) {
  const dx = x - q.x, dz = z - q.z;
  if (q.r !== undefined) { const d = Math.hypot(dx, dz), p = q.r + rad - d; return p > 0 ? { p, nx: d ? dx / d : 1, nz: d ? dz / d : 0 } : null; }
  // into the box's own frame (three.js turns by rot about y: x' = x cos - z sin, z' = x sin + z cos)
  const lx = dx * q.c - dz * q.s, lz = dx * q.s + dz * q.c;
  const px = q.hw + rad - Math.abs(lx), pz = q.hd + rad - Math.abs(lz);
  if (px <= 0 || pz <= 0) return null;
  if (px < pz) { const sx = Math.sign(lx) || 1; return { p: px, nx: sx * q.c, nz: -sx * q.s }; }
  const sz = Math.sign(lz) || 1; return { p: pz, nx: sz * q.s, nz: sz * q.c };
}
function* nearSolids(x, z) {
  for (const [id, list] of solids) { const p = byId.get(id); if (!p || Math.abs(p.x - x) > 260 || Math.abs(p.z - z) > 260) continue; yield* list; }
}
const byId = new Map();
// is a scout of radius rad at (x, z) inside anything?
AW.blocked = (x, z, rad = 1) => { for (const q of nearSolids(x, z)) if (sink(q, x, z, rad)) return true; return false; };
// a step from (x0, z0) to (x1, z1): slides along walls instead of stopping dead; returns where it ends
AW.slide = (x0, z0, x1, z1, rad = 1) => {
  if (AW.blocked(x0, z0, rad)) return [x1, z1];             // already inside (an old save, a tap trip): let it walk out
  if (!AW.blocked(x1, z1, rad)) return [x1, z1];
  if (!AW.blocked(x1, z0, rad)) return [x1, z0];
  if (!AW.blocked(x0, z1, rad)) return [x0, z1];
  return [x0, z0];
};
// pushes a point out of anything it sits in: tap trips follow the App's path, which knows nothing of houses
AW.push = (x, z, rad = 1) => {
  for (let it = 0; it < 4; it++) {
    let hit = null;
    for (const q of nearSolids(x, z)) { const h = sink(q, x, z, rad); if (h && (!hit || h.p > hit.p)) hit = h; }
    if (!hit) break;
    x += hit.nx * (hit.p + 0.01); z += hit.nz * (hit.p + 0.01);
  }
  return [x, z];
};
const WALL = ['#b8a080', '#a8907a', '#c8b090', '#9a8a7a', '#b09070', '#8a9a8a'], ROOF = ['#a8483a', '#8a5a3a', '#6a6a6a', '#9a6a3a', '#7a4a3a'];
function okSite(x, z) { const k = cellC(Math.floor(x / G.cx), Math.floor(z / G.cz)); return G.effort[k] > 0 && cellD(Math.floor(x / G.cx), Math.floor(z / G.cz)) === 0; }
function base(x, z, r) { return Math.min(groundAt(x - r, z - r), groundAt(x + r, z - r), groundAt(x - r, z + r), groundAt(x + r, z + r), groundAt(x, z)); }
function withInk(grp, mesh, w = 0.06) {
  grp.add(mesh);
  const o = new THREE.Mesh(mesh.geometry, ink); o.position.copy(mesh.position); o.rotation.copy(mesh.rotation);
  o.scale.copy(mesh.scale).multiplyScalar(1 + w); grp.add(o);
}
function house(grp, x, z, r, ruined) {
  const w = 6 + r() * 6, d = 6 + r() * 5, h = 4 + r() * 5, rot = r() * Math.PI, y = base(x, z, Math.max(w, d) / 2);
  const wall = new THREE.Mesh(new THREE.BoxGeometry(w, h + 3, d), mat(WALL[Math.floor(r() * WALL.length)]));
  wall.position.set(x, y + (h + 3) / 2 - 3, z); wall.rotation.y = rot; withInk(grp, wall); solidBox(x, z, w / 2, d / 2, rot);
  if (!ruined) {
    const roof = new THREE.Mesh(new THREE.CylinderGeometry(0.01, Math.max(w, d) * 0.62, 3.5, 4, 1), mat(ROOF[Math.floor(r() * ROOF.length)]));
    roof.position.set(x, y + h + 1.75, z); roof.rotation.y = rot + Math.PI / 4; roof.scale.set(w / Math.max(w, d), 1, d / Math.max(w, d)); withInk(grp, roof);
  } else {
    const slab = new THREE.Mesh(new THREE.BoxGeometry(w * 0.9, 0.6, d * 0.5), mat('#6a5a4a'));
    slab.position.set(x, y + h * 0.7, z); slab.rotation.set(0.35, rot, 0.1); withInk(grp, slab);
  }
}
function tower(grp, x, z, h, rad, col, top) {
  const y = base(x, z, rad); solidRound(x, z, rad);
  const t = new THREE.Mesh(new THREE.CylinderGeometry(rad * 0.8, rad, h + 3, 7), mat(col)); t.position.set(x, y + h / 2 - 1.5, z); withInk(grp, t);
  if (top) { const c = new THREE.Mesh(new THREE.ConeGeometry(rad * 1.2, rad * 1.6, 7), mat(top)); c.position.set(x, y + h + rad * 0.8, z); withInk(grp, c); }
  return y + h;
}
function buildPlace(p) {
  const grp = new THREE.Group(), r = rng(p.id * 7919), x0 = p.x, z0 = p.z;
  solidList = [];
  const spread = (n, rad, f) => { for (let k = 0, tries = 0; k < n && tries < n * 6; tries++) { const a = r() * 6.283, d = rad * Math.sqrt(r()), x = x0 + Math.cos(a) * d, z = z0 + Math.sin(a) * d; if (okSite(x, z)) { f(x, z); k++; } } };
  if (p.kind === 'town') {
    spread(20, 115, (x, z) => { if (Math.hypot(x - x0, z - z0) > 22) house(grp, x, z, r, r() < 0.35); });  // the square stays open
    const tx = x0 + 30, tz = z0 - 26, top = tower(grp, tx, tz, 18, 3.5, '#8a7a6a');
    const tank = new THREE.Mesh(new THREE.CylinderGeometry(5, 5, 5, 10), mat('#7a8a8a')); tank.position.set(tx, top + 2.5, tz); withInk(grp, tank);
  } else if (p.kind === 'village') spread(7, 52, (x, z) => { if (Math.hypot(x - x0, z - z0) > 12) house(grp, x, z, r, r() < 0.4); });
  else if (p.kind === 'fort') {
    const S = 26, y = base(x0, z0, S);
    for (let k = 0; k < 4; k++) {
      const a = k * Math.PI / 2, gap = r() < 0.5;
      const wall = new THREE.Mesh(new THREE.BoxGeometry(gap ? S * 1.1 : S * 2, 7, 2.5), mat('#8a7a68'));
      wall.position.set(x0 + Math.cos(a) * S - (gap ? Math.sin(a) * S * 0.45 : 0), y + 2, z0 + Math.sin(a) * S + (gap ? Math.cos(a) * S * 0.45 : 0)); wall.rotation.y = -a + Math.PI / 2; withInk(grp, wall);
      solidBox(wall.position.x, wall.position.z, (gap ? S * 1.1 : S * 2) / 2, 1.25, wall.rotation.y);
      tower(grp, x0 + Math.cos(a + Math.PI / 4) * S * 1.41, z0 + Math.sin(a + Math.PI / 4) * S * 1.41, 12, 4, '#7a6a5a', '#5a4a3a');
    }
  } else if (p.kind === 'beacon') {
    const top = tower(grp, x0, z0, 24, 3, '#9a8a78');
    const bowl = new THREE.Mesh(new THREE.CylinderGeometry(3.6, 2, 2, 8), mat('#4a3a2e')); bowl.position.set(x0, top + 1, z0); withInk(grp, bowl);
    const fire = new THREE.Mesh(new THREE.IcosahedronGeometry(2.6, 0), glowMat(0xffa030)); fire.position.set(x0, top + 3.2, z0); fire.userData.flicker = true; grp.add(fire);
  } else if (p.kind === 'wild') {
    const y = base(x0, z0, 16);
    for (let k = 0; k < 9; k++) { const a = k / 9 * 6.283, s = new THREE.Mesh(new THREE.BoxGeometry(2.2, 6 + r() * 4, 1.4), mat('#8a8a80')); s.position.set(x0 + Math.cos(a) * 15, y + 2.5, z0 + Math.sin(a) * 15); s.rotation.set(r() * 0.15, -a, r() * 0.15); withInk(grp, s); solidRound(s.position.x, s.position.z, 1.2); }
  } else if (p.kind === 'spot') {
    const y = base(x0, z0, 5);
    const ped = new THREE.Mesh(new THREE.BoxGeometry(7, 3, 7), mat('#8a7a6a')); ped.position.set(x0, y + 1, z0); withInk(grp, ped); solidBox(x0, z0, 3.5, 3.5);
    const st = new THREE.Mesh(new THREE.OctahedronGeometry(3.2, 0), mat('#c8a05a')); st.position.set(x0, y + 8, z0); st.scale.set(0.7, 1.6, 0.7); st.userData.spin = true; withInk(grp, st);
  } else if (p.kind === 'air') {
    const y = base(x0, z0, 20);
    const hangar = new THREE.Mesh(new THREE.CylinderGeometry(12, 12, 30, 12, 1, false, 0, Math.PI), mat('#8a9098')); hangar.rotation.set(0, 0, Math.PI / 2); hangar.position.set(x0 - 18, y, z0); withInk(grp, hangar); solidBox(x0 - 18, z0, 15, 12); solidRound(x0 + 14, z0 + 6, 2);
    const body = new THREE.Mesh(new THREE.CylinderGeometry(1.8, 1.2, 18, 8), mat('#b0b8b0')); body.rotation.set(0, 0.5, Math.PI / 2 - 0.1); body.position.set(x0 + 14, y + 1.5, z0 + 6); withInk(grp, body);
    const wing = new THREE.Mesh(new THREE.BoxGeometry(4, 0.5, 22), mat('#a0a8a0')); wing.rotation.set(0.15, 0.5, 0); wing.position.set(x0 + 14, y + 1.4, z0 + 6); withInk(grp, wing);
  } else if (p.kind === 'rail') {
    const y = base(x0, z0, 30), rot = r() * Math.PI;
    const g2 = new THREE.Group(); g2.position.set(x0, y, z0); g2.rotation.y = rot; grp.add(g2);
    for (const s of [-1.2, 1.2]) { const rl = new THREE.Mesh(new THREE.BoxGeometry(80, 0.4, 0.3), mat('#5a5a5a')); rl.position.set(0, 0.3, s); g2.add(rl); }
    for (let k = 0; k < 3; k++) { const w = new THREE.Mesh(new THREE.BoxGeometry(10, 4, 3.6), mat(['#8a4a3a', '#6a6a5a', '#4a5a6a'][k])); w.position.set(-14 + k * 12, 2.6, 0); w.rotation.z = k === 2 ? 0.25 : 0; withInk(g2, w);
      const lx = -14 + k * 12; solidBox(x0 + lx * Math.cos(rot), z0 - lx * Math.sin(rot), 5, 1.8, rot); }
    const plat = new THREE.Mesh(new THREE.BoxGeometry(30, 1.2, 5), mat('#9a8a7a')); plat.position.set(4, 0.6, 5); withInk(g2, plat);
  }
  if (p.hidden) { // a found hidden cache: a cairn with a glow
    const y = base(x0, z0, 2); solidRound(x0, z0, 1.4);
    for (let k = 0; k < 4; k++) { const s = new THREE.Mesh(new THREE.DodecahedronGeometry(1.4 - k * 0.25, 0), mat('#8a8278')); s.position.set(x0, y + 0.8 + k * 1.6, z0); withInk(grp, s); }
    const gl = new THREE.Mesh(new THREE.OctahedronGeometry(0.9, 0), glowMat(0xffe14a)); gl.position.set(x0, y + 8, z0); gl.userData.spin = true; grp.add(gl);
  }
  scene.add(grp);
  solids.set(p.id, solidList); solidList = null;
  return grp;
}

// ---- marks: foe camps, the stronghold, dug-up caches -----------------------------------------------------------
const marks = new THREE.Group(); scene.add(marks);
let markSig = '';
function camp(x, z, id) {
  const g = new THREE.Group(), y = groundAt(x, z); g.position.set(x, y, z);
  const tent = new THREE.Mesh(new THREE.ConeGeometry(4, 4.5, 4), mat('#6a4a3a')); tent.position.set(-3, 2.2, 0); tent.rotation.y = 0.6; withInk(g, tent);
  const tent2 = new THREE.Mesh(new THREE.ConeGeometry(3.2, 3.6, 4), mat('#5a3a2e')); tent2.position.set(4, 1.8, -3); withInk(g, tent2);
  const fire = new THREE.Mesh(new THREE.IcosahedronGeometry(1.2, 0), glowMat(0xff7a20)); fire.position.set(1, 0.9, 3); fire.userData.flicker = true; g.add(fire);
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.25, 0.3, 18, 5), mat('#3a2a20')); pole.position.set(0, 9, -1); g.add(pole);
  const flag = new THREE.Mesh(new THREE.PlaneGeometry(6, 3.5, 4, 1), new THREE.MeshBasicMaterial({ color: 0xe8322b, side: THREE.DoubleSide }));
  flag.position.set(3, 16, -1); flag.userData.wave = true; g.add(flag);
  g.userData = { kind: 'enc', id };
  return g;
}
function stronghold(x, z, done) {
  const g = new THREE.Group(), y = groundAt(x, z); g.position.set(x, y, z);
  for (let k = 0; k < 12; k++) {
    const a = k / 12 * 6.283, s = new THREE.Mesh(new THREE.ConeGeometry(1, 9, 4), mat(done ? '#6a5a4a' : '#4a2a22')); s.position.set(Math.cos(a) * 34, 3.5, Math.sin(a) * 34); s.rotation.set(Math.cos(a) * 0.3, 0, -Math.sin(a) * 0.3); withInk(g, s);
  }
  for (const a of [0.4, 2.5, 4.4]) {
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.35, 22, 5), mat('#2a1a14')); pole.position.set(Math.cos(a) * 30, 11, Math.sin(a) * 30); g.add(pole);
    const flag = new THREE.Mesh(new THREE.PlaneGeometry(7, 4, 4, 1), new THREE.MeshBasicMaterial({ color: done ? 0x8a7a68 : 0xa8201a, side: THREE.DoubleSide }));
    flag.position.set(Math.cos(a) * 30 + 3.5, 19.5, Math.sin(a) * 30); flag.userData.wave = true; g.add(flag);
  }
  g.userData = { kind: 'raid' };
  return g;
}
function chest(x, z) {
  const g = new THREE.Group(), y = groundAt(x, z); g.position.set(x, y, z);
  const box = new THREE.Mesh(new THREE.BoxGeometry(2.4, 1.4, 1.6), mat('#8a6a3a')); box.position.y = 0.7; withInk(g, box);
  const lid = new THREE.Mesh(new THREE.BoxGeometry(2.4, 0.5, 1.6), mat('#a8843a')); lid.position.set(0, 1.9, -0.8); lid.rotation.x = -1.1; withInk(g, lid);
  const gold = new THREE.Mesh(new THREE.IcosahedronGeometry(0.6, 0), glowMat(0xffe14a)); gold.position.y = 1.5; g.add(gold);
  return g;
}
// o: { encounters: [{id, x, z}], stronghold: {x, z, done} | null, caches: [{x, z}] }
AW.setMarks = o => {
  const sig = JSON.stringify(o); if (sig === markSig || !G) return; markSig = sig;
  for (const c of [...marks.children]) { marks.remove(c); c.traverse(q => q.geometry && q.geometry.dispose()); }
  for (const e of o.encounters) marks.add(camp(e.x, e.z, e.id));
  if (o.stronghold) marks.add(stronghold(o.stronghold.x, o.stronghold.z, o.stronghold.done));
  for (const c of o.caches) marks.add(chest(c.x, c.z));
};

// ---- junk: crates, barrels, wrecks, pylons and carts on a 120 m grid, the same hash as the App ------------------
const JUNK_KINDS = ['crate', 'barrels', 'wreck', 'pylon', 'cart'];
function junkHash(i, j) { let x = (Math.imul(i, 73856093) ^ Math.imul(j, 19349663)) >>> 0; x ^= x >>> 13; x = Math.imul(x, 0x5bd1e995) >>> 0; x ^= x >>> 15; return x >>> 0; }
let JG = 120;
function junkAt(i, j) {
  const x = junkHash(i, j);
  if (x % 100 >= 34) return null;
  const fx = ((x >>> 8) & 255) / 255, fy = ((x >>> 16) & 255) / 255;
  const px = (i + 0.15 + 0.7 * fx) * JG, pz = (j + 0.15 + 0.7 * fy) * JG, k = cellC(Math.floor(px / G.cx), Math.floor(pz / G.cz));
  if (!(G.effort[k] > 0) || k === PATH) return null;
  return { i, j, x: px, z: pz, kind: JUNK_KINDS[(x >>> 24) % JUNK_KINDS.length] };
}
const JUNK_GEO = {
  crate: merged([[new THREE.BoxGeometry(2, 2, 2), '#a8843a', M4(0, 1)], [new THREE.BoxGeometry(1.5, 1.5, 1.5), '#8a6a3a', M4(1.6, 0.75, 0.6, 1, 1, 1, 0.5)]]),
  barrels: merged([[new THREE.CylinderGeometry(0.8, 0.8, 2.2, 8), '#c84a2a', M4(0, 1.1)], [new THREE.CylinderGeometry(0.8, 0.8, 2.2, 8), '#3a7a8a', M4(1.7, 1.1, 0.4)],
    [new THREE.CylinderGeometry(0.8, 0.8, 2.2, 8), '#c8a02a', M4(0.7, 0.8, 1.6, 1, 1, 1, 0, Math.PI / 2)]]),
  wreck: merged([[new THREE.BoxGeometry(6, 1.6, 2.8), '#8a4a3a', M4(0, 1.1, 0, 1, 1, 1, 0, 0, 0.06)], [new THREE.BoxGeometry(3, 1.3, 2.5), '#6a3a2e', M4(-0.4, 2.4, 0)],
    ...[[-2, -1.4], [2, -1.4], [-2, 1.4], [2, 1.4]].map(([a, b]) => [new THREE.CylinderGeometry(0.6, 0.6, 0.5, 8), '#2a2420', M4(a, 0.5, b, 1, 1, 1, 0, Math.PI / 2)])]),
  pylon: merged([[new THREE.CylinderGeometry(0.3, 1.6, 12, 4), '#7a7a7a', M4(0, 6, 0, 1, 1, 1, Math.PI / 4)], [new THREE.BoxGeometry(6, 0.4, 0.4), '#6a6a6a', M4(0, 10.5)], [new THREE.BoxGeometry(4, 0.4, 0.4), '#6a6a6a', M4(0, 8.5)]]),
  cart: merged([[new THREE.BoxGeometry(3.4, 1.2, 2), '#8a6a4a', M4(0, 1.3)], [new THREE.CylinderGeometry(1, 1, 0.3, 8), '#4a3a2a', M4(0, 1, 1.15, 1, 1, 1, 0, Math.PI / 2)],
    [new THREE.CylinderGeometry(1, 1, 0.3, 8), '#4a3a2a', M4(0, 1, -1.15, 1, 1, 1, 0, Math.PI / 2, 0.4)]]),
};
const junkMeshes = {}; let junkAt0 = null, smashed = new Set(), junkList = [];
const JUNK_R = 320;
function refreshJunk(x, z, force) {
  if (!force && junkAt0 && Math.hypot(x - junkAt0[0], z - junkAt0[1]) < 40) return;
  junkAt0 = [x, z]; junkList = [];
  const i0 = Math.floor((x - JUNK_R) / JG), i1 = Math.floor((x + JUNK_R) / JG), j0 = Math.floor((z - JUNK_R) / JG), j1 = Math.floor((z + JUNK_R) / JG);
  for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
    if (i < 0 || j < 0) continue;
    const J = junkAt(i, j); if (J && !smashed.has(i + ':' + j) && Math.hypot(J.x - x, J.z - z) < JUNK_R) junkList.push(J);
  }
  const m = new THREE.Matrix4();
  for (const kind of JUNK_KINDS) {
    if (!junkMeshes[kind]) { junkMeshes[kind] = new THREE.InstancedMesh(JUNK_GEO[kind], propMat, 160); junkMeshes[kind].frustumCulled = false; scene.add(junkMeshes[kind]); }
    const L = junkList.filter(J => J.kind === kind).slice(0, 160), im = junkMeshes[kind];
    L.forEach((J, k) => im.setMatrixAt(k, m.copy(M4(J.x, groundAt(J.x, J.z) - 0.1, J.z, 1, 1, 1, hash(J.i, J.j, 9) * 6.28))));
    im.count = L.length; im.instanceMatrix.needsUpdate = true;
  }
}
AW.setJunk = (grid, keys) => { JG = grid || 120; smashed = new Set(keys || []); junkAt0 = null; };
AW.nearJunk = (x, z, reach) => {
  let best = null, bd = reach;
  for (const J of junkList) { const d = Math.hypot(J.x - x, J.z - z); if (d < bd && !smashed.has(J.i + ':' + J.j)) { bd = d; best = J; } }
  return best;
};
// a burst of bits where junk was smashed
const bits = [];
AW.smash = J => {
  smashed.add(J.i + ':' + J.j); junkAt0 = null;
  const y = groundAt(J.x, J.z);
  for (let k = 0; k < 14; k++) {
    const b = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.6, 0.6), mat(k % 2 ? '#a8843a' : '#7a7a7a'));
    b.position.set(J.x, y + 1.5, J.z); b.userData.v = new THREE.Vector3((Math.random() - 0.5) * 14, 8 + Math.random() * 8, (Math.random() - 0.5) * 14); b.userData.t = 0;
    scene.add(b); bits.push(b);
  }
};

// ---- the scout ---------------------------------------------------------------------------------------------------
const hero = new THREE.Group(); scene.add(hero);
const heroParts = {};
(function buildHero() {
  const add = (name, geo, col, x, y, z, w = 0.08) => { const m = new THREE.Mesh(geo, mat(col)); m.position.set(x, y, z); const g = new THREE.Group(); g.add(m); const o = new THREE.Mesh(geo, ink); o.position.copy(m.position); o.scale.setScalar(1 + w); g.add(o); hero.add(g); heroParts[name] = g; return g; };
  add('legL', new THREE.CylinderGeometry(0.28, 0.24, 1.5, 6), '#3a3028', -0.42, 0.75, 0);
  add('legR', new THREE.CylinderGeometry(0.28, 0.24, 1.5, 6), '#3a3028', 0.42, 0.75, 0);
  add('body', new THREE.ConeGeometry(1.15, 2.6, 7), '#3a6a7a', 0, 2.5, 0);
  add('pack', new THREE.BoxGeometry(1.3, 1.4, 0.7), '#8a6a3a', 0, 2.7, 0.75);
  add('head', new THREE.SphereGeometry(0.62, 10, 8), '#efe3c6', 0, 4.1, 0);
  add('hood', new THREE.SphereGeometry(0.78, 10, 8, 0, Math.PI * 2, 0, Math.PI * 0.55), '#5ad1e6', 0, 4.2, 0.05);
  add('armL', new THREE.CylinderGeometry(0.2, 0.18, 1.5, 5), '#3a6a7a', -0.95, 2.8, 0);
  add('armR', new THREE.CylinderGeometry(0.2, 0.18, 1.5, 5), '#3a6a7a', 0.95, 2.8, 0);
  const staff = add('staff', new THREE.CylinderGeometry(0.1, 0.1, 4.4, 5), '#6a4a30', 1.25, 2.6, -0.3);
  staff.rotation.x = 0.15;
  for (const k of ['legL', 'legR', 'armL', 'armR']) { const g = heroParts[k], y = g.children[0].position.y + 0.7; g.children.forEach(c => { c.position.y -= y; }); g.position.y = y; }
  const shadow = new THREE.Mesh(new THREE.CircleGeometry(1.6, 16), new THREE.MeshBasicMaterial({ color: 0, transparent: true, opacity: 0.3, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2; heroParts.shadow = shadow; scene.add(shadow);
  const ring = new THREE.Mesh(new THREE.RingGeometry(2.2, 2.7, 24), new THREE.MeshBasicMaterial({ color: 0x5ad1e6, transparent: true, opacity: 0.6, depthWrite: false }));
  ring.rotation.x = -Math.PI / 2; heroParts.ring = ring; scene.add(ring);
})();
const HERO_SCALE = 1.6;
hero.scale.setScalar(HERO_SCALE);

// the trip being planned: a dashed line on the ground
let planLine = null;
AW.setPlan = pts => {
  if (planLine) { scene.remove(planLine); planLine.geometry.dispose(); planLine = null; }
  if (!pts || pts.length < 2 || !G) return;
  const v = [];
  for (let k = 1; k < pts.length; k++) {
    const [ax, az] = pts[k - 1], [bx, bz] = pts[k], n = Math.max(1, Math.ceil(Math.hypot(bx - ax, bz - az) / 6));
    for (let s = 0; s <= n; s++) { const x = ax + (bx - ax) * s / n, z = az + (bz - az) * s / n; v.push(new THREE.Vector3(x, standAt(x, z) + 1.2, z)); }
  }
  planLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints(v), new THREE.LineDashedMaterial({ color: 0xffe14a, dashSize: 6, gapSize: 4 }));
  planLine.computeLineDistances(); scene.add(planLine);
};

// ---- set up, size, show -------------------------------------------------------------------------------------------
// o: { cols, rows, cx, cz, hgt, cls, dep, colours, effort, places: [{id, kind, x, z, hidden}] }
AW.init = o => {
  if (!R || G) return;
  G = { ...o, size: Math.max(o.cols * o.cx, o.rows * o.cz), palette: o.colours.map(c => new THREE.Color(c)), bridges: [] };
  // where each path runs over water: one plank span per wet stretch [x0, z0, x1, z1, y, width]
  const wetAt = (x, z) => { const i = Math.floor(x / G.cx), j = Math.floor(z / G.cz), k = cellC(i, j); return k === SEA || k === DEEP || k === SHALLOWS || cellD(i, j) > 0; };
  const surfAt = (x, z) => { const i = Math.floor(x / G.cx), j = Math.floor(z / G.cz); return cellC(i, j) === SEA ? 0 : cellH(i, j) + cellD(i, j); };
  for (const rd of o.roads || []) {
    let run = null;
    for (let k = 1; k < rd.pts.length; k++) {
      const [ax, az] = rd.pts[k - 1], [bx, bz] = rd.pts[k], n = Math.max(1, Math.ceil(Math.hypot(bx - ax, bz - az) / 3));
      for (let s = 0; s <= n; s++) {
        const x = ax + (bx - ax) * s / n, z = az + (bz - az) * s / n;
        if (wetAt(x, z)) { if (!run) run = { a: [x, z], y: -1e9 }; run.b = [x, z]; run.y = Math.max(run.y, surfAt(x, z)); }
        else if (run) { G.bridges.push([run.a[0], run.a[1], run.b[0], run.b[1], run.y + 0.6, rd.major ? 6 : 4.5]); run = null; }
      }
    }
    if (run) G.bridges.push([run.a[0], run.a[1], run.b[0], run.b[1], run.y + 0.6, rd.major ? 6 : 4.5]);
  }
  FOGU.uFogK.value = 1 / G.size;
  AW.places = o.places; byId.clear(); for (const p of o.places) byId.set(p.id, p);
  buildOcean();
  AW.ready = true;
};
let shown = false;
AW.show = on => { if (!R || on === shown) return; shown = on; R.domElement.style.display = on ? 'block' : 'none'; };
let size = [0, 0];
AW.resize = (left, top, w, h) => {
  if (!R) return;
  Object.assign(R.domElement.style, { left: left + 'px', top: top + 'px', width: w + 'px', height: h + 'px' });
  const pr = Math.min(devicePixelRatio || 1, 1.5);
  if (size[0] !== w || size[1] !== h || R.getPixelRatio() !== pr) { R.setPixelRatio(pr); R.setSize(w, h, false); size = [w, h]; cam.aspect = w / h; cam.updateProjectionMatrix(); }
};

// ---- picking and projecting -----------------------------------------------------------------------------------------
const ray = new THREE.Raycaster();
// a screen point (0..1 across and down) to the ground it shows: [x, z] or null
AW.pick = (u, v) => {
  if (!G) return null;
  ray.setFromCamera(new THREE.Vector2(u * 2 - 1, 1 - v * 2), cam);
  const lands = []; for (const g of chunks.values()) for (const c of g.children) if (c.userData.land) lands.push(c);
  const hit = ray.intersectObjects(lands, false)[0];
  return hit ? [hit.point.x, hit.point.z] : null;
};
const pv = new THREE.Vector3();
// a world point to the screen (0..1), or null when behind the camera
AW.toScreen = (x, y, z) => { pv.set(x, y, z).project(cam); return pv.z > 1 || pv.z < -1 ? null : [(pv.x + 1) / 2, (1 - pv.y) / 2]; };
AW.yAt = (x, z) => (G ? standAt(x, z) : 0);

// ---- a frame -----------------------------------------------------------------------------------------------------------
// f: { x, z, heading, moving, sprint, jump (m), yaw, pitch, dist, found: Set of place ids, dt, t }
let placeCheck = 0;
AW.frame = f => {
  if (!R || !G || !shown) return;
  const y = standAt(f.x, f.z);
  // camera: over the scout's shoulder from high up, north up by default
  const tgt = new THREE.Vector3(f.x, y + 3, f.z), cp = Math.cos(f.pitch), sp = Math.sin(f.pitch);
  cam.position.set(f.x + Math.sin(f.yaw) * cp * f.dist, y + 3 + sp * f.dist, f.z + Math.cos(f.yaw) * cp * f.dist);
  const gy = standAt(cam.position.x, cam.position.z) + 6; if (cam.position.y < gy) cam.position.y = gy; // never under a hill
  cam.lookAt(tgt);
  const reach = Math.min(2600, f.dist * 4.5 + 500);
  scene.fog.near = f.dist * 1.6 + 60; scene.fog.far = reach * 0.95;
  streamChunks(f.x, f.z, reach);
  // the scout
  const hs = HERO_SCALE * Math.max(1, f.dist / 130); hero.scale.setScalar(hs); // stays easy to see when zoomed out
  hero.position.set(f.x, y + (f.jump || 0), f.z);
  hero.rotation.y = f.heading;
  const P = heroParts, sw = f.moving ? Math.sin(f.t * (f.sprint ? 16 : 11)) : 0, amp = f.sprint ? 0.9 : 0.6;
  P.legL.rotation.x = sw * amp; P.legR.rotation.x = -sw * amp; P.armL.rotation.x = -sw * amp * 0.8; P.armR.rotation.x = sw * amp * 0.6;
  P.body.position.y = f.moving ? Math.abs(Math.sin(f.t * (f.sprint ? 16 : 11))) * 0.15 : Math.sin(f.t * 2.2) * 0.04;
  P.body.rotation.x = f.moving ? (f.sprint ? 0.25 : 0.1) : 0;
  P.shadow.position.set(f.x, y + 0.15, f.z); P.shadow.scale.setScalar(Math.max(0.5, 1 - (f.jump || 0) / 8) * hs);
  P.ring.position.set(f.x, y + 0.2, f.z); P.ring.scale.setScalar(hs * (1 + 0.15 * Math.sin(f.t * 3))); P.ring.visible = !f.moving;
  // fog of war to the GPU, at most 10 times a second
  if (fogDirty && f.t - (AW._fogT || 0) > 0.1) { fogTex.needsUpdate = true; fogDirty = 0; fogVersion++; AW._fogT = f.t; }
  // places come out of the fog where their ground is explored (hidden caches only once found)
  if (f.t - placeCheck > 0.4) {
    placeCheck = f.t;
    for (const p of AW.places) {
      const near = Math.hypot(p.x - f.x, p.z - f.z) < reach + 300;
      const on = near && (f.found.has(p.id) || (!p.hidden && explored(p.x, p.z) > 0.5));
      if (on && !placeGroups.has(p.id)) placeGroups.set(p.id, buildPlace(p));
      else if (!on && placeGroups.has(p.id)) { const g = placeGroups.get(p.id); scene.remove(g); g.traverse(q => q.geometry && q.geometry.dispose()); placeGroups.delete(p.id); solids.delete(p.id); }
    }
  }
  refreshJunk(f.x, f.z);
  // little motions: fires flicker, flags wave, finds spin, bits fly
  scene.traverse(o => {
    const u = o.userData; if (!u) return;
    if (u.flicker) o.scale.setScalar(0.85 + 0.25 * Math.abs(Math.sin(f.t * 9 + o.id)));
    if (u.spin) o.rotation.y = f.t * 1.5;
    if (u.wave) { const p = o.geometry.attributes.position; for (let k = 0; k < p.count; k++) { const x = p.getX(k); p.setZ(k, Math.sin(f.t * 5 + x * 0.9) * 0.5 * (x + 3) / 6); } p.needsUpdate = true; }
  });
  for (let k = bits.length - 1; k >= 0; k--) {
    const b = bits[k], u = b.userData; u.t += f.dt; u.v.y -= 30 * f.dt; b.position.addScaledVector(u.v, f.dt); b.rotation.x += f.dt * 8;
    if (u.t > 1.4) { scene.remove(b); b.geometry.dispose(); bits.splice(k, 1); }
  }
  R.render(scene, cam);
};
// names to draw over places close to the scout: [{p, u, v}] on screen (0..1)
AW.labels = (x, z, r) => {
  const out = [];
  for (const [id, g] of placeGroups) {
    const p = AW.places.find(q => q.id === id); if (!p || Math.hypot(p.x - x, p.z - z) > r) continue;
    const s = AW.toScreen(p.x, standAt(p.x, p.z) + (p.kind === 'town' ? 34 : p.kind === 'beacon' ? 36 : 18), p.z);
    if (s && s[0] > 0 && s[0] < 1 && s[1] > 0 && s[1] < 1) out.push({ p, u: s[0], v: s[1] });
  }
  return out;
};
AW.stats = () => ({ chunks: chunks.size, places: placeGroups.size, junk: junkList.length, calls: R ? R.info.render.calls : 0, tris: R ? R.info.render.triangles : 0 });
