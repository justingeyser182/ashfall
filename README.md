# Ashfall Duel

A prototype of Ashfall's Stage 1 core duel: a 1v1 card battle drawn in a comic, cel-shaded style. It's a plain browser game with no build step and no network use.

## Play

Open `index.html` in a browser. You can also serve the folder with `python3 -m http.server` and visit http://localhost:8000.

- Pick a leader: Kett, Ilse, Hale or Sato. Then hit FIGHT, or EDIT DECK to build a 20-card deck.
- Keys: 1–8 to pick a card, Enter to play, S to strip, A to attack, C for the Canteen, Space to end your turn, Esc to pause, F to speed up, M to mute.

## Files

| File | What it is |
|---|---|
| `engine.js` | Pure rules engine and AI. It doesn't touch the DOM, so it can be reused in a Home Assistant add-on. |
| `cards.js` | 48 cards, 4 leaders and the starter decks |
| `config.js` | Every tuning value (HP, Water, goals, AI depth and more) |
| `art.js` | Procedural comic-style art for figures and cards |
| `index.html` | Screens, input, animation and sound |
| `brief.md` | The design brief this build follows |
| `evidence/` | Screenshots and the prototype checklist |
| `tools/enginesmoke.js` | `node tools/enginesmoke.js .` runs 8 AI-vs-AI duels as a rules check |
