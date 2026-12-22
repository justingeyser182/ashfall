# PROTOTYPE - NOT FOR PRODUCTION
"""Ashfall App server: serves the duel through Home Assistant ingress and keeps the player save.

The ledger (a Home Assistant to-do list) is the only source of earned caps; this server reads it and
never edits or removes items. It adds one item for the first duel win each day. Spending, the card
collection, pity counters, skill tree, Stims, decks and card mastery live in a SQLite save in /data.

Python standard library only.
"""
import datetime
import math
import json
import os
import random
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
                   'activity_entity': '', 'tracker_entity': '', 'map_sports': 'Run,TrailRun,Walk,Hike',
                   'race_day': '', 'bonus_km': 0}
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
CREATE TABLE IF NOT EXISTS ground (cell TEXT PRIMARY KEY, activity_id TEXT);
CREATE TABLE IF NOT EXISTS run_stats (activity_id TEXT PRIMARY KEY, km REAL, backroad_km REAL, new_km REAL,
  caps INTEGER NOT NULL, note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS landmark_visits (place_id INTEGER NOT NULL, week TEXT NOT NULL, PRIMARY KEY (place_id, week));
CREATE TABLE IF NOT EXISTS encounters (id INTEGER PRIMARY KEY, activity_id TEXT NOT NULL, day TEXT NOT NULL,
  lat REAL, lon REAL, region INTEGER, tier INTEGER, foe TEXT, caps INTEGER, card TEXT, status TEXT NOT NULL,
  expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS weekly (week TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fights (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL,
  ref TEXT NOT NULL, foe TEXT, mods TEXT, status TEXT NOT NULL, dealt INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS bosses (region INTEGER PRIMARY KEY, won_ts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trips (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, day TEXT NOT NULL, km REAL NOT NULL,
  polyline TEXT NOT NULL, to_lat REAL NOT NULL, to_lon REAL NOT NULL, caps INTEGER NOT NULL, note TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'trip');
CREATE TABLE IF NOT EXISTS milestones (region INTEGER NOT NULL, pct INTEGER NOT NULL, ts TEXT NOT NULL,
  PRIMARY KEY (region, pct));
"""


class Save:
    def __init__(self, path, cards):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(SCHEMA)
        if 'kind' not in {r[1] for r in self.db.execute('PRAGMA table_info(trips)')}:  # saves from 0.7.0
            self.db.execute("ALTER TABLE trips ADD COLUMN kind TEXT NOT NULL DEFAULT 'trip'")
            self.db.commit()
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
    def __init__(self, ha, save, cards, options, rng=None, map_data=None, real_data=None):
        self.ha, self.save, self.cards, self.opts = ha, save, cards, options
        self.by_id = {c['id']: c for c in cards['cards']}
        self.rng = rng or secrets.SystemRandom()
        self.lock = threading.RLock()
        self.map = map_data            # The Ashlands: where the wallet walks you, and where finds are
        self.real = real_data          # real major roads, only to score real runs (back roads, new ground)
        self._route_sync = 0.0
        if self.map and self.map.get('world'):
            self._move_to_world()

    def _move_to_world(self):
        """First start in a new world: trips walked on the old map are refunded (that map is gone), open
        encounters and region milestones (keyed by region number) start afresh, and this week's caches, bounty
        and stronghold are placed again in the new world. Beaten bosses, cards and caps all stay."""
        w = self.map['world']
        if self.save.meta('world') == w:
            return
        db = self.save.db
        with db:
            db.execute("UPDATE trips SET kind = 'old' WHERE kind != 'old'")
            db.execute("UPDATE encounters SET status = 'expired' WHERE status = 'open'")
            db.execute('DELETE FROM milestones')
            wk = wasteland.week_key(datetime.date.today())
            row = db.execute('SELECT data FROM weekly WHERE week = ?', (wk,)).fetchone()
            if row:
                old = json.loads(row[0])
                db.execute('DELETE FROM weekly WHERE week = ?', (wk,))
                W = self._week(wk)
                W['raid'].update({k: v for k, v in old.get('raid', {}).items() if k in ('boss', 'max', 'race')})
                for k in ('won_ts', 'bounty_paid'):
                    W[k] = old.get(k)
                self._week_save(wk, W)
            self.save.set_meta('world', w)

    def base_price(self, pack):
        if pack == 'scrap_crate':
            return int(self.opts.get('scrap_crate_price', DEFAULT_PRICES['scrap_crate']))
        return int(self.opts.get(pack + '_price', DEFAULT_PRICES[pack]))

    def discount(self):
        """Trading posts: every town you have found takes 2% off packs, up to 20%."""
        if not self.map:
            return 0
        towns = sum(1 for pid in self._found() if (self.map['by_id'].get(pid) or {}).get('kind') == 'town')
        return min(wasteland.TOWN_DISCOUNT_MAX, towns * wasteland.TOWN_DISCOUNT_PCT)

    def price(self, pack):
        return int(round(self.base_price(pack) * (100 - self.discount()) / 100.0))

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
                            pool = [c for c in self.cards['cards'] if c['rarity'] == it.get('rarity') and not c.get('sig')]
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
    def ready_deck(self, leader):
        """A leader's ready-made deck: one of the four, or a boss that has joined you."""
        if leader in self.cards['decks']:
            return self.cards['decks'][leader]
        if leader in self.recruits():
            return self.cards['foes'][leader]['deck']
        return None

    def save_deck(self, leader, cards):
        ready = self.ready_deck(leader)
        if not ready or not isinstance(cards, list):
            raise ValueError('bad deck')
        f = self.by_id[ready[0]]['f']
        owned, counts = self.save.collection(), {}
        for cid in cards:
            c = self.by_id.get(cid)
            if not c or c['f'] != f or c.get('token') or (c.get('sig') and c['sig'] != leader):
                raise ValueError(f'{cid} is not a card for this leader')
            counts[cid] = counts.get(cid, 0) + 1
            have = MAX_COPIES if c.get('sig') else owned.get(cid, 0)  # a leader always has its own signature card
            if counts[cid] > min(MAX_COPIES, have):
                raise ValueError(f'You own {owned.get(cid, 0)} {c["name"]}')
        if len(cards) != len(ready):
            raise ValueError(f'A deck needs exactly {len(ready)} cards')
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
                'discount': self.discount(),
                'free_packs': {p: self.save.meta('free_' + p, 0) for p in PACKS},
                'duel_caps': {'amount': self.opts['duel_win_caps'], 'claimed_today': won_today},
                'skills': {'tree': SKILLS, 'costs': TIER_COST, 'unlocked': unlocked, 'points': self.points(entries),
                           'free_respec': self.save.meta('free_respec_used') != season, 'respec_price': RESPEC_PRICE},
                'mods': self.duel_mods(unlocked, stims),
                'stims': stims,
                'decks': {r[0]: json.loads(r[1]) for r in self.save.db.execute('SELECT leader, cards FROM decks')},
                'mastery': mastery,
                'trophies': self.trophies(entries),
                'recruits': self.recruits(),
                'board': self.board(entries),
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
        self._rescore_missing()
        known = {r[0] for r in self.save.db.execute('SELECT id FROM activities')}
        sports = self.sports()
        rows.sort(key=lambda st: str((st or {}).get('last_changed') or ''))  # oldest first: new ground goes in order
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
            self._score_run(aid, day, name or 'a run', pts, near)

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
                self._check_milestones(today())
                self._check_bounty(wasteland.week_key(datetime.date.today()))
        return {'caps': caps, 'map': self.map_state(sync=False), 'state': self.state()}

    def map_state(self, sync=True):
        if not self.map:
            return {'enabled': False, 'why': 'No map data in this build'}
        with self.lock:
            if sync:
                self.sync_routes()
            unlocked = self.unlocked()
            db = self.save.db
            found = {r[0]: {'ts': r[1], 'how': r[2], 'caps': r[3]}   # places in this world (finds on an old map stay in the save)
                     for r in db.execute('SELECT place_id, ts, how, caps FROM discoveries') if r[0] in self.map['by_id']}
            regions = []
            renown = self.renown()
            beaten = {r[0] for r in db.execute('SELECT region FROM bosses')}
            tried = {int(r[0]) for r in db.execute("SELECT ref FROM fights WHERE kind = 'boss' AND day = ?", (today(),))}
            stones = {}
            for r, pct in db.execute('SELECT region, pct FROM milestones'):
                stones.setdefault(r, []).append(pct)
            for i, r in enumerate(self.map['regions']):
                ids = [p['id'] for p in self.map['place_list'] if p['region'] == i]
                need = wasteland.renown_need(int(r.get('tier', 1)))
                regions.append({'found': sum(1 for x in ids if x in found), 'total': len(ids),
                                'renown': renown[i], 'need': need, 'milestones': sorted(stones.get(i, [])),
                                'boss': {'foe': wasteland.BOSSES[i][0], 'won': i in beaten, 'tried_today': i in tried,
                                         'unlocked': renown[i] >= need,
                                         'reward': wasteland.boss_reward(int(r.get('tier', 1)))}})
            wk = wasteland.week_key(datetime.date.today())
            W = self._week(wk)
            b = W['bounty']
            day = today()
            encounters = [{'id': i, 'lat': la, 'lon': lo, 'region': rg, 'tier': t, 'foe': f, 'caps': c, 'card': cd,
                           'expires': ex}
                          for i, la, lo, rg, t, f, c, cd, ex in db.execute(
                              "SELECT id, lat, lon, region, tier, foe, caps, card, expires FROM encounters "
                              "WHERE status = 'open' ORDER BY id")
                          if ex > day]
            runs = [{'id': a, 'name': n, 'day': d, 'km': k, 'backroad_km': bk, 'new_km': nk, 'caps': c, 'note': note}
                    for a, n, d, k, bk, nk, c, note in db.execute(
                        'SELECT a.id, a.name, a.day, s.km, s.backroad_km, s.new_km, s.caps, s.note FROM run_stats s '
                        'JOIN activities a ON a.id = s.activity_id ORDER BY a.ts DESC LIMIT 6')]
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
                'week': {'key': wk, 'days_left': 7 - (datetime.date.today() - self._monday(wk)).days,
                         'caches': [{'n': c['n'], 'hint': c['hint'], 'r': c['r'], 'region': c['region'],
                                     'found': bool(c.get('found')),
                                     **({'near': c['near'], 'lat': c['lat'], 'lon': c['lon']} if c.get('found') else {})}
                                    for c in W['caches']],
                         'cache_find_m': wasteland.CACHE_FIND_M,
                         'bounty': {'txt': b['txt'], 'target': b['target'], 'caps': b['caps'], 'kind': b['kind'],
                                    'progress': self._bounty_progress(wk, b), 'done': bool(W.get('bounty_paid'))}},
                'raid': self.raid(wk),
                'encounters': encounters,
                'runs': runs,
                'ground_cells': db.execute('SELECT COUNT(*) FROM ground').fetchone()[0],
                'wallet': self.wallet(),
                'scout': self.scout(),
                'trips': [{'id': i, 'day': d, 'km': k, 'poly': pl, 'caps': c, 'note': n}
                          for i, d, k, pl, c, n in db.execute(
                              "SELECT id, day, km, polyline, caps, note FROM trips WHERE kind NOT IN ('old', 'warp') ORDER BY id")],
                'travel': {'on': bool(self.land()), 'max_km': wasteland.TRAVEL_MAX_KM, 'walk_max_km': wasteland.WALK_MAX_KM,
                           'start_m': wasteland.WALK_START_M},
                'discount': self.discount(),
                'total': len(self.map['place_list']),
                'world': {'id': self.map.get('world'), 'name': self.map.get('name'), 'start': self.map.get('start'),
                          'size_m': self.map.get('size_m')},
                'junk': {'smashed': self.smashed()[0], 'today': self.smashed()[1], 'day_max': wasteland.JUNK_DAY_MAX,
                         'grid_m': wasteland.JUNK_GRID_M, 'reach_m': wasteland.JUNK_REACH_M},
            }


    # -- runs off the main roads: new ground, back roads, salvage, caches, encounters ----------------------
    def _ledger_once(self, src, day, kind, caps, items, summary, note=''):
        """Add one ledger item unless one with this src is already there."""
        if any(e['src'] == src for e in self.ledger()):
            return False
        desc = json.dumps({'v': 1, 'date': day, 'kind': kind, 'caps': caps, 'src': src, 'items': items, 'note': note})
        self.ha.add_ledger_item(self.opts['ledger_entity'], summary, day, desc)
        return True

    def _rescore_missing(self):
        """Score runs synced before back roads and new ground existed (oldest first, so new ground is fair)."""
        rows = self.save.db.execute('SELECT id, day, name, polyline FROM activities WHERE id NOT IN '
                                    '(SELECT activity_id FROM run_stats) ORDER BY ts').fetchall()
        for aid, day, name, poly in rows:
            pts = wasteland.decode_polyline(poly)
            near = wasteland.places_near_route(self.map, pts, extra_m=wasteland.NEAR_MISS_M)
            with self.save.db:
                self._score_run(aid, day, name or 'a run', pts, near)

    def _score_run(self, aid, day, name, pts, near):
        db = self.save.db
        if db.execute('SELECT 1 FROM run_stats WHERE activity_id = ?', (aid,)).fetchone():
            return
        seen = {r[0] for r in db.execute('SELECT cell FROM ground')}
        st = wasteland.route_stats(self.real or self.map, pts, seen)
        for c in st['cells']:
            db.execute('INSERT OR IGNORE INTO ground VALUES (?, ?)', (c, aid))
        back, new = wasteland.ground_caps(st)
        caps, items, parts = back + new, [], []
        if back:
            parts.append(f"{st['backroad_km']:.1f} km back roads")
        if new:
            parts.append(f"{st['new_km']:.1f} km new ground")
        d = datetime.date.fromisoformat(day)
        wk, cur = wasteland.week_key(d), wasteland.week_key(datetime.date.today())
        # salvage: a landmark found in an earlier week, passed again
        disc = {r[0]: (r[1], r[2]) for r in db.execute('SELECT place_id, activity_id, ts FROM discoveries')}
        salv = 0
        for pid, dist in sorted(near.items(), key=lambda kv: kv[1]):
            p = self.map['by_id'][pid]
            if (salv < wasteland.LANDMARK_SALVAGE_MAX and p['kind'] in wasteland.LANDMARK_KINDS and pid in disc
                    and disc[pid][0] != aid and dist <= wasteland.RADIUS_M[p['kind']]
                    and wasteland.week_key(datetime.date.fromisoformat(disc[pid][1][:10])) < wk
                    and not db.execute('SELECT 1 FROM landmark_visits WHERE place_id = ? AND week = ?', (pid, wk)).fetchone()):
                db.execute('INSERT INTO landmark_visits VALUES (?, ?)', (pid, wk))
                salv += 1
        if salv:
            caps += salv * wasteland.LANDMARK_SALVAGE_CAPS
            parts.append(f'salvage at {salv} landmark' + ('s' if salv > 1 else ''))
        if wk == cur:
            W = self._week(wk)
            changed = False
            for c in W['caches']:
                if not c.get('found') and wasteland.route_distance(self.map, pts, c) <= wasteland.CACHE_FIND_M:
                    c['found'], c['activity'] = now_iso(), aid
                    caps += wasteland.CACHE_CAPS
                    items.append({'type': 'card', 'id': '', 'rarity': wasteland.roll_rarity(wasteland.CACHE_CARD, self.rng),
                                  'name': f"cache near {c['near']}"})
                    parts.append(f"a cache near {c['near']}")
                    changed = True
            sh = W['raid'].get('stronghold')
            if sh and not W.get('stronghold_ts') and sh in self.map['by_id']:
                if wasteland.route_distance(self.map, pts, self.map['by_id'][sh]) <= wasteland.STRONGHOLD_NEAR_M:
                    W['stronghold_ts'] = now_iso()
                    caps += wasteland.STRONGHOLD_CAPS
                    parts.append(f"stormed {self.map['by_id'][sh]['name']}")
                    changed = True
            if changed:
                self._week_save(wk, W)
        # encounters wait on recent routes, at the most remote point (and halfway, on a long back-roads run)
        expires = d + datetime.timedelta(days=wasteland.ENCOUNTER_DAYS)
        if expires > datetime.date.today() and st['far']:
            # a real run stirs things up in The Ashlands: foes camp a short walk from your scout
            spots = self._world_spots(aid, 2 if st['backroad_km'] >= 3 else 1)
            share = st['backroad_km'] / st['km'] if st['km'] else 0
            for pt in spots:
                r = wasteland.region_of(self.map, pt)
                tier = int(self.map['regions'][r].get('tier', 1))
                foe = self.rng.choice(wasteland.ENCOUNTER_FOES[min(4, max(1, tier))])
                card = (wasteland.roll_rarity((('relic', 10), ('rare', 40), ('salvage', 50)), self.rng)
                        if share >= wasteland.ENCOUNTER_OFFROAD_CARD else None)
                db.execute('INSERT INTO encounters (activity_id, day, lat, lon, region, tier, foe, caps, card, status, expires) '
                           'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                           (aid, day, pt[0], pt[1], r, tier, foe, wasteland.encounter_caps(tier), card, 'open',
                            expires.isoformat()))
            open_ids = [r[0] for r in db.execute("SELECT id FROM encounters WHERE status = 'open' ORDER BY id DESC")]
            for old in open_ids[wasteland.ENCOUNTERS_MAX:]:
                db.execute("UPDATE encounters SET status = 'expired' WHERE id = ?", (old,))
        db.execute('INSERT INTO run_stats VALUES (?, ?, ?, ?, ?, ?)',
                   (aid, st['km'], st['backroad_km'], st['new_km'], caps, '; '.join(parts)))
        if caps:
            self._ledger_once('run:' + aid, day, 'discovery', caps, items,
                              f"+{caps} caps · {name}: " + ', '.join(parts), 'Off the main roads')
        self._check_milestones(day)
        self._check_bounty(wk)

    def _world_spots(self, seed, n, lo=500, hi=2500):
        """n walkable spots lo..hi metres from the scout, the same every time for one seed."""
        g, here = self.land(), tuple(self.scout())
        r = random.Random(f'spots:{seed}')
        out = []
        for _ in range(200):
            if len(out) >= n:
                break
            a, d = r.random() * 2 * 3.141592653589793, lo + r.random() * (hi - lo)
            lat = here[0] + d * math.sin(a) / 110570.0
            lon = here[1] + d * math.cos(a) / (111320.0 * math.cos(math.radians(here[0])))
            if g and not g.effort(lat, lon):
                continue
            if all(wasteland.dist_m((lat, lon), q) > 400 for q in out):
                out.append((round(lat, 6), round(lon, 6)))
        return out

    # -- the km wallet: real km in, The Ashlands out ----------------------------------------------------------
    def land(self):
        return wasteland.terrain(WWW) if self.map else None

    def wallet(self):
        db = self.save.db
        earned = db.execute('SELECT COALESCE(SUM(km), 0) FROM run_stats').fetchone()[0]
        try:  # bonus_km in the App's settings: a hand top-up, on top of real runs
            bonus = max(0.0, float(self.opts.get('bonus_km') or 0))
        except (TypeError, ValueError):
            bonus = 0.0
        earned += bonus
        spent = db.execute("SELECT COALESCE(SUM(km), 0) FROM trips WHERE kind != 'old'").fetchone()[0]
        return {'km': round(max(0.0, earned - spent), 2), 'earned': round(earned, 2), 'spent': round(spent, 2), 'bonus': round(bonus, 2)}

    def scout(self):
        """Where your scout stands: the end of its last walk, else the world's starting town."""
        row = self.save.db.execute("SELECT to_lat, to_lon FROM trips WHERE kind != 'old' ORDER BY id DESC LIMIT 1").fetchone()
        if row:
            return [row[0], row[1]]
        home = self._home()
        if home:
            return [home[0], home[1]]
        r = self.map['regions'][0]
        return [r['lat'], r['lon']]

    def _trip_target(self, body):
        if body.get('place') is not None:
            try:
                p = self.map['by_id'][int(body['place'])]
            except (KeyError, TypeError, ValueError):
                raise ValueError('unknown place')
            return p['lat'], p['lon']
        try:
            lat, lon = float(body['lat']), float(body['lon'])
        except (KeyError, TypeError, ValueError):
            raise ValueError('lat and lon, or place, are needed')
        W_, S_, E_, N_ = self.map['bbox']
        if not (S_ <= lat <= N_ and W_ <= lon <= E_):
            raise ValueError('That is off the map')
        return lat, lon

    def _land(self):
        if not self.map:
            raise ValueError('No map data')
        g = self.land()
        if not g:
            raise ValueError('This build has no open-world map')
        return g

    def _trip_plan(self, body):
        t = self._land().trip(tuple(self.scout()), self._trip_target(body))
        if t['m'] < wasteland.TRAVEL_MIN_KM * 1000:
            raise ValueError('Your scout is already there')
        return self._plan_for(t)

    def _plan_for(self, t):
        """What a walk along t['pts'] costs and passes. km is what it takes from the wallet (woods and marsh
        cost more than they measure); dist_km is how far it is."""
        km = round(t['cost'], 2)
        found = self._found()
        near = wasteland.places_near_route(self.map, t['pts'])
        places = sorted((pid for pid, d in near.items()
                         if pid not in found and d <= wasteland.RADIUS_M[self.map['by_id'][pid]['kind']]),
                        key=lambda pid: near[pid])
        wk = wasteland.week_key(datetime.date.today())
        W = self._week(wk)
        caches = [c for c in W['caches']
                  if not c.get('found') and wasteland.route_distance(self.map, t['pts'], c) <= wasteland.CACHE_FIND_M]
        sh = W['raid'].get('stronghold')
        storm = bool(sh and not W.get('stronghold_ts') and sh in self.map['by_id']
                     and wasteland.route_distance(self.map, t['pts'], self.map['by_id'][sh]) <= wasteland.STRONGHOLD_NEAR_M)
        return {'t': t, 'km': km, 'dist_km': round(t['m'] / 1000, 2), 'places': places, 'caches': caches, 'storm': storm,
                'wk': wk, 'W': W, 'sh': sh}

    def _plan_view(self, P):
        wallet = self.wallet()
        return {'km': P['km'], 'dist_km': P['dist_km'], 'poly': wasteland.encode_polyline(P['t']['pts']),
                'to': list(P['t']['to']), 'wallet': wallet, 'afford': wallet['km'] >= P['km']}
        # what lies on the way stays under the fog: the preview never says

    def travel_preview(self, body):
        with self.lock:
            return self._plan_view(self._trip_plan(body))

    def travel(self, body):
        """Tap to walk: spend wallet km to walk the scout there across country, claiming what the way passes."""
        with self.lock:
            P = self._trip_plan(body)
            wallet = self.wallet()
            if wallet['km'] < P['km']:
                raise ValueError(f"That walk costs {P['km']:.1f} km and your wallet holds {wallet['km']:.1f} km: run more")
            return self._go(P, 'trip')

    def walk(self, body):
        """Joystick: a path the scout walked, as [[lat, lon], ...] from where it stood. The App checks it on the
        land grid and stops it where water blocks the way or the wallet runs dry."""
        try:
            pts = [(float(p[0]), float(p[1])) for p in (body.get('pts') or [])][:4000]
        except (TypeError, ValueError, IndexError):
            raise ValueError('pts must be [[lat, lon], ...]')
        if len(pts) < 2:
            raise ValueError('A walk needs at least two points')
        with self.lock:
            g = self._land()
            here = tuple(self.scout())
            if wasteland.dist_m(here, pts[0]) > wasteland.WALK_START_M:
                raise ValueError('That walk does not start where your scout stands')
            pts[0] = here
            budget = min(self.wallet()['km'], wasteland.WALK_MAX_KM)
            if budget <= 0:
                raise ValueError('Your wallet is empty: run for real to fill it')
            walked, metres, cost = g.walk(pts, budget)
            if metres < 1:
                return {'trip': None, 'map': self.map_state(sync=False), 'state': self.state()}
            P = self._plan_for({'m': metres, 'cost': cost, 'pts': walked, 'to': walked[-1]})
            return self._go(P, 'walk')

    def warp(self, body):
        """Fast travel, free: to a town or beacon you have already found (they are the waypoints)."""
        try:
            p = self.map['by_id'][int(body.get('place'))]
        except (KeyError, TypeError, ValueError):
            raise ValueError('unknown place')
        if p['kind'] not in ('town', 'beacon'):
            raise ValueError('Only towns and beacons are waypoints')
        with self.lock:
            if p['id'] not in self._found():
                raise ValueError(f"Find {p['name']} on foot first")
            here = self.scout()
            with self.save.db:
                self.save.db.execute(
                    'INSERT INTO trips (ts, day, km, polyline, to_lat, to_lon, caps, note, kind) VALUES (?, ?, 0, ?, ?, ?, 0, ?, ?)',
                    (now_iso(), today(), wasteland.encode_polyline([tuple(here), (p['lat'], p['lon'])]), p['lat'], p['lon'],
                     f"warped to {p['name']}", 'warp'))
        return {'map': self.map_state(sync=False), 'state': self.state()}

    def smashed(self):
        """Junk smashed this week, as 'i:j' keys, and Scrap Parts taken from junk today."""
        wk = wasteland.week_key(datetime.date.today())
        keys = json.loads(self.save.meta('junk:' + wk, '[]'))
        return keys, int(self.save.meta('junk_parts:' + today(), 0))

    def smash(self, body):
        """Break a piece of junk next to the scout for Scrap Parts. Each piece once a week."""
        try:
            i, j = int(body['i']), int(body['j'])
            at = (float(body['at'][0]), float(body['at'][1]))
        except (KeyError, TypeError, ValueError, IndexError):
            raise ValueError('i, j and at are needed')
        g = self._land()
        kx, ky = 111320.0 * math.cos(math.radians(g.n0 - (g.n0 - g.s0) / 2)), 110570.0
        J = wasteland.junk_at(i, j, kx, ky, g)
        if not J:
            raise ValueError('Nothing to smash there')
        with self.lock:
            here = tuple(self.scout())
            # the screen walks ahead of the App by a few seconds: allow a short walk not yet sent
            if wasteland.dist_m(at, (J[0], J[1])) > wasteland.JUNK_REACH_M or wasteland.dist_m(here, at) > wasteland.WALK_START_M:
                raise ValueError('Get closer to smash it')
            keys, got = self.smashed()
            key = f'{i}:{j}'
            if key in keys:
                raise ValueError('Already smashed this week')
            kind = J[2]
            parts = wasteland.JUNK_PARTS[wasteland.JUNK_KINDS.index(kind)]
            if 'scrapper' in self.unlocked():
                parts += 1
            parts = max(0, min(parts, wasteland.JUNK_DAY_MAX - got))
            wk = wasteland.week_key(datetime.date.today())
            with self.save.db:
                keys.append(key)
                self.save.set_meta('junk:' + wk, json.dumps(keys))
                self.save.set_meta('junk_parts:' + today(), got + parts)
                if parts:
                    self.save.set_meta('scrap_parts', self.save.meta('scrap_parts', 0) + parts)
        return {'parts': parts, 'kind': kind, 'key': key, 'capped': parts == 0, 'scrap_parts': self.save.meta('scrap_parts', 0)}

    def _go(self, P, kind):
        """Spend the km, move the scout and pay what the way passed. Call holding self.lock."""
        if kind:
            day, t, tok = today(), P['t'], secrets.token_hex(4)
            with self.save.db:
                last = self.save.db.execute("SELECT id, kind, ts, polyline, km FROM trips WHERE kind != 'old' ORDER BY id DESC LIMIT 1").fetchone()
                joined = (kind == 'walk' and last and last[1] == 'walk' and last[2][:10] == day
                          and time.time() - datetime.datetime.fromisoformat(last[2]).timestamp() < 900)
                if joined:  # a joystick session keeps adding to one trail
                    tid = last[0]
                    pts = wasteland.decode_polyline(last[3]) + t['pts'][1:]
                    self.save.db.execute('UPDATE trips SET ts = ?, km = km + ?, polyline = ?, to_lat = ?, to_lon = ? WHERE id = ?',
                                         (now_iso(), P['km'], wasteland.encode_polyline(pts), t['to'][0], t['to'][1], tid))
                else:
                    cur = self.save.db.execute(
                        'INSERT INTO trips (ts, day, km, polyline, to_lat, to_lon, caps, note, kind) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)',
                        (now_iso(), day, P['km'], wasteland.encode_polyline(t['pts']), t['to'][0], t['to'][1], '', kind))
                    tid = cur.lastrowid
                caps, parts = 0, []
                if P['places']:
                    caps += self._pay_finds(P['places'], 'travel', None, f'trip:{tok}', day, 'the road')
                    parts.append(f"{len(P['places'])} place" + ('s' if len(P['places']) > 1 else ''))
                extra, items = 0, []
                W = P['W']
                for c in P['caches']:
                    for wc in W['caches']:
                        if wc['n'] == c['n'] and not wc.get('found'):
                            wc['found'], wc['activity'] = now_iso(), f'trip:{tok}'
                            extra += wasteland.CACHE_CAPS
                            items.append({'type': 'card', 'id': '', 'rarity': wasteland.roll_rarity(wasteland.CACHE_CARD, self.rng),
                                          'name': f"cache near {wc['near']}"})
                            parts.append(f"a cache near {wc['near']}")
                if P['storm']:
                    W['stronghold_ts'] = now_iso()
                    extra += wasteland.STRONGHOLD_CAPS
                    parts.append(f"stormed {self.map['by_id'][P['sh']]['name']}")
                if P['caches'] or P['storm']:
                    self._week_save(P['wk'], W)
                if extra:
                    self._ledger_once(f'trip:{tok}:loot', day, 'discovery', extra, items,
                                      f"+{extra} caps · Scout trip: " + ', '.join(p for p in parts if 'place' not in p))
                    caps += extra
                total = self.save.db.execute('SELECT km FROM trips WHERE id = ?', (tid,)).fetchone()[0]
                note = f"{total:.1f} km" + (': ' + ', '.join(parts) if parts else '')
                self.save.db.execute('UPDATE trips SET caps = caps + ?, note = ? WHERE id = ?', (caps, note, tid))
                self._check_milestones(day)
                self._check_bounty(P['wk'])
        return {'trip': {'id': tid, 'km': P['km'], 'dist_km': P['dist_km'], 'caps': caps, 'note': note,
                         'places': [self.map['by_id'][p]['name'] for p in P['places']], 'to': list(t['to'])},
                'map': self.map_state(sync=False), 'state': self.state()}

    # -- the week: caches, bounty, raid ------------------------------------------------------------------------
    def _salt(self):
        salt = self.save.meta('week_salt')
        if not salt:
            salt = secrets.token_hex(8)
            was = self.save.db.in_transaction
            self.save.set_meta('week_salt', salt)
            if not was:
                self.save.db.commit()
        return salt

    def _race(self, wk):
        """The race-day raid's (date, name) when the race_day option falls in this week."""
        raw = str(self.opts.get('race_day') or '').strip()
        if not raw:
            return None
        try:
            d = datetime.date.fromisoformat(raw[:10])
        except ValueError:
            return None
        return (d.isoformat(), raw[10:].strip() or 'Race day') if wasteland.week_key(d) == wk else None

    def _home(self):
        """Home: the world's starting town (caches, the bounty and the stronghold are placed around it)."""
        p = self.map['by_id'].get(self.map.get('start')) if self.map else None
        if p:
            return p['lat'], p['lon']
        starts = []
        for (poly,) in self.save.db.execute('SELECT polyline FROM activities'):
            pts = wasteland.decode_polyline(poly)
            if pts:
                starts.append(pts[0])
        return wasteland.home_of(starts)

    def _week(self, wk):
        row = self.save.db.execute('SELECT data FROM weekly WHERE week = ?', (wk,)).fetchone()
        if row:
            return json.loads(row[0])
        rng = random.Random(f'{self._salt()}:{wk}')
        home = self._home()
        caches = wasteland.weekly_caches(self.map, home, rng) if home else []
        found = self._found()
        choices = [b for b in wasteland.BOUNTIES if home or b['kind'] != 'pass']
        b = dict(rng.choice(choices))
        if b['kind'] == 'pass':
            cand = [p for p in wasteland.ring_places(self.map, home, (3, 10), kinds=('village',)) if p['id'] not in found]
            if cand:
                p = rng.choice(cand)
                b['place'] = p['id']
                b['txt'] = b['txt'].format(place=p['name'])
            else:
                b = dict(wasteland.BOUNTIES[2])
        b['txt'] = b['txt'].format(t=b['target'])
        race = self._race(wk)
        y, w = int(wk[:4]), int(wk[-2:])
        boss = wasteland.RACE_BOSS if race else wasteland.RAID_BOSSES[w % len(wasteland.RAID_BOSSES)]
        forts = wasteland.ring_places(self.map, home, wasteland.STRONGHOLD_KM, kinds=('fort',)) if home else []
        W = {'caches': caches, 'bounty': b,
             'raid': {'boss': boss, 'max': wasteland.RACE_HP if race else wasteland.RAID_HP,
                      'stronghold': rng.choice(forts)['id'] if forts else None, 'race': race},
             'stronghold_ts': None, 'won_ts': None, 'bounty_paid': False}
        self._week_save(wk, W)
        return W

    def _week_save(self, wk, W):
        """Save the week. Commits on its own unless the caller holds a transaction (then the caller does)."""
        was = self.save.db.in_transaction
        self.save.db.execute('INSERT OR REPLACE INTO weekly VALUES (?, ?)', (wk, json.dumps(W)))
        if not was:
            self.save.db.commit()

    @staticmethod
    def _monday(wk):
        return datetime.date.fromisocalendar(int(wk[:4]), int(wk[-2:]), 1)

    def _in_week(self, day, wk):
        try:
            return wasteland.week_key(datetime.date.fromisoformat(str(day)[:10])) == wk
        except ValueError:
            return False

    def _check_bounty(self, wk):
        if wk != wasteland.week_key(datetime.date.today()):
            return
        W = self._week(wk)
        b = W['bounty']
        prog = self._bounty_progress(wk, b)
        if prog >= b['target'] and not W.get('bounty_paid'):
            if self._ledger_once('bounty:' + wk, today(), 'bounty', b['caps'], [],
                                 f"+{b['caps']} caps · Bounty: {b['txt']}"):
                W['bounty_paid'] = now_iso()
                self._week_save(wk, W)

    def _bounty_progress(self, wk, b):
        db = self.save.db
        runs = db.execute('SELECT a.day, s.backroad_km, s.new_km FROM run_stats s JOIN activities a ON a.id = s.activity_id').fetchall()
        runs = [r for r in runs if self._in_week(r[0], wk)]
        if b['kind'] == 'backroad':
            return round(sum(r[1] for r in runs), 1)
        if b['kind'] == 'newground':
            return round(sum(r[2] for r in runs), 1)
        if b['kind'] == 'pass':
            row = db.execute('SELECT ts FROM discoveries WHERE place_id = ?', (b.get('place'),)).fetchone()
            return 1 if row and self._in_week(row[0], wk) else 0
        return sum(1 for (ts,) in db.execute('SELECT ts FROM discoveries') if self._in_week(ts, wk))

    def _check_milestones(self, day):
        found = self._found()
        for r, reg in enumerate(self.map['regions']):
            ids = [p['id'] for p in self.map['place_list'] if p['region'] == r]
            if not ids:
                continue
            pct = 100.0 * sum(1 for x in ids if x in found) / len(ids)
            for need, caps, rarity in wasteland.MILESTONES:
                if pct >= need and not self.save.db.execute('SELECT 1 FROM milestones WHERE region = ? AND pct = ?',
                                                             (r, need)).fetchone():
                    self.save.db.execute('INSERT INTO milestones VALUES (?, ?, ?)', (r, need, now_iso()))
                    items = [{'type': 'card', 'id': '', 'rarity': rarity}] if rarity else []
                    src = f"region:{self.map['world']}:{r}:{need}" if self.map.get('world') else f'region:{r}:{need}'
                    self._ledger_once(src, day, 'region', caps, items,
                                      f"+{caps} caps · {reg['name']} {need}% explored")

    def renown(self):
        """Per region: places found, 2 for each encounter won, 3 for each cache found."""
        out = [0] * len(self.map['regions'])
        for pid in self._found():
            p = self.map['by_id'].get(pid)
            if p:
                out[p['region']] += 1
        for (r,) in self.save.db.execute("SELECT region FROM encounters WHERE status = 'won'"):
            out[r] += 2
        for (data,) in self.save.db.execute('SELECT data FROM weekly'):
            for c in json.loads(data).get('caches', []):
                if c.get('found'):
                    out[c['region']] += 3
        return out

    def raid(self, wk=None, entries=None):
        """The week's raid: HP left after training hits and duels, its phase, and whether you may fight today."""
        wk = wk or wasteland.week_key(datetime.date.today())
        W = self._week(wk)
        R = W['raid']
        entries = self.ledger() if entries is None else entries
        log, per_day, train, race_hit = [], {}, 0, False
        for e in sorted(entries, key=lambda e: e.get('date') or ''):
            if not self._in_week(e.get('date'), wk):
                continue
            h = wasteland.training_hit(e)
            day = str(e.get('date'))[:10]
            if h and per_day.get(day, 0) < wasteland.RAID_HITS_PER_DAY:
                per_day[day] = per_day.get(day, 0) + 1
                train += h
                log.append({'day': day, 'dmg': h, 'what': e['summary'][:70]})
                if R.get('race') and e.get('kind') == 'event':
                    race_hit = True
        if W.get('stronghold_ts'):
            train += wasteland.RAID_HIT
            log.append({'day': W['stronghold_ts'][:10], 'dmg': wasteland.RAID_HIT, 'what': 'Stormed the stronghold'})
        duel = 0
        for d, dealt in self.save.db.execute("SELECT day, dealt FROM fights WHERE kind = 'raid' AND ref = ? "
                                             "AND status = 'done'", (wk,)):
            duel += dealt
            if dealt:
                log.append({'day': d, 'dmg': dealt, 'what': 'Raid duel'})
        mx = R['max']
        eff_train = max(0, min(train, mx - duel - wasteland.RAID_FLOOR))
        hp = 0 if (W.get('won_ts') or race_hit) else max(1, mx - duel - eff_train)
        tried = bool(self.save.db.execute("SELECT 1 FROM fights WHERE kind = 'raid' AND day = ?", (today(),)).fetchone())
        sh = self.map['by_id'].get(R.get('stronghold')) if R.get('stronghold') else None
        out = {'week': wk, 'boss': R['boss'], 'max': mx, 'hp': hp, 'phase': wasteland.raid_phase(max(hp, 1), mx),
               'race': R.get('race'), 'won': hp == 0, 'tried_today': tried, 'can_fight': hp > 0 and not tried,
               'training': train, 'log': log[-10:],
               'stronghold': ({'id': sh['id'], 'name': sh['name'], 'lat': sh['lat'], 'lon': sh['lon'],
                               'done': bool(W.get('stronghold_ts'))} if sh else None),
               'days_left': 7 - (datetime.date.today() - self._monday(wk)).days}
        if hp == 0 and not W.get('won_ts') and wk == wasteland.week_key(datetime.date.today()):
            self._pay_raid(wk, W, 'race' if race_hit else 'duel')
        return out

    def _pay_raid(self, wk, W, how):
        days_in = (datetime.date.today() - self._monday(wk)).days
        caps = wasteland.raid_chest(days_in)
        items = [{'type': 'card', 'id': '', 'rarity': 'legendary', 'name': f"{W['raid']['boss']} raid chest"}]
        what = W['raid']['race'][1] if how == 'race' and W['raid'].get('race') else 'the raid boss'
        with self.save.db:
            if self._ledger_once('raid:' + wk, today(), 'raid', caps, items, f'+{caps} caps · Raid chest: beat {what}'):
                W['won_ts'] = now_iso()
                self._week_save(wk, W)


    # -- recruits: bosses who join your roster -------------------------------------------------------------
    def recruits(self):
        """Region bosses you have beaten, raid bosses beaten RAID_RECRUIT_WINS times, and The Gauntlet once beaten
        on race day."""
        if not self.map:
            return []
        out = [wasteland.BOSSES[r][0] for (r,) in self.save.db.execute('SELECT region FROM bosses ORDER BY won_ts')
               if r in wasteland.BOSSES]
        wins = self.raid_wins()
        out += [b for b in wasteland.RAID_BOSSES + [wasteland.RACE_BOSS]
                if wins.get(b, 0) >= (1 if b == wasteland.RACE_BOSS else wasteland.RAID_RECRUIT_WINS)]
        return [f for f in out if f in self.cards.get('foes', {})]

    def raid_wins(self):
        wins = {}
        for (data,) in self.save.db.execute('SELECT data FROM weekly'):
            W = json.loads(data)
            if W.get('won_ts'):
                b = W['raid']['boss']
                wins[b] = wins.get(b, 0) + 1
        return wins

    # -- the Today board on the home screen ------------------------------------------------------------------
    def board(self, entries):
        if not self.map or not self.opts.get('activity_entity'):
            return None
        wk = wasteland.week_key(datetime.date.today())
        W = self._week(wk)
        R = self.raid(wk, entries)
        day = today()
        enc = self.save.db.execute("SELECT COUNT(*) FROM encounters WHERE status = 'open' AND expires > ?", (day,)).fetchone()[0]
        b = W['bounty']
        renown = self.renown()
        beaten = {r for (r,) in self.save.db.execute('SELECT region FROM bosses')}
        tried = {int(r) for (r,) in self.save.db.execute("SELECT ref FROM fights WHERE kind = 'boss' AND day = ?", (day,))}
        ready, nxt = [], None
        for i, reg in enumerate(self.map['regions']):
            if i in beaten:
                continue
            need = wasteland.renown_need(int(reg.get('tier', 1)))
            if renown[i] >= need and i not in tried:
                ready.append({'region': i, 'boss': reg['boss']})
            elif renown[i] < need and (nxt is None or need - renown[i] < nxt['left']):
                nxt = {'region': i, 'name': reg['name'], 'renown': renown[i], 'need': need, 'left': need - renown[i]}
        todays = [e for e in entries if str(e.get('date'))[:10] == day]
        trained = [e for e in todays if wasteland.training_hit(e)]
        line = (trained or todays or [None])[-1]
        race = None
        raw = str(self.opts.get('race_day') or '').strip()
        try:
            rd = datetime.date.fromisoformat(raw[:10]) if raw else None
        except ValueError:
            rd = None
        if rd and rd >= datetime.date.today():
            race = {'name': raw[10:].strip() or 'Race day', 'days': (rd - datetime.date.today()).days}
        wins = self.raid_wins()
        return {'raid': {'boss': R['boss'], 'hp': R['hp'], 'max': R['max'], 'won': R['won'], 'can_fight': R['can_fight'],
                         'tried_today': R['tried_today'], 'race': R['race'],
                         'recruit': {'wins': wins.get(R['boss'], 0),
                                     'need': 1 if R['boss'] == wasteland.RACE_BOSS else wasteland.RAID_RECRUIT_WINS}},
                'encounters': enc,
                'caches': {'left': sum(1 for c in W['caches'] if not c.get('found')), 'total': len(W['caches'])},
                'bounty': {'txt': b['txt'], 'progress': self._bounty_progress(wk, b), 'target': b['target'],
                           'done': bool(W.get('bounty_paid'))},
                'bosses_ready': ready, 'next_boss': nxt,
                'today': line['summary'] if line else '',
                'race': race, 'days_left': 7 - (datetime.date.today() - self._monday(wk)).days}

    # -- fights from the map: encounters, region bosses, the raid -------------------------------------------------
    def start_fight(self, kind, ref):
        if not self.map:
            raise ValueError('No map data')
        with self.lock:
            db, day = self.save.db, today()
            if kind == 'encounter':
                row = db.execute("SELECT foe, tier, expires, status FROM encounters WHERE id = ?", (int(ref),)).fetchone()
                if not row or row[3] != 'open' or row[2] <= day:
                    raise ValueError('That encounter has moved on')
                foe, mods = row[0], wasteland.encounter_mods(row[1])
            elif kind == 'boss':
                r = int(ref)
                if r not in wasteland.BOSSES:
                    raise ValueError('unknown region')
                reg = self.map['regions'][r]
                if db.execute('SELECT 1 FROM bosses WHERE region = ?', (r,)).fetchone():
                    raise ValueError(f"{reg['boss']} is already beaten")
                if self.renown()[r] < wasteland.renown_need(reg['tier']):
                    raise ValueError(f"Earn {wasteland.renown_need(reg['tier'])} renown in {reg['name']} first")
                if db.execute("SELECT 1 FROM fights WHERE kind = 'boss' AND ref = ? AND day = ?", (str(r), day)).fetchone():
                    raise ValueError(f"{reg['boss']} has gone to ground: one try a day")
                foe, mods = wasteland.BOSSES[r]
            elif kind == 'raid':
                ref = wasteland.week_key(datetime.date.today())
                st = self.raid(ref)
                if st['won']:
                    raise ValueError('The raid boss is already beaten this week')
                if st['tried_today']:
                    raise ValueError('One raid duel a day')
                foe, mods = st['boss'], wasteland.raid_mods(st['boss'], st['phase'], st['hp'])
            else:
                raise ValueError('unknown fight')
            with db:
                cur = db.execute('INSERT INTO fights (ts, day, kind, ref, foe, mods, status) VALUES (?, ?, ?, ?, ?, ?, ?)',
                                 (now_iso(), day, kind, str(ref), foe, json.dumps(mods), 'started'))
            return {'fight': cur.lastrowid, 'kind': kind, 'foe': foe, 'mods': mods}

    def finish_fight(self, fid, won, dealt=0, leader='', turns=0, cards=None):
        with self.lock:
            db = self.save.db
            row = db.execute('SELECT kind, ref, foe, mods, status FROM fights WHERE id = ?', (int(fid),)).fetchone()
            if not row or row[4] != 'started':
                raise ValueError('That fight is already over')
            kind, ref, foe, mods = row[0], row[1], row[2], json.loads(row[3] or '{}')
            day, caps, msg = today(), 0, ''
            if kind == 'raid':
                before = self.raid(ref)['hp']
                cap = mods.get('hpNow') or before
                dealt = cap if won else max(0, min(int(dealt or 0), cap - 1))
            else:
                dealt = 0
            with db:
                db.execute("UPDATE fights SET status = 'done', dealt = ? WHERE id = ?", (dealt, int(fid)))
                if won and kind == 'encounter':
                    e = db.execute('SELECT caps, card, region FROM encounters WHERE id = ?', (int(ref),)).fetchone()
                    db.execute("UPDATE encounters SET status = 'won' WHERE id = ?", (int(ref),))
                    caps = e[0]
                    items = [{'type': 'card', 'id': '', 'rarity': e[1]}] if e[1] else []
                    self._ledger_once(f'fight:enc:{ref}', day, 'fight', caps, items,
                                      f"+{caps} caps · Beat an encounter in {self.map['regions'][e[2]]['name']}")
                    msg = f'+{caps} CAPS' + (f' and a {e[1]} card' if e[1] else '')
                elif won and kind == 'boss':
                    r = int(ref)
                    reg = self.map['regions'][r]
                    caps, rarity = wasteland.boss_reward(int(reg['tier']))
                    db.execute('INSERT OR IGNORE INTO bosses VALUES (?, ?)', (r, now_iso()))
                    self._ledger_once(f'boss:{r}', day, 'boss', caps,
                                      [{'type': 'card', 'id': '', 'rarity': rarity, 'name': reg['boss']}],
                                      f"+{caps} caps · Beat {reg['boss']}, boss of {reg['name']}")
                    msg = f'+{caps} CAPS and a {rarity} card. {reg["boss"]} joins your leaders'
                elif kind == 'raid':
                    msg = f'{dealt} damage to the raid boss'
                self._record_duel(won, leader, foe, turns, cards, caps)
            if kind == 'raid' and dealt >= before:
                W = self._week(ref)
                self._pay_raid(ref, W, 'duel')
                msg = 'RAID BOSS DOWN: the chest is in the ledger'
                if foe in self.recruits():
                    msg += f". {self.cards['foes'][foe]['name']} joins your leaders"
            return {'caps': caps, 'msg': msg, 'map': self.map_state(sync=False), 'state': self.state()}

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
            pool = [c for c in self.cards['cards'] if not c.get('sig') and (not spec['faction'] or c['f'] == faction)]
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
                self._record_duel(won, leader, rival, turns, cards, paid)
        return {'caps': paid, 'state': self.state()}

    def _record_duel(self, won, leader, rival, turns, cards, paid):
        """The duel row, mastery XP for the cards played, and one match off each active Stim."""
        self.save.db.execute('INSERT INTO duels (ts, day, won, leader, rival, turns, caps) VALUES (?, ?, ?, ?, ?, ?, ?)',
                             (now_iso(), today(), 1 if won else 0, leader, rival, turns, paid))
        for cid, n in (cards or {}).items():
            if cid in self.by_id:
                try:
                    n = max(0, min(20, int(n)))
                except (TypeError, ValueError):
                    continue
                self.save.db.execute('INSERT INTO mastery VALUES (?, ?) ON CONFLICT(card_id) '
                                     'DO UPDATE SET xp = xp + excluded.xp', (cid, n))
        self.save.db.execute('UPDATE active_stims SET matches = matches - 1 WHERE matches > 0')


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
                '/api/travel/preview': lambda: app.travel_preview(body),
                '/api/travel': lambda: app.travel(body),
                '/api/walk': lambda: app.walk(body),
                '/api/warp': lambda: app.warp(body),
                '/api/smash': lambda: app.smash(body),
                '/api/fight/start': lambda: app.start_fight(str(body.get('kind')), body.get('ref')),
                '/api/fight/end': lambda: app.finish_fight(body.get('fight'), bool(body.get('won')), body.get('dealt') or 0,
                                                           str(body.get('leader', ''))[:20], int(body.get('turns') or 0),
                                                           body.get('cards') if isinstance(body.get('cards'), dict) else None),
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
                  map_data=wasteland.load_map(WWW), real_data=wasteland.load_real(WWW))
    srv = ThreadingHTTPServer(('0.0.0.0', PORT), make_handler(app))
    print('Ashfall listening on %d' % PORT, flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
