# PROTOTYPE - NOT FOR PRODUCTION
"""Ashfall App server: serves the duel through Home Assistant ingress and keeps the player save.

The ledger (a Home Assistant to-do list) is the only source of earned caps; this server reads it and
never edits or removes items. It adds one item for the first duel win each day. Spending, the card
collection, pity counters, skill tree, Stims, decks and card mastery live in a SQLite save in /data.

Python standard library only.
"""
import datetime
import json
import os
import secrets
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import wasteland

HERE = os.path.dirname(os.path.abspath(__file__))
WWW = os.environ.get('ASHFALL_WWW', os.path.join(HERE, 'www'))
DATA = os.environ.get('ASHFALL_DATA', '/data')
HA_API = os.environ.get('ASHFALL_HA_API', 'http://supervisor/core/api')
PORT = int(os.environ.get('ASHFALL_PORT', '8099'))
# Ingress traffic comes only from the Supervisor's proxy; anything else is refused unless in dev mode.
INGRESS_PEER = '172.30.32.2'
DEV = os.environ.get('ASHFALL_DEV') == '1'

RARITIES = ['scrap', 'salvage', 'rare', 'relic', 'legendary']
# Chance of each rarity per crate slot (plan: Packs). Scrap takes what is left.
SLOT_ODDS = {'legendary': 0.005, 'relic': 0.025, 'rare': 0.12, 'salvage': 0.30}
CRATE_SIZE = 5
RARE_PITY = 4        # after this many packs with no Rare or better, the next holds one
LEGENDARY_PITY = 24  # after this many packs with no Legendary, the next holds one
MAX_COPIES = 2
SCRAP_PARTS = {'scrap': 1, 'salvage': 2, 'rare': 5, 'relic': 10, 'legendary': 25}
CRATE_PARTS_BONUS = 1.5  # faction crates return 50% more Scrap Parts for duplicates
DEFAULT_OPTIONS = {'ledger_entity': 'todo.ashfall_ledger', 'duel_win_caps': 20, 'scrap_crate_price': 150,
                   'rare_cache_price': 900, 'hoard_price': 5000,
                   'activity_entity': '', 'tracker_entity': '', 'map_sports': 'Run,TrailRun,Walk,Hike'}
PLACES_HELPER = 'input_number.ashfall_places_discovered'
ROUTE_SYNC_S = 60      # read the activity sensor at most this often
BACKFILL_DAYS = 30     # on the first map visit, read this much of the sensor's history

MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
        '.json': 'application/json', '.png': 'image/png', '.yaml': 'text/plain; charset=utf-8',
        '.svg': 'image/svg+xml', '.css': 'text/css; charset=utf-8'}


def load_options(path=None):
    """Read the App options Home Assistant writes to /data/options.json, over the defaults."""
    opts = dict(DEFAULT_OPTIONS)
    path = path or os.path.join(DATA, 'options.json')
    try:
        with open(path, encoding='utf-8') as f:
            opts.update(json.load(f))
    except (OSError, ValueError):
        pass
    return opts


def load_cards(www=WWW):
    with open(os.path.join(www, 'cards.json'), encoding='utf-8') as f:
        return json.load(f)


def starter_collection(cards):
    """Every card the starter decks need, at the most copies any one deck uses."""
    need = {}
    for deck in cards['decks'].values():
        counts = {}
        for cid in deck:
            counts[cid] = counts.get(cid, 0) + 1
        for cid, n in counts.items():
            need[cid] = max(need.get(cid, 0), n)
    return need


# ---- ledger -------------------------------------------------------------------------------------
def parse_ledger(items):
    """Turn to-do items into ledger entries. Items whose description is not v1 JSON are skipped."""
    out = []
    for it in items or []:
        try:
            d = json.loads(it.get('description') or '')
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get('v') != 1:
            continue
        try:
            caps = int(d.get('caps') or 0)
        except (TypeError, ValueError):
            caps = 0
        out.append({'uid': it.get('uid'), 'summary': it.get('summary', ''), 'date': d.get('date') or it.get('due'),
                    'kind': d.get('kind', ''), 'caps': caps, 'src': d.get('src', ''), 'items': d.get('items') or [],
                    'points': d.get('points')})
    return out


BRANCHES = ('endurance', 'strength', 'recovery')
MAX_ITEM_POINTS = 5        # no single ledger item gives more than this to a branch
WELL_RESTED_PER_WEEK = 3   # plan: Well Rested mornings give 1 Recovery, up to 3 a week
EVENT_BONUS = 3            # plan: a race or HYROX event finished, 3 bonus (race: Endurance, HYROX: Strength)


def ledger_points(entries):
    """Skill points earned, from the ledger. An item's own `points` object ({"endurance": 2} and so on)
    counts; an event item without one gets the finish bonus. The ledger is keyed by source, so a re-run
    of the earnings task can't count a session twice."""
    tot = {b: 0 for b in BRANCHES}
    rested = {}
    for e in sorted(entries, key=lambda e: e.get('date') or ''):
        pts = e.get('points')
        if isinstance(pts, dict):
            for b in BRANCHES:
                try:
                    n = max(0, min(MAX_ITEM_POINTS, int(pts.get(b) or 0)))
                except (TypeError, ValueError):
                    n = 0
                if b == 'recovery' and n and e.get('kind') in ('rested', 'well-rested'):
                    try:
                        week = datetime.date.fromisoformat(str(e.get('date'))[:10]).isocalendar()[:2]
                    except ValueError:
                        week = None
                    n = min(n, WELL_RESTED_PER_WEEK - rested.get(week, 0))
                    rested[week] = rested.get(week, 0) + n
                tot[b] += n
        elif e.get('kind') == 'event':
            text = (e.get('summary', '') + ' ' + e.get('src', '') + ' ' + json.dumps(e.get('items'))).lower()
            tot['strength' if 'hyrox' in text else 'endurance'] += EVENT_BONUS
    return tot


