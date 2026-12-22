# PROTOTYPE - NOT FOR PRODUCTION
"""Unit tests for the Ashfall App server. Run: python3 -m unittest discover tests"""
import datetime
import json
import math
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'ashfall'))
import server  # noqa: E402
import wasteland  # noqa: E402

CARDS = server.load_cards(os.path.join(os.path.dirname(__file__), '..', 'ashfall', 'www'))


def item(caps, src, kind='session', date='2026-12-20', uid=None):
    return {'uid': uid or src, 'summary': f'+{caps} caps', 'status': 'needs_action', 'due': date,
            'description': json.dumps({'v': 1, 'date': date, 'kind': kind, 'caps': caps, 'src': src, 'items': []})}


class FakeHA:
    def __init__(self, items, helpers=None):
        self.items = list(items)
        self.added = []
        self.helpers = helpers or {}
        self.entities, self.past, self.calls, self.fail_writes = {}, [], [], False

    def state(self, entity):
        if entity not in self.helpers:
            raise KeyError(entity)
        return self.helpers[entity]

    def ledger_items(self, entity):
        return list(self.items)

    def entity(self, entity):
        if entity not in self.entities:
            raise KeyError(entity)
        return self.entities[entity]

    def history(self, entity, start):
        return list(self.past)

    def call(self, domain, service, data):
        self.calls.append((domain, service, data))

    def add_ledger_item(self, entity, summary, due, description):
        if self.fail_writes:
            raise OSError('Home Assistant is down')
        self.added.append((entity, summary, due, description))
        self.items.append({'uid': 'new%d' % len(self.added), 'summary': summary, 'due': due, 'description': description})


MAP = wasteland.load_map(os.path.join(os.path.dirname(__file__), '..', 'ashfall', 'www'))


def make_app(items, seed=1, helpers=None, **opts):
    tmp = tempfile.mkdtemp()
    o = dict(server.DEFAULT_OPTIONS, **opts)
    return server.Ashfall(FakeHA(items, helpers), server.Save(os.path.join(tmp, 's.db'), CARDS), CARDS, o,
                          rng=random.Random(seed), map_data=MAP)


def run(aid, pts, sport='Run', when='2026-12-20T14:35:18+00:00'):
    return {'state': 'Afternoon Run', 'last_changed': when,
            'attributes': {'activity_id': aid, 'sport_type': sport, 'polyline': wasteland.encode_polyline(pts)}}


# A village in The Ashlands near the starting town, out on open ground. Tests feed "runs" through world
# coordinates to drive the find, cache and ledger machinery the same way walks do.
_start = MAP['by_id'][MAP['start']]
_vill = sorted((p for p in MAP['place_list'] if p['kind'] == 'village' and not p['hidden']),
               key=lambda p: wasteland.dist_m((p['lat'], p['lon']), (_start['lat'], _start['lon'])))[0]
SWARDESTON = (_vill['lat'], _vill['lon'])
VILLAGE = _vill['name']
FAR_TOWN = max((p for p in MAP['place_list'] if p['kind'] == 'town'),
               key=lambda p: wasteland.dist_m((p['lat'], p['lon']), (_start['lat'], _start['lon'])))


def drop(src, items, caps=0, kind='gym-drop', uid=None):
    return {'uid': uid or src, 'summary': 'drop', 'due': '2026-12-21',
            'description': json.dumps({'v': 1, 'date': '2026-12-21', 'kind': kind, 'caps': caps, 'src': src, 'items': items})}


def points(e=0, s=0, r=0):
    return {'input_number.ashfall_points_endurance': str(e), 'input_number.ashfall_points_strength': str(s),
            'input_number.ashfall_points_recovery': str(r), 'input_datetime.ashfall_season_end': '2027-01-21'}


class LedgerTests(unittest.TestCase):
    def test_parse_skips_non_v1_items(self):
        items = [item(100, 'a'), {'uid': 'x', 'summary': 'hand-written', 'description': 'not json'},
                 {'uid': 'y', 'summary': 'old', 'description': json.dumps({'v': 2, 'caps': 999})},
                 {'uid': 'z', 'summary': 'none'}]
        self.assertEqual([e['caps'] for e in server.parse_ledger(items)], [100])

    def test_zero_cap_entries_count_as_zero(self):
        app = make_app([item(750, 'race', 'event'), item(0, 'sleep', 'rested'), item(-0, 'gym', 'gym-drop')])
        self.assertEqual(app.state()['balance'], 750)


class SaveTests(unittest.TestCase):
    def test_new_save_owns_every_starter_deck(self):
        owned = make_app([]).state()['collection']
        for deck in CARDS['decks'].values():
            for cid in set(deck):
                self.assertGreaterEqual(owned.get(cid, 0), deck.count(cid), cid)


class CrateTests(unittest.TestCase):
    def test_crate_costs_price_and_adds_cards(self):
        app = make_app([item(400, 'a')])
        before = sum(app.state()['collection'].values())
        res = app.open_crate('RR')
        self.assertEqual(len(res['cards']), server.CRATE_SIZE)
        self.assertEqual(res['state']['balance'], 250)
        added = sum(1 for c in res['cards'] if c['scrap'] == 0)
        self.assertEqual(sum(res['state']['collection'].values()), before + added)
        self.assertTrue(all(CARDS['cards'][[c['id'] for c in CARDS['cards']].index(x['id'])]['f'] == 'RR' for x in res['cards']))

    def test_cannot_overspend(self):
        app = make_app([item(149, 'a')])
        with self.assertRaises(ValueError):
            app.open_crate('VR')
        self.assertEqual(app.state()['spent'], 0)

    def test_bad_faction_refused(self):
        with self.assertRaises(ValueError):
            make_app([item(999, 'a')]).open_crate('XX')

    def test_copies_past_two_become_scrap_parts(self):
        app = make_app([item(150 * 40, 'a')])
        for _ in range(40):
            app.open_crate('VR')
        st = app.state()
        self.assertTrue(all(q <= server.MAX_COPIES for q in st['collection'].values()))
        self.assertGreater(st['scrap_parts'], 0)

    def test_rare_pity_on_fifth_pack(self):
        pool = [c for c in CARDS['cards'] if c['f'] == 'RR']

        class AlwaysScrap(random.Random):
            def random(self):
                return 0.99
        ids, rare_hit, _ = server.roll_crate(pool, {}, server.RARE_PITY, 0, AlwaysScrap(3))
        self.assertTrue(rare_hit)
        ids, rare_hit, _ = server.roll_crate(pool, {}, server.RARE_PITY - 1, 0, AlwaysScrap(3))
        self.assertFalse(rare_hit)

    def test_legendary_pity_prefers_unowned(self):
        pool = [c for c in CARDS['cards'] if c['f'] == 'VR']
        ids, _, leg = server.roll_crate(pool, {'colossus': 0}, 0, server.LEGENDARY_PITY, random.Random(5))
        self.assertTrue(leg)
        self.assertIn('colossus', ids)

    def test_fill_first_gives_cards_you_can_use(self):
        app = make_app([item(150, 'a')])
        res = app.open_crate('RR')
        self.assertTrue(all(c['scrap'] == 0 for c in res['cards']), res['cards'])

    def test_full_collection_gives_scrap(self):
        app = make_app([item(150 * 30, 'a')])
        for _ in range(30):
            app.open_crate('RR')
        rr = [c['id'] for c in CARDS['cards'] if c['f'] == 'RR' and not c.get('sig')]
        self.assertTrue(all(app.state()['collection'].get(i) == server.MAX_COPIES for i in rr))
        sigs = [c['id'] for c in CARDS['cards'] if c.get('sig')]
        self.assertFalse(any(app.state()['collection'].get(i) for i in sigs))  # signature cards never drop

    def test_pity_counters_persist_and_reset(self):
        app = make_app([item(150 * 30, 'a')])
        for _ in range(30):
            app.open_crate('RR')
            self.assertLessEqual(app.save.meta('rare_drought'), server.RARE_PITY)
            self.assertLessEqual(app.save.meta('legendary_drought'), server.LEGENDARY_PITY)


