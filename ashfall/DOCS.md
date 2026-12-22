# Ashfall

Opens the Ashfall duel in a sidebar panel. Your caps come from the Ashfall ledger, the to-do list
`todo.ashfall_ledger`.

- **Balance** is every ledger item's `caps` added up, minus what you have spent in the App.
  The App never edits or removes ledger items.
- **Scrap Crate** (150 caps): 5 cards from the faction you choose. If 4 packs in a row hold no Rare or
  better, the 5th is guaranteed one. If 24 packs hold no Legendary, the 25th is guaranteed one you don't own.
- **Rare Cache** (900 caps): 5 cards, at least 3 of them Rare or better. **Hoard** (5000 caps): 10 cards,
  at least 4 Rare or better and one Legendary. Both draw from every faction.
- **Free packs**: a ledger item with `{"type": "pack", "id": "hoard"}` in its `items` gives one free pack
  (`scrap_crate`, `rare_cache` or `hoard`), for example on a race finish.
- **Collection**: you start with every card the four starter decks need. The deck builder only offers
  cards you own. Copies past 2 break down into Scrap Parts.
- **Duel caps**: your first duel win each day adds one ledger item worth `duel_win_caps` caps (20).
  Later wins that day pay nothing.

- **Card mastery**: every card you play in a duel gains 1 XP. Titles at 5, 15, 30 and 60 plays (Blooded,
  Veteran, Scarred, Legend of the Waste) are for show and never change a card's stats.
- **Card finishes**: rarity sets a card's finish: scrap is matte, salvage riveted steel, rare shiny, relic
  holo foil and legendary a prismatic holo with a gold frame. Mastery adds marks on top: Blooded scratches,
  Veteran chevrons, Scarred burnt edges and a gold LEGEND ribbon. Mutated units glow green (irradiated).
  Hold any card to lift it out as a 3D card: drag, move the mouse or tilt your phone and the foil and glare
  follow; tap to put it back. The CARD STYLES screen (Kit, or V on the title) shows every finish and mark.
- **Saved decks**: decks are saved in the App, so they follow you between phones and computers.
- **Today board**: the title screen shows what's waiting today: the raid and whether its duel is ready,
  encounters on your routes, caches still buried, the bounty, the next region boss and its renown, today's
  ledger line and the days to `race_day`. Tap a line to open it on the map.

## Gym drops

Ledger items whose `items` list holds these are claimed once, the first time the App sees them:

| Item | Effect |
|---|---|
| `{"type": "stim", "id": "power-stim"}` | Power Stim. Your first Survivor in the duel gets +2 attack. |
| `{"type": "stim", "id": "speed-stim"}` | Speed Stim. Your first Survivor gains Rush (the next one, with Fleet Foot). |
| `{"type": "stim", "id": "endurance-stim"}` | Endurance Stim. Your leader has 5 more max HP. |
| `{"type": "card", "id": "<card id>"}` | That card. With only a `rarity`, a random card of that rarity. |
| `{"type": "card", "id": "venue:...", "rarity": "rare"}` | A venue card: kept as a trophy on the Kit screen, and it adds a random playable card of its rarity to your collection. |
| `{"type": "scrap", "qty": 20}` | Scrap Parts. |

A Stim sits in your kit until you press USE; it then lasts one duel (Endurance with Long Haul: three).
What each Stim does in a duel is this App's own choice: the plan names the Stims but not their effects.

## The Ashlands

The **MAP** button opens **The Ashlands**: a made-up world of about 12 by 12 km, made for Ashfall, that you
explore in 3D, seen from above at an angle. Snow peaks, canyons, deep forest, meres and fen, a stormy coast, a
rusting port, rivers with plank bridges, ten regions and 183 places: 18 towns, 105 villages and 60 landmarks (ruined forts, beacons,
stone circles, statues, air wrecks, rail halts, windmills, mines and shipwrecks). Between them lie about 900 bits
of scenery: farms with fenced fields, ruins, woodland cabins, camps, standing stones, beached boats, stilt huts
and cairns. Your real runs fill a
**km wallet**, and the wallet pays for every step your hooded **scout** takes there: 1 km in the world costs
1 km of real running. Everything you find there pays through the ledger as before.