def supervisor_token():
    """The Supervisor's API token. s6-overlay starts the server with a cleaned environment, so when the
    variable is missing, read the copy s6 keeps of the container's environment."""
    tok = os.environ.get('SUPERVISOR_TOKEN', '')
    if not tok:
        try:
            with open('/run/s6/container_environment/SUPERVISOR_TOKEN', encoding='utf-8') as f:
                tok = f.read().strip()
        except OSError:
            pass
    if not tok:
        print('Warning: no SUPERVISOR_TOKEN; Home Assistant calls will fail', file=sys.stderr, flush=True)
    return tok


class HomeAssistant:
    """The calls the App makes to Home Assistant, through the Supervisor's Core API proxy."""

    def __init__(self, api=HA_API, token=None, timeout=10):
        self.api = api.rstrip('/')
        self.token = token if token is not None else supervisor_token()
        self.timeout = timeout

    def _post(self, path, body):
        req = urllib.request.Request(self.api + path, data=json.dumps(body).encode(), method='POST',
                                     headers={'Authorization': 'Bearer ' + self.token,
                                              'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read() or b'null')

    def state(self, entity):
        req = urllib.request.Request(self.api + '/states/' + entity, headers={'Authorization': 'Bearer ' + self.token})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())['state']

    def ledger_items(self, entity):
        res = self._post('/services/todo/get_items?return_response', {'entity_id': entity})
        return ((res or {}).get('service_response') or {}).get(entity, {}).get('items', [])

    def entity(self, entity):
        """The whole state object: state, attributes, last_changed."""
        req = urllib.request.Request(self.api + '/states/' + entity, headers={'Authorization': 'Bearer ' + self.token})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())

    def history(self, entity, start):
        """Every recorded state of one entity since start (ISO time), attributes included."""
        # without end_time Home Assistant returns only the first day after start
        end = datetime.datetime.now(datetime.timezone.utc).isoformat()
        q = urllib.parse.urlencode({'filter_entity_id': entity, 'significant_changes_only': '0', 'end_time': end})
        req = urllib.request.Request(self.api + '/history/period/' + urllib.parse.quote(start) + '?' + q,
                                     headers={'Authorization': 'Bearer ' + self.token})
        with urllib.request.urlopen(req, timeout=max(self.timeout, 30)) as r:
            rows = json.loads(r.read() or b'[]')
        return rows[0] if rows else []

    def call(self, domain, service, data):
        return self._post(f'/services/{domain}/{service}', data)

    def add_ledger_item(self, entity, summary, due, description):
        self._post('/services/todo/add_item', {'entity_id': entity, 'item': summary, 'due_date': due,
                                               'description': description})


