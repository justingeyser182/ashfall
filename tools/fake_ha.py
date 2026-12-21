# PROTOTYPE - NOT FOR PRODUCTION
"""A stand-in for the Supervisor's Core API, for running the App on a laptop.

python3 tools/fake_ha.py 8123 &
mkdir -p /tmp/ashfall && echo '{"activity_entity": "sensor.demo_recent_activity",
  "tracker_entity": "device_tracker.demo_phone"}' > /tmp/ashfall/options.json
ASHFALL_DEV=1 ASHFALL_DATA=/tmp/ashfall ASHFALL_HA_API=http://127.0.0.1:8123/api python3 ashfall/server.py
then open http://127.0.0.1:8099
"""
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'ashfall'))
import wasteland  # noqa: E402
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

def run(aid, name, when, pts):
    return {'entity_id': 'sensor.demo_recent_activity', 'state': name, 'last_changed': when,
            'attributes': {'activity_id': aid, 'sport_type': 'Run', 'polyline': wasteland.encode_polyline(pts)}}


# Synthetic runs (not anyone's real route): a loop through the middle of Norwich, and one out to the east.
NORWICH_LOOP = [(52.6300, 1.2820), (52.6290, 1.2965), (52.6262, 1.3072), (52.6225, 1.3091), (52.6205, 1.3240),
                (52.6170, 1.3150), (52.6121, 1.3186), (52.6180, 1.2950), (52.6300, 1.2820)]
EAST_RUN = [(52.6262, 1.3072), (52.6300, 1.3300), (52.6333, 1.3500), (52.6280, 1.3800), (52.6200, 1.4000)]
ENTITIES = {
    'sensor.demo_recent_activity': run('9001', 'Evening Run', (_dt.date.today()).isoformat() + 'T07:05:00+00:00', EAST_RUN),
    'device_tracker.demo_phone': {'entity_id': 'device_tracker.demo_phone', 'state': 'away',
                                  'attributes': {'latitude': 52.6319, 'longitude': 1.3013, 'gps_accuracy': 15}},
}
HISTORY = [run('9000', 'Morning Run', (_dt.date.today() - _dt.timedelta(days=2)).isoformat() + 'T07:30:00+00:00', NORWICH_LOOP)]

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
        ent = self.path.split('?')[0].rsplit('/', 1)[-1]
        if self.path.startswith('/api/states/') and ent in ENTITIES:
            self._json(ENTITIES[ent])
        elif self.path.startswith('/api/states/') and ent in STATES:
            self._json({'entity_id': ent, 'state': STATES[ent], 'attributes': {}})
        elif self.path.startswith('/api/history/period/'):
            self._json([HISTORY + [ENTITIES['sensor.demo_recent_activity']]])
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
        elif self.path.startswith('/api/services/'):
            out = []
        else:
            self.send_error(404)
            return
        self._json(out)


if __name__ == '__main__':
    HTTPServer(('127.0.0.1', int(sys.argv[1] if len(sys.argv) > 1 else 8123)), H).serve_forever()