- **Walk**: put your left thumb anywhere at the bottom left and a stick appears under it. Up on the stick is away
  from the camera. **RUN** (or Shift) toggles a faster pace at the same cost per km; **JUMP** (or Space) hops.
  The fog lifts behind you at once; every few seconds, and when you let go, the App checks the path and pays
  what it passed. One stretch of walking makes one trail.
- **Look**: drag anywhere on the right to turn and tilt the camera, pinch (or the wheel, or + and -) to zoom
  from a few streets to a few kilometres. Q and E turn it on a computer.
- **ACT**: the big round button does whatever is next to you: **FIGHT** a foe camp, **RAID** the stronghold,
  **SMASH** junk, or **TRAVEL** from a waypoint. F or Enter on a computer.
- **Tap the ground** to send your scout there: the App works out the easiest way across country, round water
  and cliffs, shows the line on the ground and what it costs; **GO** spends that and the scout walks it. The
  line bends round houses, walls and scenery; a tap on a building sends the scout to its doorstep.
- **Minimap** (top right): turns with the camera, shows the fog, your finds and foe camps. Tap it, or **MAP**,
  for the full map.
- **The map** is the parchment view of the whole world, with the paths between settlements. It also shows the
  week's raid, bounty and caches. Tap a place to see it; tap open ground to send your scout.
- **Fast travel**: every town and beacon you have found on foot is a waypoint. Tap one on the map and press
  **FAST TRAVEL: FREE**, or press ACT (TRAVEL) while standing at one. It costs no km and clears no fog on the way.
- **Junk**: crates, barrels, wrecks, old pylons and carts lie all over the world. Stand next to one and press
  SMASH: 1 to 4 Scrap Parts (one more with Scrapper), up to 40 a day. Each piece comes back the next week.
- **The JOURNAL** opens the side panel: this week (raid, bounty, caches, encounters, your last run) and the
  regions with their bosses.
- **The ground** costs wallet km for each km walked, and slows the scout the same way. The sea, deep water and
  cliffs block the way; paths are quickest. Houses, walls, towers and standing stones are solid: the scout
  slides along them and has to walk round, through a fort's gate or along a town's streets. Towns have two
  streets crossing at a market square, with the main street along the path in.

  | Ground | Cost per km |
  |---|---|
  | Path | 0.9 |
  | Grass | 1.0 |
  | Ruins (towns and villages) | 1.15 |
  | Heath | 1.2 |
  | Sand | 1.3 |
  | Forest | 1.4 |
  | Marsh | 1.7 |
  | Rock | 1.8 |
  | Shallows | 2.0 |
  | Snow | 2.2 |

- **Places**: a place is found when your scout passes within its ring: 250 m of a village's centre, 400 m of
  a town or airstrip, 300 m of wild ground, 200 m of a shipwreck, 150 m of a mill or mine, 120 m of other
  landmarks. A village pays 5 caps and 5 Scrap Parts,
  a town 15 caps, a landmark 25 caps and a random card (60% Salvage, 30% Rare, 9% Relic, 1% Legendary). About
  one place in six is a hidden cache: 25 caps and a card of the rarity it holds, and it shows itself only once
  found. The App also sets `input_number.ashfall_places_discovered`.
- **The fog stays fog**: unexplored ground is greyed out, and nothing in it shows: no buildings, caches or
  stronghold until your scout has walked near. Only foe camps (red banners) show through it.
- **Real runs**: each kilometre of a run the App reads goes into the wallet. Back-road and new-ground caps and
  landmark salvage still come from the run itself, scored on the real roads you ran (see below), and each run
  sets foes camping in The Ashlands a short walk from your scout.