class DuelTests(unittest.TestCase):
    def test_first_win_each_day_pays_once(self):
        app = make_app([])
        self.assertEqual(app.duel_result(True, 'kett', 'hale', 7)['caps'], 20)
        self.assertEqual(app.duel_result(True, 'kett', 'hale', 7)['caps'], 0)
        self.assertEqual(len(app.ha.added), 1)
        d = json.loads(app.ha.added[0][3])
        self.assertEqual((d['v'], d['kind'], d['caps'], d['src']), (1, 'duel', 20, 'duel:' + server.today()))
        self.assertEqual(app.state()['balance'], 20)
        self.assertTrue(app.state()['duel_caps']['claimed_today'])

    def test_loss_pays_nothing(self):
        app = make_app([])
        self.assertEqual(app.duel_result(False, 'kett', 'hale', 7)['caps'], 0)
        self.assertEqual(app.ha.added, [])

    def test_existing_ledger_claim_blocks_payment(self):
        app = make_app([item(20, 'duel:' + server.today(), 'duel', server.today())])
        self.assertEqual(app.duel_result(True, 'ilse', 'sato', 5)['caps'], 0)

    def test_zero_option_turns_duel_caps_off(self):
        app = make_app([], duel_win_caps=0)
        self.assertEqual(app.duel_result(True, 'ilse', 'sato', 5)['caps'], 0)
        self.assertEqual(app.ha.added, [])


RANK = {r: i for i, r in enumerate(server.RARITIES)}


class PackTests(unittest.TestCase):
    def test_rare_cache_holds_three_rare_or_better(self):
        for seed in range(20):
            app = make_app([item(900, 'a')], seed=seed)
            res = app.open_pack('rare_cache')
            self.assertEqual(len(res['cards']), 5)
            self.assertGreaterEqual(sum(RANK[c['rarity']] >= 2 for c in res['cards']), 3, res['cards'])
            self.assertEqual(res['state']['balance'], 0)

    def test_hoard_holds_ten_cards_and_a_legendary(self):
        app = make_app([item(5000, 'a')])
        res = app.open_pack('hoard')
        self.assertEqual(len(res['cards']), 10)
        self.assertIn('legendary', [c['rarity'] for c in res['cards']])
        self.assertGreaterEqual(sum(RANK[c['rarity']] >= 2 for c in res['cards']), 4)

    def test_free_hoard_from_the_ledger(self):
        app = make_app([drop('race:manchester', [{'type': 'pack', 'id': 'hoard'}], caps=0, kind='event')])
        self.assertEqual(app.state()['free_packs']['hoard'], 1)
        res = app.open_pack('hoard')
        self.assertTrue(res['free'])
        self.assertEqual(res['state']['balance'], 0)
        self.assertEqual(res['state']['free_packs']['hoard'], 0)
        with self.assertRaises(ValueError):
            app.open_pack('hoard')

    def test_scrapper_raises_parts(self):
        plain, scrapper = make_app([item(150 * 30, 'a')], seed=2), make_app([item(150 * 30, 'a')], seed=2,
                                                                               helpers=points(r=5))
        scrapper.unlock('scrapper')
        for _ in range(30):
            plain.open_crate('RR')
            scrapper.open_crate('RR')
        self.assertGreater(scrapper.state()['scrap_parts'], plain.state()['scrap_parts'])


class RefundTests(unittest.TestCase):
    def test_refund_keeps_cards_and_restores_balance(self):
        app = make_app([item(500, 'a')])
        app.open_crate('RR')
        cards = sum(app.state()['collection'].values())
        st = app.refund_spending()
        self.assertEqual((st['balance'], st['spent'], sum(st['collection'].values())), (500, 0, cards))
        with self.assertRaises(ValueError):
            app.refund_spending()
        self.assertEqual(app.open_crate('VR')['state']['balance'], 350)


class DropTests(unittest.TestCase):
    def test_drops_are_claimed_once(self):
        app = make_app([drop('gym:1', [{'type': 'stim', 'id': 'endurance-stim', 'qty': 1},
                                       {'type': 'scrap', 'qty': 20},
                                       {'type': 'card', 'id': 'buzzsaw'},
                                       {'type': 'card', 'id': 'venue:pump', 'name': 'Pump Gyms', 'rarity': 'rare'}])])
        for _ in range(3):
            st = app.state()
        self.assertEqual(st['stims']['endurance']['have'], 1)
        self.assertEqual(st['scrap_parts'], 20)
        self.assertEqual(st['collection'].get('buzzsaw'), 1)
        self.assertEqual([t['name'] for t in st['trophies']], ['Pump Gyms'])
        self.assertEqual(sum(st['collection'].values()), sum(make_app([]).state()['collection'].values()) + 2)

    def test_rarity_card_drop_grants_a_library_card(self):
        app = make_app([drop('gym:2', [{'type': 'card', 'rarity': 'rare', 'id': ''}])])
        before = sum(make_app([]).state()['collection'].values())
        self.assertEqual(sum(app.state()['collection'].values()), before + 1)


