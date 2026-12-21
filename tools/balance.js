// PROTOTYPE - NOT FOR PRODUCTION
// Balance sweep: every leader pair, both seats, N seeds each, AI vs AI.
// Usage: node tools/balance.js [dir] [seedsPerPairing] [key=value ...]   (overrides config values)
global.window = {};
const path = require('path');
const dir = path.resolve(process.argv[2] || 'ashfall/www');
const N = +(process.argv[3] || 25);
require(dir + '/cards.js'); require(dir + '/config.js'); require(dir + '/engine.js');
const E = window.AshfallEngine, D = window.ASHFALL_DATA;
const R = E.rulesFromConfig(window.CONFIG);
for (const kv of process.argv.slice(4)) { const [k, v] = kv.split('='); R[k] = +v; }
const L = ['kett', 'ilse', 'hale', 'sato'];
const lw = {}, lg = {}, pw = {}, pt = {}, mu = {};
L.forEach(l => { lw[l] = 0; lg[l] = 0; pw[l] = 0; pt[l] = 0; mu[l] = {}; });
let firstWins = 0, games = 0, draws = 0, turnsSum = 0, fatigueGames = 0, short = 0, long = 0, illegal = 0;
const hist = {};
const t0 = Date.now();
for (const a of L) for (const b of L) {
  if (a === b) continue;
  for (let s = 0; s < N; s++) {
    const S = E.newDuel(R, { leader: a, deck: D.decks[a] }, { leader: b, deck: D.decks[b] }, 1000 + s * 7 + L.indexOf(a) * 131 + L.indexOf(b) * 17);
    E.aiMulligan(S, 0); E.aiMulligan(S, 1);
    const powerAt = [0, 0];
    let guard = 0;
    while (S.phase === 'play' && guard++ < 600) {
      const pi = S.turn, act = E.aiChoose(S, pi);
      if (act) { if (!E.apply(S, pi, act)) { illegal++; E.endTurn(S, pi); } } else E.endTurn(S, pi);
      for (const i of [0, 1]) if (!powerAt[i] && S.p[i].powered) powerAt[i] = S.p[i].turns;
      S.ev.length = 0;
    }
    games++; turnsSum += S.turnNum; hist[S.turnNum] = (hist[S.turnNum] || 0) + 1;
    if (S.turnNum <= 5) short++; if (S.turnNum >= 13) long++;
    if (S.p[0].fatigue || S.p[1].fatigue) fatigueGames++;
    lg[a]++; lg[b]++;
    S.p.forEach((p, i) => { if (powerAt[i]) { pw[p.leader]++; pt[p.leader] += powerAt[i]; } });
    if (S.winner === 'draw' || S.winner == null) { draws++; continue; }
    const wl = S.p[S.winner].leader; lw[wl]++;
    if (S.winner === S.first) firstWins++;
    const opp = S.p[1 - S.winner].leader;
    mu[wl][opp] = (mu[wl][opp] || 0) + 1;
  }
}
const pct = x => (100 * x).toFixed(0) + '%';
console.log(`games ${games}  ms ${Date.now() - t0}  illegal ${illegal}  draws ${draws}`);
console.log(`first-player wins ${pct(firstWins / (games - draws))}  avg rounds ${(turnsSum / games).toFixed(1)}  <=5 rounds ${pct(short / games)}  >=13 rounds ${pct(long / games)}  fatigue ${pct(fatigueGames / games)}`);
console.log('rounds histogram', Object.entries(hist).map(([k, v]) => k + ':' + v).join(' '));
for (const l of L) console.log(`${l.padEnd(5)} win ${pct(lw[l] / lg[l])}  powered ${pct(pw[l] / lg[l])}  avg power on own turn ${pw[l] ? (pt[l] / pw[l]).toFixed(1) : '-'}  vs ` +
  L.filter(o => o !== l).map(o => o + ' ' + pct((mu[l][o] || 0) / (2 * N))).join(', '));
