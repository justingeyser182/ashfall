// PROTOTYPE - NOT FOR PRODUCTION
// Ashfall Duel art: comic-book cel shading drawn in code. Thick uneven black ink outlines, flat
// fills with one hard shadow tone and ink hatching, grungy paper. No images, no emoji.
// Figures are drawn once into offscreen canvases and cached.
'use strict';
window.AshfallArt = (() => {
  const INK = '#17110d';
  const HEAD = '"Impact","Haettenschweiler","Arial Narrow Bold","Arial Black",sans-serif';
  const BODY = '"Trebuchet MS","Arial",sans-serif';
  const TYPE_COL = { Flesh: '#e8735a', Mutant: '#8fe33a', Machine: '#a9c3cf' };
  const FACTION = { RR: { c: '#d9682b', c2: '#f0c27a', sky: ['#f7b45a', '#c2502a'] }, VR: { c: '#2f8f9d', c2: '#efe8d8', sky: ['#9fd8d2', '#2a5d6e'] } };
  let ctx = null;

  // ---- colour --------------------------------------------------------------------------------
  function shade(hex, k) { // k < 0 darkens, k > 0 lightens
    const n = parseInt(hex.slice(1), 16); let r = n >> 16, g = (n >> 8) & 255, b = n & 255;
    const f = v => Math.max(0, Math.min(255, Math.round(k < 0 ? v * (1 + k) : v + (255 - v) * k)));
    return `rgb(${f(r)},${f(g)},${f(b)})`;
  }
  // ---- paths ---------------------------------------------------------------------------------
  function P(pts) { ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]); ctx.closePath(); }
  function E(x, y, rx, ry, rot = 0) { ctx.beginPath(); ctx.ellipse(x, y, Math.abs(rx), Math.abs(ry), rot, 0, Math.PI * 2); }
  function RR(x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); }
  // One cel-shaded part: flat fill, a hard shadow on the right of sx with ink hatching, ink outline.
  function part(path, fill, sx = 0, lw = 3.2, hatch = true) {
    ctx.save(); path(); ctx.fillStyle = fill; ctx.fill(); ctx.clip();
    ctx.fillStyle = 'rgba(25,12,6,0.30)'; ctx.fillRect(sx, -400, 600, 800);
    if (hatch) {
      ctx.beginPath(); ctx.rect(sx, -400, 600, 800); ctx.clip();
      ctx.strokeStyle = 'rgba(23,17,13,0.55)'; ctx.lineWidth = 1.1; ctx.beginPath();
      for (let x = sx - 160; x < sx + 260; x += 5) { ctx.moveTo(x, -200); ctx.lineTo(x + 140, 60); }
      ctx.stroke();
    }
    ctx.restore();
    path(); ctx.lineJoin = 'round'; ctx.lineCap = 'round'; ctx.strokeStyle = INK; ctx.lineWidth = lw; ctx.stroke();
  }
  function flat(path, fill, lw = 3) { path(); ctx.fillStyle = fill; ctx.fill(); if (lw) { ctx.strokeStyle = INK; ctx.lineWidth = lw; ctx.lineJoin = 'round'; ctx.stroke(); } }
  function line(pts, w, col = INK) { ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]); ctx.strokeStyle = col; ctx.lineWidth = w; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.stroke(); }
  function limb(pts, w, col) { line(pts, w + 4.5, INK); line(pts, w, col); } // a thick inked stroke
  function glow(x, y, r, col) { ctx.save(); ctx.shadowColor = col; ctx.shadowBlur = r * 1.6; E(x, y, r, r); ctx.fillStyle = col; ctx.fill(); ctx.restore(); E(x, y, r, r); ctx.strokeStyle = INK; ctx.lineWidth = 1.8; ctx.stroke(); }
  function eyeSlit(x, y, w, col) { flat(() => RR(x - w / 2, y - 2.5, w, 5, 2), col, 1.8); }

  const SKIN = ['#e3a77c', '#c98a5f', '#a86b45', '#f0c19b'];

  // ---- heads ----------------------------------------------------------------------------------
  function head(sp, hx, hy, k = 1) {
    const c = sp.c, c2 = sp.c2, skin = SKIN[(sp.skin || 0) % SKIN.length];
    const face = () => E(hx, hy, 10 * k, 11 * k);
    const h = sp.head;
    if (h !== 'welder' && h !== 'vault' && h !== 'visor' && h !== 'skull' && h !== 'horned') part(face, skin, hx + 2 * k);
    if (h === 'mohawk') {
      part(() => P([[hx - 3 * k, hy - 10 * k], [hx - 6 * k, hy - 24 * k], [hx, hy - 15 * k], [hx + 3 * k, hy - 27 * k], [hx + 5 * k, hy - 14 * k], [hx + 10 * k, hy - 22 * k], [hx + 6 * k, hy - 8 * k]]), '#d8322b', hx + 4);
      line([[hx - 8 * k, hy - 1 * k], [hx + 8 * k, hy - 1 * k]], 3, '#3a1a10'); eyeSlit(hx + 3 * k, hy - 3 * k, 7 * k, '#ffe08a');
    } else if (h === 'goggles') {
      flat(() => RR(hx - 11 * k, hy - 7 * k, 22 * k, 6 * k, 2), '#3a2a20', 2);
      glow(hx - 4 * k, hy - 4 * k, 4 * k, c2); glow(hx + 5 * k, hy - 4 * k, 4 * k, c2);
      part(() => P([[hx - 10 * k, hy - 8 * k], [hx - 6 * k, hy - 15 * k], [hx + 8 * k, hy - 14 * k], [hx + 10 * k, hy - 8 * k]]), '#5a3a26', hx);
    } else if (h === 'bandana') {
      part(() => P([[hx - 10 * k, hy + 1 * k], [hx + 10 * k, hy + 1 * k], [hx + 3 * k, hy + 13 * k], [hx - 4 * k, hy + 12 * k]]), c2, hx + 3);
      part(() => P([[hx - 10 * k, hy - 6 * k], [hx + 10 * k, hy - 6 * k], [hx + 9 * k, hy - 12 * k], [hx - 8 * k, hy - 12 * k]]), c, hx + 3);
      eyeSlit(hx + 2 * k, hy - 2 * k, 10 * k, '#fff3c4');
    } else if (h === 'cap') {
      part(() => P([[hx - 11 * k, hy - 5 * k], [hx - 8 * k, hy - 14 * k], [hx + 7 * k, hy - 14 * k], [hx + 11 * k, hy - 5 * k]]), c2, hx + 2);
      flat(() => P([[hx + 4 * k, hy - 6 * k], [hx + 20 * k, hy - 4 * k], [hx + 18 * k, hy - 1 * k], [hx + 3 * k, hy - 2 * k]]), shade(c2, -0.3), 2.2);
      eyeSlit(hx + 4 * k, hy, 6 * k, '#fff'); line([[hx - 4 * k, hy + 6 * k], [hx + 7 * k, hy + 6 * k]], 2);
    } else if (h === 'gasmask') {
      part(() => P([[hx - 2 * k, hy - 2 * k], [hx + 12 * k, hy + 1 * k], [hx + 14 * k, hy + 9 * k], [hx + 2 * k, hy + 10 * k]]), '#4a4a44', hx + 8);
      flat(() => RR(hx + 10 * k, hy + 4 * k, 10 * k, 8 * k, 3), '#6b6b60', 2.2);
      glow(hx - 3 * k, hy - 4 * k, 3.5 * k, '#ff4a2a'); glow(hx + 6 * k, hy - 5 * k, 3.5 * k, '#ff4a2a');
    } else if (h === 'hood') {
      part(() => P([[hx - 14 * k, hy + 12 * k], [hx - 13 * k, hy - 8 * k], [hx - 2 * k, hy - 18 * k], [hx + 12 * k, hy - 10 * k], [hx + 14 * k, hy + 12 * k], [hx + 8 * k, hy + 4 * k], [hx - 8 * k, hy + 4 * k]]), c, hx + 3);
      flat(() => E(hx, hy, 7 * k, 7 * k), '#2a1a12', 1.5);
      if (sp.goggles) { glow(hx - 3 * k, hy - 2 * k, 3 * k, '#7ff0ff'); glow(hx + 4 * k, hy - 2 * k, 3 * k, '#7ff0ff'); }
      else { glow(hx - 3 * k, hy - 1 * k, 2 * k, '#ffb02a'); glow(hx + 3 * k, hy - 1 * k, 2 * k, '#ffb02a'); }
    } else if (h === 'welder') {
      part(() => RR(hx - 11 * k, hy - 13 * k, 22 * k, 25 * k, 4), '#55524a', hx + 3);
      flat(() => RR(hx - 8 * k, hy - 5 * k, 16 * k, 5 * k, 1), c2 === '#f2d24a' ? '#7ff0ff' : '#ffb02a', 2);
      line([[hx - 11 * k, hy + 4 * k], [hx + 11 * k, hy + 4 * k]], 2);
    } else if (h === 'skull') {
      part(() => P([[hx - 10 * k, hy - 12 * k], [hx + 10 * k, hy - 12 * k], [hx + 11 * k, hy + 2 * k], [hx + 6 * k, hy + 12 * k], [hx - 6 * k, hy + 12 * k], [hx - 11 * k, hy + 2 * k]]), '#efe6cf', hx + 3);
      flat(() => E(hx - 4 * k, hy - 2 * k, 3.5 * k, 4 * k), INK, 0); flat(() => E(hx + 4 * k, hy - 2 * k, 3.5 * k, 4 * k), INK, 0);
      glow(hx - 4 * k, hy - 2 * k, 1.5 * k, '#ff3a2a'); glow(hx + 4 * k, hy - 2 * k, 1.5 * k, '#ff3a2a');
      for (let i = -2; i <= 2; i++) line([[hx + i * 2.5 * k, hy + 6 * k], [hx + i * 2.5 * k, hy + 11 * k]], 1.5);
    } else if (h === 'flame') {
      ctx.save(); ctx.shadowColor = '#ff7a1a'; ctx.shadowBlur = 14;
      part(() => P([[hx - 11 * k, hy - 2 * k], [hx - 16 * k, hy - 20 * k], [hx - 6 * k, hy - 14 * k], [hx - 4 * k, hy - 30 * k], [hx + 3 * k, hy - 16 * k], [hx + 9 * k, hy - 28 * k], [hx + 11 * k, hy - 12 * k], [hx + 17 * k, hy - 18 * k], [hx + 11 * k, hy - 2 * k]]), '#ff8a1f', hx + 6, 3, false);
      ctx.restore();
      flat(() => P([[hx - 6 * k, hy - 10 * k], [hx - 3 * k, hy - 20 * k], [hx + 2 * k, hy - 12 * k], [hx + 7 * k, hy - 19 * k], [hx + 6 * k, hy - 9 * k]]), '#ffe14a', 0);
      eyeSlit(hx + 3 * k, hy - 2 * k, 8 * k, '#fff'); line([[hx - 2 * k, hy + 6 * k], [hx + 6 * k, hy + 6 * k]], 2, '#8a1a10');
    } else if (h === 'vault') {
      part(() => E(hx, hy - 1 * k, 12 * k, 12.5 * k), c, hx + 3);
      flat(() => RR(hx - 9 * k, hy - 3 * k, 18 * k, 8 * k, 3), '#1d2b30', 2);
      glow(hx - 3 * k, hy + 1 * k, 2 * k, c2); glow(hx + 4 * k, hy + 1 * k, 2 * k, c2);
      flat(() => RR(hx - 2 * k, hy - 13 * k, 4 * k, 9 * k, 1), c2, 1.6);
    } else if (h === 'visor') {
      part(() => P([[hx - 12 * k, hy + 8 * k], [hx - 12 * k, hy - 6 * k], [hx - 4 * k, hy - 14 * k], [hx + 8 * k, hy - 13 * k], [hx + 13 * k, hy - 4 * k], [hx + 13 * k, hy + 8 * k]]), c, hx + 4);
      flat(() => P([[hx - 10 * k, hy - 5 * k], [hx + 12 * k, hy - 5 * k], [hx + 12 * k, hy + 4 * k], [hx - 10 * k, hy + 4 * k]]), '#203238', 2);
      line([[hx - 8 * k, hy - 3 * k], [hx + 2 * k, hy - 3 * k]], 2, 'rgba(255,255,255,0.7)');
    } else if (h === 'hardhat') {
      part(() => P([[hx - 13 * k, hy - 5 * k], [hx - 9 * k, hy - 15 * k], [hx + 9 * k, hy - 15 * k], [hx + 13 * k, hy - 5 * k]]), '#f2c33a', hx + 3);
      glow(hx, hy - 11 * k, 3 * k, '#fff7c4'); eyeSlit(hx + 3 * k, hy, 7 * k, '#fff'); line([[hx - 3 * k, hy + 6 * k], [hx + 6 * k, hy + 5 * k]], 2);
    } else if (h === 'officer') {
      part(() => P([[hx - 13 * k, hy - 6 * k], [hx - 10 * k, hy - 16 * k], [hx + 12 * k, hy - 18 * k], [hx + 14 * k, hy - 6 * k]]), c, hx + 3);
      flat(() => P([[hx - 4 * k, hy - 7 * k], [hx + 16 * k, hy - 5 * k], [hx + 14 * k, hy - 2 * k], [hx - 4 * k, hy - 3 * k]]), INK, 1);
      flat(() => E(hx + 1 * k, hy - 11 * k, 3 * k, 3 * k), c2, 1.5);
      eyeSlit(hx + 4 * k, hy + 1 * k, 7 * k, '#e8f6ff'); line([[hx - 2 * k, hy + 7 * k], [hx + 7 * k, hy + 7 * k]], 2);
    } else if (h === 'horned') {
      part(() => P([[hx - 9 * k, hy - 8 * k], [hx - 26 * k, hy - 14 * k], [hx - 30 * k, hy - 30 * k], [hx - 18 * k, hy - 16 * k], [hx - 6 * k, hy - 13 * k]]), '#efe6cf', hx - 20);
      part(() => P([[hx + 9 * k, hy - 8 * k], [hx + 26 * k, hy - 14 * k], [hx + 30 * k, hy - 30 * k], [hx + 18 * k, hy - 16 * k], [hx + 6 * k, hy - 13 * k]]), '#efe6cf', hx + 20);
      part(() => P([[hx - 11 * k, hy - 12 * k], [hx + 11 * k, hy - 12 * k], [hx + 12 * k, hy + 4 * k], [hx + 6 * k, hy + 13 * k], [hx - 6 * k, hy + 13 * k], [hx - 12 * k, hy + 4 * k]]), '#3a2a22', hx + 3);
      glow(hx - 4 * k, hy - 2 * k, 2.6 * k, '#ff3a1a'); glow(hx + 5 * k, hy - 2 * k, 2.6 * k, '#ff3a1a');
      line([[hx - 6 * k, hy + 7 * k], [hx + 7 * k, hy + 7 * k]], 2.5, '#efe6cf');
    }
  }

  // ---- held items (hand at hx, hy) ------------------------------------------------------------
  function held(sp, hx, hy, k = 1) {
    const h = sp.held;
    if (h === 'blade') part(() => P([[hx - 2, hy + 4], [hx + 2, hy + 4], [hx + 6 * k, hy - 30 * k], [hx + 1, hy - 36 * k], [hx - 3, hy - 24 * k]]), '#cfd6d8', hx + 2);
    else if (h === 'club') { limb([[hx, hy + 6], [hx + 8 * k, hy - 32 * k]], 5 * k, '#8a6a4a'); for (let i = 0; i < 3; i++) line([[hx + (4 + i * 2) * k, hy - (14 + i * 8) * k], [hx + (11 + i * 2) * k, hy - (17 + i * 8) * k]], 2.4, '#ccc'); }
    else if (h === 'chain') { for (let i = 0; i < 6; i++) { E(hx + 3 * k + i * 3 * k, hy + 4 + i * 6 * k, 3.5 * k, 2.6 * k, i % 2 ? 0 : 1.2); ctx.strokeStyle = INK; ctx.lineWidth = 4; ctx.stroke(); ctx.strokeStyle = '#b9b9b0'; ctx.lineWidth = 2; ctx.stroke(); } }
    else if (h === 'wrench') { limb([[hx, hy + 4], [hx + 6 * k, hy - 24 * k]], 4.5 * k, '#9aa0a2'); part(() => P([[hx + 1 * k, hy - 22 * k], [hx + 12 * k, hy - 26 * k], [hx + 12 * k, hy - 32 * k], [hx + 7 * k, hy - 30 * k], [hx + 5 * k, hy - 34 * k], [hx, hy - 30 * k]]), '#9aa0a2', hx + 6); }
    else if (h === 'torch') {
      limb([[hx, hy + 6], [hx + 4 * k, hy - 22 * k]], 4 * k, '#6a4a2a');
      ctx.save(); ctx.shadowColor = '#ff7a1a'; ctx.shadowBlur = 16;
      flat(() => P([[hx - 3 * k, hy - 22 * k], [hx + 1 * k, hy - 40 * k], [hx + 4 * k, hy - 30 * k], [hx + 8 * k, hy - 38 * k], [hx + 10 * k, hy - 22 * k]]), '#ff9a2a', 2.4);
      ctx.restore();
    } else if (h === 'saw') {
      limb([[hx, hy + 2], [hx + 6 * k, hy - 8 * k]], 4 * k, '#777');
      ctx.save(); ctx.translate(hx + 10 * k, hy - 14 * k);
      const teeth = []; for (let i = 0; i < 16; i++) { const a = i / 16 * Math.PI * 2, r = i % 2 ? 9 * k : 12 * k; teeth.push([Math.cos(a) * r, Math.sin(a) * r]); }
      part(() => P(teeth), '#cfd6d8', 2); flat(() => E(0, 0, 3 * k, 3 * k), '#555', 1.5); ctx.restore();
    } else if (h === 'staff') {
      limb([[hx - 2, hy + 30 * k], [hx + 6 * k, hy - 38 * k]], 3.5 * k, '#4a3020');
      ctx.save(); ctx.shadowColor = '#ff6a1a'; ctx.shadowBlur = 18; glow(hx + 7 * k, hy - 42 * k, 6 * k, '#ffb02a'); ctx.restore();
    } else if (h === 'shield') {
      part(() => RR(-34 * k, -78 * k, 24 * k, 52 * k, 4), sp.c2 || '#ddd', -24 * k);
      line([[-30 * k, -70 * k], [-14 * k, -70 * k]], 2.5); flat(() => RR(-30 * k, -64 * k, 16 * k, 8 * k, 2), '#203238', 1.6);
    } else if (h === 'baton') {
      limb([[hx, hy + 4], [hx + 8 * k, hy - 26 * k]], 4 * k, '#2a2a2a'); glow(hx + 9 * k, hy - 28 * k, 3.5 * k, '#7ff0ff');
      line([[hx + 12 * k, hy - 32 * k], [hx + 16 * k, hy - 30 * k], [hx + 14 * k, hy - 36 * k]], 1.6, '#7ff0ff');
    }
  }

  // ---- bodies (feet at y = 0, about 100 units tall, facing right) ------------------------------
  const B = {};
  B.human = sp => {
    const bw = sp.build === 'thin' ? 0.82 : sp.build === 'stocky' ? 1.18 : 1, bh = sp.build === 'tall' ? 1.08 : 1;
    ctx.save(); ctx.scale(bw, bh);
    const c = sp.c, pants = shade(c, -0.45), skin = SKIN[(sp.skin || 0) % SKIN.length];
    if (sp.held === 'bag') part(() => E(-16, -56, 13, 16), '#8a7a5a', -12);
    part(() => P([[-12, -40], [-2, -40], [-4, -4], [-15, -4]]), pants, -6);
    part(() => P([[2, -40], [12, -40], [15, -4], [4, -4]]), pants, 9);
    flat(() => RR(-18, -7, 15, 8, 3), '#2a1d16', 2.6); flat(() => RR(3, -7, 16, 8, 3), '#2a1d16', 2.6);
    part(() => P([[-26, -68], [-19, -71], [-21, -44], [-27, -44]]), shade(c, -0.15), -22);
    part(() => P([[-17, -73], [17, -73], [14, -38], [-14, -38]]), c, 5);
    flat(() => RR(-15, -45, 30, 5, 1), sp.c2, 2);
    if (sp.mecharm) { part(() => P([[16, -71], [27, -66], [30, -46], [22, -44]]), '#9aa0a2', 22); flat(() => E(27, -44, 5, 5), '#55524a', 2); }
    else { part(() => P([[16, -71], [24, -67], [30, -47], [23, -44]]), shade(c, -0.15), 24); flat(() => E(27, -44, 4.5, 4.5), skin, 2.2); }
    part(() => E(-24, -42, 4.2, 4.2), skin, -22);
    head(sp, 1, -84);
    held(sp, 27, -44);
    ctx.restore();
  };
  B.hulk = sp => {
    const c = sp.c, pants = shade(c, -0.5), skin = SKIN[1];
    part(() => P([[-20, -36], [-6, -36], [-8, -4], [-22, -4]]), pants, -12);
    part(() => P([[6, -36], [20, -36], [22, -4], [8, -4]]), pants, 14);
    flat(() => RR(-25, -8, 20, 9, 3), '#2a1d16', 2.6); flat(() => RR(5, -8, 20, 9, 3), '#2a1d16', 2.6);
    part(() => P([[-38, -74], [-28, -80], [-26, -40], [-40, -36]]), skin, -32);
    part(() => P([[-30, -84], [30, -84], [22, -34], [-22, -34]]), c, 8);
    part(() => P([[-34, -86], [-18, -92], [-12, -80], [-32, -76]]), sp.c2, -22);
    part(() => P([[34, -86], [18, -92], [12, -80], [32, -76]]), sp.c2, 22);
    part(() => P([[28, -78], [40, -72], [42, -42], [30, -40]]), skin, 34);
    flat(() => E(36, -38, 6, 6), skin, 2.4); flat(() => E(-33, -34, 6, 6), skin, 2.4);
    head(sp, 0, -92, 1.05);
    held(sp, 36, -38, 1.2);
  };
  B.hound = sp => {
    const c = sp.c, k = sp.spikes ? 1.15 : 1;
    ctx.save(); ctx.scale(k, k);
    limb([[-22, -26], [-26, -2]], 5, shade(c, -0.2)); limb([[16, -26], [20, -2]], 5, shade(c, -0.2));
    line([[-30, -32], [-44, -46], [-48, -40]], 7); line([[-30, -32], [-44, -46], [-48, -40]], 3.5, c);
    part(() => E(-4, -32, 28, 13), c, 4);
    limb([[-14, -24], [-12, -2]], 5, c); limb([[8, -24], [12, -2]], 5, c);
    if (sp.spikes) for (let i = 0; i < 5; i++) flat(() => P([[-22 + i * 9, -42], [-18 + i * 9, -56], [-14 + i * 9, -42]]), '#cfd6d8', 2);
    part(() => P([[16, -46], [30, -52], [46, -40], [44, -32], [26, -30]]), c, 34);
    flat(() => P([[22, -48], [24, -62], [30, -50]]), shade(c, -0.3), 2.2);
    flat(() => P([[30, -36], [44, -34], [42, -30], [30, -31]]), '#f3ecd8', 1.6);
    glow(34, -44, 2.6, sp.c2);
    for (const [x, y, r] of [[-14, -36, 3], [-2, -28, 2.5], [8, -38, 2]]) glow(x, y, r, sp.c2);
    ctx.restore();
  };
  B.mechdog = sp => {
    const c = sp.c;
    for (const x of [-22, 14]) limb([[x, -28], [x - 5, -14], [x + 2, -2]], 4, '#6a7a80');
    part(() => RR(-30, -46, 50, 20, 4), c, 0);
    for (const x of [-14, 22]) limb([[x - 6, -28], [x - 11, -14], [x - 4, -2]], 4, '#9aa0a2');
    flat(() => RR(-20, -44, 30, 5, 1), sp.c2, 1.8);
    part(() => P([[16, -56], [40, -54], [44, -40], [18, -38]]), c, 32);
    eyeSlit(33, -48, 12, '#ff3a2a');
    line([[22, -56], [18, -70]], 2.5); glow(18, -71, 2.2, '#ff3a2a');
    line([[-30, -42], [-42, -52]], 5); line([[-30, -42], [-42, -52]], 2.5, '#9aa0a2');
  };
  B.rat = sp => {
    const c = sp.c;
    ctx.beginPath(); ctx.moveTo(-24, -14); ctx.bezierCurveTo(-46, -10, -50, -36, -40, -44);
    ctx.strokeStyle = INK; ctx.lineWidth = 6; ctx.stroke(); ctx.strokeStyle = '#c99a8a'; ctx.lineWidth = 3; ctx.stroke();
    limb([[-14, -10], [-16, -2]], 4, c); limb([[10, -10], [12, -2]], 4, c);
    part(() => E(-4, -18, 24, 13), c, 4);
    part(() => P([[12, -28], [36, -16], [14, -8]]), c, 24);
    part(() => E(14, -32, 7, 8), '#c99a8a', 16); part(() => E(4, -32, 6, 7), '#c99a8a', 6);
    glow(24, -21, 2.4, sp.c2); glow(-10, -22, 3, sp.c2); glow(2, -14, 2.2, sp.c2);
  };
  B.crawler = sp => {
    const c = sp.c;
    for (let i = 0; i < 3; i++) { limb([[-8, -24], [-26 - i * 6, -34 + i * 8], [-32 - i * 4, -2]], 3.5, shade(c, -0.25)); limb([[8, -24], [26 + i * 6, -34 + i * 8], [32 + i * 4, -2]], 3.5, shade(c, -0.25)); }
    part(() => E(0, -28, 22, 16), c, 4);
    for (const [x, y] of [[-12, -52], [0, -58], [12, -50]]) { limb([[x * 0.4, -40], [x, y]], 3, c); glow(x, y, 4.5, sp.c2); flat(() => E(x + 1, y, 1.6, 1.6), INK, 0); }
    flat(() => P([[-8, -24], [8, -24], [6, -18], [-6, -18]]), '#3a1010', 2);
    for (let i = -1; i <= 1; i++) flat(() => P([[i * 4 - 2, -24], [i * 4 + 2, -24], [i * 4, -20]]), '#f3ecd8', 0);
  };
  B.buggy = sp => {
    const c = sp.c;
    part(() => P([[-44, -20], [-30, -36], [26, -36], [44, -22], [44, -12], [-44, -12]]), c, 8);
    line([[-16, -36], [-10, -58], [18, -58], [22, -36]], 7); line([[-16, -36], [-10, -58], [18, -58], [22, -36]], 3, '#777');
    head({ head: 'mohawk', c: '#d9682b', c2: '#f0c27a' }, 4, -46, 0.8);
    for (const x of [-26, 28]) { part(() => E(x, -10, 13, 13), '#2a2a2a', x + 3); flat(() => E(x, -10, 5, 5), '#9aa0a2', 2); }
    for (let i = 0; i < 3; i++) flat(() => P([[44, -26 + i * 6], [56, -24 + i * 6], [44, -21 + i * 6]]), '#cfd6d8', 2);
    limb([[-36, -30], [-40, -48]], 4, '#555'); flat(() => E(-42, -56, 6, 5), 'rgba(90,80,70,0.8)', 1.5);
  };
  B.bot = sp => {
    const c = sp.c;
    part(() => RR(-30, -18, 60, 18, 8), '#3a3a3a', 6);
    for (let i = 0; i < 5; i++) flat(() => E(-22 + i * 11, -9, 4, 4), '#777', 1.5);
    part(() => RR(-24, -64, 48, 46, 6), c, 6);
    flat(() => RR(-18, -30, 36, 6, 2), sp.c2, 1.8);
    flat(() => E(0, -46, 12, 12), '#1d2b30', 2.4); glow(0, -46, 6, '#ff3a2a');
    line([[14, -64], [18, -80]], 2.5); glow(18, -82, 2.5, '#ffd84a');
    limb([[-24, -44], [-34, -32]], 4.5, '#9aa0a2'); limb([[24, -44], [34, -32]], 4.5, '#9aa0a2');
  };
  B.drone = sp => {
    const c = sp.c;
    for (const x of [-34, 34]) { limb([[0, -52], [x, -60]], 3.5, '#6a7a80'); part(() => E(x, -64, 16, 4), 'rgba(200,220,230,0.8)', x); }
    part(() => E(0, -50, 22, 11), c, 6);
    flat(() => RR(-4, -58, 8, 16, 1), sp.c2, 1.5); flat(() => RR(-8, -54, 16, 8, 1), sp.c2, 1.5);
    glow(0, -36, 5, '#7ff0ff'); line([[-12, -40], [-16, -26]], 2.5); line([[12, -40], [16, -26]], 2.5);
  };
  B.orb = sp => {
    const c = sp.c;
    flat(() => P([[-20, -56], [-36, -70], [-30, -48]]), sp.c2, 2.4); flat(() => P([[20, -56], [36, -70], [30, -48]]), sp.c2, 2.4);
    part(() => E(0, -54, 22, 22), c, 6);
    E(0, -54, 34, 8, -0.2); ctx.strokeStyle = INK; ctx.lineWidth = 5; ctx.stroke(); ctx.strokeStyle = sp.c2; ctx.lineWidth = 2.5; ctx.stroke();
    flat(() => E(4, -56, 9, 9), '#1d2b30', 2); glow(5, -56, 4.5, '#7ff0ff');
    for (const y of [-26, -18, -10]) flat(() => RR(-10 + (y + 26) / 3, y, 20 - (y + 26) / 1.5, 3, 1), 'rgba(127,240,255,0.6)', 0);
  };
  B.turret = sp => {
    const c = sp.c;
    limb([[0, -26], [-24, -2]], 4, '#555'); limb([[0, -26], [24, -2]], 4, '#555'); limb([[0, -26], [0, -2]], 4, '#555');
    part(() => RR(-18, -50, 34, 26, 4), c, 4);
    part(() => RR(14, -44, 34, 12, 3), '#9aa0a2', 30);
    for (let i = 0; i < 4; i++) flat(() => RR(18 + i * 7, -46, 4, 16, 1), '#b87333', 1.4);
    glow(50, -38, 4, sp.c2); eyeSlit(-2, -42, 14, '#7ff0ff');
  };
  B.crane = sp => {
    const c = sp.c;
    part(() => RR(-26, -20, 40, 20, 4), '#3a3a3a', 0);
    part(() => RR(-20, -34, 28, 16, 3), sp.c2, 0);
    limb([[-6, -30], [-14, -70], [22, -84]], 7, c);
    flat(() => E(-14, -70, 5, 5), '#555', 2);
    limb([[22, -84], [30, -64]], 4, '#9aa0a2'); limb([[22, -84], [14, -64]], 4, '#9aa0a2');
    limb([[-2, -36], [-10, -58]], 3, '#9aa0a2'); glow(-20, -28, 2.6, '#ff3a2a');
  };
  B.walker = sp => {
    const c = sp.c;
    for (const s of [-1, 1]) limb([[s * 12, -48], [s * 24, -28], [s * 10, -6], [s * 18, -2]], 6, '#6a7a80');
    part(() => RR(-26, -84, 48, 38, 6), c, 4);
    part(() => P([[20, -86], [36, -80], [36, -40], [20, -44]]), sp.c2, 28);
    for (let i = 0; i < 3; i++) flat(() => E(28, -74 + i * 12, 2, 2), '#555', 1);
    eyeSlit(-4, -72, 20, '#ff3a2a'); flat(() => RR(-18, -58, 28, 5, 1), '#f2d24a', 1.6);
  };
  B.tripod = sp => {
    const c = sp.c;
    for (const [x2, x3] of [[-30, -36], [30, 36], [0, 4]]) limb([[0, -50], [x2 * 0.7, -26], [x3, -2]], 3.5, '#6a7a80');
    part(() => E(0, -54, 18, 13), c, 4);
    for (let i = 0; i < 4; i++) flat(() => RR(-6 + i, -70 - i * 8, 12 - i * 2, 6, 2), '#b87333', 1.6);
    glow(0, -104, 6, sp.c2);
    line([[0, -104], [-14, -112], [-8, -118], [-22, -126]], 2, sp.c2); line([[0, -104], [14, -114], [10, -120], [24, -124]], 2, sp.c2);
    eyeSlit(6, -54, 12, '#7ff0ff');
  };
  B.golem = sp => {
    const c = sp.c;
    part(() => RR(-22, -34, 16, 34, 3), '#5a5048', -14); part(() => RR(6, -34, 16, 34, 3), '#5a5048', 14);
    for (const y of [-26, -12]) line([[-22, y], [-6, y], [6, y], [22, y]], 2);
    limb([[-26, -74], [-40, -50], [-36, -30]], 8, '#777'); limb([[26, -74], [40, -50], [38, -30]], 8, '#777');
    part(() => E(0, -60, 28, 26), '#2a2a2a', 6); flat(() => E(0, -60, 14, 12), c, 2.4);
    part(() => RR(-14, -104, 28, 22, 3), c, 4); glow(0, -94, 5, '#ffb02a');
    flat(() => P([[-28, -76], [-34, -88], [-20, -82]]), sp.c2, 2); flat(() => P([[28, -76], [34, -88], [20, -82]]), sp.c2, 2);
  };
  B.beast = sp => {
    const c = sp.c;
    ctx.save(); ctx.scale(1.15, 1.15);
    limb([[-24, -30], [-30, -2]], 8, shade(c, -0.25)); limb([[14, -30], [18, -2]], 8, shade(c, -0.25));
    part(() => P([[-40, -34], [-26, -62], [12, -66], [30, -44], [26, -26], [-34, -24]]), c, 6);
    limb([[-16, -28], [-14, -2]], 8, c); limb([[20, -30], [24, -2]], 8, c);
    part(() => P([[20, -60], [50, -56], [56, -44], [30, -42]]), c, 40);
    part(() => P([[28, -40], [54, -38], [50, -26], [24, -30]]), shade(c, -0.15), 40);
    for (let i = 0; i < 4; i++) { flat(() => P([[30 + i * 6, -43], [33 + i * 6, -36], [36 + i * 6, -43]]), '#f3ecd8', 1.2); flat(() => P([[28 + i * 6, -31], [31 + i * 6, -38], [34 + i * 6, -31]]), '#f3ecd8', 1.2); }
    glow(44, -52, 2.8, '#ff3a1a');
    for (const [x, y, r] of [[-22, -54, 5], [-6, -60, 4], [6, -50, 3.5], [-30, -40, 3]]) glow(x, y, r, sp.c2);
    ctx.restore();
  };
  B.brute = sp => {
    const c = sp.c;
    part(() => P([[-16, -34], [-2, -34], [-6, -4], [-18, -4]]), shade(c, -0.4), -10);
    part(() => P([[4, -34], [18, -34], [20, -4], [8, -4]]), shade(c, -0.4), 14);
    part(() => RR(-36, -92, 20, 40, 8), '#55524a', -28); glow(-26, -72, 7, sp.c2);
    part(() => P([[-22, -84], [16, -92], [28, -60], [18, -32], [-20, -32]]), c, 6);
    limb([[18, -80], [34, -52], [38, -16]], 10, c); flat(() => E(39, -12, 7, 7), shade(c, -0.1), 2.4);
    head({ head: 'none', c, c2: sp.c2, skin: 2 }, 12, -88, 0.85);
    glow(16, -89, 2.2, '#ff3a1a'); for (const [x, y] of [[-4, -70], [8, -54], [-12, -48]]) glow(x, y, 3.6, sp.c2);
  };
  B.tank = sp => {
    const c = sp.c;
    ctx.save(); ctx.scale(1.12, 1.12);
    part(() => RR(-48, -22, 96, 22, 11), '#2a2a2a', 10);
    for (let i = 0; i < 7; i++) flat(() => E(-36 + i * 12, -11, 4.5, 4.5), '#6a6a6a', 1.5);
    part(() => P([[-44, -22], [-36, -58], [30, -62], [44, -22]]), c, 8);
    part(() => P([[40, -54], [60, -48], [60, -26], [40, -24]]), sp.c2, 50);
    for (let i = 0; i < 4; i++) flat(() => P([[58, -46 + i * 5], [66, -44 + i * 5], [58, -42 + i * 5]]), '#efe6cf', 1.2);
    for (const x of [-26, -12]) { part(() => RR(x, -84, 8, 24, 2), '#4a4a4a', x + 4); flat(() => E(x + 4, -92, 7, 5), 'rgba(90,80,70,0.85)', 1.5); }
    glow(16, -46, 5, '#ffb02a'); glow(30, -46, 5, '#ffb02a');
    for (let i = 0; i < 4; i++) flat(() => P([[-30 + i * 14, -58], [-26 + i * 14, -70], [-22 + i * 14, -58]]), '#cfd6d8', 2);
    ctx.restore();
  };
  B.colossus = sp => {
    const c = sp.c;
    part(() => RR(-24, -46, 18, 46, 4), shade(c, -0.3), -14); part(() => RR(6, -46, 18, 46, 4), shade(c, -0.3), 16);
    flat(() => RR(-28, -8, 24, 8, 2), '#2a2a2a', 2.4); flat(() => RR(4, -8, 24, 8, 2), '#2a2a2a', 2.4);
    part(() => RR(-48, -96, 18, 44, 6), '#6a7a80', -38);
    part(() => P([[-30, -104], [30, -104], [26, -46], [-26, -46]]), c, 8);
    part(() => E(-30, -100, 14, 10), sp.c2, -30); part(() => E(30, -100, 14, 10), sp.c2, 30);
    part(() => P([[30, -92], [52, -88], [52, -40], [30, -44]]), sp.c2, 42);
    part(() => RR(-10, -122, 20, 18, 4), c, 2); eyeSlit(2, -114, 14, '#ff3a2a');
    glow(0, -80, 8, '#7ff0ff'); flat(() => RR(-20, -62, 40, 5, 1), '#f2d24a', 1.6);
  };

  // ---- icons for Gear and actions ----------------------------------------------------------------
  const I = {};
  I.club = () => { limb([[-30, 0], [26, -70]], 10, '#8a6a4a'); for (let i = 0; i < 4; i++) line([[4 + i * 7, -36 - i * 9], [16 + i * 7, -32 - i * 9]], 3, '#cfd6d8'); flat(() => RR(-36, -8, 18, 12, 3), '#3a2a20', 2.4); };
  I.saw = () => { part(() => RR(-40, -40, 36, 22, 5), '#6a6a6a', -22); const t = []; for (let i = 0; i < 20; i++) { const a = i / 20 * Math.PI * 2, r = i % 2 ? 22 : 29; t.push([14 + Math.cos(a) * r, -40 + Math.sin(a) * r]); } part(() => P(t), '#cfd6d8', 14); flat(() => E(14, -40, 7, 7), '#555', 2); };
  I.tyre = () => { part(() => E(0, -42, 34, 34), '#2a2a2a', 8); flat(() => E(0, -42, 18, 18), '#8a6a4a', 2.4); for (let i = 0; i < 8; i++) { const a = i / 8 * Math.PI * 2; line([[Math.cos(a) * 24, -42 + Math.sin(a) * 24], [Math.cos(a) * 32, -42 + Math.sin(a) * 32]], 2.5, '#555'); } limb([[-36, -42], [36, -42]], 4, '#b87333'); };
  I.pauldron = () => { part(() => P([[-38, -20], [-30, -56], [0, -70], [30, -56], [38, -20], [0, -34]]), '#9a5a32', 6); for (let i = 0; i < 5; i++) flat(() => P([[-26 + i * 13, -56 + Math.abs(i - 2) * 4], [-22 + i * 13, -84 + Math.abs(i - 2) * 6], [-18 + i * 13, -56 + Math.abs(i - 2) * 4]]), '#cfd6d8', 2.2); };
  I.molotov = () => { part(() => P([[-14, -6], [-16, -44], [-6, -52], [-6, -66], [6, -66], [6, -52], [16, -44], [14, -6]]), '#6a8a3a', 4); flat(() => RR(-12, -34, 24, 14, 2), '#efe6cf', 2); ctx.save(); ctx.shadowColor = '#ff7a1a'; ctx.shadowBlur = 18; flat(() => P([[-6, -66], [-10, -88], [-2, -80], [2, -98], [8, -80], [12, -86], [8, -66]]), '#ff9a2a', 2.4); ctx.restore(); };
  I.claws = () => { for (let i = 0; i < 3; i++) { ctx.save(); ctx.shadowColor = '#ff3a2a'; ctx.shadowBlur = 10; flat(() => P([[-34 + i * 18, -84], [-24 + i * 18, -84], [6 + i * 18, -4], [0 + i * 18, -4]]), '#e8322b', 2.4); ctx.restore(); } };
  I.sack = () => { part(() => P([[-30, -6], [-36, -40], [-16, -62], [16, -62], [36, -40], [30, -6]]), '#8a7a5a', 6); line([[-16, -62], [16, -62]], 4, '#3a2a20'); flat(() => P([[-6, -62], [-14, -84], [-2, -74], [8, -88], [10, -62]]), '#efe6cf', 2.2); flat(() => E(-4, -34, 8, 9), '#efe6cf', 2); flat(() => E(-7, -36, 2, 2), INK, 0); flat(() => E(-1, -36, 2, 2), INK, 0); };
  I.banner = () => { limb([[-26, 0], [-26, -96]], 5, '#4a3020'); part(() => P([[-24, -92], [34, -86], [24, -68], [36, -52], [-24, -56]]), '#c33a1f', 10); flat(() => E(4, -72, 8, 8), '#efe6cf', 2); flat(() => P([[-4, -66], [12, -66], [4, -56]]), '#efe6cf', 1.5); };
  I.baton = () => { limb([[-28, -4], [24, -70]], 8, '#2a2a2a'); flat(() => RR(-34, -12, 14, 14, 3), '#555', 2); glow(26, -74, 7, '#7ff0ff'); line([[30, -80], [42, -84], [36, -92], [48, -98]], 2.4, '#7ff0ff'); line([[20, -82], [14, -96], [22, -98]], 2.4, '#7ff0ff'); };
  I.prod = () => { limb([[-30, -4], [16, -64]], 7, '#3a3a3a'); limb([[16, -64], [20, -84]], 3.5, '#cfd6d8'); limb([[16, -64], [32, -78]], 3.5, '#cfd6d8'); glow(20, -86, 4, '#7ff0ff'); glow(34, -80, 4, '#7ff0ff'); line([[20, -86], [27, -88], [34, -80]], 2, '#7ff0ff'); };
  I.riotshield = () => { part(() => RR(-28, -88, 56, 84, 8), '#efe8d8', 6); flat(() => RR(-20, -78, 40, 16, 3), '#203238', 2.4); line([[-28, -46], [28, -46]], 3); flat(() => RR(-6, -40, 12, 22, 2), '#2f8f9d', 2); };
  I.plate = () => { part(() => P([[-34, -84], [34, -84], [30, -32], [0, -6], [-30, -32]]), '#2f8f9d', 6); flat(() => P([[-20, -72], [20, -72], [18, -40], [0, -24], [-18, -40]]), '#efe8d8', 2.4); glow(0, -52, 6, '#7ff0ff'); };
  I.bolt = () => { ctx.save(); ctx.shadowColor = '#7ff0ff'; ctx.shadowBlur = 22; part(() => P([[8, -96], [-26, -40], [-2, -40], [-14, 0], [26, -58], [2, -58], [18, -96]]), '#bff6ff', 4); ctx.restore(); };
  I.repair = () => { limb([[-30, -12], [26, -76]], 7, '#9aa0a2'); limb([[-30, -76], [26, -12]], 7, '#9aa0a2'); part(() => RR(-18, -62, 36, 34, 5), '#efe8d8', 4); flat(() => RR(-4, -58, 8, 26, 1), '#e8322b', 1.6); flat(() => RR(-14, -49, 28, 8, 1), '#e8322b', 1.6); };
  I.crate = () => { part(() => RR(-36, -66, 72, 60, 4), '#9a7a4a', 6); for (const y of [-54, -18]) line([[-36, y], [36, y]], 3); line([[-36, -66], [36, -6]], 3); line([[36, -66], [-36, -6]], 3); flat(() => RR(-16, -44, 32, 16, 2), '#2f8f9d', 2); };
  I.fort = () => { part(() => P([[-40, -6], [-40, -46], [-30, -46], [-30, -38], [-20, -38], [-20, -46], [-10, -46], [-10, -38], [0, -38], [0, -46], [10, -46], [10, -38], [20, -38], [20, -46], [30, -46], [30, -38], [40, -38], [40, -6]]), '#9aa0a2', 6); part(() => P([[-12, -46], [-12, -86], [12, -86], [12, -46]]), '#7a8a90', 4); flat(() => P([[-16, -86], [0, -102], [16, -86]]), '#2f8f9d', 2.4); flat(() => RR(-4, -74, 8, 12, 2), '#203238', 1.6); };

  // ---- cached figure canvases -------------------------------------------------------------------
  const cache = new Map();
  // spec: a card's art, or { icon }. mutated: adds glowing growths and a green ink rim.
  function figureCanvas(spec, mutated, px = 220) {
    const key = JSON.stringify(spec) + (mutated ? 'M' : '') + px;
    if (cache.has(key)) return cache.get(key);
    const cv = document.createElement('canvas'); cv.width = px; cv.height = px;
    const prev = ctx; ctx = cv.getContext('2d');
    const s = px / 134; ctx.translate(px / 2, px * 0.92); ctx.scale(s * (spec.size || 1), s * (spec.size || 1));
    if (mutated) { ctx.shadowColor = '#8fe33a'; ctx.shadowBlur = 0; ctx.scale(1.08, 1.08); }
    if (spec.icon) (I[spec.icon] || (() => {}))(spec); else (B[spec.body] || B.human)(spec);
    if (mutated) {
      for (const [x, y, r] of [[-14, -60, 6], [10, -40, 5], [-4, -24, 4], [18, -70, 4]]) glow(x, y, r, '#8fe33a');
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      const d = ctx.getImageData(0, 0, px, px); // green rim: tint the ink outline's outer pixels
      const out = ctx.createImageData(px, px);
      for (let i = 3; i < d.data.length; i += 4) {
        if (d.data[i] > 0) continue;
        const p = (i - 3) / 4, x = p % px, y = (p / px) | 0;
        let near = false;
        for (const [dx, dy] of [[3, 0], [-3, 0], [0, 3], [0, -3]]) { const xx = x + dx, yy = y + dy; if (xx >= 0 && yy >= 0 && xx < px && yy < px && d.data[(yy * px + xx) * 4 + 3] > 128) near = true; }
        if (near) { out.data[i - 3] = 143; out.data[i - 2] = 227; out.data[i - 1] = 58; out.data[i] = 220; }
      }
      const tmp = document.createElement('canvas'); tmp.width = px; tmp.height = px; tmp.getContext('2d').putImageData(out, 0, 0);
      ctx.globalCompositeOperation = 'destination-over'; ctx.drawImage(tmp, 0, 0); ctx.globalCompositeOperation = 'source-over';
    }
    ctx = prev; cache.set(key, cv); return cv;
  }

  // ---- paper and comic furniture -----------------------------------------------------------------
  let paperCv = null;
  function paper(W, H) {
    if (paperCv) return paperCv;
    const cv = document.createElement('canvas'); cv.width = W; cv.height = H; const c = cv.getContext('2d');
    let s = 7; const r = () => (s = (s * 16807) % 2147483647) / 2147483647;
    const g = c.createRadialGradient(W / 2, H / 2, 100, W / 2, H / 2, W * 0.75);
    g.addColorStop(0, '#c9a46e'); g.addColorStop(1, '#6e4a2c'); c.fillStyle = g; c.fillRect(0, 0, W, H);
    for (let i = 0; i < 9000; i++) { c.fillStyle = r() < 0.5 ? 'rgba(60,35,20,0.10)' : 'rgba(255,235,200,0.07)'; c.fillRect(r() * W, r() * H, 1 + r() * 2.5, 1 + r() * 2.5); }
    c.strokeStyle = 'rgba(40,24,14,0.22)'; c.lineWidth = 1;
    for (let i = 0; i < 40; i++) { let x = r() * W, y = r() * H; c.beginPath(); c.moveTo(x, y); for (let j = 0; j < 6; j++) { x += (r() - 0.5) * 60; y += (r() - 0.3) * 30; c.lineTo(x, y); } c.stroke(); }
    c.fillStyle = 'rgba(30,15,8,0.15)'; for (let y = 0; y < H; y += 3) if (r() < 0.25) c.fillRect(0, y, W, 1);
    paperCv = cv; return cv;
  }
  function outlinedText(g, s, x, y, size, fill, align = 'center', font = HEAD, stroke = INK, lw) {
    g.font = `${size}px ${font}`; g.textAlign = align; g.textBaseline = 'middle';
    g.lineJoin = 'round'; g.strokeStyle = stroke; g.lineWidth = lw || Math.max(2.5, size * 0.18); g.strokeText(s, x, y);
    g.fillStyle = fill; g.fillText(s, x, y);
  }
  function burstPath(g, x, y, r1, r2, n, rot = 0) {
    g.beginPath();
    for (let i = 0; i < n * 2; i++) { const a = rot + i / (n * 2) * Math.PI * 2, r = i % 2 ? r2 : r1; g.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r); }
    g.closePath();
  }
  function dropPath(g, x, y, r) { g.beginPath(); g.moveTo(x, y - r * 1.45); g.bezierCurveTo(x + r * 0.5, y - r * 0.7, x + r, y - r * 0.2, x + r, y + r * 0.25); g.arc(x, y + r * 0.25, r, 0, Math.PI); g.bezierCurveTo(x - r, y - r * 0.2, x - r * 0.5, y - r * 0.7, x, y - r * 1.45); g.closePath(); }
  function shieldPath(g, x, y, r) { g.beginPath(); g.moveTo(x - r, y - r * 0.9); g.lineTo(x + r, y - r * 0.9); g.lineTo(x + r, y + r * 0.1); g.quadraticCurveTo(x + r * 0.8, y + r * 0.8, x, y + r * 1.1); g.quadraticCurveTo(x - r * 0.8, y + r * 0.8, x - r, y + r * 0.1); g.closePath(); }
  function inkFill(g, pathFn, fill, lw = 3) { pathFn(); g.fillStyle = fill; g.fill(); g.strokeStyle = INK; g.lineWidth = lw; g.lineJoin = 'round'; g.stroke(); }
  function wrap(g, s, maxW) {
    const words = s.split(' '), lines = []; let cur = '';
    for (const w of words) { const t = cur ? cur + ' ' + w : w; if (g.measureText(t).width > maxW && cur) { lines.push(cur); cur = w; } else cur = t; }
    if (cur) lines.push(cur); return lines;
  }
  function hatchRect(g, x, y, w, h, col, gap = 7) {
    g.save(); g.beginPath(); g.rect(x, y, w, h); g.clip(); g.strokeStyle = col; g.lineWidth = 1; g.beginPath();
    for (let i = -h; i < w; i += gap) { g.moveTo(x + i, y + h); g.lineTo(x + i + h, y); } g.stroke(); g.restore();
  }

  const KW_TXT = { rush: 'Rush: can attack Survivors the turn it is played.', guard: 'Guard: must be attacked first.',
    mutates: 'Mutates: after surviving one rival turn, becomes its next form.' };
  function keywordsOf(d) { const k = (d.kw || []).slice(); if (d.mut) k.push('mutates'); return k; }
  const cap = s => s[0].toUpperCase() + s.slice(1);

  // A card face in a 200 x 280 frame, scaled to w. opt: { cost, dim, glow, back, mutated }

  // ---- Card stature: a finish from rarity, marks from mastery, and the irradiated glow ------------------
  // Finishes: matte (scrap), riveted (salvage), shiny (rare), holo (relic), prism (legendary).
  const FINISH = { scrap: 'matte', salvage: 'riveted', rare: 'shiny', relic: 'holo', legendary: 'prism' };
  const MASTERY_TITLES = ['', 'Blooded', 'Veteran', 'Scarred', 'Legend of the Waste'];
  let masteryOf = () => 0; // set by the page: card id -> mastery level 0..4
  function setMasteryLookup(fn) { masteryOf = fn; }
  // The card outside its text box: foil never covers the rules text.
  function foilClip(g) {
    g.beginPath(); g.roundRect(0, 0, 200, 280, 14);
    g.rect(16, 246, 168, -70); // text box, wound the other way so evenodd leaves it out
    g.clip('evenodd');
  }
  function rainbow(g, x0, y0, x1, y1, shift, alpha) {
    const gr = g.createLinearGradient(x0, y0, x1, y1), hues = 7;
    for (let i = 0; i <= hues; i++) gr.addColorStop(i / hues, `hsla(${(i / hues * 360 + shift) % 360},100%,62%,${alpha})`);
    return gr;
  }
  function drawFinish(g, d, opt) {
    const finish = opt.finish || FINISH[d.rarity] || 'matte';
    const t = opt.t ?? performance.now() / 1000, tilt = opt.tilt || { x: Math.sin(t * 0.7) * 0.5, y: Math.cos(t * 0.5) * 0.5 };
    if (finish === 'riveted') {
      g.strokeStyle = 'rgba(210,214,216,0.85)'; g.lineWidth = 2.5; g.beginPath(); g.roundRect(9, 9, 182, 262, 9); g.stroke();
      for (const [x, y] of [[12, 12], [188, 12], [12, 268], [188, 268], [100, 268]]) {
        inkFill(g, () => { g.beginPath(); g.arc(x, y, 4.5, 0, 7); }, '#c8ccce', 1.5);
        g.fillStyle = 'rgba(255,255,255,0.8)'; g.beginPath(); g.arc(x - 1.3, y - 1.3, 1.4, 0, 7); g.fill();
      }
    }
    if (finish === 'shiny' || finish === 'holo' || finish === 'prism') {
      g.save(); foilClip(g);
      if (finish !== 'shiny') {
        // holo foil: a rainbow that slides with tilt and time, over fine diagonal foil lines
        const sh = (tilt.x * 120 + tilt.y * 80 + t * 25) % 360;
        g.globalCompositeOperation = 'overlay';
        g.fillStyle = rainbow(g, 0, 0, 200, 280, sh, finish === 'prism' ? 0.85 : 0.7); g.fillRect(0, 0, 200, 280);
        g.globalCompositeOperation = 'soft-light';
        g.strokeStyle = 'rgba(255,255,255,0.35)'; g.lineWidth = 1;
        for (let i = -280; i < 200; i += 6) { g.beginPath(); g.moveTo(i, 0); g.lineTo(i + 280, 280); g.stroke(); }
        g.globalCompositeOperation = 'source-over';
      }
      // the light sweep: a white band that crosses the card
      const p = ((t * (finish === 'shiny' ? 0.45 : 0.3) + (tilt.x + 1) * 0.3) % 1.6) - 0.3, cx = p * 360 - 80;
      const band = g.createLinearGradient(cx - 50, 0, cx + 50, 60);
      band.addColorStop(0, 'rgba(255,255,255,0)'); band.addColorStop(0.5, `rgba(255,255,255,${finish === 'shiny' ? 0.55 : 0.4})`); band.addColorStop(1, 'rgba(255,255,255,0)');
      g.globalCompositeOperation = 'lighter'; g.fillStyle = band; g.fillRect(0, 0, 200, 280);
      g.restore();
    }
    if (finish === 'prism') {
      // gold frame and twinkling sparks
      const gold = g.createLinearGradient(0, 0, 200, 280);
      gold.addColorStop(0, '#fff2a8'); gold.addColorStop(0.35, '#e0a020'); gold.addColorStop(0.65, '#fff6c8'); gold.addColorStop(1, '#b8780e');
      g.strokeStyle = gold; g.lineWidth = 5; g.beginPath(); g.roundRect(3.5, 3.5, 193, 273, 12); g.stroke();
      g.strokeStyle = INK; g.lineWidth = 1.5; g.beginPath(); g.roundRect(6.5, 6.5, 187, 267, 10); g.stroke();
      for (let i = 0; i < 9; i++) {
        const x = 14 + ((i * 73 + 31) % 172), y = 14 + ((i * 131 + 57) % 160), a = Math.max(0, Math.sin(t * 2.2 + i * 1.7));
        if (a < 0.2) continue;
        g.save(); g.translate(x, y); g.rotate(t * 0.5 + i); g.globalAlpha = a; g.fillStyle = '#fffbe6';
        g.beginPath(); for (let k = 0; k < 8; k++) { const r = k % 2 ? 1.6 : 7 * a; g.lineTo(Math.cos(k * Math.PI / 4) * r, Math.sin(k * Math.PI / 4) * r); } g.fill();
        g.restore();
      }
    }
    // mastery marks, cumulative
    const lv = opt.mastery ?? masteryOf(d.id);
    if (lv >= 1) { // Blooded: claw scratches on the art
      g.strokeStyle = 'rgba(150,20,14,0.85)'; g.lineWidth = 2.6; g.lineCap = 'round';
      for (let i = 0; i < 3; i++) { g.beginPath(); g.moveTo(150 + i * 7, 46); g.quadraticCurveTo(160 + i * 7, 62, 166 + i * 6, 80); g.stroke(); }
    }
    if (lv >= 2) { // Veteran: rank chevrons, one per level
      for (let i = 0; i < Math.min(lv, 4); i++) {
        inkFill(g, () => { g.beginPath(); const y = 48 + i * 9; g.moveTo(20, y); g.lineTo(28, y + 6); g.lineTo(36, y); g.lineTo(36, y + 4); g.lineTo(28, y + 10); g.lineTo(20, y + 4); g.closePath(); }, '#f2c33a', 1.5);
      }
    }
    if (lv >= 3) { // Scarred: scorched edges
      g.save(); g.beginPath(); g.roundRect(0, 0, 200, 280, 14); g.clip();
      const burn = g.createRadialGradient(100, 140, 120, 100, 140, 175);
      burn.addColorStop(0, 'rgba(30,14,4,0)'); burn.addColorStop(1, 'rgba(30,14,4,0.75)');
      g.fillStyle = burn; g.fillRect(0, 0, 200, 280);
      for (let i = 0; i < 6; i++) { const ex = Math.max(0, Math.sin(t * 3 + i * 2.1)); g.fillStyle = `rgba(255,${120 + i * 15},40,${0.6 * ex})`; g.beginPath(); g.arc(8 + (i * 37) % 184, i % 2 ? 6 : 274, 2.2, 0, 7); g.fill(); }
      g.restore();
    }
    if (lv >= 4) { // Legend of the Waste: a gold ribbon
      inkFill(g, () => { g.beginPath(); g.moveTo(8, 146); g.lineTo(112, 146); g.lineTo(104, 157); g.lineTo(112, 168); g.lineTo(8, 168); g.closePath(); }, '#f2c33a', 2.5);
      outlinedText(g, 'LEGEND', 58, 158, 14, '#fff6c8', 'center', HEAD, INK, 3);
    }
    if (opt.glowing) { // irradiated: a green pulse and a scan line
      const a = 0.35 + Math.sin(t * 4) * 0.2;
      g.save(); g.shadowColor = '#8fe33a'; g.shadowBlur = 24; g.strokeStyle = `rgba(143,227,58,${a + 0.3})`; g.lineWidth = 4;
      g.beginPath(); g.roundRect(2, 2, 196, 276, 13); g.stroke(); g.restore();
      g.save(); g.beginPath(); g.roundRect(16, 38, 168, 132, 6); g.clip();
      const sy = 38 + ((t * 60) % 150); g.fillStyle = `rgba(143,227,58,${a})`; g.fillRect(16, sy, 168, 3);
      g.globalCompositeOperation = 'overlay'; g.fillStyle = `rgba(143,227,58,${a * 0.6})`; g.fillRect(16, 38, 168, 132);
      g.restore();
    }
  }
  function drawCard(g, x, y, w, d, opt = {}) {
    const k = w / 200, small = w < 150;
    g.save(); g.translate(x, y); g.scale(k, k);
    if (opt.glow) { g.save(); g.shadowColor = opt.glow; g.shadowBlur = 26; inkFill(g, () => { g.beginPath(); g.roundRect(0, 0, 200, 280, 14); }, opt.glow, 0); g.restore(); }
    if (opt.back) { drawBack(g, d); g.restore(); return; }
    const F = FACTION[d.f];
    inkFill(g, () => { g.beginPath(); g.roundRect(0, 0, 200, 280, 14); }, INK, 0);
    inkFill(g, () => { g.beginPath(); g.roundRect(6, 6, 188, 268, 10); }, F.c, 2);
    hatchRect(g, 6, 6, 188, 268, 'rgba(23,17,13,0.18)', 9);
    // art window
    g.save(); g.beginPath(); g.roundRect(16, 38, 168, 132, 6); g.clip();
    const sky = g.createLinearGradient(0, 38, 0, 170); sky.addColorStop(0, F.sky[0]); sky.addColorStop(1, F.sky[1]);
    g.fillStyle = sky; g.fillRect(16, 38, 168, 132);
    g.fillStyle = 'rgba(40,20,10,0.35)'; g.beginPath(); g.moveTo(16, 150); g.lineTo(60, 138); g.lineTo(110, 146); g.lineTo(184, 134); g.lineTo(184, 170); g.lineTo(16, 170); g.fill();
    if (!opt.noFigure) g.drawImage(figureCanvas(d.art, opt.mutated), 30, 24, 140, 140);
    g.restore();
    g.strokeStyle = INK; g.lineWidth = 4; g.beginPath(); g.roundRect(16, 38, 168, 132, 6); g.stroke();
    // name banner
    inkFill(g, () => { g.beginPath(); g.moveTo(40, 8); g.lineTo(192, 8); g.lineTo(186, 36); g.lineTo(34, 36); g.closePath(); }, INK, 0);
    let ns = small ? 23 : 19; g.font = `${ns}px ${HEAD}`;
    const nm = (opt.mutated && d.mut ? d.mut.name : d.name).toUpperCase();
    while (g.measureText(nm).width > 148 && ns > (small ? 18 : 12)) { ns--; g.font = `${ns}px ${HEAD}`; }
    outlinedText(g, nm, 116, 22, ns, '#fff3dc', 'center', HEAD, INK, 1);
    // cost
    inkFill(g, () => dropPath(g, 26, 28, 17), '#3aa7e8', 3);
    outlinedText(g, String(opt.cost ?? d.cost), 26, 32, 26, '#fff', 'center', HEAD, INK, 5);
    // type / kind tag
    const tag = d.k === 'S' ? d.type.toUpperCase() : d.k === 'X' ? 'ACTION' : 'GEAR';
    const tc = d.k === 'S' ? TYPE_COL[d.type] : '#efe6cf';
    g.font = `${small ? 18 : 14}px ${HEAD}`; const tw = g.measureText(tag).width + 14;
    inkFill(g, () => { g.beginPath(); g.roundRect(184 - tw, 150, tw, small ? 24 : 20, 4); }, tc, 2.5);
    outlinedText(g, tag, 184 - tw / 2, small ? 162 : 160, small ? 18 : 14, INK, 'center', HEAD, tc, 0.1);
    // text box
    inkFill(g, () => { g.beginPath(); g.roundRect(16, 176, 168, 70, 5); }, '#efe3c6', 3);
    const kws = d.k === 'S' ? keywordsOf(d).map(cap) : [];
    if (small) {
      const s2 = kws.length ? kws.join(' ') : (d.k === 'S' ? (d.txt ? 'Effect' : '') : d.k === 'W' ? 'Weapon' : d.k === 'A' ? 'Armour' : 'Action');
      g.font = `bold 21px ${BODY}`; const lines = wrap(g, s2, 156).slice(0, 2);
      lines.forEach((l, i) => { g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(l, 100, 196 + i * 22 - (lines.length - 1) * 4); });
    } else {
      g.font = `bold 14px ${BODY}`; g.fillStyle = INK; g.textAlign = 'left'; g.textBaseline = 'top';
      let ty = 182;
      if (kws.length) { g.fillText(kws.join('. ') + '.', 22, ty); ty += 17; }
      g.font = `14px ${BODY}`;
      for (const l of wrap(g, d.txt || '', 156).slice(0, 4 - (kws.length ? 1 : 0))) { g.fillText(l, 22, ty); ty += 16; }
    }
    // stats
    if (d.k === 'S') {
      const st = opt.stats || { atk: opt.mutated ? d.mut.atk : d.atk, hp: opt.mutated ? d.mut.hp : d.hp };
      statBadges(g, st.atk, st.hp, st.hurt, 30, 258, 170, 258, 1);
    } else if (d.k === 'W') {
      statBadges(g, d.atk, d.dur, false, 30, 258, 170, 258, 1, true);
    } else if (d.k === 'A') {
      inkFill(g, () => shieldPath(g, 170, 256, 18), '#9aa0a2', 3);
      outlinedText(g, '+' + d.armor, 170, 258, 22, '#fff', 'center', HEAD, INK, 4);
    }
    if (!opt.plain) drawFinish(g, d, opt);
    if (opt.dim) { g.fillStyle = 'rgba(20,12,8,0.45)'; g.beginPath(); g.roundRect(0, 0, 200, 280, 14); g.fill(); }
    g.restore();
  }
  function statBadges(g, atk, hp, hurt, ax, ay, hx, hy, k, weapon) {
    inkFill(g, () => burstPath(g, ax, ay, 22 * k, 16 * k, 8, 0.2), '#f2c33a', 3);
    outlinedText(g, String(atk), ax, ay + 2, 26 * k, '#fff', 'center', HEAD, INK, 5 * k);
    if (weapon) { inkFill(g, () => { g.beginPath(); g.roundRect(hx - 18 * k, hy - 18 * k, 36 * k, 36 * k, 6 * k); }, '#9aa0a2', 3); }
    else inkFill(g, () => shieldPath(g, hx, hy, 18 * k), '#d8322b', 3);
    outlinedText(g, String(hp), hx, hy + 2, 26 * k, hurt ? '#ffd0c8' : '#fff', 'center', HEAD, INK, 5 * k);
  }
  function drawBack(g, d) {
    inkFill(g, () => { g.beginPath(); g.roundRect(0, 0, 200, 280, 14); }, INK, 0);
    inkFill(g, () => { g.beginPath(); g.roundRect(8, 8, 184, 264, 10); }, '#5a3a24', 2);
    hatchRect(g, 8, 8, 184, 264, 'rgba(240,194,122,0.25)', 10);
    inkFill(g, () => burstPath(g, 100, 140, 70, 46, 12), '#d9682b', 4);
    if (d && d.big) { outlinedText(g, 'ASH', 100, 124, 40, '#f0c27a', 'center', HEAD, INK, 6); outlinedText(g, 'FALL', 100, 160, 40, '#f0c27a', 'center', HEAD, INK, 6); }
    else { g.strokeStyle = INK; g.lineWidth = 8; g.beginPath(); g.arc(100, 140, 26, 0, 7); g.stroke(); g.beginPath(); g.moveTo(100, 104); g.lineTo(100, 176); g.moveTo(64, 140); g.lineTo(136, 140); g.stroke(); }
  }

  return { FINISH, MASTERY_TITLES, setMasteryLookup, drawFinish, INK, HEAD, BODY, TYPE_COL, FACTION, shade, figureCanvas, paper, outlinedText, burstPath, dropPath, shieldPath,
    inkFill, wrap, hatchRect, drawCard, statBadges, KW_TXT, keywordsOf, cap };
})();