class SkillTests(unittest.TestCase):
    def test_points_come_from_the_helpers(self):
        st = make_app([], helpers=points(e=12, s=5)).state()['skills']['points']
        self.assertEqual((st['endurance']['free'], st['strength']['free'], st['recovery']['free']), (12, 5, 0))

    def test_unlock_rules(self):
        app = make_app([], helpers=points(s=40))
        with self.assertRaises(ValueError):
            app.unlock('drill')  # tier 2 needs a tier 1 node
        app.unlock('hardened')
        app.unlock('drill')
        app.unlock('iron_will')
        self.assertEqual(app.state()['skills']['points']['strength']['free'], 5)
        with self.assertRaises(ValueError):
            app.unlock('hardened')
        mods = app.state()['mods']
        self.assertTrue(mods['hardened'] and mods['drill'] and mods['ironWill'])

    def test_not_enough_points(self):
        app = make_app([], helpers=points(e=4))
        with self.assertRaises(ValueError):
            app.unlock('scouts_eye')

    def test_missing_helpers_mean_zero_points(self):
        self.assertEqual(make_app([]).state()['skills']['points']['strength']['free'], 0)

    def test_respec_free_once_a_season_then_costs_caps(self):
        app = make_app([item(200, 'a')], helpers=points(s=10))
        app.unlock('hardened')
        st = app.respec()
        self.assertEqual((st['skills']['unlocked'], st['balance']), ([], 200))
        app.unlock('hardened')
        st = app.respec()
        self.assertEqual(st['balance'], 200 - server.RESPEC_PRICE)
        app.unlock('hardened')
        with self.assertRaises(ValueError):
            app.respec()  # 50 caps left


def tagged(src, kind, pts, date='2026-12-21', summary='session'):
    return {'uid': src, 'summary': summary, 'due': date,
            'description': json.dumps({'v': 1, 'date': date, 'kind': kind, 'caps': 10, 'src': src, 'items': [], 'points': pts})}


class LedgerPointsTests(unittest.TestCase):
    def test_points_from_tagged_items(self):
        items = [tagged('s1', 'session', {'endurance': 2}), tagged('s2', 'session', {'strength': 1}),
                 tagged('r1', 'rest', {'recovery': 1}), tagged('x', 'session', {'endurance': 99, 'bogus': 3})]
        self.assertEqual(server.ledger_points(server.parse_ledger(items)), {'endurance': 7, 'strength': 1, 'recovery': 1})

    def test_well_rested_capped_at_three_a_week(self):
        days = ['2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17', '2026-12-21']  # Mon-Thu, then next Mon
        items = [tagged('w' + d, 'rested', {'recovery': 1}, date=d) for d in days]
        self.assertEqual(server.ledger_points(server.parse_ledger(items))['recovery'], 4)

    def test_event_finish_bonus_without_tags(self):
        hyrox = {'uid': 'e', 'summary': '+750 caps · HYROX race London', 'due': '2026-12-05',
                 'description': json.dumps({'v': 1, 'date': '2026-12-05', 'kind': 'event', 'caps': 750,
                                            'src': 'strava:1:event', 'items': []})}
        race = {'uid': 'r', 'summary': '+300 caps · Norwich half', 'due': '2026-12-06',
                'description': json.dumps({'v': 1, 'date': '2026-12-06', 'kind': 'event', 'caps': 300,
                                           'src': 'strava:2:event', 'items': []})}
        self.assertEqual(server.ledger_points(server.parse_ledger([hyrox, race])), {'endurance': 3, 'strength': 3, 'recovery': 0})

    def test_app_uses_ledger_points_and_raises_helpers(self):
        app = make_app([tagged('s1', 'session', {'strength': 5}), tagged('s2', 'session', {'strength': 2})])
        st = app.state()['skills']['points']
        self.assertEqual(st['strength']['earned'], 7)
        self.assertIn(('input_number', 'set_value', {'entity_id': 'input_number.ashfall_points_strength', 'value': 7}),
                      app.ha.calls)
        app.unlock('hardened')
        self.assertEqual(app.state()['skills']['points']['strength']['free'], 2)

    def test_a_higher_helper_still_counts(self):
        app = make_app([tagged('s1', 'session', {'strength': 2})], helpers=points(s=9))
        self.assertEqual(app.state()['skills']['points']['strength']['earned'], 9)
        self.assertFalse([c for c in app.ha.calls if c[2].get('entity_id') == 'input_number.ashfall_points_strength'])


class StimTests(unittest.TestCase):
    def test_use_stim_lasts_one_match(self):
        app = make_app([drop('gym:1', [{'type': 'stim', 'id': 'power-stim', 'qty': 2}])])
        st = app.use_stim('power')
        self.assertEqual(st['stims']['power'], {'have': 1, 'active': 1})
        self.assertTrue(st['mods']['stims']['power'])
        with self.assertRaises(ValueError):
            app.use_stim('power')
        st = app.duel_result(False, 'kett', 'hale', 5)['state']
        self.assertEqual(st['stims']['power']['active'], 0)
        self.assertNotIn('power', st['mods']['stims'])

    def test_long_haul_adds_two_matches_to_endurance(self):
        app = make_app([drop('gym:1', [{'type': 'stim', 'id': 'endurance-stim'}])], helpers=points(e=35))
        for s in ('scouts_eye', 'fleet_foot', 'long_haul'):
            app.unlock(s)
        self.assertEqual(app.use_stim('endurance')['stims']['endurance']['active'], 3)

    def test_no_stim_no_use(self):
        with self.assertRaises(ValueError):
            make_app([]).use_stim('speed')


class DeckAndMasteryTests(unittest.TestCase):
    def test_saved_deck_round_trips(self):
        app = make_app([])
        st = app.save_deck('kett', CARDS['decks']['kett'])
        self.assertEqual(st['decks']['kett'], CARDS['decks']['kett'])

    def test_deck_must_be_owned_and_right_faction(self):
        app = make_app([])
        deck = list(CARDS['decks']['kett'])
        deck[0] = 'pauldrons'  # not owned at start
        with self.assertRaises(ValueError):
            app.save_deck('kett', deck)
        deck[0] = 'cadet'  # other faction
        with self.assertRaises(ValueError):
            app.save_deck('kett', deck)
        with self.assertRaises(ValueError):
            app.save_deck('kett', CARDS['decks']['kett'][:-1])

    def test_mastery_counts_plays(self):
        app = make_app([])
        app.duel_result(True, 'kett', 'hale', 7, {'runt': 3, 'raider': 1, 'nonsense': 9})
        st = app.duel_result(False, 'kett', 'hale', 7, {'runt': 3})['state']
        self.assertEqual(st['mastery']['runt']['xp'], 6)
        self.assertEqual(st['mastery']['runt']['level'], 1)
        self.assertNotIn('nonsense', st['mastery'])


