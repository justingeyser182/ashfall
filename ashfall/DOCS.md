# Ashfall

Opens the Ashfall duel in a sidebar panel. Your caps come from the Ashfall ledger, the to-do list
`todo.ashfall_ledger`.

- **Balance** is every ledger item's `caps` added up, minus what you have spent in the App.
  The App never edits or removes ledger items.
- **Scrap Crate** (150 caps): 5 cards from the faction you choose. If 4 packs in a row hold no Rare or
  better, the 5th is guaranteed one. If 24 packs hold no Legendary, the 25th is guaranteed one you don't own.
- **Collection**: you start with every card the four starter decks need. The deck builder only offers
  cards you own. Copies past 2 break down into Scrap Parts.
- **Duel caps**: your first duel win each day adds one ledger item worth `duel_win_caps` caps (20).
  Later wins that day pay nothing.

Your save (collection, spending, pity counters) is a SQLite file in the App's `/data` folder, so
Home Assistant backups include it.

## Options

| Option | Default | What it does |
|---|---|---|
| `ledger_entity` | `todo.ashfall_ledger` | The to-do list to read caps from and write duel wins to |
| `duel_win_caps` | 20 | Caps for the first duel win each day; 0 turns this off |
| `scrap_crate_price` | 150 | Price of a Scrap Crate |