# ---- save -----------------------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS collection (card_id TEXT PRIMARY KEY, qty INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS spends (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL,
  caps INTEGER NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS duels (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, day TEXT NOT NULL,
  won INTEGER NOT NULL, leader TEXT, rival TEXT, turns INTEGER, caps INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ledger_claims (key TEXT PRIMARY KEY, ts TEXT NOT NULL, note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS skills (skill TEXT PRIMARY KEY, ts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS active_stims (kind TEXT PRIMARY KEY, matches INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS decks (leader TEXT PRIMARY KEY, cards TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS mastery (card_id TEXT PRIMARY KEY, xp INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS activities (id TEXT PRIMARY KEY, ts TEXT NOT NULL, day TEXT NOT NULL, name TEXT,
  sport TEXT, polyline TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS discoveries (place_id INTEGER PRIMARY KEY, ts TEXT NOT NULL, how TEXT NOT NULL,
  activity_id TEXT, caps INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS near_misses (place_id INTEGER NOT NULL, activity_id TEXT NOT NULL, metres INTEGER NOT NULL,
  PRIMARY KEY (place_id, activity_id));
"""


class Save:
    def __init__(self, path, cards):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(SCHEMA)
        if self.meta('created') is None:
            with self.db:
                for cid, n in starter_collection(cards).items():
                    self.db.execute('INSERT INTO collection VALUES (?, ?)', (cid, n))
                self.set_meta('created', now_iso())
                self.set_meta('scrap_parts', 0)
                self.set_meta('rare_drought', 0)
                self.set_meta('legendary_drought', 0)
                self.set_meta('packs_opened', 0)

    def meta(self, key, default=None):
        row = self.db.execute('SELECT value FROM meta WHERE key = ?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_meta(self, key, value):
        self.db.execute('INSERT OR REPLACE INTO meta VALUES (?, ?)', (key, json.dumps(value)))

    def collection(self):
        return dict(self.db.execute('SELECT card_id, qty FROM collection WHERE qty > 0').fetchall())

    def spent(self):
        return self.db.execute('SELECT COALESCE(SUM(caps), 0) FROM spends').fetchone()[0]


def now_iso():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def today():
    return datetime.date.today().isoformat()


# ---- packs ----------------------------------------------------------------------------------------
# Rare Cache and Hoard contents are not in the plan; these are the App's own choices (DOCS.md).
PACKS = {
    'scrap_crate': {'size': 5, 'faction': True, 'min_rare': 0, 'legendary': False, 'parts_bonus': CRATE_PARTS_BONUS},
    'rare_cache': {'size': 5, 'faction': False, 'min_rare': 3, 'legendary': False, 'parts_bonus': 1.0},
    'hoard': {'size': 10, 'faction': False, 'min_rare': 4, 'legendary': True, 'parts_bonus': 1.0},
}
DEFAULT_PRICES = {'scrap_crate': 150, 'rare_cache': 900, 'hoard': 5000}


def roll_pack(pool, owned, rare_drought, legendary_drought, rng, size=CRATE_SIZE, min_rare=0, legendary=False):
    """Pick `size` cards from the pool, applying the pack's guarantees and the two pity counters.

    pool: list of card dicts ({id, rarity}). owned: {card_id: qty}, updated as cards are picked.
    Returns (card ids, rare_hit, legendary_hit).
    """
    by_r = {r: [c for c in pool if c['rarity'] == r] for r in RARITIES}

    def pick_rarity():
        x = rng.random()
        for r in ('legendary', 'relic', 'rare', 'salvage'):
            if x < SLOT_ODDS[r]:
                return r
            x -= SLOT_ODDS[r]
        return 'scrap'

    def pick(r, prefer_unowned=False):
        # Fill first: a card you hold fewer than MAX_COPIES of, at the rolled rarity, else the nearest
        # rarity below, else above. Duplicates only once the whole pool is full.
        i = RARITIES.index(r)
        order = [i] + [j for d in range(1, len(RARITIES)) for j in (i - d, i + d) if 0 <= j < len(RARITIES)]
        for j in order:
            fill = [c for c in by_r[RARITIES[j]] if owned.get(c['id'], 0) < MAX_COPIES]
            if prefer_unowned:
                fill = [c for c in fill if not owned.get(c['id'])] or fill
            if fill:
                c = rng.choice(fill)
                owned[c['id']] = owned.get(c['id'], 0) + 1  # later slots see this one
                return c
        options = [c for j in order for c in by_r[RARITIES[j]]] or pool
        return rng.choice(options)

    slots = sorted((pick_rarity() for _ in range(size)), key=RARITIES.index)
    want_rare = max(min_rare, 1 if rare_drought >= RARE_PITY else 0)
    for k in range(want_rare):  # upgrade the lowest slots to Rare
        if RARITIES.index(slots[k]) < 2:
            slots[k] = 'rare'
    if (legendary or legendary_drought >= LEGENDARY_PITY) and 'legendary' not in slots:
        slots[want_rare if want_rare < len(slots) else 0] = 'legendary'  # keeps the Rare guarantees
    chosen = [pick(r, prefer_unowned=(r == 'legendary')) for r in slots]
    got = [c['rarity'] for c in chosen]
    return ([c['id'] for c in chosen], any(RARITIES.index(r) >= 2 for r in got), 'legendary' in got)


def roll_crate(pool, owned, rare_drought, legendary_drought, rng):
    """A Scrap Crate: CRATE_SIZE cards from one faction's pool."""
    return roll_pack(pool, owned, rare_drought, legendary_drought, rng)


# ---- skill tree (plan: First nodes) -------------------------------------------------------------------
# where: 'duel' works now; 'app' works in the App; 'map' and 'earnings' are stored and wait for those parts.
SKILLS = [
    {'id': 'scouts_eye', 'branch': 'endurance', 'tier': 1, 'name': "Scout's Eye", 'where': 'map',
     'txt': 'Fog clears 10% wider around visited places.'},
    {'id': 'pathfinder', 'branch': 'endurance', 'tier': 1, 'name': 'Pathfinder', 'where': 'map',
     'txt': 'Explorer-stamp places pay +25 caps on first visit.'},
    {'id': 'fleet_foot', 'branch': 'endurance', 'tier': 2, 'name': 'Fleet Foot', 'where': 'duel',
     'txt': 'Your first Survivor each duel gains Rush.'},
    {'id': 'long_haul', 'branch': 'endurance', 'tier': 3, 'name': 'Long Haul', 'where': 'app',
     'txt': 'Endurance Stims last 2 more matches.'},
    {'id': 'hardened', 'branch': 'strength', 'tier': 1, 'name': 'Hardened', 'where': 'duel',
     'txt': 'Your leader starts each duel with 2 Armour.'},
    {'id': 'quartermaster', 'branch': 'strength', 'tier': 1, 'name': 'Quartermaster', 'where': 'duel',
     'txt': 'Weapons start with +1 durability.'},
    {'id': 'drill', 'branch': 'strength', 'tier': 2, 'name': 'Drill Sergeant', 'where': 'duel',
     'txt': 'Leader goals need 1 less to complete.'},
    {'id': 'iron_will', 'branch': 'strength', 'tier': 3, 'name': 'Iron Will', 'where': 'duel',
     'txt': 'Once per duel, when your leader first drops below 5 HP, gain 3 Armour.'},
    {'id': 'field_medic', 'branch': 'recovery', 'tier': 1, 'name': 'Field Medic', 'where': 'map',
     'txt': 'Wounded Survivors heal after 6 h of sleep instead of 7.'},
    {'id': 'scrapper', 'branch': 'recovery', 'tier': 1, 'name': 'Scrapper', 'where': 'app',
     'txt': 'Duplicates give 20% more Scrap Parts.'},
    {'id': 'deep_rest', 'branch': 'recovery', 'tier': 2, 'name': 'Deep Rest', 'where': 'earnings',
     'txt': 'The Well Rested multiplier rises from 1.25x to 1.3x.'},
    {'id': 'second_wind', 'branch': 'recovery', 'tier': 3, 'name': 'Second Wind', 'where': 'map',
     'txt': 'Once per wasteland run, bring back one Survivor that died on that run.'},
]
SKILL_BY_ID = {s['id']: s for s in SKILLS}
TIER_COST = {1: 5, 2: 10, 3: 20}
POINT_HELPERS = {b: f'input_number.ashfall_points_{b}' for b in ('endurance', 'strength', 'recovery')}
SEASON_HELPER = 'input_datetime.ashfall_season_end'
RESPEC_PRICE = 150
DUEL_PERKS = {'hardened': 'hardened', 'quartermaster': 'quartermaster', 'drill': 'drill',
              'iron_will': 'ironWill', 'fleet_foot': 'fleetFoot'}  # skill id -> engine mod
SCRAPPER_BONUS = 1.2

# ---- Stims (power, speed, endurance from gym drops). What each does is the App's own choice (DOCS.md).
STIM_KINDS = ('power', 'speed', 'endurance')
STIM_MATCHES = 1
LONG_HAUL_EXTRA = 2

# ---- card mastery: XP is plays; levels are cosmetic titles (plan: mastery stays small)
MASTERY_LEVELS = [(0, ''), (5, 'Blooded'), (15, 'Veteran'), (30, 'Scarred'), (60, 'Legend of the Waste')]


def mastery_level(xp):
    lvl = 0
    for i, (need, _) in enumerate(MASTERY_LEVELS):
        if xp >= need:
            lvl = i
    return lvl


def stim_kind(item_id):
    for k in STIM_KINDS:
        if k in (item_id or ''):
            return k
    return None


# ---- the App ----------------------------------------------------------------------------------------
class Ashfall:
    def __init__(self, ha, save, cards, options, rng=None, map_data=None):
        self.ha, self.save, self.cards, self.opts = ha, save, cards, options
        self.by_id = {c['id']: c for c in cards['cards']}
        self.rng = rng or secrets.SystemRandom()
        self.lock = threading.RLock()
        self.map = map_data
        self._route_sync = 0.0

    def price(self, pack):
        if pack == 'scrap_crate':
            return int(self.opts.get('scrap_crate_price', DEFAULT_PRICES['scrap_crate']))
        return int(self.opts.get(pack + '_price', DEFAULT_PRICES[pack]))

    def ledger(self):
        return parse_ledger(self.ha.ledger_items(self.opts['ledger_entity']))

    def helper(self, entity, default=None):
        """A helper's state from Home Assistant, or default when it can't be read."""
        try:
            return self.ha.state(entity)
        except (AttributeError, urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
            return default

    # -- ledger drops: cards, Stims, Scrap Parts and free Hoards, each claimed once ------------------
    def sync_drops(self, entries):
        db = self.save.db
        claimed = {r[0] for r in db.execute('SELECT key FROM ledger_claims')}
        owned = self.save.collection()
        with db:
            for e in entries:
                for i, it in enumerate(e['items']):
                    if not isinstance(it, dict):
                        continue
                    key = f"{e['uid']}:{i}"
                    if key in claimed:
                        continue
                    kind, iid = it.get('type'), str(it.get('id') or '')
                    try:
                        qty = max(1, int(it.get('qty') or 1))
                    except (TypeError, ValueError):
                        qty = 1
                    note = None
                    if kind == 'stim' and stim_kind(iid):
                        self._add_stims(stim_kind(iid), qty)
                        note = f'{qty} {stim_kind(iid)} stim'
                    elif kind in ('scrap', 'parts', 'scrap_parts'):
                        self.save.set_meta('scrap_parts', self.save.meta('scrap_parts', 0) + qty)
                        note = f'{qty} scrap parts'
                    elif kind == 'pack' and iid in PACKS:
                        self.save.set_meta('free_' + iid, self.save.meta('free_' + iid, 0) + qty)
                        note = f'free {iid}'
                    elif kind == 'card' and (iid in self.by_id or it.get('rarity') in RARITIES):
                        for _ in range(qty):
                            pool = [c for c in self.cards['cards'] if c['rarity'] == it.get('rarity')]
                            cid = iid if iid in self.by_id else roll_pack(pool, dict(owned), 0, 0, self.rng,
                                                                          size=1, min_rare=0)[0][0]
                            self._grant(cid, owned)
                        note = f'card {it.get("name") or iid or it.get("rarity")}'  # venue cards: a playable card too
                    db.execute('INSERT OR IGNORE INTO ledger_claims VALUES (?, ?, ?)', (key, now_iso(), note or ''))

    def _add_stims(self, kind, qty):
        self.save.set_meta('stims_' + kind, self.save.meta('stims_' + kind, 0) + qty)

    def _grant(self, cid, owned):
        """Add one card to the collection. False when you already hold MAX_COPIES (the caller scraps it)."""
        have = owned.get(cid, 0)
        if have >= MAX_COPIES:
            return False
        owned[cid] = have + 1
        self.save.db.execute('INSERT OR REPLACE INTO collection VALUES (?, ?)', (cid, have + 1))
        return True

    # -- skills -----------------------------------------------------------------------------------------
    def points(self, entries=None):
        """Points per branch: the ledger's count, or the helper if it was set higher by hand. The App keeps
        the helpers up to date with the ledger (it never lowers them)."""
        from_ledger = ledger_points(self.ledger() if entries is None else entries)
        out = {}
        for b, ent in POINT_HELPERS.items():
            try:
                helper = int(float(self.helper(ent, 0) or 0))
            except (TypeError, ValueError):
                helper = 0
            earned = max(helper, from_ledger[b])
            if from_ledger[b] > helper:
                try:
                    self.ha.call('input_number', 'set_value', {'entity_id': ent, 'value': from_ledger[b]})
                except (AttributeError, urllib.error.URLError, OSError, ValueError):
                    pass
            spent = sum(TIER_COST[SKILL_BY_ID[s]['tier']] for s in self.unlocked() if SKILL_BY_ID[s]['branch'] == b)
            out[b] = {'earned': earned, 'spent': spent, 'free': earned - spent}
        return out

    def unlocked(self):
        return [r[0] for r in self.save.db.execute('SELECT skill FROM skills ORDER BY ts')]

    def unlock(self, skill_id):
        s = SKILL_BY_ID.get(skill_id)
        if not s:
            raise ValueError('unknown skill')
        with self.lock:
            have = set(self.unlocked())
            if skill_id in have:
                raise ValueError('already unlocked')
            same = [SKILL_BY_ID[x] for x in have if SKILL_BY_ID[x]['branch'] == s['branch']]
            if s['tier'] > 1 and not any(x['tier'] == s['tier'] - 1 for x in same):
                raise ValueError(f"Needs a tier {s['tier'] - 1} {s['branch']} node first")
            pts = self.points()[s['branch']]
            if pts['free'] < TIER_COST[s['tier']]:
                raise ValueError(f"Needs {TIER_COST[s['tier']]} {s['branch']} points; you have {pts['free']}")
            with self.save.db:
                self.save.db.execute('INSERT INTO skills VALUES (?, ?)', (skill_id, now_iso()))
        return self.state()

    def respec(self):
        """Clear every node. One free respec each season; later ones cost RESPEC_PRICE caps."""
        with self.lock:
            if not self.unlocked():
                raise ValueError('Nothing to respec')
            season = str(self.helper(SEASON_HELPER, '') or 'season')
            free = self.save.meta('free_respec_used') != season
            with self.save.db:
                if not free:
                    st = self.state()
                    if st['balance'] < RESPEC_PRICE:
                        raise ValueError(f"A second respec this season costs {RESPEC_PRICE} caps")
                    self.save.db.execute('INSERT INTO spends (ts, kind, caps, detail) VALUES (?, ?, ?, ?)',
                                         (now_iso(), 'respec', RESPEC_PRICE, json.dumps({'skills': self.unlocked()})))
                else:
                    self.save.set_meta('free_respec_used', season)
                self.save.db.execute('DELETE FROM skills')
        return self.state()

    # -- Stims ------------------------------------------------------------------------------------------
    def stims(self):
        active = dict(self.save.db.execute('SELECT kind, matches FROM active_stims WHERE matches > 0').fetchall())
        return {k: {'have': self.save.meta('stims_' + k, 0), 'active': active.get(k, 0)} for k in STIM_KINDS}

    def use_stim(self, kind):
        if kind not in STIM_KINDS:
            raise ValueError('unknown stim')
        with self.lock:
            self.sync_drops(self.ledger())
            st = self.stims()[kind]
            if st['active']:
                raise ValueError(f'A {kind} stim is already active')
            if st['have'] < 1:
                raise ValueError(f'No {kind} stims: they drop from gym and HYROX visits')
            n = STIM_MATCHES + (LONG_HAUL_EXTRA if kind == 'endurance' and 'long_haul' in self.unlocked() else 0)
            with self.save.db:
                self.save.set_meta('stims_' + kind, st['have'] - 1)
                self.save.db.execute('INSERT OR REPLACE INTO active_stims VALUES (?, ?)', (kind, n))
        return self.state()

    # -- decks ------------------------------------------------------------------------------------------
    def save_deck(self, leader, cards):
        if leader not in self.cards['decks'] or not isinstance(cards, list):
            raise ValueError('bad deck')
        f = self.by_id[self.cards['decks'][leader][0]]['f']
        owned, counts = self.save.collection(), {}
        for cid in cards:
            c = self.by_id.get(cid)
            if not c or c['f'] != f:
                raise ValueError(f'{cid} is not a card for this leader')
            counts[cid] = counts.get(cid, 0) + 1
            if counts[cid] > min(MAX_COPIES, owned.get(cid, 0)):
                raise ValueError(f'You own {owned.get(cid, 0)} {c["name"]}')
        if len(cards) != len(self.cards['decks'][leader]):
            raise ValueError(f'A deck needs exactly {len(self.cards["decks"][leader])} cards')
        with self.lock, self.save.db:
            self.save.db.execute('INSERT OR REPLACE INTO decks VALUES (?, ?)', (leader, json.dumps(cards)))
        return self.state()

    def trophies(self, entries):
        out = []
        for e in entries:
            for it in e['items']:
                if not isinstance(it, dict):
                    continue
                kind, iid = it.get('type'), str(it.get('id') or '')
                if kind == 'badge' or (kind == 'card' and iid not in self.by_id and ':' in iid):
                    out.append({'date': e['date'], 'name': it.get('name') or iid, 'kind': kind,
                                'tier': it.get('tier') or it.get('rarity') or '', 'time': it.get('time') or ''})
        return sorted(out, key=lambda t: t['date'] or '', reverse=True)

    # -- state --------------------------------------------------------------------------------------------
    def state(self):
        with self.lock:
            self.sync_routes()
            entries = self.ledger()
            self.sync_drops(entries)
            earned = sum(e['caps'] for e in entries)
            spent = self.save.spent()
            day = today()
            won_today = (any(e['src'] == 'duel:' + day for e in entries) or
                         bool(self.save.db.execute('SELECT 1 FROM duels WHERE day = ? AND caps > 0', (day,)).fetchone()))
            unlocked = self.unlocked()
            stims = self.stims()
            mastery = {cid: {'xp': xp, 'level': mastery_level(xp), 'title': MASTERY_LEVELS[mastery_level(xp)][1]}
                       for cid, xp in self.save.db.execute('SELECT card_id, xp FROM mastery')}
            season = str(self.helper(SEASON_HELPER, '') or 'season')
            return {
                'balance': earned - spent, 'earned': earned, 'spent': spent,
                'collection': self.save.collection(),
                'scrap_parts': self.save.meta('scrap_parts', 0),
                'packs_opened': self.save.meta('packs_opened', 0),
                'pity': {'rare_in': max(1, RARE_PITY + 1 - self.save.meta('rare_drought', 0)),
                         'legendary_in': max(1, LEGENDARY_PITY + 1 - self.save.meta('legendary_drought', 0))},
                'prices': {p: self.price(p) for p in PACKS},
                'free_packs': {p: self.save.meta('free_' + p, 0) for p in PACKS},
                'duel_caps': {'amount': self.opts['duel_win_caps'], 'claimed_today': won_today},
                'skills': {'tree': SKILLS, 'costs': TIER_COST, 'unlocked': unlocked, 'points': self.points(entries),
                           'free_respec': self.save.meta('free_respec_used') != season, 'respec_price': RESPEC_PRICE},
                'mods': self.duel_mods(unlocked, stims),
                'stims': stims,
                'decks': {r[0]: json.loads(r[1]) for r in self.save.db.execute('SELECT leader, cards FROM decks')},
                'mastery': mastery,
                'trophies': self.trophies(entries),
                'recent': [{'date': e['date'], 'summary': e['summary'], 'caps': e['caps']}
                           for e in sorted(entries, key=lambda e: e['date'] or '', reverse=True)[:8]],
            }

    @staticmethod
    def duel_mods(unlocked, stims):
        """What the engine's newDuel takes as the player's mods for the next duel."""
        mods = {DUEL_PERKS[s]: True for s in unlocked if s in DUEL_PERKS}
        mods['stims'] = {k: True for k, v in stims.items() if v['active'] > 0}
        return mods

    def refund_spending(self):
        """Give back every cap spent in the App, keeping the cards. Adds one negative 'refund' spend, so the
        purchase history stays readable."""
        with self.lock:
            spent = self.save.spent()
            if spent <= 0:
                raise ValueError('Nothing to refund')
            with self.save.db:
                self.save.db.execute('INSERT INTO spends (ts, kind, caps, detail) VALUES (?, ?, ?, ?)',
                                     (now_iso(), 'refund', -spent, json.dumps({'refunded': spent})))
        return self.state()

    # -- the wasteland map --------------------------------------------------------------------------------
    def sports(self):
        return {x.strip() for x in str(self.opts.get('map_sports') or '').split(',') if x.strip()}

    def sync_routes(self, force=False):
        """Read new activities from the Strava sensor (and, once, its history) and find places along them."""
        ent = self.opts.get('activity_entity')
        if not ent or not self.map:
            return
        if not force and time.time() - self._route_sync < ROUTE_SYNC_S:
            return
        self._route_sync = time.time()
        rows = []
        try:
            rows.append(self.ha.entity(ent))
        except (AttributeError, urllib.error.URLError, OSError, ValueError, KeyError):
            pass
        if not self.save.meta('routes_backfilled_2'):
            start = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=BACKFILL_DAYS)).isoformat()
            try:
                rows += self.ha.history(ent, start)
                with self.save.db:
                    self.save.set_meta('routes_backfilled_2', now_iso())
            except (AttributeError, urllib.error.URLError, OSError, ValueError, KeyError):
                pass
        known = {r[0] for r in self.save.db.execute('SELECT id FROM activities')}
        sports = self.sports()
        for st in rows:
            a = (st or {}).get('attributes') or {}
            aid, poly = str(a.get('activity_id') or ''), a.get('polyline') or ''
            if not aid or not poly or aid in known or (sports and a.get('sport_type') not in sports):
                continue
            known.add(aid)
            when = str(st.get('last_changed') or now_iso())
            self._add_activity(aid, when, str(st.get('state') or ''), str(a.get('sport_type') or ''), poly)

    def _found(self):
        return {r[0] for r in self.save.db.execute('SELECT place_id FROM discoveries')}

    def _add_activity(self, aid, when, name, sport, poly):
        pts = wasteland.decode_polyline(poly)
        day = when[:10]
        found = self._found()
        near = wasteland.places_near_route(self.map, pts, extra_m=wasteland.NEAR_MISS_M)
        new = sorted((pid for pid, d in near.items()
                      if pid not in found and d <= wasteland.RADIUS_M[self.map['by_id'][pid]['kind']]),
                     key=lambda pid: near[pid])
        with self.save.db:
            self.save.db.execute('INSERT INTO activities VALUES (?, ?, ?, ?, ?, ?)', (aid, when, day, name, sport, poly))
            for pid, d in near.items():
                if pid not in found and pid not in new:
                    self.save.db.execute('INSERT OR IGNORE INTO near_misses VALUES (?, ?, ?)', (pid, aid, int(d)))
            if new:
                self._pay_finds(new, 'route', aid, 'map:' + aid, day, name or 'a run')

    def _pay_finds(self, pids, how, aid, src, day, what):
        """Record finds and add one ledger item for them. Call inside a save transaction: a failed ledger
        write rolls the finds back, so they are paid on the next try."""
        pathfinder = 'pathfinder' in self.unlocked()
        total, items, names = 0, [], []
        for pid in pids:
            p = self.map['by_id'][pid]
            caps, its = wasteland.reward_for(p, pathfinder, self.rng)
            total += caps
            items += its
            names.append(p['name'])
            self.save.db.execute('INSERT OR IGNORE INTO discoveries VALUES (?, ?, ?, ?, ?)', (pid, now_iso(), how, aid, caps))
        self.save.db.execute('DELETE FROM near_misses WHERE place_id IN (%s)' % ','.join('?' * len(pids)), pids)
        if not any(e['src'] == src for e in self.ledger()):
            shown = ', '.join(names[:4]) + (f' and {len(names) - 4} more' if len(names) > 4 else '')
            desc = json.dumps({'v': 1, 'date': day, 'kind': 'discovery', 'caps': total, 'src': src, 'items': items,
                               'note': f'Found on {what}: ' + ', '.join(names)})
            self.ha.add_ledger_item(self.opts['ledger_entity'], f'+{total} caps · Found {shown}', day, desc)
        try:
            self.ha.call('input_number', 'set_value', {'entity_id': PLACES_HELPER, 'value': len(self._found())})
        except (AttributeError, urllib.error.URLError, OSError, ValueError):
            pass
        return total

    def claim(self, place_id):
        """The claim button: a route that passed just outside the ring, or the phone standing at the place."""
        if not self.map:
            raise ValueError('No map data')
        try:
            pid = int(place_id)
        except (TypeError, ValueError):
            raise ValueError('unknown place')
        p = self.map['by_id'].get(pid)
        if not p:
            raise ValueError('unknown place')
        with self.lock:
            if pid in self._found():
                raise ValueError(f"{p['name']} is already found")
            how = None
            miss = self.save.db.execute('SELECT activity_id FROM near_misses WHERE place_id = ? ORDER BY metres LIMIT 1',
                                        (pid,)).fetchone()
            if miss:
                how, aid = 'near-miss', miss[0]
            elif self.opts.get('tracker_entity'):
                aid = None
                try:
                    a = self.ha.entity(self.opts['tracker_entity']).get('attributes') or {}
                    here = (float(a['latitude']), float(a['longitude']))
                except (AttributeError, urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
                    raise ValueError("Can't read your phone's location from Home Assistant")
                d = wasteland.dist_m(here, (p['lat'], p['lon']))
                reach = wasteland.RADIUS_M[p['kind']] + max(wasteland.PHONE_SLACK_M, float(a.get('gps_accuracy') or 0))
                if d > reach:
                    far = f'{d / 1000:.1f} km' if d >= 1000 else f'{int(d)} m'
                    raise ValueError(f"Your phone is {far} from {p['name']}: get within {int(reach)} m to claim it")
                how = 'phone'
            else:
                raise ValueError('No route passed near enough, and no phone tracker is set in the App options')
            with self.save.db:
                caps = self._pay_finds([pid], how, aid, f'claim:{pid}', today(), p['name'])
        return {'caps': caps, 'map': self.map_state(sync=False), 'state': self.state()}

    def map_state(self, sync=True):
        if not self.map:
            return {'enabled': False, 'why': 'No map data in this build'}
        with self.lock:
            if sync:
                self.sync_routes()
            unlocked = self.unlocked()
            db = self.save.db
            found = {r[0]: {'ts': r[1], 'how': r[2], 'caps': r[3]}
                     for r in db.execute('SELECT place_id, ts, how, caps FROM discoveries')}
            regions = []
            for i, r in enumerate(self.map['regions']):
                ids = [p['id'] for p in self.map['place_list'] if p['region'] == i]
                regions.append({'found': sum(1 for x in ids if x in found), 'total': len(ids)})
            recent = [{'id': pid, 'name': self.map['by_id'][pid]['name'], 'ts': ts, 'how': how, 'caps': caps}
                      for pid, ts, how, caps in db.execute(
                          'SELECT place_id, ts, how, caps FROM discoveries ORDER BY ts DESC LIMIT 12')
                      if pid in self.map['by_id']]
            return {
                'enabled': bool(self.opts.get('activity_entity')),
                'why': '' if self.opts.get('activity_entity') else 'Set activity_entity in the App options to your Strava sensor',
                'phone': bool(self.opts.get('tracker_entity')),
                'fog_m': int(wasteland.FOG_RADIUS_M * (wasteland.SCOUTS_EYE if 'scouts_eye' in unlocked else 1)),
                'radius_m': wasteland.RADIUS_M,
                'routes': [{'id': a, 'day': d, 'name': n, 'sport': s, 'poly': pl}
                           for a, d, n, s, pl in db.execute('SELECT id, day, name, sport, polyline FROM activities ORDER BY ts')],
                'found': found,
                'near': sorted({r[0] for r in db.execute('SELECT place_id FROM near_misses')} - set(found)),
                'regions': regions,
                'recent': recent,
                'total': len(self.map['place_list']),
            }

    # -- packs --------------------------------------------------------------------------------------------
    def open_pack(self, pack, faction=None):
        spec = PACKS.get(pack)
        if not spec:
            raise ValueError('unknown pack')
        if spec['faction'] and faction not in ('RR', 'VR'):
            raise ValueError('faction must be RR or VR')
        price = self.price(pack)
        with self.lock:
            st = self.state()
            free = st['free_packs'][pack] > 0
            if not free and st['balance'] < price:
                raise ValueError(f"Not enough caps: {st['balance']} of {price}")
            pool = [c for c in self.cards['cards'] if not spec['faction'] or c['f'] == faction]
            owned = self.save.collection()
            ids, rare_hit, leg_hit = roll_pack(pool, dict(owned), self.save.meta('rare_drought', 0),
                                               self.save.meta('legendary_drought', 0), self.rng, size=spec['size'],
                                               min_rare=spec['min_rare'], legendary=spec['legendary'])
            bonus = spec['parts_bonus'] * (SCRAPPER_BONUS if 'scrapper' in self.unlocked() else 1)
            result, parts = [], 0
            with self.save.db:
                for cid in ids:
                    card = self.by_id[cid]
                    new = owned.get(cid, 0) == 0
                    if not self._grant(cid, owned):
                        p = int(SCRAP_PARTS[card['rarity']] * bonus)
                        parts += p
                        result.append({'id': cid, 'rarity': card['rarity'], 'new': False, 'scrap': p})
                    else:
                        result.append({'id': cid, 'rarity': card['rarity'], 'new': new, 'scrap': 0})
                self.save.set_meta('scrap_parts', self.save.meta('scrap_parts', 0) + parts)
                self.save.set_meta('rare_drought', 0 if rare_hit else self.save.meta('rare_drought', 0) + 1)
                self.save.set_meta('legendary_drought', 0 if leg_hit else self.save.meta('legendary_drought', 0) + 1)
                self.save.set_meta('packs_opened', self.save.meta('packs_opened', 0) + 1)
                if free:
                    self.save.set_meta('free_' + pack, st['free_packs'][pack] - 1)
                self.save.db.execute('INSERT INTO spends (ts, kind, caps, detail) VALUES (?, ?, ?, ?)',
                                     (now_iso(), pack, 0 if free else price,
                                      json.dumps({'faction': faction, 'cards': ids, 'free': free})))
        return {'cards': result, 'scrap_parts': parts, 'free': free, 'state': self.state()}

    def open_crate(self, faction):
        return self.open_pack('scrap_crate', faction)

    # -- duels ----------------------------------------------------------------------------------------------
    def duel_result(self, won, leader=None, rival=None, turns=None, cards=None):
        """Record a duel: mastery XP for the cards played, Stim matches used, and the first win each day
        adds one ledger item. Returns the caps paid."""
        day = today()
        paid = 0
        with self.lock:
            amount = int(self.opts['duel_win_caps'])
            if won and amount > 0:
                src = 'duel:' + day
                paid_here = self.save.db.execute('SELECT 1 FROM duels WHERE day = ? AND caps > 0', (day,)).fetchone()
                if not paid_here and not any(e['src'] == src for e in self.ledger()):
                    desc = json.dumps({'v': 1, 'date': day, 'kind': 'duel', 'caps': amount, 'src': src,
                                       'items': [], 'note': f'{leader} beat {rival} in {turns} rounds'})
                    self.ha.add_ledger_item(self.opts['ledger_entity'],
                                            f'+{amount} caps · First duel win of the day', day, desc)
                    paid = amount
            with self.save.db:
                self.save.db.execute('INSERT INTO duels (ts, day, won, leader, rival, turns, caps) '
                                     'VALUES (?, ?, ?, ?, ?, ?, ?)',
                                     (now_iso(), day, 1 if won else 0, leader, rival, turns, paid))
                for cid, n in (cards or {}).items():
                    if cid in self.by_id:
                        n = max(0, min(20, int(n)))
                        self.save.db.execute('INSERT INTO mastery VALUES (?, ?) ON CONFLICT(card_id) '
                                             'DO UPDATE SET xp = xp + excluded.xp', (cid, n))
                self.save.db.execute('UPDATE active_stims SET matches = matches - 1 WHERE matches > 0')
        return {'caps': paid, 'state': self.state()}


def make_handler(app, www=WWW):
    root = os.path.realpath(www)

    class Handler(BaseHTTPRequestHandler):
        server_version = 'Ashfall/0.2'

        def log_message(self, fmt, *args):
            sys.stderr.write('%s %s\n' % (self.command, fmt % args))

        def _allowed(self):
            if DEV or self.client_address[0] == INGRESS_PEER:
                return True
            self.send_error(403)
            return False

        def _json(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get('Content-Length') or 0)
            if n > 65536:
                raise ValueError('request too large')
            return json.loads(self.rfile.read(n) or b'{}') if n else {}

        def _api(self, fn):
            try:
                self._json(200, fn())
            except ValueError as e:
                self._json(400, {'error': str(e)})
            except (urllib.error.URLError, OSError) as e:
                self._json(502, {'error': 'Home Assistant did not answer: %s' % e})

        def do_GET(self):
            if not self._allowed():
                return
            path = self.path.split('?', 1)[0]
            if path == '/api/state':
                return self._api(app.state)
            if path == '/api/map':
                return self._api(app.map_state)
            rel = path.lstrip('/') or 'index.html'
            full = os.path.realpath(os.path.join(root, rel))
            if not full.startswith(root + os.sep) or not os.path.isfile(full):
                return self.send_error(404)
            with open(full, 'rb') as f:
                body = f.read()
            self.send_response(200)
            self.send_header('Content-Type', MIME.get(os.path.splitext(full)[1], 'application/octet-stream'))
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if not self._allowed():
                return
            path = self.path.split('?', 1)[0]
            try:
                body = self._body()
            except ValueError:
                return self._json(400, {'error': 'bad JSON'})
            routes = {
                '/api/crate': lambda: app.open_pack('scrap_crate', body.get('faction')),
                '/api/pack': lambda: app.open_pack(str(body.get('pack')), body.get('faction')),
                '/api/skill': lambda: app.unlock(str(body.get('skill'))),
                '/api/respec': app.respec,
                '/api/claim': lambda: app.claim(body.get('place')),
                '/api/admin/refund_spending': app.refund_spending,  # not in the game UI
                '/api/stim': lambda: app.use_stim(str(body.get('kind'))),
                '/api/deck': lambda: app.save_deck(str(body.get('leader')), body.get('cards')),
                '/api/duel': lambda: app.duel_result(bool(body.get('won')), str(body.get('leader', ''))[:20],
                                                     str(body.get('rival', ''))[:20], int(body.get('turns') or 0),
                                                     body.get('cards') if isinstance(body.get('cards'), dict) else None),
            }
            if path in routes:
                return self._api(routes[path])
            self.send_error(404)

    return Handler


def main():
    cards = load_cards()
    os.makedirs(DATA, exist_ok=True)
    app = Ashfall(HomeAssistant(), Save(os.path.join(DATA, 'ashfall.db'), cards), cards, load_options(),
                  map_data=wasteland.load_map(WWW))
    srv = ThreadingHTTPServer(('0.0.0.0', PORT), make_handler(app))
    print('Ashfall listening on %d' % PORT, flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