class MapTests(unittest.TestCase):
    def app(self, **kw):
        a = make_app([], activity_entity='sensor.run', tracker_entity='device_tracker.phone', **kw)
        a.ha.entities['sensor.run'] = {'state': 'unknown', 'attributes': {}}
        return a

    def through(self, lat, lon):
        return [(lat, lon - 0.01), (lat, lon), (lat, lon + 0.01)]

    def test_polyline_round_trip_and_google_example(self):
        self.assertEqual(wasteland.decode_polyline('_p~iF~ps|U_ulLnnqC_mqNvxq`@'),
                         [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])
        pts = [(52.5, 1.4), (52.51234, 1.41111)]
        self.assertEqual(wasteland.decode_polyline(wasteland.encode_polyline(pts)), pts)

    def test_a_run_finds_places_once_and_pays_through_the_ledger(self):
        app = self.app()
        app.ha.entities['sensor.run'] = run('111', self.through(*SWARDESTON))
        st = app.map_state()
        name = {p['id']: p['name'] for p in MAP['place_list']}
        self.assertIn(VILLAGE, [name[int(i)] for i in st['found']])
        finds = [x for x in app.ha.added if json.loads(x[3])['src'].startswith('map:')]
        self.assertEqual(len(finds), 1)
        desc = json.loads(finds[0][3])
        self.assertEqual(desc['src'], 'map:111')
        self.assertEqual(desc['caps'], sum(f['caps'] for f in st['found'].values()))
        self.assertEqual(st['routes'][0]['id'], '111')
        bal = app.state()['balance']
        self.assertEqual(bal, sum(json.loads(x[3])['caps'] for x in app.ha.added))
        n = len(app.ha.added)
        app.sync_routes(force=True)  # the same activity again pays nothing
        self.assertEqual(len(app.ha.added), n)
        self.assertEqual(app.ha.calls[-1][2]['value'], len(st['found']))

    def test_backfill_reads_history_once_and_skips_rides(self):
        app = self.app()
        app.ha.past = [run('1', self.through(*SWARDESTON)), run('2', self.through(52.9, 1.1), sport='Ride')]
        st = app.map_state()
        self.assertEqual([r['id'] for r in st['routes']], ['1'])
        app.ha.past = [run('3', self.through(52.9, 1.1))]
        app.sync_routes(force=True)
        self.assertEqual(len(app.map_state(sync=False)['routes']), 1)

    def test_failed_ledger_write_is_retried(self):
        app = self.app()
        app.ha.entities['sensor.run'] = run('5', self.through(*SWARDESTON))
        app.ha.fail_writes = True
        with self.assertRaises(OSError):
            app.sync_routes(force=True)
        self.assertEqual(app.map_state(sync=False)['found'], {})
        app.ha.fail_writes = False
        app.sync_routes(force=True)
        self.assertTrue(app.map_state(sync=False)['found'])

    def test_near_miss_can_be_claimed(self):
        app = self.app()
        lat, lon = SWARDESTON
        app.ha.entities['sensor.run'] = run('7', self.through(lat + 0.0032, lon))  # about 350 m north
        st = app.map_state()
        sw = [p['id'] for p in MAP['place_list'] if p['name'] == VILLAGE][0]
        self.assertNotIn(sw, st['found'])
        self.assertIn(sw, st['near'])
        res = app.claim(sw)
        self.assertIn(sw, res['map']['found'])
        self.assertEqual(res['map']['found'][sw]['how'], 'near-miss')
        with self.assertRaises(ValueError):
            app.claim(sw)

    def test_claim_by_phone(self):
        app = self.app()
        sw = [p for p in MAP['place_list'] if p['name'] == VILLAGE][0]
        app.ha.entities['device_tracker.phone'] = {'attributes': {'latitude': 52.0, 'longitude': 1.0, 'gps_accuracy': 10}}
        with self.assertRaisesRegex(ValueError, 'km from ' + VILLAGE):
            app.claim(sw['id'])
        app.ha.entities['device_tracker.phone'] = {'attributes': {'latitude': sw['lat'] + 0.001, 'longitude': sw['lon'],
                                                                 'gps_accuracy': 12}}
        self.assertEqual(app.claim(sw['id'])['map']['found'][sw['id']]['how'], 'phone')

    def test_landmark_gives_a_card_and_pathfinder_caps(self):
        castle = [p for p in MAP['place_list'] if p['kind'] == 'fort' and not p['hidden']][0]
        plain, pf = wasteland.reward_for(castle, False, random.Random(1)), wasteland.reward_for(castle, True, random.Random(1))
        self.assertEqual(pf[0] - plain[0], wasteland.PATHFINDER_CAPS)
        self.assertEqual(plain[1][0]['type'], 'card')
        hidden = dict(castle, hidden='relic')
        self.assertEqual(wasteland.reward_for(hidden, False, random.Random(1))[1][0]['rarity'], 'relic')

    def test_scouts_eye_widens_the_fog_reveal(self):
        app = self.app(**{})
        base = app.map_state()['fog_m']
        app.ha.helpers.update(points(e=5))
        app.unlock('scouts_eye')
        self.assertGreater(app.map_state()['fog_m'], base)

    def test_map_off_without_an_activity_sensor(self):
        self.assertFalse(make_app([]).map_state()['enabled'])


TODAY = datetime.date.today()
WEEK = wasteland.week_key(TODAY)


def recent_run(aid, pts):
    return run(aid, pts, when=TODAY.isoformat() + 'T08:00:00+00:00')


def srcs(app, prefix):
    return [json.loads(x[3]) for x in app.ha.added if json.loads(x[3])['src'].startswith(prefix)]


