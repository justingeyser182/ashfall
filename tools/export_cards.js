// PROTOTYPE - NOT FOR PRODUCTION
// Writes ashfall/www/cards.json (id, faction, kind, rarity, name, starter decks) for the App server,
// which has no JavaScript runtime. Run after editing cards.js: node tools/export_cards.js
global.window = {};
const path = require('path'), fs = require('fs');
const www = path.resolve(__dirname, '../ashfall/www');
require(www + '/cards.js');
const D = window.ASHFALL_DATA;
const out = {
  cards: D.cards.map(c => ({ id: c.id, name: c.name, f: c.f, k: c.k, cost: c.cost, rarity: c.rarity, ...(c.sig ? { sig: c.sig } : {}), ...(c.token ? { token: true } : {}) })),
  decks: D.decks,
  foes: Object.fromEntries(D.foes.map(f => [f.id, { name: f.name, f: f.f, deck: f.deck, recruit: !!f.pwr }])),
};
fs.writeFileSync(www + '/cards.json', JSON.stringify(out, null, 1) + '\n');
console.log('wrote', out.cards.length, 'cards');
