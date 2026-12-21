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
- **Saved decks**: decks are saved in the App, so they follow you between phones and computers.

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

## Skill tree

Points come from `input_number.ashfall_points_endurance`, `_strength` and `_recovery`, which your
evening earnings task writes. A missing helper counts as 0 points. Tier 1 costs 5 points, tier 2 costs 10
and needs a tier 1 node in the branch, tier 3 costs 20 and needs a tier 2 node.

| Branch | Skill | Tier | Effect |
|---|---|---|---|
| Endurance | Scout's Eye | 1 | Map: fog clears 10% wider (stored now, works once the map exists) |
| Endurance | Pathfinder | 1 | Map: Explorer places pay +25 caps on first visit (stored, map later) |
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