class QuestTests(unittest.TestCase):
    """Back roads, new ground, caches, encounters, bounties, bosses, raids and milestones."""
    def app(self, **kw):
        a = make_app([], activity_entity='sensor.run', **kw)
        a.ha.entities['sensor.run'] = {'state': 'unknown', 'attributes': {}}
        return a

    def through(self, lat, lon, span=0.03):
        return [(lat, lon - span + i * span / 10) for i in range(21)]

    def go(self, app, aid, pts):
        app.ha.entities['sensor.run'] = recent_run(aid, pts)
        app.sync_routes(force=True)
        return app.map_state(sync=False)

    def test_new_ground_pays_once_and_back_roads_are_capped(self):
        app = self.app()
        st = self.go(app, 'a', self.through(*SWARDESTON))
        r = st['runs'][0]
        self.assertGreater(r['new_km'], 3)
        item = srcs(app, 'run:a')[0]
        b, n = wasteland.ground_caps({'backroad_km': r['backroad_km'], 'new_km': r['new_km']})
        self.assertEqual(item['caps'], b + n)
        self.assertLessEqual(b, wasteland.BACKROAD_CAP)
        self.assertLessEqual(n, wasteland.NEW_GROUND_CAP)
        st = self.go(app, 'b', self.through(*SWARDESTON))  # the same route again: no new ground
        self.assertEqual(next(r for r in st['runs'] if r['id'] == 'b')['new_km'], 0)

    def test_encounter_spawns_on_a_recent_run_and_pays_one_win(self):
        app = self.app()
        st = self.go(app, 'a', self.through(*SWARDESTON))
        self.assertTrue(st['encounters'])
        enc = st['encounters'][0]
        f = app.start_fight('encounter', enc['id'])
        self.assertIn(f['foe'], sum(wasteland.ENCOUNTER_FOES.values(), []))
        res = app.finish_fight(f['fight'], True, leader='kett', turns=6, cards={'runt': 2})
        self.assertEqual(res['caps'], enc['caps'])
        self.assertEqual(len(srcs(app, f"fight:enc:{enc['id']}")), 1)
        self.assertEqual(res['state']['mastery']['runt']['xp'], 2)
        with self.assertRaises(ValueError):
            app.finish_fight(f['fight'], True)
        with self.assertRaises(ValueError):
            app.start_fight('encounter', enc['id'])
        self.assertEqual(app.renown()[enc['region']], 2 + sum(1 for pid in app._found()
                                                              if MAP['by_id'][pid]['region'] == enc['region']))

    def test_old_runs_spawn_no_encounters(self):
        app = self.app()
        app.ha.entities['sensor.run'] = run('old', self.through(*SWARDESTON), when='2026-01-02T08:00:00+00:00')
        self.assertEqual(app.map_state()['encounters'], [])

    def test_a_cache_on_the_route_is_found(self):
        app = self.app()
        self.go(app, 'a', self.through(52.9, 1.1, 0.005))  # sets home
        W = app._week(WEEK)
        lat, lon = SWARDESTON
        W['caches'] = [{'n': 0, 'lat': lat, 'lon': lon, 'near': VILLAGE, 'region': 0, 'hint': [lat, lon], 'r': 400}]
        app._week_save(WEEK, W)
        st = self.go(app, 'b', self.through(*SWARDESTON))
        self.assertTrue(st['week']['caches'][0]['found'])
        item = srcs(app, 'run:b')[0]
        self.assertTrue(any(i['type'] == 'card' for i in item['items']))
        self.assertIn('cache near ' + VILLAGE, item['note'] + app.ha.added[-1][1] + json.dumps(item))

    def test_raid_training_hits_stop_short_and_a_duel_lands_the_blow(self):
        day = TODAY.isoformat()
        items = [item(30, f's{i}', kind='session', date=day, uid=f'u{i}') for i in range(12)]
        app = make_app(items, activity_entity='sensor.run')
        app.ha.entities['sensor.run'] = {'state': 'unknown', 'attributes': {}}
        r = app.raid()
        self.assertEqual(r['training'], wasteland.RAID_HIT * wasteland.RAID_HITS_PER_DAY)  # two a day
        self.assertEqual(r['hp'], r['max'] - r['training'])
        W = app._week(WEEK)
        W['raid']['max'] = 60  # a nearly beaten boss: training can't finish it
        app._week_save(WEEK, W)
        r = app.raid()
        self.assertEqual(r['hp'], wasteland.RAID_FLOOR)
        self.assertEqual(r['phase'], 3)
        f = app.start_fight('raid', None)
        self.assertEqual(f['mods']['hpNow'], wasteland.RAID_FLOOR)
        self.assertTrue(f['mods'].get('ironWill'))
        res = app.finish_fight(f['fight'], True, leader='kett')
        self.assertIn('RAID BOSS DOWN', res['msg'])
        self.assertTrue(res['map']['raid']['won'])
        self.assertEqual(len(srcs(app, 'raid:' + WEEK)), 1)
        with self.assertRaises(ValueError):
            app.start_fight('raid', None)

    def test_raid_duel_lost_still_hurts_and_only_one_a_day(self):
        app = make_app([], activity_entity='sensor.run')
        app.ha.entities['sensor.run'] = {'state': 'unknown', 'attributes': {}}
        f = app.start_fight('raid', None)
        app.finish_fight(f['fight'], False, dealt=12)
        self.assertEqual(app.raid()['hp'], wasteland.RAID_HP - 12)
        with self.assertRaises(ValueError):
            app.start_fight('raid', None)

    def test_race_day_raid_falls_to_the_race(self):
        day = TODAY.isoformat()
        app = make_app([item(750, 'race', kind='event', date=day)], activity_entity='sensor.run',
                       race_day=day + ' HYROX Test Pro')
        app.ha.entities['sensor.run'] = {'state': 'unknown', 'attributes': {}}
        r = app.raid()
        self.assertEqual(r['boss'], wasteland.RACE_BOSS)
        self.assertTrue(r['won'])
        self.assertIn('HYROX Test Pro', srcs(app, 'raid:')[0]['note'] + app.ha.added[-1][1])

    def test_places_bounty_pays_when_met(self):
        app = self.app()
        W = app._week(WEEK)
        W['bounty'] = dict(wasteland.BOUNTIES[2], txt='Find 1 new places', target=1)
        app._week_save(WEEK, W)
        st = self.go(app, 'a', self.through(*SWARDESTON))
        self.assertTrue(st['week']['bounty']['done'])
        self.assertEqual(len(srcs(app, 'bounty:' + WEEK)), 1)

    def test_boss_locked_until_renown_then_one_try_a_day(self):
        app = self.app()
        with self.assertRaises(ValueError):
            app.start_fight('boss', 0)
        ids = [p['id'] for p in MAP['place_list'] if p['region'] == 0][:20]
        with app.save.db:
            for pid in ids:
                app.save.db.execute('INSERT INTO discoveries VALUES (?, ?, ?, ?, ?)', (pid, server.now_iso(), 'test', None, 0))
        f = app.start_fight('boss', 0)
        self.assertEqual(f['foe'], wasteland.BOSSES[0][0])
        app.finish_fight(f['fight'], False)
        with self.assertRaises(ValueError):
            app.start_fight('boss', 0)

    def test_region_milestone_and_town_discount(self):
        app = self.app()
        price = app.price('scrap_crate')
        r0 = [p for p in MAP['place_list'] if p['region'] == 0]
        towns = [p['id'] for p in r0 if p['kind'] == 'town'][:2]
        need = int(len(r0) * 0.1) + 1
        ids = towns + [p['id'] for p in r0 if p['kind'] != 'town'][:need]
        with app.save.db:
            for pid in ids:
                app.save.db.execute('INSERT INTO discoveries VALUES (?, ?, ?, ?, ?)', (pid, server.now_iso(), 'test', None, 0))
            app._check_milestones(TODAY.isoformat())
        self.assertEqual(len(srcs(app, f"region:{MAP['world']}:0:10")), 1)
        self.assertEqual(app.discount(), 2 * len(towns))
        self.assertLess(app.price('scrap_crate'), price)


