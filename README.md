# Ashfall Duel

A prototype of Ashfall's Stage 1 core duel: a 1v1 card battle drawn in a comic, cel-shaded style. It's a plain browser game with no build step and no network use.

## Play

Open `ashfall/www/index.html` in a browser. Opened this way, every card is unlocked and nothing is saved to Home Assistant.

## Home Assistant App

The `ashfall/` folder is a Home Assistant App (formerly called an add-on) with an **Ashfall** sidebar panel. It reads your caps from `todo.ashfall_ledger` and sells Scrap Crates, Rare Caches and Hoards. It keeps your card collection, saved decks and card mastery, and adds +20 caps to the ledger for your first duel win each day. The Kit screen spends your Endurance, Strength and Recovery points on a skill tree, and turns gym-drop Stims into one-duel boosts. The Map button opens The Ashlands, an original 3D world of peaks, forests, meres, coast and ruined towns, seen from above at an angle: every real km you run goes into a wallet that pays for each step your scout takes there, with a thumbstick, camera drag, round action buttons, a minimap and fast travel between the towns and beacons you have found. Places found there pay caps and cards, junk smashes for Scrap Parts, and real runs on back roads and new ground pay more than the same old loop. Each week brings treasure caches, a bounty and a raid boss your planned sessions wear down; foe camps and region bosses are fought as duels, and beaten bosses join your leaders, each one of a kind with its own 3D model, deck and trait. The title screen's Today board lists what's waiting. See `ashfall/DOCS.md` for details.

**Install:** Settings → Apps → App store → ⋮ → Repositories, then add this repository's URL. Home Assistant can only download a **public** repository. Or copy the `ashfall/` folder into the `addons` share (Samba or SSH app) and install it from **Local apps**.

**Run locally without Home Assistant:**

```bash
python3 tools/fake_ha.py 8123 &
ASHFALL_DEV=1 ASHFALL_DATA=/tmp/ashfall ASHFALL_HA_API=http://127.0.0.1:8123/api python3 ashfall/server.py
```

Then open http://127.0.0.1:8099.

**Tests:** `python3 -m unittest discover tests`. After editing `cards.js`, run `node tools/export_cards.js`.

- Pick a leader: Kett, Ilse, Hale or Sato, or a boss you've recruited. Then hit FIGHT, or EDIT DECK to build a 20-card deck.
- Keys: 1–8 to pick a card, Enter to play, S to strip, A to attack, C for the Canteen, Space to end your turn, Esc to pause, F to speed up, M to mute.

## Files

| File | What it is |
|---|---|
| `ashfall/www/engine.js` | Pure rules engine and AI. It doesn't touch the DOM, so it can be reused in a Home Assistant add-on. |
| `ashfall/www/cards.js` | 48 cards plus 14 signature cards, 4 leaders, 19 foes and bosses with their own decks and traits, and the starter decks |
| `ashfall/www/leaders3d.js` | The 18 leaders as 3D models (three.js, vendored in `www/vendor/`), drawn cel-shaded with ink outlines |
| `ashfall/www/config.js` | Every tuning value (HP, Water, goals, AI depth and more) |
| `ashfall/www/art.js` | Procedural comic-style art for figures and cards |
| `ashfall/www/index.html` | Screens, input, animation and sound |
| `ashfall/wasteland.py` | Map logic: Strava polylines, places along a route, back roads and new ground, caches, bounties, encounters, bosses and raids |
| `ashfall/www/world3d.js` | The Ashlands in 3D (three.js): land, water, trees, towns, camps, junk and the scout |
| `ashfall/www/world.png`, `terrain.*`, `map.json` | The Ashlands: height, ground and water per cell, the App's ground grid, and regions, places and paths, all from `tools/build_world.py` |
| `ashfall/www/real.json` | Real major roads (Natural Earth), only for scoring real runs |
| `ashfall/server.py` | App server: ledger reads, save DB (SQLite), packs with the pity timer, gym drops, skill tree, Stims, decks, mastery, duel caps |
| `brief.md` | The design brief this build follows |
| `evidence/` | Screenshots and the prototype checklist |
| `tools/enginesmoke.js` | `node tools/enginesmoke.js` runs 8 AI-vs-AI duels as a rules check |
| `tools/balance.js` | `node tools/balance.js ashfall/www 100` plays 1,200 AI-vs-AI duels (every leader pairing, both seats) and reports win rates. Add `key=value` to try a config change without editing files. |

## Tuning log

**21 Dec 2026, pass 1.** Measured with `tools/balance.js` (AI vs AI, 1,200 duels).

| | Before | After |
|---|---|---|
| First player wins | 63% | 51% |
| Duels over by round 5 | 20% | 12% |
| Kett / Ilse / Hale / Sato wins | 65 / 60 / 22 / 54% | 57 / 48 / 45 / 50% |

Changes:
- Leader HP goes from 20 to 25, as the plan suggests if aggro wins too often.
- The Spare Canteen gives +2 Water instead of +1, to make up for going second.
- Hale's starter deck was a wall of 1-attack Guards that couldn't win, whoever led it. It now runs Mech Hounds, two Arc Bolts and a Reactor Brute instead of the Patch Drone pair, the Baton, Repair and Fortify.
- Hale's power adds "Your Guards get +2 attack" (`hale_power_guard_attack`), and her goal drops from 10 to 8.
- Vault Cadet is now 2/2 instead of 1/2.
- Sato's goal rises from 4 to 5 Machines.

Still open: Kett sits about 7 points high (a greedy AI favours fast aggro), and Sato beats Hale 65% through the type triangle. Check both with human play before tuning further.