- **Top-up**: the App's `bonus_km` setting (Settings, Apps, Ashfall, Configuration) adds that many km to the
  wallet on top of your runs, for testing or a treat. Set it back to 0 to take what's left of it away.
- Your scout starts in Copperstead, in Cinder Hollow, and stays where it last stopped. One tap walk is at most
  60 km; one walking batch at most 25 km.
- Scout's Eye clears fog 10% wider; Pathfinder adds 25 caps to every landmark find.
- **Moving in**: the first start of 0.9.0 refunds the km your scout walked on the old Norfolk and Suffolk map,
  starts region milestones afresh, sends open encounters on their way and places this week's caches, bounty
  and stronghold in The Ashlands. Caps, cards, beaten bosses and recruits all stay.
- Without WebGL the 3D view can't open; the game says so.

`tools/build_world.py` makes the world from a fixed seed: `www/world.png` (each cell's height, ground and
water, for the screen), `www/terrain.bin.gz` and `www/terrain.json` (the same ground for the App) and
`www/map.json` (regions, places and paths). `www/real.json` keeps the real major roads (Natural Earth, public
domain), used only to score real runs.

### Off the main roads

The map pays for going somewhere new, never for going further. Every reward below is capped per run or per
week, so extra distance past the cap earns nothing.

- **Back roads**: a real run more than 300 m from a major road (the A roads and motorways) pays 2 caps a km,
  up to 15 a run.
- **New ground**: route through ground no run has covered before (cells about 280 m across) pays 3 caps a km,
  up to 15 a run. Repeat a loop and it pays nothing here.
- **Salvage**: passing a landmark you found in an earlier week pays 5 caps, up to 3 landmarks a run.
- **Trading posts**: each town you have found takes 2% off packs, up to 20%.
- These come as one ledger item per run (`run:<activity id>`), beside the finds item (`map:<activity id>`).

### This week

Each week (Monday to Sunday) brings:

- **Treasure caches**: three caches buried at quiet places 2 to 12 km from Copperstead, away from the paths.
  They stay hidden under the fog: nothing marks them. Walk your scout within 150 m of one to dig it up: 30 caps and a card (60% Rare, 30% Relic, 5% Legendary). Unfound caches go at the
  week's end.
- **A bounty**: one of cover 10 km of back roads, run 8 km of new ground, find 3 new places, or pass through a
  named village 3 to 10 km away. 60 to 75 caps.
- **A raid**: a raid boss with 200 HP (The Scrap King, Mother Rust or The Warmonger in turn). Training items
  in the ledger hit it: 25 for a session, 10 for a well-rested morning, 80 for a race or HYROX event, up to 2
  hits a day. Game items (finds, duels, chests) and bonus items (badges, station tiers) don't count, and an
  extra session pays nothing more than the plan's. Training alone can't take it below 10 HP: the last blow
  must land in a **raid duel** (one a day), where the boss brings up to 40 of its HP and keeps any damage
  you deal. It gets harder at two thirds and one third HP (Armour, then a minion and Iron Will). Walking your
  scout within 1 km of its **stronghold** (a ruin 3 to 15 km away, behind spikes and red banners) pays 50 caps
  and deals 25 damage. The chest: 200 caps on
  a Monday, 20 fewer each day after (at least 80), and a Legendary card.
- **Race-day raid**: set `race_day` to a date and name (`2027-01-21 HYROX Manchester Pro`). That week's boss
  is The Gauntlet with 300 HP, and the race's event item in the ledger beats it outright.

### Encounters and region bosses

- **Encounters**: each run read within 3 days brings a foe camp to The Ashlands, 0.5 to 2.5 km from your
  scout (a second one after a run with 3 km or more of back roads). Walk up to its red banner and press FIGHT: a duel against a
  regional foe, harder in higher tiers. A win pays 20 to 35 caps, plus a card when at least 40% of the run was
  on back roads. Encounters wait 3 days; at most 3 at once.