class SignatureTests(unittest.TestCase):
    def test_signature_cards_only_for_their_leader(self):
        app = make_app([])
        bad = list(CARDS['decks']['kett'][:18]) + ['shuckwhelp', 'shuckwhelp']
        with self.assertRaises(ValueError):
            app.save_deck('kett', bad)

    def test_every_boss_deck_is_its_own(self):
        seen = set()
        for fid, f in CARDS['foes'].items():
            if not f['recruit']:
                continue
            key = tuple(sorted(f['deck']))
            self.assertNotIn(key, seen, fid)
            seen.add(key)
            self.assertEqual(len(f['deck']), 20, fid)


class RecruitTests(unittest.TestCase):
    def app(self):
        a = make_app([], activity_entity='sensor.run')
        a.ha.entities['sensor.run'] = {'state': 'unknown', 'attributes': {}}
        return a

    def unlock(self, app, region):
        ids = [p['id'] for p in MAP['place_list'] if p['region'] == region][:40]
        with app.save.db:
            for pid in ids:
                app.save.db.execute('INSERT INTO discoveries VALUES (?, ?, ?, ?, ?)', (pid, server.now_iso(), 'test', None, 0))

    def test_a_beaten_region_boss_joins_and_takes_a_deck(self):
        app = self.app()
        self.unlock(app, 0)
        self.assertEqual(app.state()['board']['bosses_ready'][0]['boss'], MAP['regions'][0]['boss'])
        boss = wasteland.BOSSES[0][0]
        with self.assertRaises(ValueError):  # not yours yet
            app.save_deck(boss, CARDS['foes'][boss]['deck'])
        f = app.start_fight('boss', 0)
        res = app.finish_fight(f['fight'], True, leader='kett')
        self.assertIn('joins your leaders', res['msg'])
        self.assertEqual(res['state']['recruits'], [boss])
        self.assertEqual(res['state']['board']['bosses_ready'], [])
        deck = list(CARDS['foes'][boss]['deck'])
        owned = app.save.collection()
        deck = [c for c in deck if owned.get(c)] or deck
        with app.save.db:  # own every card in the ready-made deck
            for cid in set(CARDS['foes'][boss]['deck']):
                app.save.db.execute('INSERT OR REPLACE INTO collection VALUES (?, ?)', (cid, 2))
        st = app.save_deck(boss, CARDS['foes'][boss]['deck'])
        self.assertIn(boss, st['decks'])

    def test_raid_boss_joins_after_three_wins_and_the_gauntlet_after_one(self):
        app = self.app()
        boss = wasteland.RAID_BOSSES[0]
        for i, wk in enumerate(['2026-W40', '2026-W41']):
            app._week_save(wk, {'caches': [], 'bounty': {}, 'raid': {'boss': boss, 'max': 200, 'race': None},
                                'won_ts': '2026-10-01T00:00:00+00:00'})
        self.assertNotIn(boss, app.recruits())
        app._week_save('2026-W42', {'caches': [], 'bounty': {}, 'raid': {'boss': boss, 'max': 200, 'race': None},
                                    'won_ts': '2026-10-08T00:00:00+00:00'})
        self.assertIn(boss, app.recruits())
        app._week_save('2027-W03', {'caches': [], 'bounty': {}, 'raid': {'boss': wasteland.RACE_BOSS, 'max': 300,
                                    'race': ['2027-01-21', 'Race']}, 'won_ts': '2027-01-21T12:00:00+00:00'})
        self.assertIn(wasteland.RACE_BOSS, app.recruits())

    def test_board_shows_the_day(self):
        day = TODAY.isoformat()
        app = make_app([item(30, 's1', kind='session', date=day, uid='u1')], activity_entity='sensor.run',
                       race_day=(TODAY + datetime.timedelta(days=10)).isoformat() + ' Test Race')
        app.ha.entities['sensor.run'] = {'state': 'unknown', 'attributes': {}}
        b = app.state()['board']
        self.assertEqual(b['raid']['hp'], b['raid']['max'] - wasteland.RAID_HIT)
        self.assertEqual(b['race'], {'name': 'Test Race', 'days': 10})
        self.assertTrue(b['today'])
        self.assertEqual(b['next_boss']['region'], 0)
        self.assertIsNone(make_app([]).state()['board'])


class CardsJsonTests(unittest.TestCase):
    def test_cards_json_matches_cards_js(self):
        import subprocess
        root = os.path.join(os.path.dirname(__file__), '..')
        js = ("global.window={};require('./ashfall/www/cards.js');const D=window.ASHFALL_DATA;"
              "console.log(JSON.stringify({ids:D.cards.map(c=>c.id+':'+c.rarity),decks:D.decks}))")
        try:
            out = json.loads(subprocess.run(['node', '-e', js], cwd=root, capture_output=True, check=True, text=True).stdout)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('node not available')
        self.assertEqual(out['ids'], [c['id'] + ':' + c['rarity'] for c in CARDS['cards']],
                         'cards.json is stale: run node tools/export_cards.js')
        self.assertEqual(out['decks'], CARDS['decks'])

    def test_every_foe_the_server_sends_exists(self):
        import subprocess
        root = os.path.join(os.path.dirname(__file__), '..')
        js = ("global.window={};require('./ashfall/www/cards.js');const D=window.ASHFALL_DATA;"
              "console.log(JSON.stringify({foes:D.foes.map(f=>f.id),cards:D.cards.map(c=>c.id)}))")
        try:
            out = json.loads(subprocess.run(['node', '-e', js], cwd=root, capture_output=True, check=True, text=True).stdout)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('node not available')
        sent = set(sum(wasteland.ENCOUNTER_FOES.values(), [])) | {f for f, _ in wasteland.BOSSES.values()}
        sent |= set(wasteland.RAID_BOSSES) | {wasteland.RACE_BOSS}
        self.assertEqual(sent - set(out['foes']), set())
        minions = {c for _, m in wasteland.BOSSES.values() for c in m.get('startBoard', [])}
        minions |= set(wasteland.RAID_MINIONS.values()) | set(wasteland.encounter_mods(4).get('startBoard', []))
        self.assertEqual(minions - set(out['cards']), set())
        self.assertEqual(len(wasteland.BOSSES), len(MAP['regions']))


