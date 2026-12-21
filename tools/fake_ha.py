# PROTOTYPE - NOT FOR PRODUCTION
"""A stand-in for the Supervisor's Core API, for running the App on a laptop.

python3 tools/fake_ha.py 8123 &
ASHFALL_DEV=1 ASHFALL_DATA=/tmp/ashfall ASHFALL_HA_API=http://127.0.0.1:8123/api python3 ashfall/server.py
then open http://127.0.0.1:8099
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


def entry(caps, src, kind, date, summary):
    return {'uid': src, 'summary': summary, 'status': 'needs_action', 'due': date,
            'description': json.dumps({'v': 1, 'date': date, 'kind': kind, 'caps': caps, 'src': src, 'items': []})}


def drop(src, date, summary, items):
    return {'uid': src, 'summary': summary, 'status': 'needs_action', 'due': date,
            'description': json.dumps({'v': 1, 'date': date, 'kind': 'gym-drop', 'caps': 0, 'src': src, 'items': items})}


STATES = {
    'input_number.ashfall_points_endurance': '30',
    'input_number.ashfall_points_strength': '15',
    'input_number.ashfall_points_recovery': '5',
    'input_datetime.ashfall_season_end': '2027-01-21',
}

ITEMS = [
    entry(120, 'demo:1', 'session', '2026-12-18', '+120 caps · Easy run as planned'),
    entry(150, 'demo:2', 'session', '2026-12-19', '+150 caps · Threshold intervals as planned'),
    entry(0, 'demo:3', 'rested', '2026-12-20', 'Short sleep: training caps -50% today'),
    entry(75, 'demo:4', 'badge', '2026-12-20', '+75 caps · Badge: Week one done'),
    entry(160, 'demo:5', 'session', '2026-12-21', '+160 caps · HYROX simulation as planned'),
    drop('demo:6', '2026-12-21', 'Gym drop: Power Stim, Pump Gyms', [
        {'type': 'stim', 'id': 'power-stim', 'qty': 1},
        {'type': 'card', 'id': 'venue:pump-gyms', 'name': 'Pump Gyms', 'rarity': 'rare'}]),
    drop('demo:7', '2026-12-21', 'HYROX finish: free Hoard', [{'type': 'pack', 'id': 'hoard'}]),
]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, out):
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        ent = self.path.rsplit('/', 1)[-1]
        if self.path.startswith('/api/states/') and ent in STATES:
            self._json({'entity_id': ent, 'state': STATES[ent], 'attributes': {}})
        else:
            self.send_error(404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
        if self.path.startswith('/api/services/todo/get_items'):
            out = {'changed_states': [], 'service_response': {body['entity_id']: {'items': ITEMS}}}
        elif self.path.startswith('/api/services/todo/add_item'):
            ITEMS.append({'uid': 'added%d' % len(ITEMS), 'summary': body['item'], 'status': 'needs_action',
                          'due': body.get('due_date'), 'description': body.get('description', '')})
            out = []
        else:
            self.send_error(404)
            return
        self._json(out)


if __name__ == '__main__':
    HTTPServer(('127.0.0.1', int(sys.argv[1] if len(sys.argv) > 1 else 8123)), H).serve_forever()