- **Renown**: each region counts 1 for every place found, 2 for every encounter won and 3 for every cache.
- **Region bosses**: at 15 to 30 renown (by tier) the region's boss, from its folklore, will fight: The Iron
  Bishop, The Hytersprites, The Lantern Man, The Hollow Reeve, Black Shuck, The Warren Beast, The Green
  Children of Woolpit, The Fen Tiger, The Wild Man of Orford and The Dockside King. One try a day; a win pays
  100 + 50 per tier caps and a Relic card (Legendary in tiers 3 and 4).
- **Region milestones**: 10%, 25%, 50% and 100% of a region's places found pay 50, 100 (and a Rare card), 250
  (Relic) and 500 caps (Legendary).
- **Recruits**: a region boss joins your leaders once beaten, and a raid boss after 3 wins over it (The
  Gauntlet after one). Each is one of a kind, the only one in the game, marked 1 OF 1. A recruit plays with its
  own deck, which no other leader shares (you can edit it), and its own goal, power and trait. The title screen
  pages through your leaders 4 at a time.
- **Signature cards**: each boss has a card only it can play, such as Black Shuck's Shuck Whelp or the
  Gauntlet's Wall Ball. They never drop from packs: a recruit always has two in its deck builder.
- **Traits**: every leader has a signature trait, always on, besides its goal and power. As foes, bosses use
  their trait from the start and their power once their goal is met.

| Leader | Trait |
|---|---|
| Warlord Kett | Bloodrush: the first Survivor you play each turn has Rush. |
| Scrapmother Ilse | Salvage: stripping a card that costs 4 or more draws you a card. |
| Overseer Hale | Shieldwall: whenever one of your Guards takes damage, you gain 1 Armour. |
| Engineer Sato | Drone Buddy: you start every duel with a Patch Drone on the board. |
| The Iron Bishop | Confession: hold 4 or more cards at the start of your turn and you give up your costliest; he gains its cost in Armour. |
| The Hytersprites | Swarm: no hit deals them more than 2 damage. |
| The Lantern Man | Lure: every 3rd turn, a rival Survivor with 2 or less health left goes over to his side. |
| The Hollow Reeve | Tithe: every card after your first each turn costs you 1 HP, and he takes it. |
| Black Shuck | Omen: each turn he marks your strongest Survivor; unless it attacks that turn, it is wrecked. |
| The Warren Beast | Burrow: his Survivors costing 2 or less can't be targeted until his next turn, or until they attack. |
| The Green Children | Twins: her brother starts on the board as a Guard; while he stands both heal 2 a turn, and if he falls her Survivors get +1 attack. |
| The Fen Tiger | Stalker: every 3rd turn, 3 damage to your strongest Survivor. |
| The Wild Man of Orford | Tide: every 4th turn, every Survivor on both sides with 2 or less health left is wrecked. |
| The Dockside King | Customs: every 2nd turn he takes the top card of your deck into his hand. |
| The Scrap King | Junk Crown: +2 Armour whenever one of his Machines is wrecked. |
| Mother Rust | Corrode: each turn your Armour rusts away by 2 and your weapon loses a use. |
| The Warmonger | War Drums: each of your Survivors that could attack and doesn't takes 2 damage. |
| The Gauntlet | Stations: each of his turns brings the next HYROX station, a rule for both sides until his next turn (SkiErg, Sled Push, Sled Pull, Burpee Broad Jumps, Rowing, Farmers Carry, Sandbag Lunges, Wall Balls). |

- **3D leaders**: every leader is its own 3D model. Drag one on the title screen to turn it; hold it to see it
  large. In a duel they flinch when hit, light up when powered and fall when beaten, and a boss fight opens with
  the boss. Without WebGL (or opening `index.html` from a file) the game draws the flat figures instead.
- Fights use your chosen leader and saved deck, your perks and Stims, and count toward card mastery. They don't
  pay the daily duel caps. Starting a boss or raid fight uses that day's try, even if you leave it.