if __name__ == '__main__':
    unittest.main()


LAND = wasteland.terrain(os.path.join(os.path.dirname(__file__), '..', 'ashfall', 'www'))


@unittest.skipUnless(LAND, 'no land grid in this checkout')
class TravelTests(unittest.TestCase):
    """The km wallet: real run km in, scout walks across the open world out."""
    def app(self):
        a = make_app([], activity_entity='sensor.run')
        a.ha.entities['sensor.run'] = {'state': 'unknown', 'attributes': {}}
        return a

    def ran(self, app, aid='a', lat=SWARDESTON[0], lon=SWARDESTON[1], span=0.03):
        app.ha.entities['sensor.run'] = recent_run(aid, [(lat, lon - span + i * span / 10) for i in range(21)])
        app.sync_routes(force=True)
        return app.map_state(sync=False)

    def target(self, st, lo=3000, hi=6000):
        here = tuple(st['scout'])
        for p in sorted(MAP['place_list'], key=lambda p: wasteland.dist_m(here, (p['lat'], p['lon']))):
            d = wasteland.dist_m(here, (p['lat'], p['lon']))
            if lo < d < hi and str(p['id']) not in {str(k) for k in st['found']} and p['kind'] == 'village':
                return p
        self.fail('no village in range')

    def test_wallet_is_run_km_and_an_empty_wallet_cannot_travel(self):
        app = self.app()
        st = app.map_state(sync=False)
        self.assertEqual(st['wallet']['km'], 0)
        self.assertTrue(st['travel']['on'])
        with self.assertRaisesRegex(ValueError, 'run more'):
            app.travel({'place': FAR_TOWN['id']})
        st = self.ran(app)
        self.assertAlmostEqual(st['wallet']['km'], st['runs'][0]['km'], places=1)
        self.assertGreater(st['wallet']['km'], 3)

    def test_a_tap_walk_spends_km_moves_the_scout_and_claims_places(self):
        app = self.app()
        st = self.ran(app)
        st = self.ran(app, 'b', SWARDESTON[0] + 0.004)  # more km in the wallet
        p = self.target(st)
        pre = app.travel_preview({'place': p['id']})
        self.assertGreater(pre['dist_km'], wasteland.dist_m(tuple(st['scout']), (p['lat'], p['lon'])) / 1000 * 0.85)
        self.assertGreaterEqual(pre['km'], pre['dist_km'] * 0.99)  # woods and marsh cost more than they measure
        self.assertNotIn('places', pre)  # the fog keeps what is on the way secret
        self.assertNotIn('caches', pre)
        self.assertEqual(app.map_state(sync=False)['wallet'], st['wallet'])  # a preview costs nothing
        if not pre['afford']:
            self.skipTest('the nearest village is further than two test runs')
        cells = app.save.db.execute('SELECT COUNT(*) FROM ground').fetchone()[0]
        r = app.travel({'place': p['id']})
        m = r['map']
        self.assertAlmostEqual(m['wallet']['km'], st['wallet']['km'] - pre['km'], places=1)
        self.assertLess(wasteland.dist_m(tuple(m['scout']), (p['lat'], p['lon'])), wasteland.TRAVEL_SNAP_M + 60)
        self.assertEqual(m['found'][p['id']]['how'], 'travel')
        self.assertEqual(len(m['trips']), 1)
        item = [json.loads(x[3]) for x in app.ha.added if json.loads(x[3])['src'].startswith('trip:')]
        self.assertEqual(sum(i['caps'] for i in item), r['trip']['caps'])
        # trips are not runs: no new ground, no run stats
        self.assertEqual(app.save.db.execute('SELECT COUNT(*) FROM ground').fetchone()[0], cells)
        self.assertEqual(len(m['runs']), 2)
        with self.assertRaisesRegex(ValueError, 'already there'):
            app.travel_preview({'place': p['id']})

    def test_bad_targets_are_refused(self):
        app = self.app()
        self.ran(app)
        for body, msg in (({'lat': 40, 'lon': 1}, 'off the map'), ({'place': 1}, 'unknown place'), ({}, 'needed')):
            with self.assertRaisesRegex(ValueError, msg):
                app.travel_preview(body)

    def test_bonus_km_setting_tops_up_the_wallet(self):
        app = self.app()
        self.ran(app)
        before = app.wallet()
        app.opts['bonus_km'] = 30
        after = app.wallet()
        self.assertAlmostEqual(after['km'], before['km'] + 30, places=2)
        self.assertEqual(after['bonus'], 30)
        app.opts['bonus_km'] = 'junk'
        self.assertAlmostEqual(app.wallet()['km'], before['km'], places=2)

    def test_joystick_walk_pays_finds_and_joins_one_trail(self):
        app = self.app()
        st = self.ran(app)
        st = self.ran(app, 'b', SWARDESTON[0] + 0.004)
        p = self.target(st, 1500, 6000)
        here = tuple(st['scout'])
        path = [here] + [(here[0] + (p['lat'] - here[0]) * k / 20, here[1] + (p['lon'] - here[1]) * k / 20) for k in range(1, 21)]
        half = path[:11]
        r1 = app.walk({'pts': half})
        if r1['trip'] is None or wasteland.dist_m(tuple(r1['map']['scout']), half[-1]) > 60:
            self.skipTest('water on the straight line in this test data')
        r2 = app.walk({'pts': [tuple(r1['map']['scout'])] + path[11:]})
        m = r2['map']
        self.assertEqual(len(m['trips']), 1)  # one joystick session, one trail
        self.assertAlmostEqual(m['wallet']['spent'], r1['trip']['km'] + r2['trip']['km'], places=1)
        if wasteland.dist_m(tuple(m['scout']), (p['lat'], p['lon'])) < 200:
            self.assertEqual(m['found'][p['id']]['how'], 'travel')

    def test_a_walk_must_start_at_the_scout_and_stops_at_water_and_an_empty_wallet(self):
        app = self.app()
        st = self.ran(app)
        here = tuple(st['scout'])
        with self.assertRaisesRegex(ValueError, 'does not start'):
            app.walk({'pts': [(here[0] + 0.05, here[1]), (here[0] + 0.06, here[1])]})
        g = LAND
        s0 = (_start['lat'], _start['lon'])
        walked, metres, cost = g.walk([s0, (s0[0], MAP['bbox'][2] + 0.02)])  # due east, out to sea: stops at the shore
        self.assertLess(walked[-1][1], MAP['bbox'][2])
        self.assertGreater(metres, 100)
        walked, metres, cost = g.walk([s0, (s0[0], s0[1] - 0.03)], budget_km=1.0)  # the budget stops a walk
        self.assertLessEqual(cost, 1.0 + 1e-6)
        self.assertLess(metres, 1000.1)

    def test_tap_walks_go_round_deep_water(self):
        g = LAND
        W_, S_, E_, N_ = MAP['bbox']
        self.assertEqual(g.at(N_ - 0.001, W_ + 0.001), wasteland.SEA)  # the corners are open sea
        s0 = (_start['lat'], _start['lon'])
        straight = wasteland.dist_m(s0, SWARDESTON)
        t = g.trip(s0, SWARDESTON)  # the starting town to the nearest village
        self.assertTrue(straight * 0.9 < t['m'] < straight * 3 + 500)
        for a, b in zip(t['pts'], t['pts'][1:]):
            self.assertIsNotNone(g._line(g._cell(a), g._cell(b)))
        with self.assertRaisesRegex(ValueError, 'open water'):
            g.trip(s0, (N_ - 0.001, W_ + 0.001))


