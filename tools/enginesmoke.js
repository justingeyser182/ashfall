// PROTOTYPE - NOT FOR PRODUCTION
global.window = {};
const dir = require('path').resolve(process.argv[2] || 'ashfall/www');
require(dir + '/cards.js'); require(dir + '/config.js');
require(dir + '/engine.js');
const E = window.AshfallEngine, D = window.ASHFALL_DATA, R = E.rulesFromConfig(window.CONFIG);
const pairs = [['kett','hale'],['ilse','sato'],['hale','kett'],['sato','ilse']];
let t0 = Date.now(), wins=[0,0,0], turns=0, n=0;
for (let g = 0; g < 8; g++) {
  const [a,b] = pairs[g%4];
  const S = E.newDuel(R, {leader:a, deck:D.decks[a]}, {leader:b, deck:D.decks[b]}, g+1);
  E.aiMulligan(S,0); E.aiMulligan(S,1);
  let guard = 0;
  while (S.phase==='play' && guard++ < 400) {
    const pi = S.turn; const a2 = E.aiChoose(S, pi);
    if (a2) { if (!E.apply(S, pi, a2)) { console.log('illegal', a2); E.endTurn(S,pi);} } else E.endTurn(S, pi);
  }
  wins[S.winner==='draw'?2:S.winner]++; turns += S.turnNum; n++;
  console.log(a,'vs',b,'winner',S.winner,'turns',S.turnNum,'hp',S.p[0].hp,S.p[1].hp,'powered',S.p[0].powered,S.p[1].powered, 'mut', S.p[0].stats.mutations, S.p[1].stats.mutations, 'strips', S.p[0].strips, S.p[1].strips);
}
console.log('ms', Date.now()-t0, 'avg turns', turns/n);
