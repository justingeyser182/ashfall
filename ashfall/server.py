# PROTOTYPE - NOT FOR PRODUCTION
"""Ashfall App server: serves the duel through Home Assistant ingress and keeps the player save.

The ledger (a Home Assistant to-do list) is the only source of earned caps; this server reads it and
never edits or removes items. It adds one item for the first duel win each day. Spending, the card
collection and the pity counters live in a SQLite save in /data.

Python standard library only.
"""
import datetime
import json
import os
import secrets
import sqlite3
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
DEFAULT_OPTIONS = {'ledger_entity': 'todo.ashfall_ledger', 'duel_win_caps': 20, 'scrap_crate_price': 150}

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
                    'kind': d.get('kind', ''), 'caps': caps, 'src': d.get('src', ''), 'items': d.get('items') or []})
    return out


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
    """The two calls the App makes to Home Assistant, through the Supervisor's Core API proxy."""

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

    def ledger_items(self, entity):
        res = self._post('/services/todo/get_items?return_response', {'entity_id': entity})
        return ((res or {}).get('service_response') or {}).get(entity, {}).get('items', [])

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
def roll_crate(pool, owned, rare_drought, legendary_drought, rng):
    """Pick CRATE_SIZE cards from one faction's pool, applying the two pity counters.

    pool: list of card dicts ({id, rarity}) for the chosen faction. owned: {card_id: qty}.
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
        # rarity below, else above. Duplicates only once the whole faction is full.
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

    slots = [pick_rarity() for _ in range(CRATE_SIZE)]
    if legendary_drought >= LEGENDARY_PITY and 'legendary' not in slots:
        slots[-1] = 'legendary'
    if rare_drought >= RARE_PITY and not any(RARITIES.index(r) >= 2 for r in slots):
        slots[-2 if slots[-1] == 'legendary' else -1] = 'rare'
    chosen = [pick(r, prefer_unowned=(r == 'legendary')) for r in slots]
    got = [c['rarity'] for c in chosen]
    return ([c['id'] for c in chosen], any(RARITIES.index(r) >= 2 for r in got), 'legendary' in got)


# ---- the App ----------------------------------------------------------------------------------------
class Ashfall:
    def __init__(self, ha, save, cards, options, rng=None):
        self.ha, self.save, self.cards, self.opts = ha, save, cards, options
        self.by_id = {c['id']: c for c in cards['cards']}
        self.rng = rng or secrets.SystemRandom()
        self.lock = threading.Lock()

    def ledger(self):
        return parse_ledger(self.ha.ledger_items(self.opts['ledger_entity']))

    def state(self):
        entries = self.ledger()
        earned = sum(e['caps'] for e in entries)
        spent = self.save.spent()
        day = today()
        won_today = (any(e['src'] == 'duel:' + day for e in entries) or
                     bool(self.save.db.execute('SELECT 1 FROM duels WHERE day = ? AND caps > 0', (day,)).fetchone()))
        return {
            'balance': earned - spent, 'earned': earned, 'spent': spent,
            'collection': self.save.collection(),
            'scrap_parts': self.save.meta('scrap_parts', 0),
            'packs_opened': self.save.meta('packs_opened', 0),
            'pity': {'rare_in': max(1, RARE_PITY + 1 - self.save.meta('rare_drought', 0)),
                     'legendary_in': max(1, LEGENDARY_PITY + 1 - self.save.meta('legendary_drought', 0))},
            'prices': {'scrap_crate': self.opts['scrap_crate_price']},
            'duel_caps': {'amount': self.opts['duel_win_caps'], 'claimed_today': won_today},
            'recent': [{'date': e['date'], 'summary': e['summary'], 'caps': e['caps']}
                       for e in sorted(entries, key=lambda e: e['date'] or '', reverse=True)[:8]],
        }

    def open_crate(self, faction):
        if faction not in ('RR', 'VR'):
            raise ValueError('faction must be RR or VR')
        price = self.opts['scrap_crate_price']
        with self.lock:
            st = self.state()
            if st['balance'] < price:
                raise ValueError(f"Not enough caps: {st['balance']} of {price}")
            pool = [c for c in self.cards['cards'] if c['f'] == faction]
            owned = self.save.collection()
            ids, rare_hit, leg_hit = roll_crate(pool, dict(owned), self.save.meta('rare_drought', 0),
                                                self.save.meta('legendary_drought', 0), self.rng)
            result, parts = [], 0
            with self.save.db:
                for cid in ids:
                    have = owned.get(cid, 0)
                    card = self.by_id[cid]
                    if have >= MAX_COPIES:
                        p = int(SCRAP_PARTS[card['rarity']] * CRATE_PARTS_BONUS)
                        parts += p
                        result.append({'id': cid, 'rarity': card['rarity'], 'new': False, 'scrap': p})
                    else:
                        owned[cid] = have + 1
                        self.save.db.execute('INSERT OR REPLACE INTO collection VALUES (?, ?)', (cid, have + 1))
                        result.append({'id': cid, 'rarity': card['rarity'], 'new': have == 0, 'scrap': 0})
                self.save.set_meta('scrap_parts', self.save.meta('scrap_parts', 0) + parts)
                self.save.set_meta('rare_drought', 0 if rare_hit else self.save.meta('rare_drought', 0) + 1)
                self.save.set_meta('legendary_drought', 0 if leg_hit else self.save.meta('legendary_drought', 0) + 1)
                self.save.set_meta('packs_opened', self.save.meta('packs_opened', 0) + 1)
                self.save.db.execute('INSERT INTO spends (ts, kind, caps, detail) VALUES (?, ?, ?, ?)',
                                     (now_iso(), 'scrap_crate', price, json.dumps({'faction': faction, 'cards': ids})))
        return {'cards': result, 'scrap_parts': parts, 'state': self.state()}

    def duel_result(self, won, leader=None, rival=None, turns=None):
        """Record a duel. The first win each day adds one ledger item; returns the caps paid."""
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
        return {'caps': paid, 'state': self.state()}


def make_handler(app, www=WWW):
    root = os.path.realpath(www)

    class Handler(BaseHTTPRequestHandler):
        server_version = 'Ashfall/0.1'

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
            if path == '/api/crate':
                return self._api(lambda: app.open_crate(body.get('faction')))
            if path == '/api/duel':
                return self._api(lambda: app.duel_result(bool(body.get('won')), str(body.get('leader', ''))[:20],
                                                         str(body.get('rival', ''))[:20], int(body.get('turns') or 0)))
            self.send_error(404)

    return Handler


def main():
    cards = load_cards()
    os.makedirs(DATA, exist_ok=True)
    app = Ashfall(HomeAssistant(), Save(os.path.join(DATA, 'ashfall.db'), cards), cards, load_options())
    srv = ThreadingHTTPServer(('0.0.0.0', PORT), make_handler(app))
    print('Ashfall listening on %d' % PORT, flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