@unittest.skipUnless(MAP.get('world'), 'no world in this checkout')
class WorldTests(unittest.TestCase):
    """The Ashlands: a made-up world the wallet walks you around, with waypoints and junk to smash."""
    def app(self, **kw):
        app = make_app([], **dict({'activity_entity': 'sensor.run', 'bonus_km': 20}, **kw))
        return app

    def test_the_scout_starts_in_the_starting_town_and_real_runs_find_nothing_there(self):
        app = self.app()
        st = app.map_state(sync=False)
        self.assertEqual(st['world']['id'], MAP['world'])
        self.assertLess(wasteland.dist_m(tuple(st['scout']), (_start['lat'], _start['lon'])), 1)
        app.ha.entities['sensor.run'] = run('real', [(52.6, 1.25), (52.62, 1.27)])  # a run in Norfolk
        app.sync_routes(force=True)
        st = app.map_state(sync=False)
        self.assertEqual(st['found'], {})
        self.assertGreater(st['wallet']['earned'], 20)  # but it fills the wallet

    def test_a_real_run_sets_an_encounter_near_the_scout_in_the_world(self):
        app = self.app()
        app.ha.entities['sensor.run'] = recent_run('r1', [(52.6, 1.25 + i * 0.003) for i in range(30)])
        app.sync_routes(force=True)
        st = app.map_state(sync=False)
        self.assertTrue(st['encounters'])
        for e in st['encounters']:
            d = wasteland.dist_m((e['lat'], e['lon']), tuple(st['scout']))
            self.assertTrue(400 < d < 2600, d)

    def test_warp_only_to_found_waypoints(self):
        app = self.app()
        town = FAR_TOWN
        with self.assertRaisesRegex(ValueError, 'on foot first'):
            app.warp({'place': town['id']})
        with app.save.db:
            app.save.db.execute('INSERT INTO discoveries VALUES (?, ?, ?, ?, ?)', (town['id'], server.now_iso(), 'test', None, 0))
        before = app.wallet()['km']
        st = app.warp({'place': town['id']})['map']
        self.assertLess(wasteland.dist_m(tuple(st['scout']), (town['lat'], town['lon'])), 1)
        self.assertEqual(st['wallet']['km'], before)  # free
        with self.assertRaisesRegex(ValueError, 'waypoints'):
            app.warp({'place': SWARDESTON and _vill['id']})

    def test_smash_junk_next_to_the_scout_once_a_week(self):
        app = self.app()
        g = LAND
        kx, ky = 111320.0 * math.cos(math.radians(g.n0 - (g.n0 - g.s0) / 2)), 110570.0
        here = tuple(app.scout())
        i0 = int((here[1] - g.w0) * kx / wasteland.JUNK_GRID_M)
        j0 = int((g.n0 - here[0]) * ky / wasteland.JUNK_GRID_M)
        near = None
        for r in range(1, 4):
            for i in range(i0 - r, i0 + r + 1):
                for j in range(j0 - r, j0 + r + 1):
                    J = wasteland.junk_at(i, j, kx, ky, g)
                    if J and wasteland.dist_m(here, J[:2]) < wasteland.WALK_START_M:
                        near = (i, j, J)
                        break
                if near:
                    break
            if near:
                break
        self.assertTrue(near, 'no junk near the start')
        i, j, J = near
        parts0 = app.save.meta('scrap_parts', 0)
        r = app.smash({'i': i, 'j': j, 'at': [J[0], J[1]]})
        self.assertGreater(r['parts'], 0)
        self.assertEqual(app.save.meta('scrap_parts', 0), parts0 + r['parts'])
        with self.assertRaisesRegex(ValueError, 'Already'):
            app.smash({'i': i, 'j': j, 'at': [J[0], J[1]]})
        with self.assertRaisesRegex(ValueError, 'closer'):
            app.smash({'i': i, 'j': j, 'at': [J[0] + 0.01, J[1]]})

    def test_moving_to_the_world_refunds_old_map_trips(self):
        app = make_app([], activity_entity='sensor.run')
        with app.save.db:
            app.save.db.execute("INSERT INTO trips (ts, day, km, polyline, to_lat, to_lon, caps, note, kind) "
                                "VALUES ('x', '2026-12-01', 5, '', 52.6, 1.3, 0, '', 'trip')")
            app.save.set_meta('world', 'norfolk')
        app2 = server.Ashfall(app.ha, app.save, CARDS, app.opts, rng=random.Random(1), map_data=MAP)
        self.assertEqual(app2.wallet()['spent'], 0)
        self.assertLess(wasteland.dist_m(tuple(app2.scout()), (_start['lat'], _start['lon'])), 1)