The Ashlands is an original world made for Ashfall. Real major roads for scoring runs: [Natural Earth](https://www.naturalearthdata.com/) (public domain).

## Zoom

Pinch with two fingers anywhere in the game, including mid-duel, to zoom in on cards and text; ctrl + wheel does
the same on a computer. A touch that turns into a pinch never plays or drags a card. **RESET** (top right)
goes back to the whole screen. On the map, a pinch over the map zooms the map itself.

## Skill tree

Points come from the ledger. Each ledger item may carry a `points` object in its description JSON,
for example `"points": {"endurance": 2}`; the earnings tasks add one for each graded session:

| Plan item | Points | Branch |
|---|---|---|
| Perfect session (an AMBER cut version counts) | 2 | Run: Endurance. Strength, HYROX or erg: Strength |
| Close session | 1 | Same |
| Rest day kept | 1 | Recovery |
| Well Rested morning | 1, up to 3 a week (the App enforces the cap) | Recovery |
| Race or HYROX event finished | 3 bonus, added by the App to `event` items without `points` | Race: Endurance. HYROX: Strength |

No item gives more than 5 points to a branch. The ledger is keyed by source, so a re-run can't count a
session twice. The App writes the totals to `input_number.ashfall_points_endurance`, `_strength` and
`_recovery`; it never lowers them, and a helper set higher by hand counts. Tier 1 costs 5 points, tier 2 costs 10
and needs a tier 1 node in the branch, tier 3 costs 20 and needs a tier 2 node.

| Branch | Skill | Tier | Effect |
|---|---|---|---|
| Endurance | Scout's Eye | 1 | Map: fog clears 10% wider |
| Endurance | Pathfinder | 1 | Map: landmarks pay +25 caps when found |
| Endurance | Fleet Foot | 2 | Duel: your first Survivor gains Rush |
| Endurance | Long Haul | 3 | Endurance Stims last 2 more duels |
| Strength | Hardened | 1 | Duel: start with 2 Armour |
| Strength | Quartermaster | 1 | Duel: weapons get +1 durability |
| Strength | Drill Sergeant | 2 | Duel: leader goals need 1 less |
| Strength | Iron Will | 3 | Duel: once, below 5 HP, gain 3 Armour |
| Recovery | Field Medic | 1 | Map: wounded Survivors heal after 6 h (stored, map later) |
| Recovery | Scrapper | 1 | Duplicates give 20% more Scrap Parts |
| Recovery | Deep Rest | 2 | Earnings: Well Rested 1.3x (stored; your earnings task must read it) |
| Recovery | Second Wind | 3 | Map: bring back one fallen Survivor per run (stored, map later) |

Respec returns every point. The first respec each season (`input_datetime.ashfall_season_end`) is free,
later ones cost 150 caps. Skill perks apply to duels against the computer.

Your save (collection, spending, pity counters) is a SQLite file in the App's `/data` folder, so
Home Assistant backups include it.

## Options

| Option | Default | What it does |
|---|---|---|
| `ledger_entity` | `todo.ashfall_ledger` | The to-do list to read caps from and write duel wins to |
| `duel_win_caps` | 20 | Caps for the first duel win each day; 0 turns this off |
| `scrap_crate_price` | 150 | Price of a Scrap Crate |
| `rare_cache_price` | 900 | Price of a Rare Cache |
| `hoard_price` | 5000 | Price of a Hoard |
| `activity_entity` | (empty) | Strava sensor with a `polyline` attribute; empty turns the map's finds off |
| `tracker_entity` | (empty) | Your phone's `device_tracker`, for claiming a place where you stand |
| `map_sports` | `Run,TrailRun,Walk,Hike` | Strava sport types whose routes count |
| `race_day` | (empty) | A race date and name, such as `2027-01-21 HYROX Manchester Pro`: that week's raid is the race-day raid |
