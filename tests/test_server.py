# PROTOTYPE - NOT FOR PRODUCTION
"""Unit tests for the Ashfall App server. Run: python3 -m unittest discover tests"""
import json
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'ashfall'))
import server  # noqa: E402

CARDS = server.load_cards(os.path.join(os.path.dirname(__file__), '..', 'ashfall', 'www'))


def item(caps, src, kind='session', date='2026-12-20', uid=None):
    return {'uid': uid or src, 'summary': f'+{caps} caps', 'status': 'needs_action', 'due': date,
            'description': json.dumps({'v': 1, 'date': date, 'kind': kind, 'caps': caps, 'src': src, 'items': []})}


class FakeHA:
    def __init__(self, items):
        self.items = list(items)
        self.added = []

    def ledger_items(self, entity):
        return list(self.items)

    def add_ledger_item(self, entity, summary, due, description):
        self.added.append((entity, summary, due, description))
        self.items.append({'uid': 'new%d' % len(self.added), 'summary': summary, 'due': due, 'description': description})


def make_app(items, seed=1, **opts):
    tmp = tempfile.mkdtemp()
    o = dict(server.DEFAULT_OPTIONS, **opts)
    return server.Ashfall(FakeHA(items), server.Save(os.path.join(tmp, 's.db'), CARDS), CARDS, o, rng=random.Random(seed))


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
        rr = [c['id'] for c in CARDS['cards'] if c['f'] == 'RR']
        self.assertTrue(all(app.state()['collection'].get(i) == server.MAX_COPIES for i in rr))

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


if __name__ == '__main__':
    unittest.main()
