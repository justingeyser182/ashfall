// PROTOTYPE - NOT FOR PRODUCTION
// Question: Is a five-minute Ashfall duel fun on its own, with no training rewards attached?
// Date: 2026-12-21
// Every tuning value lives here, each with value, min, max and step. The game reads them live
// through tune.<name> (index.html); the tweak panel, an add-on, writes them back here.
window.CONFIG = {
  seed: 1, // every gameplay random call reads rng(), seeded from this (or ?seed= in the address)
  volume: { value: 0.5, min: 0, max: 1, step: 0.05 },

  // ---- Duel rules (Ashfall plan, Combat rules) ----
  leader_hp: { value: 25, min: 10, max: 40, step: 1 },        // HP each leader starts with (plan: 20; 25 since tuning: 20% of duels ended by round 5)
  deck_size: { value: 20, min: 10, max: 40, step: 1 },        // cards in a deck
  max_copies: { value: 2, min: 1, max: 4, step: 1 },          // copies of one card a deck may hold
  water_max: { value: 8, min: 4, max: 12, step: 1 },          // Water crystals cap
  board_max: { value: 5, min: 3, max: 7, step: 1 },           // Survivors a side
  hand_max: { value: 8, min: 5, max: 10, step: 1 },           // cards in hand; a draw into a full hand is lost
  first_draw: { value: 3, min: 2, max: 6, step: 1 },          // opening hand of the player who goes first
  second_draw: { value: 4, min: 2, max: 7, step: 1 },         // opening hand of the second player (plus the Spare Canteen)
  canteen_water: { value: 2, min: 0, max: 3, step: 1 },       // Water the Spare Canteen gives, once (2 since tuning: first player won 63% with 1)
  strip_water: { value: 1, min: 0, max: 3, step: 1 },         // Water next turn from stripping a card
  type_bonus: { value: 1, min: 0, max: 3, step: 1 },          // extra damage attacking the type you beat

  // ---- Leader goals and powers ----
  kett_goal: { value: 8, min: 2, max: 20, step: 1 },          // damage to the rival leader
  ilse_goal: { value: 3, min: 1, max: 8, step: 1 },           // cards stripped
  hale_goal: { value: 8, min: 2, max: 25, step: 1 },         // damage absorbed by Armour or Guard
  sato_goal: { value: 5, min: 1, max: 10, step: 1 },          // Machines played
  hale_power_armour: { value: 3, min: 1, max: 6, step: 1 },   // Armour Hale gains each turn once powered
  hale_power_guard_attack: { value: 2, min: 0, max: 4, step: 1 }, // attack Hale's Guard Survivors gain once powered
  ilse_power_damage: { value: 1, min: 1, max: 3, step: 1 },   // damage each strip deals once Ilse is powered
  kett_power_attack: { value: 1, min: 1, max: 3, step: 1 },   // attack Kett's Rush Survivors gain
  sato_power_stats: { value: 1, min: 1, max: 3, step: 1 },    // attack and health Sato's Machines gain

  // ---- Skill-tree perks and Stims (the player's only; the App says which are on) ----
  perk_hardened_armour: { value: 2, min: 0, max: 6, step: 1 },     // Hardened: Armour your leader starts each duel with
  perk_quartermaster_uses: { value: 1, min: 0, max: 3, step: 1 },  // Quartermaster: extra uses on each weapon
  perk_drill_less: { value: 1, min: 0, max: 3, step: 1 },          // Drill Sergeant: leader goals need this much less
  perk_iron_will_below: { value: 5, min: 1, max: 10, step: 1 },    // Iron Will: triggers when HP first drops below this
  perk_iron_will_armour: { value: 3, min: 1, max: 8, step: 1 },    // Iron Will: Armour gained, once a duel
  stim_power_attack: { value: 2, min: 0, max: 4, step: 1 },        // Power Stim: attack for the first Survivor you play in the duel
  stim_speed_rush: { value: 1, min: 0, max: 4, step: 1 },          // Speed Stim: your first this-many Survivors gain Rush
  stim_endurance_hp: { value: 5, min: 0, max: 15, step: 1 },       // Endurance Stim: extra leader HP for the duel

  // ---- AI opponent (greedy, one action at a time, small beam) ----
  ai_beam_width: { value: 4, min: 1, max: 8, step: 1 },       // partial turns kept at each step
  ai_depth: { value: 6, min: 1, max: 10, step: 1 },           // actions looked ahead within the turn
  ai_aggression: { value: 1.2, min: 0.6, max: 2, step: 0.05 },// weight on the rival leader's life versus its own
  ai_action_delay: { value: 0.7, min: 0.1, max: 2, step: 0.05 }, // seconds between AI actions, before speed-up

  // ---- Presentation ----
  anim_speed: { value: 1, min: 0.5, max: 3, step: 0.1 },      // multiplier on every animation
  fast_speed: { value: 3, min: 1.5, max: 6, step: 0.5 },      // speed-up while F is on
  hold_to_read: { value: 0.35, min: 0.1, max: 1, step: 0.05 },// seconds held before a card shows large
};
