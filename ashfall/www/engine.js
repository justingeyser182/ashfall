// PROTOTYPE - NOT FOR PRODUCTION
// Ashfall Duel rules engine and AI. Pure JavaScript: no DOM, no drawing, no clock.
// Every rule follows the Ashfall plan's Combat rules. The duel state is plain data, so it can be
// cloned for the AI's look-ahead and, later, saved by a Home Assistant add-on.
// Randomness reads the duel's own seed (S.seed), so a duel replays the same from the same seed.
'use strict';
window.AshfallEngine = (() => {
  const D = window.ASHFALL_DATA;
  const BEATS = { Flesh: 'Mutant', Mutant: 'Machine', Machine: 'Flesh' };
  const LEADER = 0; // a target ref's uid 0 means the leader

  // ---- helpers ------------------------------------------------------------------------------
  function rnd(S) { // mulberry32 on the duel's own seed
    S.seed = (S.seed + 0x6D2B79F5) | 0;
    let t = Math.imul(S.seed ^ (S.seed >>> 15), S.seed | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  function shuffle(S, a) {
    for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd(S) * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a;
  }
  function pick(S, a) { return a.length ? a[Math.floor(rnd(S) * a.length)] : null; }
  function emit(S, ev) { if (!S.sim) S.ev.push(ev); }
  function rulesFromConfig(C) { const R = {}; for (const k in C) if (C[k] && C[k].value !== undefined) R[k] = C[k].value; return R; }
  const def = id => D.byId[id];
  const leaderDef = p => D.leaderById[p.leader];
  // A map foe borrows one of the four leaders' powers (its `power`); the four leaders use their own.
  const pw = p => leaderDef(p).power || p.leader;
  // A boss leader's own powers, once powered: [{ t: 'aura' | 'turnArmor' | 'turnWater' | 'turnHeal' | 'turnBuff' |
  // 'turnPing' | 'turnSummon' | 'killWater' | 'hunt' | 'stripBuff', ... }] (cards.js, foes).
  const NONE = [];
  // Every leader's signature trait, always on: { id, name, txt } (cards.js). The engine reads only its id.
  const tr = p => (leaderDef(p).trait || NONE).id;
  const either = (S, id) => tr(S.p[0]) === id || tr(S.p[1]) === id;
  const visible = list => list.filter(u => !u.burrow);
  const wreck = (S, side, u) => { u.dmg = Math.max(u.dmg, effHp(S, side, u)); };
  const pwrs = p => (p.powered && leaderDef(p).pwr) || NONE;
  function aura(S, side, u, key) {
    let n = 0;
    for (const q of pwrs(S.p[side])) if (q.t === 'aura' && (!q.type || q.type === u.type) && (!q.rush || u.rush) && (!q.guard || u.guard)) n += q[key] || 0;
    return n;
  }

  // ---- set-up --------------------------------------------------------------------------------
  // mods: the player's perks from the skill tree and Stims, e.g.
  // { hardened, quartermaster, drill, ironWill, fleetFoot, stims: { power, speed, endurance } },
  // and a map foe's boss rules: { bonusHp, hpNow (a raid boss's carried-over HP), armor, startBoard: [card ids] }.
  function newPlayer(R, leader, deck, mods) {
    mods = mods || {}; const st = mods.stims || {};
    const maxHp = R.leader_hp + (st.endurance ? R.stim_endurance_hp : 0) + (mods.bonusHp | 0);
    const hp = mods.hpNow > 0 ? Math.min(maxHp, mods.hpNow | 0) : maxHp;
    return {
      leader, mods, maxHp, hp, armor: (mods.hardened ? R.perk_hardened_armour : 0) + (mods.armor | 0), weapon: null, wAttacked: false,
      ironUsed: false, fleetUsed: false, powerTurn: false, speedLeft: st.speed ? R.stim_speed_rush : 0,
      deck: deck.slice(), hand: [], board: [],
      water: 0, maxWater: 0, nextBonus: 0,
      canteen: false, canteenTurn: false, strippedTurn: false, strips: 0, fatigue: 0,
      goal: 0, powered: false, turns: 0, mulled: false,
      stats: { dmgLeader: 0, mutations: 0, strips: 0, played: 0, kills: 0, cards: {} },
    };
  }
  function newDuel(R, a, b, seed) {
    const S = { R, seed: (seed | 0) || 1, p: [newPlayer(R, a.leader, a.deck, a.mods), newPlayer(R, b.leader, b.deck, b.mods)],
      turn: 0, first: 0, turnNum: 0, phase: 'mulligan', winner: null, uid: 1, ev: [], sim: false, station: -1 };
    shuffle(S, S.p[0].deck); shuffle(S, S.p[1].deck);
    S.p.forEach((p, i) => {
      const extra = tr(p) === 'drone' ? ['patchdrone'] : tr(p) === 'twins' ? ['twinchild'] : [];
      for (const id of [...extra, ...(p.mods.startBoard || [])]) if (def(id) && p.board.length < R.board_max) { const u = makeUnit(S, def(id)); u.sick = false; if (tr(p) === 'burrow') u.burrow = true; p.board.push(u); }
    });
    S.first = rnd(S) < 0.5 ? 0 : 1;
    emit(S, { e: 'coin', first: S.first });
    const second = 1 - S.first;
    for (let i = 0; i < R.first_draw; i++) drawRaw(S, S.first);
    for (let i = 0; i < R.second_draw; i++) drawRaw(S, second);
    S.p[second].canteen = true;
    return S;
  }
  function drawRaw(S, pi) { const p = S.p[pi]; if (p.deck.length) p.hand.push(p.deck.pop()); }
  // Swap the cards at the given hand positions once; the duel starts when both have chosen.
  function mulligan(S, pi, idxs) {
    const p = S.p[pi];
    if (p.mulled || S.phase !== 'mulligan') return;
    const back = [...new Set(idxs)].sort((x, y) => y - x).map(i => p.hand.splice(i, 1)[0]).filter(Boolean);
    p.deck.push(...back); shuffle(S, p.deck);
    back.forEach(() => drawRaw(S, pi));
    p.mulled = true;
    if (S.p[0].mulled && S.p[1].mulled) { S.phase = 'play'; startTurn(S, S.first); }
  }
  function aiMulligan(S, pi) { // swap anything that costs more than 3
    const p = S.p[pi];
    mulligan(S, pi, p.hand.map((id, i) => (def(id).cost > 3 ? i : -1)).filter(i => i >= 0));
  }

  // ---- stats with auras ----------------------------------------------------------------------
  function effAtk(S, side, u) {
    const L = S.p[side]; let a = u.atk + u.bA;
    if (L.powered && pw(L) === 'kett' && u.rush) a += S.R.kett_power_attack;
    if (L.powered && pw(L) === 'sato' && u.type === 'Machine') a += S.R.sato_power_stats;
    if (L.powered && pw(L) === 'hale' && u.guard) a += S.R.hale_power_guard_attack;
    a += aura(S, side, u, 'a');
    if (L.twinLost) a += 1;                     // The Green Children: the survivor's rage
    if (S.station === 0) a += 1;                // The Gauntlet's SkiErg
    if (S.station === 6) a -= 1;                // Sandbag Lunges
    return Math.max(0, a);
  }
  function effHp(S, side, u) {
    const L = S.p[side]; let h = u.hp + u.bH;
    if (L.powered && pw(L) === 'sato' && u.type === 'Machine') h += S.R.sato_power_stats;
    return h + aura(S, side, u, 'h');
  }
  function cost(S, pi, id) {
    const d = def(id); let c = d.cost;
    if (d.costMod === 'strips') c -= S.p[pi].strips;
    return Math.max(0, c);
  }
  function typeBonus(S, att, tgt) { return att && tgt && BEATS[att.type] === tgt.type ? S.R.type_bonus : 0; }
  function findUnit(S, side, uid) { return S.p[side].board.find(u => u.uid === uid) || null; }

  // ---- turns ---------------------------------------------------------------------------------
  function startTurn(S, pi) {
    const R = S.R, p = S.p[pi];
    S.turn = pi; p.turns++;
    if (pi === S.first) S.turnNum++;
    p.maxWater = Math.min(R.water_max, p.maxWater + 1);
    p.water = p.maxWater + p.nextBonus; p.nextBonus = 0;
    p.strippedTurn = false; p.canteenTurn = false; p.wAttacked = false; p.playedTurn = 0; p.rushTurn = false;
    emit(S, { e: 'turn', pi });
    if (p.powered && pw(p) === 'hale') gainArmor(S, pi, R.hale_power_armour);
    for (const u of p.board) { // a Survivor that lived through the rival's turn mutates now
      u.burrow = false;          // the Warren Beast's Survivors surface
      if (u.mutPending) mutate(S, pi, u);
      u.sick = false; u.attacked = false;
    }
    for (const q of pwrs(p)) {
      if (q.t === 'turnArmor') gainArmor(S, pi, q.n);
      else if (q.t === 'turnWater') p.water += q.n;
      else if (q.t === 'turnHeal') { const b = p.hp; p.hp = Math.min(p.maxHp, p.hp + q.n); emit(S, { e: 'heal', pi, n: p.hp - b }); }
      else if (q.t === 'turnBuff') for (const u of p.board) if (!q.guard || u.guard) { u.bA += q.a || 0; u.bH += q.h || 0; emit(S, { e: 'buff', side: pi, uid: u.uid, a: q.a || 0, h: q.h || 0 }); }
      else if (q.t === 'turnPing') {
        const op = 1 - pi, list = visible(S.p[op].board);
        let t = null; for (const u of list) if (!t || effHp(S, op, u) - u.dmg < effHp(S, op, t) - t.dmg) t = u;
        if (t) damageUnit(S, op, t, q.n);
      } else if (q.t === 'turnSummon' && def(q.id) && p.board.length < R.board_max) {
        const u = makeUnit(S, def(q.id)); u.sick = false; p.board.push(u); emit(S, { e: 'summon', side: pi, uid: u.uid });
      }
    }
    traitsAtStart(S, pi);
    cleanup(S);
    if (S.phase === 'over') return;
    draw(S, pi);
    cleanup(S);
  }
  // Signature traits that fire as a turn starts: the rival's (aimed at this player) and this player's own.
  function traitsAtStart(S, pi) {
    const R = S.R, p = S.p[pi], op = 1 - pi, o = S.p[op];
    // Black Shuck's Omen: he marks your strongest Survivor; unless it attacks this turn, it is wrecked.
    if (tr(o) === 'omen') {
      p.board.forEach(u => { u.omen = false; });
      const list = visible(p.board).filter(u => effAtk(S, pi, u) > 0);
      let t = null; for (const u of list) if (!t || effAtk(S, pi, u) > effAtk(S, pi, t)) t = u;
      if (t) { t.omen = true; emit(S, { e: 'omen', side: pi, uid: t.uid }); }
    }
    // The Iron Bishop's Confession: holding 4 or more cards, you give up your costliest; he gains its cost in Armour.
    if (tr(o) === 'confession' && p.hand.length >= 4) {
      let hi = 0; p.hand.forEach((id, i) => { if (def(id).cost > def(p.hand[hi]).cost) hi = i; });
      const id = p.hand.splice(hi, 1)[0];
      emit(S, { e: 'confess', pi, id });
      gainArmor(S, op, Math.max(1, def(id).cost));
    }
    const t = tr(p);
    if (t === 'lure' && p.turns % 3 === 0) { // The Lantern Man, every 3rd turn: a rival Survivor with 2 or less health left follows the light
      const list = visible(o.board).filter(u => effHp(S, op, u) - u.dmg <= 2 && def(u.id) && !def(u.id).token);
      let u = null; for (const x of list) if (!u || effAtk(S, op, x) > effAtk(S, op, u)) u = x;
      if (u && p.board.length < R.board_max) {
        o.board.splice(o.board.indexOf(u), 1); u.omen = false; u.sick = true; u.attacked = false; u.bA = 0; u.bH = 0; u.dmg = Math.min(u.dmg, u.hp - 1);
        p.board.push(u); emit(S, { e: 'lure', from: op, side: pi, uid: u.uid });
      }
    } else if (t === 'stalker' && p.turns % 3 === 0) { // The Fen Tiger leaps from the reeds every 3rd turn: 3 damage
      let u = null; for (const x of visible(o.board)) if (!u || effAtk(S, op, x) > effAtk(S, op, u)) u = x;
      if (u) { emit(S, { e: 'pounce', side: op, uid: u.uid }); damageUnit(S, op, u, 3); }
    } else if (t === 'tide' && p.turns % 4 === 0) { // The Wild Man's Tide: every Survivor with 2 or less health left drowns
      emit(S, { e: 'tide', pi });
      for (let s2 = 0; s2 < 2; s2++) for (const u of S.p[s2].board) if (effHp(S, s2, u) - u.dmg <= 2) wreck(S, s2, u);
    } else if (t === 'customs' && p.turns % 2 === 0 && o.deck.length && p.hand.length < R.hand_max) { // The Dockside King seizes cargo
      const id = o.deck.pop(); p.hand.push(id); emit(S, { e: 'customs', pi, id });
    } else if (t === 'corrode') { // Mother Rust: the rival's weapon loses a use, their Armour rusts away by 2
      if (o.armor) { o.armor = Math.max(0, o.armor - 2); }
      if (o.weapon) { o.weapon.dur--; if (o.weapon.dur <= 0) { emit(S, { e: 'break', pi: op, id: o.weapon.id }); o.weapon = null; } }
      emit(S, { e: 'corrode', pi: op });
    } else if (t === 'twins') { // The Green Children: while the brother stands, both heal 2 each turn
      const b = p.board.find(u => u.id === 'twinchild');
      if (b) { const h = p.hp; p.hp = Math.min(p.maxHp, p.hp + 2); b.dmg = Math.max(0, b.dmg - 2); emit(S, { e: 'heal', pi, n: p.hp - h }); }
    } else if (t === 'stations') { // The Gauntlet: the next HYROX station sets a rule for the round
      S.station = (p.turns - 1) % 8;
      emit(S, { e: 'station', pi, n: S.station });
      if (S.station === 1) { gainArmor(S, 0, 3); gainArmor(S, 1, 3); }
      else if (S.station === 2) { S.p[0].nextBonus += 1; S.p[1].nextBonus += 1; }
      else if (S.station === 4) S.p.forEach((q, i) => { const h = q.hp; q.hp = Math.min(q.maxHp, q.hp + 3); emit(S, { e: 'heal', pi: i, n: q.hp - h }); });
      else if (S.station === 5) { draw(S, op); draw(S, pi); }
      else if (S.station === 7) for (let s2 = 0; s2 < 2; s2++) for (const u of S.p[s2].board.slice()) damageUnit(S, s2, u, 1);
    }
  }
  // Traits that fire as a turn ends: Black Shuck's Omen comes due, and the Warmonger's war drums punish idlers.
  function traitsAtEnd(S, pi) {
    const p = S.p[pi];
    if (tr(S.p[1 - pi]) === 'omen') for (const u of p.board) if (u.omen) { u.omen = false; if (!u.attacked) { emit(S, { e: 'doom', side: pi, uid: u.uid }); wreck(S, pi, u); } }
    if (tr(S.p[1 - pi]) === 'drums') for (const u of p.board) if (idle(S, pi, u)) { emit(S, { e: 'drums', side: pi, uid: u.uid }); damageUnit(S, pi, u, 2); }
    cleanup(S);
  }
  // A Survivor that could have attacked this turn and didn't.
  function idle(S, pi, u) { return !u.attacked && (!u.sick || u.rush) && effAtk(S, pi, u) > 0 && attackTargets(S, pi, u).length > 0 && !(u.sick && u.rush && !visible(S.p[1 - pi].board).length); }
  function endTurn(S, pi) {
    if (S.phase !== 'play' || S.turn !== pi) return false;
    emit(S, { e: 'end', pi });
    traitsAtEnd(S, pi);
    if (S.phase === 'over') return true;
    startTurn(S, 1 - pi);
    return true;
  }
  function mutate(S, side, u) {
    const m = def(u.id).mut;
    u.atk = m.atk; u.hp = m.hp; u.name = m.name; u.mutated = true; u.mutPending = false;
    S.p[side].stats.mutations++;
    emit(S, { e: 'mutate', side, uid: u.uid });
  }
  function draw(S, pi) {
    const p = S.p[pi];
    if (!p.deck.length) {
      p.fatigue++; emit(S, { e: 'fatigue', pi, n: p.fatigue });
      damageLeader(S, pi, p.fatigue, null); return;
    }
    const id = p.deck.pop();
    if (p.hand.length >= S.R.hand_max) emit(S, { e: 'burn', pi, id });
    else { p.hand.push(id); emit(S, { e: 'draw', pi, id }); }
  }

  // ---- damage, armour, goals -----------------------------------------------------------------
  function gainArmor(S, pi, n) { S.p[pi].armor += n; emit(S, { e: 'armor', pi, n }); }
  function damageLeader(S, side, n, srcSide) {
    if (n <= 0) return;
    if (tr(S.p[side]) === 'swarm') n = Math.min(n, 2); // the Hytersprites: no single body to strike
    const p = S.p[side], abs = Math.min(p.armor, n);
    p.armor -= abs; p.hp -= n - abs;
    emit(S, { e: 'dmg', side, uid: LEADER, n, abs });
    if (p.mods.ironWill && !p.ironUsed && p.hp > 0 && p.hp < S.R.perk_iron_will_below) { p.ironUsed = true; gainArmor(S, side, S.R.perk_iron_will_armour); }
    if (abs) addGoal(S, side, 'absorb', abs);
    if (srcSide != null && srcSide !== side) { S.p[srcSide].stats.dmgLeader += n; addGoal(S, srcSide, 'dmgLeader', n); }
  }
  function damageUnit(S, side, u, n) {
    if (n <= 0 || !u) return;
    u.dmg += n;
    if (u.guard && tr(S.p[side]) === 'shieldwall') gainArmor(S, side, 1); // Hale: a Guard's wound is his Armour
    emit(S, { e: 'dmg', side, uid: u.uid, n });
    if (u.guard) addGoal(S, side, 'absorb', n);
  }
  function dealTo(S, srcSide, ref, n) {
    if (!ref) return;
    if (ref.uid === LEADER) damageLeader(S, ref.side, n, srcSide);
    else damageUnit(S, ref.side, findUnit(S, ref.side, ref.uid), n);
  }
  function addGoal(S, side, kind, n) {
    const p = S.p[side], L = leaderDef(p);
    if (L.goal !== kind || p.powered) return;
    const need = goalNeed(S, side);
    p.goal = Math.min(need, p.goal + n);
    emit(S, { e: 'goal', pi: side, goal: p.goal, need });
    if (p.goal >= need) { p.powered = true; emit(S, { e: 'power', pi: side }); }
  }
  // Drill Sergeant: leader goals need 1 less.
  function goalNeed(S, side) { const p = S.p[side], L = leaderDef(p); return Math.max(1, (L.goalN || S.R[L.goalKey]) - (p.mods.drill ? S.R.perk_drill_less : 0)); }
  function cleanup(S) {
    for (let side = 0; side < 2; side++) {
      const p = S.p[side];
      for (const u of p.board.slice()) {
        if (u.dmg >= effHp(S, side, u)) {
          p.board.splice(p.board.indexOf(u), 1);
          S.p[1 - side].stats.kills++;
          emit(S, { e: 'death', side, uid: u.uid, id: u.id });
          addGoal(S, 1 - side, 'kills', 1);
          if (tr(p) === 'crown' && u.type === 'Machine') gainArmor(S, side, 2); // the Scrap King wears his fallen Machines' parts
          if (u.id === 'twinchild') { p.twinLost = true; emit(S, { e: 'rage', pi: side }); }
          for (const q of pwrs(S.p[1 - side])) if (q.t === 'killWater') S.p[1 - side].nextBonus += q.n;
        }
      }
    }
    if (S.phase !== 'over' && (S.p[0].hp <= 0 || S.p[1].hp <= 0)) {
      S.phase = 'over';
      S.winner = S.p[0].hp <= 0 && S.p[1].hp <= 0 ? 'draw' : (S.p[0].hp <= 0 ? 1 : 0);
      emit(S, { e: 'over', winner: S.winner });
    }
  }

  // ---- playing cards -------------------------------------------------------------------------
  function refsOf(side, units) { return units.map(u => ({ side, uid: u.uid })); }
  function targetsFor(S, pi, spec) {
    const op = 1 - pi;
    if (spec === 'enemyAny') return [...refsOf(op, visible(S.p[op].board)), { side: op, uid: LEADER }];
    if (spec === 'enemyUnit') return refsOf(op, visible(S.p[op].board));
    if (spec === 'friendlyUnit') return refsOf(pi, S.p[pi].board);
    return [];
  }
  const sameRef = (a, b) => a && b && a.side === b.side && a.uid === b.uid;
  function myTurn(S, pi) { return S.phase === 'play' && S.turn === pi; }
  function canPlay(S, pi, hi) {
    if (!myTurn(S, pi)) return false;
    const p = S.p[pi], id = p.hand[hi]; if (!id) return false;
    const d = def(id);
    if (cost(S, pi, id) > p.water) return false;
    if (d.k === 'S' && p.board.length >= S.R.board_max) return false;
    if (d.tgt && !targetsFor(S, pi, d.tgt).length) return false;
    return true;
  }
  function makeUnit(S, d) {
    const kw = d.kw || [];
    return { uid: S.uid++, id: d.id, name: d.name, type: d.type, atk: d.atk, hp: d.hp, bA: 0, bH: 0, dmg: 0,
      guard: kw.includes('guard'), rush: kw.includes('rush'), sick: true, attacked: false,
      mutPending: !!d.mut, mutated: false };
  }
  function play(S, pi, hi, target) {
    if (!canPlay(S, pi, hi)) return false;
    const p = S.p[pi], id = p.hand[hi], d = def(id);
    if (d.tgt && !targetsFor(S, pi, d.tgt).some(r => sameRef(r, target))) return false;
    p.water -= cost(S, pi, id); p.hand.splice(hi, 1); p.stats.played++; p.stats.cards[id] = (p.stats.cards[id] || 0) + 1;
    emit(S, { e: 'play', pi, id, target: target || null });
    // The Hollow Reeve's Tithe: every card after your first each turn costs you 1 HP, and he takes it
    if (tr(S.p[1 - pi]) === 'tithe' && p.playedTurn >= 1) { emit(S, { e: 'tithe', pi }); damageLeader(S, pi, 1, 1 - pi); const o = S.p[1 - pi]; o.hp = Math.min(o.maxHp, o.hp + 1); }
    p.playedTurn = (p.playedTurn || 0) + 1;
    let self = null;
    if (d.k === 'S') {
      self = makeUnit(S, d); p.board.push(self);
      if (tr(p) === 'burrow' && d.cost <= 2) self.burrow = true;                                              // The Warren Beast's Survivors arrive underground
      if (S.station === 3) self.rush = true;                                                   // The Gauntlet's Burpee Broad Jumps
      if (tr(p) === 'bloodrush' && !p.rushTurn) { p.rushTurn = true; self.rush = true; }       // Kett: the first Survivor each turn
      if (p.mods.fleetFoot && !p.fleetUsed) { p.fleetUsed = true; self.rush = true; }          // Fleet Foot
      else if (p.speedLeft > 0) { p.speedLeft--; self.rush = true; }                           // Speed Stim: the next one
      const st = p.mods.stims || {};
      if (st.power && !p.powerTurn) { p.powerTurn = true; self.bA += S.R.stim_power_attack; } // Power Stim: first Survivor of the duel
      emit(S, { e: 'summon', side: pi, uid: self.uid });
      if (d.type === 'Machine') addGoal(S, pi, 'machines', 1);
    } else if (d.k === 'W') {
      p.weapon = { id, atk: d.atk, dur: d.dur + (p.mods.quartermaster ? S.R.perk_quartermaster_uses : 0) }; emit(S, { e: 'equip', pi, id });
    } else if (d.k === 'A') gainArmor(S, pi, d.armor);
    runFx(S, pi, d.fx, target, self);
    cleanup(S);
    return true;
  }
  function runFx(S, pi, fx, target, self) {
    if (!fx) return;
    const p = S.p[pi], op = 1 - pi;
    for (const f of fx) {
      if (f.do === 'dmg') {
        if (f.to === 'target') dealTo(S, pi, target, f.n);
        else if (f.to === 'allEnemyUnits') visible(S.p[op].board).forEach(u => damageUnit(S, op, u, f.n));
        else if (f.to === 'randomEnemyUnit') { const u = pick(S, visible(S.p[op].board)); if (u) damageUnit(S, op, u, f.n); }
        else if (f.to === 'randomEnemy') dealTo(S, pi, pick(S, [...refsOf(op, visible(S.p[op].board)), { side: op, uid: LEADER }]), f.n);
      } else if (f.do === 'draw') { for (let i = 0; i < f.n; i++) draw(S, pi); }
      else if (f.do === 'drawIf') {
        const ok = f.cond === 'stripped' ? p.strippedTurn : p.board.some(u => u !== self && u.type === 'Machine');
        if (ok) draw(S, pi);
      } else if (f.do === 'armor') gainArmor(S, pi, f.n);
      else if (f.do === 'heal') {
        const before = p.hp; p.hp = Math.min(p.maxHp, p.hp + f.n);
        emit(S, { e: 'heal', pi, n: p.hp - before });
      } else if (f.do === 'buff') {
        let list = [];
        if (f.to === 'target' && target) list = [findUnit(S, target.side, target.uid)];
        else if (f.to === 'allFriendly') list = p.board.slice();
        else if (f.to === 'self') list = [self];
        else if (f.to === 'randomFriendlyMachine') list = [pick(S, p.board.filter(u => u !== self && u.type === 'Machine'))];
        for (const u of list) {
          if (!u) continue;
          u.bA += f.a; u.bH += f.h; if (f.guard) u.guard = true;
          emit(S, { e: 'buff', side: pi, uid: u.uid, a: f.a, h: f.h });
        }
      }
    }
  }

  // ---- strip for parts and the Spare Canteen ---------------------------------------------------
  function canStrip(S, pi) { const p = S.p[pi]; return myTurn(S, pi) && !p.strippedTurn && !p.canteenTurn && p.hand.length > 0; }
  function strip(S, pi, hi) {
    if (!canStrip(S, pi)) return false;
    const p = S.p[pi], id = p.hand[hi]; if (!id) return false;
    p.hand.splice(hi, 1);
    p.nextBonus += S.R.strip_water; p.strippedTurn = true; p.strips++; p.stats.strips++;
    emit(S, { e: 'strip', pi, id });
    addGoal(S, pi, 'strip', 1);
    if (p.powered && pw(p) === 'ilse') {
      const op = 1 - pi;
      dealTo(S, pi, pick(S, [...refsOf(op, visible(S.p[op].board)), { side: op, uid: LEADER }]), S.R.ilse_power_damage);
    }
    if (tr(p) === 'salvage' && def(id).cost >= 4) { emit(S, { e: 'salvage', pi }); draw(S, pi); } // Ilse: a big strip pays a new card
    for (const q of pwrs(p)) if (q.t === 'stripBuff') { const u = pick(S, p.board); if (u) { u.bA += q.a; u.bH += q.h; emit(S, { e: 'buff', side: pi, uid: u.uid, a: q.a, h: q.h }); } }
    for (const u of p.board.slice()) { const d = def(u.id); if (d.onStrip) runFx(S, pi, d.onStrip, null, u); }
    cleanup(S);
    return true;
  }
  function canCanteen(S, pi) { const p = S.p[pi]; return myTurn(S, pi) && p.canteen && !p.strippedTurn; }
  function canteen(S, pi) {
    if (!canCanteen(S, pi)) return false;
    const p = S.p[pi]; p.water += S.R.canteen_water; p.canteen = false; p.canteenTurn = true;
    emit(S, { e: 'canteen', pi }); return true;
  }

  // ---- attacking -----------------------------------------------------------------------------
  function canAttack(S, pi, u) { return myTurn(S, pi) && u && !u.attacked && (!u.sick || u.rush) && effAtk(S, pi, u) > 0; }
  // asIfReady: the AI's intent preview treats every Survivor as ready next turn.
  function attackTargets(S, pi, u, asIfReady) {
    const op = 1 - pi, seen = visible(S.p[op].board), guards = seen.filter(g => g.guard);
    const list = refsOf(op, guards.length ? guards : seen);
    const rushOnly = u.sick && u.rush && !asIfReady; // Rush hits Survivors only on the turn it is played
    if (!guards.length && !rushOnly) list.push({ side: op, uid: LEADER });
    return list;
  }
  function attackRaw(S, pi, u, ref) {
    const op = 1 - pi;
    emit(S, { e: 'attack', side: pi, uid: u.uid, to: ref });
    u.attacked = true; u.burrow = false;
    if (ref.uid === LEADER) damageLeader(S, op, effAtk(S, pi, u), pi); // leaders don't hit back
    else {
      const t = findUnit(S, op, ref.uid);
      let hunt = 0; if (t.dmg > 0) for (const q of pwrs(S.p[pi])) if (q.t === 'hunt') hunt += q.a;
      const a = effAtk(S, pi, u) + typeBonus(S, u, t) + hunt, b = effAtk(S, op, t); // melee: both hit at once
      damageUnit(S, op, t, a); damageUnit(S, pi, u, b);
    }
    cleanup(S);
  }
  function attack(S, pi, uid, ref) {
    const u = findUnit(S, pi, uid);
    if (!canAttack(S, pi, u) || !attackTargets(S, pi, u).some(r => sameRef(r, ref))) return false;
    attackRaw(S, pi, u, ref); return true;
  }
  function weaponTargets(S, pi) { // melee weapons hit Survivors only, Guard first
    const op = 1 - pi, seen = visible(S.p[op].board), guards = seen.filter(g => g.guard);
    return refsOf(op, guards.length ? guards : seen);
  }
  function canWeapon(S, pi) { const p = S.p[pi]; return myTurn(S, pi) && !!p.weapon && !p.wAttacked && weaponTargets(S, pi).length > 0; }
  function weaponAttack(S, pi, ref) {
    if (!canWeapon(S, pi) || !weaponTargets(S, pi).some(r => sameRef(r, ref))) return false;
    const p = S.p[pi], op = 1 - pi, t = findUnit(S, op, ref.uid);
    emit(S, { e: 'attack', side: pi, uid: LEADER, to: ref });
    p.wAttacked = true;
    const back = effAtk(S, op, t);
    damageUnit(S, op, t, p.weapon.atk);
    damageLeader(S, pi, back, op); // the leader takes return fire; Armour soaks it first
    p.weapon.dur--;
    if (p.weapon.dur <= 0) { emit(S, { e: 'break', pi, id: p.weapon.id }); p.weapon = null; }
    cleanup(S);
    return true;
  }

  // ---- AI: greedy, one action at a time, with a small beam ---------------------------------------
  function clone(S) {
    return { ...S, ev: [], sim: true, p: S.p.map(p => ({ ...p, deck: p.deck.slice(), hand: p.hand.slice(),
      board: p.board.map(u => ({ ...u })), weapon: p.weapon && { ...p.weapon }, stats: { ...p.stats, cards: { ...p.stats.cards } } })) };
  }
  function listActions(S, pi) {
    const p = S.p[pi], acts = [];
    if (!myTurn(S, pi)) return acts;
    const seen = new Set();
    p.hand.forEach((id, hi) => {
      if (seen.has(id)) return; seen.add(id);
      if (!canPlay(S, pi, hi)) return;
      const d = def(id);
      if (d.tgt) targetsFor(S, pi, d.tgt).forEach(t => acts.push({ t: 'play', hi, tgt: t }));
      else acts.push({ t: 'play', hi });
    });
    if (canStrip(S, pi)) { const s2 = new Set(); p.hand.forEach((id, hi) => { if (!s2.has(id)) { s2.add(id); acts.push({ t: 'strip', hi }); } }); }
    for (const u of p.board) if (canAttack(S, pi, u)) attackTargets(S, pi, u).forEach(r => acts.push({ t: 'attack', uid: u.uid, tgt: r }));
    if (canWeapon(S, pi)) weaponTargets(S, pi).forEach(r => acts.push({ t: 'weapon', tgt: r }));
    if (canCanteen(S, pi)) acts.push({ t: 'canteen' });
    return acts;
  }
  function apply(S, pi, a) {
    if (a.t === 'play') return play(S, pi, a.hi, a.tgt);
    if (a.t === 'strip') return strip(S, pi, a.hi);
    if (a.t === 'attack') return attack(S, pi, a.uid, a.tgt);
    if (a.t === 'weapon') return weaponAttack(S, pi, a.tgt);
    if (a.t === 'canteen') return canteen(S, pi);
    if (a.t === 'end') return endTurn(S, pi);
    return false;
  }
  // The one board score shared by the AI, the intent preview and (later) simulated balance matches.
  function evaluate(S, pi) {
    if (S.phase === 'over') return S.winner === pi ? 1e5 : (S.winner === 'draw' ? -5e4 : -1e5);
    const R = S.R, me = S.p[pi], op = S.p[1 - pi];
    const life = p => p.hp + p.armor * 0.7;
    let v = life(me) - life(op) * R.ai_aggression;
    if (me.hp <= 8) v -= (9 - me.hp) * 1.5;
    const uv = (side, u) => effAtk(S, side, u) * 1.1 + (effHp(S, side, u) - u.dmg) * 0.9 +
      (u.guard ? 1 : 0) + (u.rush ? 0.3 : 0) + (u.mutPending ? 1.6 : 0) + 0.5;
    for (const u of me.board) {
      v += uv(pi, u) + (u.burrow ? 1 : 0);
      if (u.omen && !u.attacked) v -= uv(pi, u) * 0.9;                       // Omen: attack with it or lose it
      if (tr(op) === 'drums' && S.turn === pi && idle(S, pi, u)) v -= 1.6;   // war drums punish idlers
    }
    for (const u of op.board) v -= uv(1 - pi, u) * 1.05;
    for (const id of me.hand) v += cost(S, pi, id) <= me.maxWater + 2 ? 1.1 : 0.6;
    v -= op.hand.length * 0.9;
    v += me.nextBonus * 0.7 + (me.canteen ? 0.4 : 0);
    if (me.weapon) v += me.weapon.atk * me.weapon.dur * 0.35;
    if (op.weapon) v -= op.weapon.atk * op.weapon.dur * 0.35;
    const gv = (p, i) => (p.powered ? 5 : (p.goal / goalNeed(S, i)) * 3.5);
    v += gv(me, pi) - gv(op, 1 - pi);
    const opAtk = op.board.reduce((s, u) => s + effAtk(S, 1 - pi, u), 0);
    if (opAtk >= me.hp + me.armor && !me.board.some(u => u.guard)) v -= 25;
    const myAtk = me.board.reduce((s, u) => s + effAtk(S, pi, u), 0);
    if (myAtk >= op.hp + op.armor && !op.board.some(u => u.guard)) v += 8;
    return v;
  }
  // Returns the next action to take, or null to end the turn.
  function aiChoose(S, pi) {
    const width = S.R.ai_beam_width, depth = S.R.ai_depth;
    let bestScore = evaluate(S, pi), bestFirst = null, beam = [{ s: S, first: null }];
    for (let d = 0; d < depth; d++) {
      const cand = [];
      for (const b of beam) {
        for (const a of listActions(b.s, pi)) {
          const s2 = clone(b.s);
          if (!apply(s2, pi, a)) continue;
          const sc = evaluate(s2, pi), first = b.first || a;
          cand.push({ s: s2, first, sc });
          if (sc > bestScore + 0.01) { bestScore = sc; bestFirst = first; }
        }
      }
      if (!cand.length) break;
      cand.sort((x, y) => y.sc - x.sc);
      beam = cand.slice(0, width);
    }
    return bestFirst;
  }
  // What each of a side's Survivors would attack next turn: drawn as the rival's telegraphed intent.
  function computeIntents(S, side) {
    const out = [];
    for (const u of S.p[side].board) {
      let best = null, bestSc = -Infinity;
      for (const ref of attackTargets(S, side, u, true)) {
        const s2 = clone(S); const u2 = findUnit(s2, side, u.uid);
        s2.phase = 'play'; s2.turn = side;
        attackRaw(s2, side, u2, ref);
        const sc = evaluate(s2, side);
        if (sc > bestSc) { bestSc = sc; best = ref; }
      }
      if (best && effAtk(S, side, u) > 0) out.push({ uid: u.uid, to: best, bonus: best.uid ? typeBonus(S, u, findUnit(S, best.side, best.uid)) : 0 });
    }
    return out;
  }
  return { tr, BEATS, LEADER, rulesFromConfig, newDuel, mulligan, aiMulligan, endTurn,
    canPlay, play, targetsFor, cost, canStrip, strip, canCanteen, canteen,
    canAttack, attackTargets, attack, canWeapon, weaponTargets, weaponAttack,
    effAtk, effHp, goalNeed, typeBonus, findUnit, listActions, apply, evaluate, aiChoose, computeIntents, clone, sameRef };
})();
