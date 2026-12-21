# Game Brief: Ashfall Duel

## In your words
"yes build it with the same sort of art style as borderlands"

Agreed scope (from the Ashfall design revisions and expansion plan, Stage 1: the core duel): build the Stage 1 duel as a standalone browser prototype, outside Home Assistant. Two factions, four leaders (Kett, Hale, Ilse, Sato), full combat rules, a deck builder and the AI opponent. Gate: a five-minute duel is fun without any training rewards attached.

**Pitch:** A wasteland card duel where your Survivors mutate mid-fight, you strip cards for Water when the hand is bad, and every leader wins by chasing their own goal.

**Genre:** card battler (one duel against an AI)

**Controls:** mouse: click a card to play it, click your Survivor then a target to attack, drag or right-click a card onto the Scrap pile to strip it; Space or the End Turn button ends the turn; hold a card to read it large; F speeds the AI's turn.

**Question:** Is a five-minute Ashfall duel fun on its own, with no training rewards attached?

**Hooks:** Mutation you can see coming (a Survivor that lives through one rival turn mutates, and the rival gets one turn to stop it); Strip for parts (bin a card for +1 Water next turn); leader match goals that unlock a special power mid-duel.

**Intent:**

## Look and references
- Look: comic-book cel shading in the Borderlands way: thick uneven black ink outlines on every figure and card frame, flat colour fills with one hard-edged shadow tone, hand-hatched ink lines in the shadows, grungy paper texture. Palette: rust orange and sand for Rust Raiders, teal steel and off-white for Vault Remnant, sickly glow green for Mutant marks and Irradiated, black ink and warm dust brown for the table, hot red for damage. Signature detail: big chunky comic damage numbers with ink outlines and a starburst behind them when a hit lands. Every figure drawn, no emoji, no plain circles.
- References: Borderlands (the look only: cel shading, ink outlines, hatching, comic damage numbers). The plan's own combat rules for everything else.
- View: 2D · Camera: static, the table seen from your seat, your side at the bottom.

## First minute
The coin flips and says who goes first. You see your opening hand and may swap any cards once. Turn 1 gives 1 Water: you play a 1-cost Survivor and it lands with an ink splash. The AI plays one; its Survivors show their intended target with a dashed arrow. Turn 2 a card in your hand is useless, so you drag it to Scrap for +1 Water next turn. On turn 3 your Survivor that lived through the AI's turn mutates: green ink, a new form, bigger numbers. That is the hook paying off.

## Challenge
The AI plays to win from turn 1: it trades well, uses the type triangle and respects Guard. Real trouble by turn 4 or 5, when its board threatens your leader. A loss ends the duel; Rematch starts a new one at once. Your leader goal is the swing: reaching it turns the duel.

## Core loop
- Gain a Water crystal, draw a card.
- Play Survivors and Gear, strip a bad card for Water, attack with Survivors and your armed leader.
- Keep Survivors alive through a rival turn so they mutate; chase your leader goal for the power.
- Bring the rival leader from 20 HP to 0 before they do it to you; rematch or rebuild the deck.

## Goal & fail state
- Win: the rival leader reaches 0 HP. Lose: yours does. Fatigue from an empty deck can finish either.

## Features
- [x] Full duel rules: coin flip, 3 vs 4 cards and the Spare Canteen, mulligan, Water 1 to 8, board of 5, hand of 8, fatigue
- [x] Strip for parts once per turn: discard a card for +1 Water next turn, allowed above 8
- [x] Attacking: readiness, Rush (Survivors only), Guard first, melee return fire, leaders don't hit back
- [x] Type triangle (Flesh beats Mutant, Mutant beats Machine, Machine beats Flesh), +1 shown on the targeting arrow
- [x] Mutation: a Survivor that survives one rival turn mutates, with a visible marker; keeps its damage
- [x] Leader Gear: weapon and armour slots, durability, armour soaks damage
- [x] Four leaders with match goals and powers: Warlord Kett, Scrapmother Ilse (Rust Raiders), Overseer Hale, Engineer Sato (Vault Remnant)
- [x] Two factions of about 24 cards (around 48 total) and a ready-made 20-card deck per leader
- [x] Deck builder: swap cards in and out of a 20-card deck, at most 2 copies of a card
- [x] AI opponent: greedy action-by-action with a small beam, one shared board-evaluation function
- [x] Telegraphed intent on AI Survivors; cards resolve one at a time; hold any card to read it large

## Your systems
- Combat rules (Hearthstone-style core) · in the slice
- Mutation in a duel · in the slice
- Strip for parts · in the slice
- Leaders with goals and powers · in the slice
- Gear (melee weapons and armour) · in the slice
- Deck builder · in the slice
- AI opponent · in the slice
- Training rewards, caps, ledger, packs, pity timer · later
- Card mastery and Survivor history · later
- Leader trees and player skill tree · later
- Bosses and the map · later
- Guns and Arms and Ammo · later
- Glowkin faction · later

## Keep
-

## Avoid
- Borderlands' names, characters, logos or UI: only its art style is borrowed
- Forced discards from ordinary rivals
- Rush hitting the rival leader on the turn it is played

## Out of scope
- Caps, packs, the pity timer and the ledger: grow it, then wire to Home Assistant
- Card mastery, history and leader trees: add it as a feature
- Bosses, regions and the map: grow it
- Guns, ammo and reloads (Gunner Vos): add it as a feature
- Glowkin and its leaders: add it as a feature
- Online play: needs a server, not built

## Build order
1. One duel against the AI with the four leaders' starter decks, every combat rule, mutation, stripping, gear and leader goals, from coin flip to a win or a loss, then Rematch.
2. Deck builder for each leader.
3. AI tuning and balance notes from real play.

---
**Kill condition:** If after two tuning rounds a five-minute duel is still not fun without rewards, rethink the core before Stage 2.

**Who it's for / what they feel:** Justin, after training; clever and a little ruthless, winning with a turn set up two turns earlier.

**Games you love / don't:** Love the Borderlands look *(you said)*.
