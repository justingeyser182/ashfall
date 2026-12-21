// PROTOTYPE - NOT FOR PRODUCTION
// Ashfall Duel card library: data only, no logic. Rust Raiders (RR) and Vault Remnant (VR).
// k: S = Survivor, W = weapon (Gear), A = armour (Gear), X = action.
// fx: on-play effects. tgt: the one target a card asks for. onStrip: fires when its owner strips.
// art: how art.js draws the figure (body, head, held, colours, build).
'use strict';
window.ASHFALL_DATA = (() => {
  const RR = '#d9682b', RR2 = '#f0c27a', VR = '#2f8f9d', VR2 = '#efe8d8', MUT = '#8fe33a';
  const cards = [
    // ---------------- Rust Raiders ----------------
    { id: 'scavpup', name: 'Scav Pup', f: 'RR', k: 'S', cost: 1, type: 'Mutant', atk: 1, hp: 2,
      mut: { name: 'Rad Hound', atk: 2, hp: 3 }, art: { body: 'hound', c: '#a8865a', c2: MUT, size: 0.7 } },
    { id: 'runt', name: 'Wasteland Runt', f: 'RR', k: 'S', cost: 1, type: 'Flesh', atk: 2, hp: 1, kw: ['rush'],
      mut: { name: 'Runt Boss', atk: 3, hp: 2 }, art: { body: 'human', head: 'mohawk', held: 'blade', c: RR, c2: RR2, build: 'thin', size: 0.8 } },
    { id: 'scrapkid', name: 'Scrap Kid', f: 'RR', k: 'S', cost: 1, type: 'Flesh', atk: 1, hp: 2,
      onStrip: [{ do: 'buff', a: 1, h: 0, to: 'self' }], txt: 'When you strip a card, this gains +1 attack.',
      mut: { name: 'Scrap Prodigy', atk: 2, hp: 3 }, art: { body: 'human', head: 'goggles', held: 'bag', c: '#b5562a', c2: RR2, build: 'thin', size: 0.72 } },
    { id: 'raider', name: 'Rust Raider', f: 'RR', k: 'S', cost: 2, type: 'Flesh', atk: 2, hp: 2, kw: ['rush'],
      mut: { name: 'Rust Reaver', atk: 3, hp: 3 }, art: { body: 'human', head: 'bandana', held: 'club', c: RR, c2: '#6b3a22' } },
    { id: 'grease', name: 'Grease Monkey', f: 'RR', k: 'S', cost: 2, type: 'Flesh', atk: 2, hp: 3,
      fx: [{ do: 'drawIf', cond: 'stripped' }], txt: 'If you stripped a card this turn, draw a card.',
      mut: { name: 'Grease Boss', atk: 3, hp: 4 }, art: { body: 'human', head: 'cap', held: 'wrench', c: '#8a5a32', c2: RR2, build: 'stocky' } },
    { id: 'whipper', name: 'Chain Whipper', f: 'RR', k: 'S', cost: 2, type: 'Flesh', atk: 3, hp: 1, kw: ['rush'],
      mut: { name: 'Chain Fiend', atk: 4, hp: 2 }, art: { body: 'human', head: 'gasmask', held: 'chain', c: '#9c3d22', c2: RR2, build: 'tall' } },
    { id: 'bonepicker', name: 'Bone Picker', f: 'RR', k: 'S', cost: 2, type: 'Mutant', atk: 1, hp: 3,
      onStrip: [{ do: 'dmg', n: 1, to: 'randomEnemy' }], txt: 'When you strip a card, deal 1 damage to a random enemy.',
      mut: { name: 'Bone Hoarder', atk: 2, hp: 4 }, art: { body: 'crawler', c: '#c9b48a', c2: MUT } },
    { id: 'firebug', name: 'Firebug', f: 'RR', k: 'S', cost: 3, type: 'Flesh', atk: 3, hp: 2,
      fx: [{ do: 'dmg', n: 1, to: 'allEnemyUnits' }], txt: 'Deal 1 damage to all enemy Survivors.',
      mut: { name: 'Firestarter', atk: 4, hp: 3 }, art: { body: 'human', head: 'hood', held: 'torch', c: '#7a2e1c', c2: '#f2a33a' } },
    { id: 'roadhog', name: 'Road Hog', f: 'RR', k: 'S', cost: 3, type: 'Machine', atk: 3, hp: 4, kw: ['rush'],
      mut: { name: 'Road Ripper', atk: 4, hp: 5 }, art: { body: 'buggy', c: RR, c2: '#5b5b5b' } },
    { id: 'scraphound', name: 'Scrap Hound', f: 'RR', k: 'S', cost: 3, type: 'Mutant', atk: 4, hp: 2, kw: ['rush'],
      mut: { name: 'Gnasher', atk: 5, hp: 3 }, art: { body: 'hound', c: '#7d6a55', c2: MUT, spikes: true } },
    { id: 'gutz', name: 'Tinkerer Gutz', f: 'RR', k: 'S', cost: 3, type: 'Flesh', atk: 2, hp: 3,
      fx: [{ do: 'draw', n: 1 }], txt: 'Draw a card.',
      mut: { name: 'Gutz Unbound', atk: 3, hp: 4 }, art: { body: 'human', head: 'welder', held: 'saw', c: '#a5672f', c2: RR2, build: 'stocky' } },
    { id: 'bonecrusher', name: 'Bonecrusher', f: 'RR', k: 'S', cost: 4, type: 'Flesh', atk: 5, hp: 4,
      mut: { name: 'Skullsplitter', atk: 6, hp: 5 }, art: { body: 'hulk', head: 'skull', held: 'club', c: '#b04a26', c2: RR2 } },
    { id: 'junkgolem', name: 'Junk Golem', f: 'RR', k: 'S', cost: 4, type: 'Machine', atk: 3, hp: 6, kw: ['guard'],
      mut: { name: 'Scrap Bastion', atk: 4, hp: 7 }, art: { body: 'golem', c: '#8c6b4a', c2: RR } },
    { id: 'pyroqueen', name: 'Pyro Queen', f: 'RR', k: 'S', cost: 5, type: 'Flesh', atk: 4, hp: 4,
      tgt: 'enemyAny', fx: [{ do: 'dmg', n: 3, to: 'target' }], txt: 'Deal 3 damage to an enemy.',
      mut: { name: 'Inferno Queen', atk: 5, hp: 5 }, art: { body: 'human', head: 'flame', held: 'staff', c: '#c33a1f', c2: '#ffc23a', build: 'tall' } },
    { id: 'wreckmaw', name: 'Wreckmaw', f: 'RR', k: 'S', cost: 6, type: 'Mutant', atk: 6, hp: 6, kw: ['rush'],
      mut: { name: 'Wreckmaw Prime', atk: 8, hp: 7 }, art: { body: 'beast', c: '#6f7d3a', c2: MUT } },
    { id: 'titan', name: 'Scrapstorm Titan', f: 'RR', k: 'S', cost: 7, type: 'Machine', atk: 7, hp: 7, costMod: 'strips',
      txt: 'Costs 1 less for each card you have stripped this duel.',
      mut: { name: 'Scrapstorm Colossus', atk: 8, hp: 8 }, art: { body: 'tank', c: RR, c2: '#4a4a4a' } },
    { id: 'rebar', name: 'Rebar Club', f: 'RR', k: 'W', cost: 2, atk: 2, dur: 2, txt: 'Weapon: 2 attack, 2 uses.', art: { icon: 'club' } },
    { id: 'buzzsaw', name: 'Buzzsaw Arm', f: 'RR', k: 'W', cost: 4, atk: 3, dur: 3, txt: 'Weapon: 3 attack, 3 uses.', art: { icon: 'saw' } },
    { id: 'tyre', name: 'Tyre Plate', f: 'RR', k: 'A', cost: 1, armor: 3, txt: 'Your leader gains 3 Armour.', art: { icon: 'tyre' } },
    { id: 'pauldrons', name: 'Spiked Pauldrons', f: 'RR', k: 'A', cost: 3, armor: 5, txt: 'Your leader gains 5 Armour.', art: { icon: 'pauldron' } },
    { id: 'molotov', name: 'Molotov', f: 'RR', k: 'X', cost: 1, tgt: 'enemyUnit', fx: [{ do: 'dmg', n: 2, to: 'target' }],
      txt: 'Deal 2 damage to an enemy Survivor.', art: { icon: 'molotov' } },
    { id: 'riptear', name: 'Rip and Tear', f: 'RR', k: 'X', cost: 2, tgt: 'friendlyUnit', fx: [{ do: 'buff', a: 2, h: 1, to: 'target' }],
      txt: 'Give a friendly Survivor +2 attack and +1 health.', art: { icon: 'claws' } },
    { id: 'loot', name: 'Loot the Dead', f: 'RR', k: 'X', cost: 2, fx: [{ do: 'draw', n: 2 }], txt: 'Draw 2 cards.', art: { icon: 'sack' } },
    { id: 'warcry', name: 'War Cry', f: 'RR', k: 'X', cost: 3, fx: [{ do: 'buff', a: 1, h: 0, to: 'allFriendly' }],
      txt: 'Your Survivors get +1 attack.', art: { icon: 'banner' } },

    // ---------------- Vault Remnant ----------------
    { id: 'cadet', name: 'Vault Cadet', f: 'VR', k: 'S', cost: 1, type: 'Flesh', atk: 2, hp: 2,
      mut: { name: 'Vault Guard', atk: 2, hp: 3 }, art: { body: 'human', head: 'vault', held: 'none', c: VR, c2: '#f2d24a', build: 'thin', size: 0.8 } },
    { id: 'patchdrone', name: 'Patch Drone', f: 'VR', k: 'S', cost: 1, type: 'Machine', atk: 1, hp: 1,
      fx: [{ do: 'armor', n: 2 }], txt: 'Your leader gains 2 Armour.',
      mut: { name: 'Patch Drone Mk II', atk: 2, hp: 2 }, art: { body: 'drone', c: VR2, c2: VR } },
    { id: 'sentry', name: 'Sentry Bot', f: 'VR', k: 'S', cost: 2, type: 'Machine', atk: 1, hp: 4, kw: ['guard'],
      mut: { name: 'Sentry Prime', atk: 2, hp: 5 }, art: { body: 'bot', c: VR, c2: VR2 } },
    { id: 'warden', name: 'Riot Warden', f: 'VR', k: 'S', cost: 2, type: 'Flesh', atk: 2, hp: 3, kw: ['guard'],
      mut: { name: 'Riot Captain', atk: 3, hp: 4 }, art: { body: 'human', head: 'visor', held: 'shield', c: '#23646e', c2: VR2, build: 'stocky' } },
    { id: 'spark', name: 'Spark Turret', f: 'VR', k: 'S', cost: 2, type: 'Machine', atk: 2, hp: 2,
      fx: [{ do: 'dmg', n: 1, to: 'randomEnemyUnit' }], txt: 'Deal 1 damage to a random enemy Survivor.',
      mut: { name: 'Arc Turret', atk: 3, hp: 3 }, art: { body: 'turret', c: VR2, c2: '#f2d24a' } },
    { id: 'glowrat', name: 'Glow Rat', f: 'VR', k: 'S', cost: 2, type: 'Mutant', atk: 3, hp: 2,
      mut: { name: 'Glow Rat King', atk: 4, hp: 3 }, art: { body: 'rat', c: '#8c8478', c2: MUT } },
    { id: 'engineer', name: 'Field Engineer', f: 'VR', k: 'S', cost: 3, type: 'Flesh', atk: 2, hp: 3,
      fx: [{ do: 'buff', a: 1, h: 1, to: 'randomFriendlyMachine' }], txt: 'Give a random friendly Machine +1 attack and +1 health.',
      mut: { name: 'Chief Engineer', atk: 3, hp: 4 }, art: { body: 'human', head: 'hardhat', held: 'wrench', c: '#e0a03a', c2: VR } },
    { id: 'shieldbearer', name: 'Shield Bearer', f: 'VR', k: 'S', cost: 3, type: 'Flesh', atk: 2, hp: 5, kw: ['guard'],
      mut: { name: 'Shield Wall', atk: 3, hp: 6 }, art: { body: 'hulk', head: 'vault', held: 'shield', c: VR, c2: VR2 } },
    { id: 'assembly', name: 'Assembly Arm', f: 'VR', k: 'S', cost: 3, type: 'Machine', atk: 3, hp: 3,
      fx: [{ do: 'drawIf', cond: 'otherMachine' }], txt: 'If you have another Machine, draw a card.',
      mut: { name: 'Assembly Line', atk: 4, hp: 4 }, art: { body: 'crane', c: '#f2d24a', c2: VR } },
    { id: 'mechhound', name: 'Mech Hound', f: 'VR', k: 'S', cost: 3, type: 'Machine', atk: 3, hp: 3, kw: ['rush'],
      mut: { name: 'Mech Wolf', atk: 4, hp: 4 }, art: { body: 'mechdog', c: VR2, c2: VR } },
    { id: 'archdrone', name: 'Archivist Drone', f: 'VR', k: 'S', cost: 3, type: 'Machine', atk: 1, hp: 3,
      fx: [{ do: 'draw', n: 1 }], txt: 'Draw a card.',
      mut: { name: 'Archive Core', atk: 2, hp: 4 }, art: { body: 'orb', c: VR, c2: '#f2d24a' } },
    { id: 'bulwark', name: 'Bulwark Mech', f: 'VR', k: 'S', cost: 4, type: 'Machine', atk: 3, hp: 6, kw: ['guard'],
      mut: { name: 'Bulwark Prime', atk: 4, hp: 7 }, art: { body: 'walker', c: VR, c2: VR2 } },
    { id: 'overhand', name: "Overseer's Hand", f: 'VR', k: 'S', cost: 4, type: 'Flesh', atk: 4, hp: 4,
      fx: [{ do: 'armor', n: 3 }], txt: 'Your leader gains 3 Armour.',
      mut: { name: "Overseer's Fist", atk: 5, hp: 5 }, art: { body: 'human', head: 'officer', held: 'baton', c: '#1f4a55', c2: '#f2d24a', build: 'tall' } },
    { id: 'arcwalker', name: 'Arc Walker', f: 'VR', k: 'S', cost: 5, type: 'Machine', atk: 4, hp: 5,
      tgt: 'enemyAny', fx: [{ do: 'dmg', n: 2, to: 'target' }], txt: 'Deal 2 damage to an enemy.',
      mut: { name: 'Storm Walker', atk: 5, hp: 6 }, art: { body: 'tripod', c: VR2, c2: '#59d0ff' } },
    { id: 'reactor', name: 'Reactor Brute', f: 'VR', k: 'S', cost: 5, type: 'Mutant', atk: 5, hp: 5,
      mut: { name: 'Meltdown Brute', atk: 6, hp: 6 }, art: { body: 'brute', c: '#7f9a6a', c2: MUT } },
    { id: 'colossus', name: 'Vault Colossus', f: 'VR', k: 'S', cost: 7, type: 'Machine', atk: 6, hp: 8, kw: ['guard'],
      mut: { name: 'Colossus Ascendant', atk: 7, hp: 9 }, art: { body: 'colossus', c: VR, c2: VR2 } },
    { id: 'baton', name: 'Shock Baton', f: 'VR', k: 'W', cost: 2, atk: 2, dur: 2, txt: 'Weapon: 2 attack, 2 uses.', art: { icon: 'baton' } },
    { id: 'prod', name: 'Stun Prod', f: 'VR', k: 'W', cost: 3, atk: 3, dur: 2, txt: 'Weapon: 3 attack, 2 uses.', art: { icon: 'prod' } },
    { id: 'riotshield', name: 'Riot Shield', f: 'VR', k: 'A', cost: 2, armor: 4, txt: 'Your leader gains 4 Armour.', art: { icon: 'riotshield' } },
    { id: 'plate', name: 'Power Plate', f: 'VR', k: 'A', cost: 4, armor: 6, txt: 'Your leader gains 6 Armour.', art: { icon: 'plate' } },
    { id: 'arcbolt', name: 'Arc Bolt', f: 'VR', k: 'X', cost: 3, tgt: 'enemyUnit', fx: [{ do: 'dmg', n: 3, to: 'target' }],
      txt: 'Deal 3 damage to an enemy Survivor.', art: { icon: 'bolt' } },
    { id: 'repair', name: 'Repair Protocol', f: 'VR', k: 'X', cost: 2, fx: [{ do: 'heal', n: 4 }, { do: 'armor', n: 2 }],
      txt: 'Heal your leader 4 and gain 2 Armour.', art: { icon: 'repair' } },
    { id: 'requisition', name: 'Requisition', f: 'VR', k: 'X', cost: 3, fx: [{ do: 'draw', n: 2 }], txt: 'Draw 2 cards.', art: { icon: 'crate' } },
    { id: 'fortify', name: 'Fortify', f: 'VR', k: 'X', cost: 2, tgt: 'friendlyUnit', fx: [{ do: 'buff', a: 1, h: 3, guard: true, to: 'target' }],
      txt: 'Give a friendly Survivor +1 attack, +3 health and Guard.', art: { icon: 'fort' } },

    // ---------------- Signature cards: one per boss, playable only by that leader, never in packs ----------------
    { id: 'shuckwhelp', sig: 'blackshuck', name: 'Shuck Whelp', f: 'RR', k: 'S', cost: 2, type: 'Mutant', atk: 3, hp: 2, kw: ['rush'],
      mut: { name: 'Grave Hound', atk: 4, hp: 3 }, art: { body: 'hound', c: '#1e1c22', c2: '#ff3a1a', size: 0.8 } },
    { id: 'wisp', sig: 'lanternman', name: "Will-o'-the-Wisp", f: 'RR', k: 'S', cost: 1, type: 'Mutant', atk: 1, hp: 1,
      fx: [{ do: 'dmg', n: 1, to: 'randomEnemyUnit' }], txt: 'Deal 1 damage to a random enemy Survivor.',
      mut: { name: 'Corpse Light', atk: 2, hp: 2 }, art: { body: 'orb', c: '#9affd0', c2: '#ffb02a', size: 0.7 } },
    { id: 'tithecollector', sig: 'hollowreeve', name: 'Tithe Collector', f: 'RR', k: 'S', cost: 3, type: 'Flesh', atk: 2, hp: 3,
      fx: [{ do: 'draw', n: 1 }], txt: 'Draw a card.',
      mut: { name: 'Tithe Reeve', atk: 3, hp: 4 }, art: { body: 'human', head: 'hood', held: 'bag', c: '#3a2a22', c2: '#c8743a', build: 'tall' } },
    { id: 'fairyring', sig: 'hytersprites', name: 'Fairy Ring', f: 'RR', k: 'X', cost: 2, fx: [{ do: 'buff', a: 0, h: 2, to: 'allFriendly' }],
      txt: 'Your Survivors get +2 health.', art: { icon: 'fort' } },
    { id: 'burrowrat', sig: 'warrenbeast', name: 'Burrow Rat', f: 'RR', k: 'S', cost: 2, type: 'Mutant', atk: 3, hp: 2,
      mut: { name: 'Warren Rat', atk: 4, hp: 3 }, art: { body: 'rat', c: '#6a5a4a', c2: '#9aff5a' } },
    { id: 'reedstalker', sig: 'fentiger', name: 'Reed Stalker', f: 'RR', k: 'S', cost: 4, type: 'Mutant', atk: 5, hp: 3, kw: ['rush'],
      mut: { name: 'Fen Cat', atk: 6, hp: 4 }, art: { body: 'beast', c: '#c8742a', c2: '#ffe14a', size: 0.85 } },
    { id: 'fishernet', sig: 'wildman', name: "Fisher's Net", f: 'RR', k: 'X', cost: 2, fx: [{ do: 'dmg', n: 1, to: 'allEnemyUnits' }],
      txt: 'Deal 1 damage to all enemy Survivors.', art: { icon: 'sack' } },
    { id: 'rustmite', sig: 'motherrust', name: 'Rust Mite', f: 'RR', k: 'S', cost: 1, type: 'Mutant', atk: 1, hp: 2,
      onStrip: [{ do: 'buff', a: 1, h: 1, to: 'self' }], txt: 'When you strip a card, this gains +1 attack and +1 health.',
      mut: { name: 'Rust Broodling', atk: 2, hp: 3 }, art: { body: 'crawler', c: '#8a4a2a', c2: '#ffb02a', size: 0.8 } },
    { id: 'wardrummer', sig: 'warmonger', name: 'War Drummer', f: 'RR', k: 'S', cost: 3, type: 'Flesh', atk: 2, hp: 3,
      fx: [{ do: 'buff', a: 1, h: 0, to: 'allFriendly' }], txt: 'Your Survivors get +1 attack.',
      mut: { name: 'War Chief', atk: 3, hp: 4 }, art: { body: 'human', head: 'horned', held: 'club', c: '#5a2a1a', c2: '#ff6a2a', build: 'stocky' } },
    { id: 'acolyte', sig: 'ironbishop', name: 'Stone Acolyte', f: 'VR', k: 'S', cost: 3, type: 'Flesh', atk: 2, hp: 5, kw: ['guard'],
      fx: [{ do: 'armor', n: 2 }], txt: 'Your leader gains 2 Armour.',
      mut: { name: 'Stone Deacon', atk: 3, hp: 6 }, art: { body: 'human', head: 'hood', held: 'staff', c: '#8a7a6a', c2: '#f2c33a', build: 'stocky' } },
    { id: 'beanfeast', sig: 'greenchildren', name: 'Bean Feast', f: 'VR', k: 'X', cost: 2, fx: [{ do: 'heal', n: 3 }, { do: 'draw', n: 1 }],
      txt: 'Heal your leader 3 and draw a card.', art: { icon: 'repair' } },
    { id: 'craneop', sig: 'docksideking', name: 'Crane Operator', f: 'VR', k: 'S', cost: 4, type: 'Machine', atk: 3, hp: 5,
      fx: [{ do: 'draw', n: 1 }], txt: 'Draw a card.',
      mut: { name: 'Gantry Crane', atk: 4, hp: 6 }, art: { body: 'crane', c: '#f2c33a', c2: '#2a3a5a' } },
    { id: 'carcrusher', sig: 'scrapking', name: 'Car Crusher', f: 'VR', k: 'S', cost: 5, type: 'Machine', atk: 5, hp: 6, kw: ['guard'],
      mut: { name: 'Compactor', atk: 6, hp: 7 }, art: { body: 'tank', c: '#b8322b', c2: '#d8d8d0' } },
    { id: 'wallball', sig: 'gauntlet', name: 'Wall Ball', f: 'VR', k: 'X', cost: 1, tgt: 'enemyAny', fx: [{ do: 'dmg', n: 2, to: 'target' }],
      txt: 'Deal 2 damage to an enemy.', art: { icon: 'bolt' } },
    // A token: the Green Children's brother, on the board from the start; never in a deck.
    { id: 'twinchild', sig: 'greenchildren', token: true, name: 'The Brother', f: 'VR', k: 'S', cost: 0, type: 'Flesh', atk: 2, hp: 6, kw: ['guard'],
      txt: 'While he stands, he and his sister heal 2 each turn.', art: { body: 'human', head: 'hood', held: 'none', c: '#5a4a7a', c2: '#9aff5a', build: 'thin', size: 0.75 } },
  ];

  // goal kinds: dmgLeader, strip, absorb, machines. The engine reads the goal size from CONFIG.
  const leaders = [
    { id: 'kett', name: 'Warlord Kett', f: 'RR', style: 'Aggro', goal: 'dmgLeader', goalKey: 'kett_goal',
      goalTxt: n => `Deal ${n} damage to the rival leader`, powerTxt: 'Your Rush Survivors get +1 attack.',
      trait: { id: 'bloodrush', name: 'Bloodrush', txt: 'The first Survivor you play each turn has Rush.' },
      art: { body: 'hulk', head: 'horned', held: 'blade', c: '#a83d1f', c2: RR2 } },
    { id: 'ilse', name: 'Scrapmother Ilse', f: 'RR', style: 'Discard engine', goal: 'strip', goalKey: 'ilse_goal',
      goalTxt: n => `Strip ${n} cards for parts`, powerTxt: 'Stripping also deals 1 damage to a random enemy.',
      trait: { id: 'salvage', name: 'Salvage', txt: 'Stripping a card that costs 4 or more draws you a card.' },
      art: { body: 'human', head: 'hood', held: 'bag', c: '#8f4a2a', c2: RR2, build: 'tall', goggles: true } },
    { id: 'hale', name: 'Overseer Hale', f: 'VR', style: 'Control', goal: 'absorb', goalKey: 'hale_goal',
      goalTxt: n => `Absorb ${n} damage with Armour or Guard`, powerTxt: 'Gain 3 Armour each turn. Your Guards get +2 attack.',
      trait: { id: 'shieldwall', name: 'Shieldwall', txt: 'Whenever one of your Guards takes damage, you gain 1 Armour.' },
      art: { body: 'human', head: 'officer', held: 'shield', c: '#1d4f5a', c2: '#f2d24a', build: 'stocky' } },
    { id: 'sato', name: 'Engineer Sato', f: 'VR', style: 'Machines', goal: 'machines', goalKey: 'sato_goal',
      goalTxt: n => `Play ${n} Machines`, powerTxt: 'Your Machines get +1 attack and +1 health.',
      trait: { id: 'drone', name: 'Drone Buddy', txt: 'You start every duel with a Patch Drone on the board.' },
      art: { body: 'human', head: 'welder', held: 'wrench', c: '#2f8f9d', c2: '#f2d24a', mecharm: true } },
  ];

  const x2 = (...ids) => ids.flatMap(i => [i, i]);
  const decks = {
    kett: [...x2('runt', 'raider', 'whipper', 'scraphound', 'roadhog', 'molotov'),
      'scavpup', 'firebug', 'bonecrusher', 'wreckmaw', 'rebar', 'riptear', 'warcry', 'pyroqueen'],
    ilse: [...x2('scrapkid', 'bonepicker', 'grease', 'scavpup', 'gutz', 'junkgolem', 'titan'),
      'firebug', 'bonecrusher', 'loot', 'molotov', 'tyre', 'pyroqueen'],
    hale: [...x2('cadet', 'warden', 'sentry', 'shieldbearer', 'mechhound', 'overhand', 'bulwark', 'arcbolt'),
      'patchdrone', 'riotshield', 'reactor', 'colossus'],
    sato: [...x2('patchdrone', 'spark', 'engineer', 'assembly', 'mechhound', 'archdrone', 'arcwalker'),
      'sentry', 'bulwark', 'colossus', 'requisition', 'arcbolt', 'prod'],
  };

  // Map foes: encounters, region bosses and raid bosses. Each borrows one leader's power and goal (`power`);
  // the server sends its boss rules (extra HP, Armour, Survivors already on the board) with each fight.
  // own: a boss's own goal and powers ({ goal, goalN, goalTxt, powerTxt, pwr }), which it keeps when it joins you.
  const foe = (id, name, f, power, deck, art, txt, own) => {
    if (own) return { id, name, f, style: txt, art, foe: true, deck, ...own };
    const L = leaders.find(l => l.id === power);
    return { id, name, f, power, goal: L.goal, goalKey: L.goalKey, goalTxt: L.goalTxt, powerTxt: L.powerTxt, style: txt, art, foe: true, deck };
  };
  const G = {
    absorb: n => `Absorb ${n} damage with Armour or Guard`, kills: n => `Wreck ${n} enemy Survivors`,
    strip: n => `Strip ${n} cards for parts`, dmg: n => `Deal ${n} damage to the rival leader`, machines: n => `Play ${n} Machines`,
  };
  const own = (trait, goal, goalN, powerTxt, ...pwr) => ({ trait, goal, goalN, goalTxt: G[goal === 'dmgLeader' ? 'dmg' : goal], powerTxt, pwr });
  const T = (id, name, txt) => ({ id, name, txt });
  // A boss's own deck: 18 of its faction's cards and 2 of its signature card.
  const bd = (sig, twos, ones) => [...x2(...twos), ...ones, sig, sig];
  const dogs = [...x2('scavpup', 'bonepicker', 'scraphound', 'runt', 'raider', 'whipper', 'molotov', 'riptear'), 'wreckmaw', 'firebug', 'roadhog', 'warcry'];
  const foes = [
    foe('raiders', 'Road Raiders', 'RR', 'kett', 'kett', { body: 'human', head: 'mohawk', held: 'club', c: '#a8502a', c2: RR2 }, 'Encounter'),
    foe('dogs', 'Scrap Dog Pack', 'RR', 'kett', dogs, { body: 'hound', c: '#6a7a3a', c2: '#c8ff6a' }, 'Encounter'),
    foe('scavvers', 'Scavver Gang', 'RR', 'ilse', 'ilse', { body: 'human', head: 'gasmask', held: 'bag', c: '#7a6a4a', c2: RR2 }, 'Encounter'),
    foe('drones', 'Rogue Drones', 'VR', 'sato', 'sato', { body: 'drone', c: '#5a6a70', c2: '#7ff0ff' }, 'Encounter'),
    foe('wardens', 'Rogue Wardens', 'VR', 'hale', 'hale', { body: 'human', head: 'officer', held: 'baton', c: '#3a4a5a', c2: '#f2d24a', build: 'stocky' }, 'Encounter'),
    foe('ironbishop', 'The Iron Bishop', 'VR', null, bd('acolyte', ['warden', 'sentry', 'shieldbearer', 'bulwark', 'mechhound', 'fortify'], ['overhand', 'plate', 'colossus', 'repair', 'arcwalker', 'arcbolt']),
      { body: 'golem', c: '#7a6a5a', c2: '#f2c33a' }, 'Boss of Norwich Ruins',
      own(T('confession', 'Confession', 'Hold 4 or more cards at the start of your turn and you give up your costliest; he gains its cost in Armour.'),
        'absorb', 6, 'Each turn, gain 2 Armour and your Guard Survivors gain +1 attack and +1 health.', { t: 'turnBuff', guard: true, a: 1, h: 1 }, { t: 'turnArmor', n: 2 })),
    foe('hytersprites', 'The Hytersprites', 'RR', null, bd('fairyring', ['scavpup', 'runt', 'bonepicker', 'whipper', 'raider', 'grease', 'roadhog'], ['scraphound', 'firebug', 'molotov', 'wreckmaw']),
      { body: 'orb', c: '#bff0ff', c2: '#c8322b' }, 'Boss of Chet and Waveney',
      own(T('swarm', 'Swarm', 'No single body to strike: no hit deals them more than 2 damage.'),
        'kills', 3, 'Your Mutants get +1 attack and +1 health.', { t: 'aura', type: 'Mutant', a: 1, h: 1 })),
    foe('lanternman', 'The Lantern Man', 'RR', null, bd('wisp', ['scrapkid', 'grease', 'bonepicker', 'gutz', 'loot', 'molotov'], ['firebug', 'junkgolem', 'tyre', 'titan', 'pyroqueen', 'scavpup']),
      { body: 'human', head: 'hood', held: 'torch', c: '#2a3a3a', c2: '#ffb02a', build: 'thin' }, 'Boss of The Broads',
      own(T('lure', 'Lure', 'Every 3rd turn, a rival Survivor with 2 or less health left follows his light to his side.'),
        'strip', 3, 'Each turn, 1 damage to the weakest enemy Survivor.', { t: 'turnPing', n: 1 })),
    foe('hollowreeve', 'The Hollow Reeve', 'RR', null, bd('tithecollector', ['raider', 'runt', 'whipper', 'gutz', 'firebug', 'scraphound'], ['roadhog', 'bonecrusher', 'junkgolem', 'buzzsaw', 'pyroqueen', 'loot']),
      { body: 'human', head: 'skull', held: 'staff', c: '#4a3a2a', c2: '#c8743a', build: 'tall' }, 'Boss of Mid Norfolk',
      own(T('tithe', 'Tithe', 'Every card the rival plays after their first each turn costs them 1 HP, and he takes it.'),
        'kills', 3, 'Each enemy Survivor wrecked gives you 1 extra Water next turn.', { t: 'killWater', n: 1 })),
    foe('blackshuck', 'Black Shuck', 'RR', null, bd('shuckwhelp', ['scraphound', 'raider', 'roadhog', 'whipper', 'molotov', 'riptear'], ['wreckmaw', 'firebug', 'warcry', 'pyroqueen', 'bonecrusher', 'rebar']),
      { body: 'hound', spikes: true, c: '#1e1c22', c2: '#ff3a1a', size: 1.15 }, 'Boss of the North Coast',
      own(T('omen', 'Omen', "Each turn he marks the rival's strongest Survivor: unless it attacks that turn, it is wrecked."),
        'dmgLeader', 6, 'Your Mutants get +1 attack, and your Survivors deal +2 damage to damaged Survivors.', { t: 'hunt', a: 2 }, { t: 'aura', type: 'Mutant', a: 1 })),
    foe('warrenbeast', 'The Warren Beast', 'RR', null, bd('burrowrat', ['scavpup', 'scraphound', 'bonepicker', 'grease', 'roadhog', 'molotov'], ['wreckmaw', 'gutz', 'riptear', 'rebar', 'firebug', 'bonecrusher']),
      { body: 'rat', c: '#6a5a4a', c2: '#9aff5a', size: 1.2 }, 'Boss of Breckland',
      own(T('burrow', 'Burrow', 'His Survivors costing 2 or less arrive underground: they cannot be targeted until his next turn, or until they attack.'),
        'kills', 4, 'Each turn, a Scav Pup joins you if there is room.', { t: 'turnSummon', id: 'scavpup' })),
    foe('greenchildren', 'The Green Children of Woolpit', 'VR', null, bd('beanfeast', ['cadet', 'glowrat', 'engineer', 'repair', 'requisition', 'fortify'], ['shieldbearer', 'reactor', 'archdrone', 'warden', 'baton', 'arcbolt']),
      { body: 'human', head: 'hood', c: '#3a8a3a', c2: '#9aff5a', build: 'thin' }, 'Boss of High Suffolk',
      own(T('twins', 'Twins', 'Her brother starts on the board as a Guard. While he stands, both heal 2 each turn; if he falls, her Survivors get +1 attack.'),
        'strip', 3, 'Each turn, your leader heals 2.', { t: 'turnHeal', n: 2 })),
    foe('fentiger', 'The Fen Tiger', 'RR', null, bd('reedstalker', ['runt', 'raider', 'whipper', 'scraphound', 'grease', 'riptear', 'scavpup'], ['wreckmaw', 'loot', 'molotov', 'tyre']),
      { body: 'beast', c: '#c8742a', c2: '#ffe14a' }, 'Boss of the Fens',
      own(T('stalker', 'Stalker', "Every 3rd turn she leaps from the reeds: 3 damage to the rival's strongest Survivor."),
        'kills', 4, 'Your Rush Survivors get +1 health.', { t: 'aura', rush: true, h: 1 })),
    foe('wildman', 'The Wild Man of Orford', 'RR', null, bd('fishernet', ['grease', 'gutz', 'junkgolem', 'bonecrusher', 'tyre', 'pauldrons'], ['titan', 'wreckmaw', 'roadhog', 'bonepicker', 'buzzsaw', 'loot']),
      { body: 'brute', c: '#5a4a3a', c2: '#8fd0c8' }, 'Boss of the Suffolk Coast',
      own(T('tide', 'Tide', 'Every 4th turn the sea comes in: every Survivor on both sides with 2 or less health left is wrecked.'),
        'kills', 4, 'Your Survivors get +2 health.', { t: 'aura', h: 2 })),
    foe('docksideking', 'The Dockside King', 'VR', null, bd('craneop', ['patchdrone', 'spark', 'assembly', 'archdrone', 'mechhound', 'sentry'], ['bulwark', 'arcwalker', 'colossus', 'requisition', 'prod', 'plate']),
      { body: 'human', head: 'officer', held: 'wrench', c: '#2a3a5a', c2: '#f2c33a', build: 'stocky' }, 'Boss of Ipswich and Stour',
      own(T('customs', 'Customs', "Every 2nd turn he seizes the top card of the rival's deck into his hand."),
        'machines', 5, 'Each turn, 1 extra Water.', { t: 'turnWater', n: 1 })),
    foe('scrapking', 'The Scrap King', 'VR', null, bd('carcrusher', ['spark', 'assembly', 'mechhound', 'bulwark', 'arcwalker', 'engineer'], ['colossus', 'archdrone', 'patchdrone', 'requisition', 'arcbolt', 'sentry']),
      { body: 'colossus', c: '#8a7a5a', c2: '#f2a020' }, 'Raid boss',
      own(T('crown', 'Junk Crown', 'Whenever one of his Machines is wrecked, he wears its parts: +2 Armour.'),
        'machines', 4, 'Each turn, a Spark Turret joins you if there is room.', { t: 'turnSummon', id: 'spark' })),
    foe('motherrust', 'Mother Rust', 'RR', null, bd('rustmite', ['scrapkid', 'bonepicker', 'grease', 'junkgolem', 'titan', 'loot', 'gutz'], ['pauldrons', 'tyre', 'firebug', 'scavpup']),
      { body: 'crawler', c: '#8a4a2a', c2: '#ffb02a' }, 'Raid boss',
      own(T('corrode', 'Corrode', "Each turn the rival's Armour rusts away by 2 and their weapon loses a use."),
        'strip', 3, 'Stripping gives a random friendly Survivor +1 attack and +1 health.', { t: 'stripBuff', a: 1, h: 1 })),
    foe('warmonger', 'The Warmonger', 'RR', null, bd('wardrummer', ['raider', 'whipper', 'runt', 'bonecrusher', 'roadhog', 'warcry'], ['pyroqueen', 'wreckmaw', 'scraphound', 'buzzsaw', 'riptear', 'molotov']),
      { body: 'tank', c: '#5a2a1a', c2: '#ff6a2a' }, 'Raid boss',
      own(T('drums', 'War Drums', 'Every rival Survivor that could attack and does not takes 2 damage at the end of its turn.'),
        'dmgLeader', 8, 'All your Survivors get +1 attack.', { t: 'aura', a: 1 })),
    foe('gauntlet', 'The Gauntlet', 'VR', null, bd('wallball', ['sentry', 'shieldbearer', 'overhand', 'mechhound', 'arcbolt', 'arcwalker'], ['bulwark', 'colossus', 'reactor', 'requisition', 'repair', 'plate']),
      { body: 'walker', c: '#2a2a2a', c2: '#ffe14a' }, 'Race-day raid boss',
      own(T('stations', 'Stations', 'Each of his turns brings the next HYROX station, a rule for both sides until his next turn: SkiErg, Sled Push, Sled Pull, Burpee Broad Jumps, Rowing, Farmers Carry, Sandbag Lunges, Wall Balls.'),
        'absorb', 8, 'Each turn, gain 2 Armour. Your Guards get +1 attack.', { t: 'turnArmor', n: 2 }, { t: 'aura', guard: true, a: 1 })),
  ];
  foes.forEach(F => { if (typeof F.deck === 'string') F.deck = decks[F.deck]; });

  // Rarity, for packs and the pity timer (plan: Packs). Unlisted cards go by cost: 1 Scrap, 2-3 Salvage.
  const RARITY = {
    titan: 'legendary', colossus: 'legendary',
    wreckmaw: 'relic', pyroqueen: 'relic', arcwalker: 'relic', reactor: 'relic',
    bonecrusher: 'rare', junkgolem: 'rare', buzzsaw: 'rare', pauldrons: 'rare', warcry: 'rare',
    bulwark: 'rare', overhand: 'rare', plate: 'rare', requisition: 'rare', archdrone: 'rare',
  };
  cards.forEach(c => { c.rarity = c.sig ? 'signature' : RARITY[c.id] || (c.cost <= 1 ? 'scrap' : 'salvage'); });

  const byId = {};
  cards.forEach(c => { byId[c.id] = c; });
  const leaderById = {};
  leaders.forEach(l => { leaderById[l.id] = l; });
  foes.forEach(l => { leaderById[l.id] = l; });
  return { cards, byId, leaders, leaderById, decks, foes, colors: { RR, RR2, VR, VR2, MUT } };
})();
