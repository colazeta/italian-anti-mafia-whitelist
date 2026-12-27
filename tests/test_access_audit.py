import unittest

from white_list_archive.publishing.access_audit import dashboard, partition


class AccessTest(unittest.TestCase):
    def setUp(self):
        self.n = dict(total=34, authorities=3, series=[])
        self.c = dict(series=[])
        self.m = dict(corporate=4, minimal=30, series={})
        for key, kind, n, k, cells in (
            ('a', 'national', 12, 2, {'withheld': 10}),
            ('b', 'national', 11, 1, {'listed': 10}),
            ('c', 'corporate_only', 1, 1, {}),
            ('d', 'documentary_only', 10, 0, {'documented_listing': 10}),
        ):
            auth = 'a' if key == 'b' else key
            date = '2026-12-26'
            self.n['series'].append(dict(authority_key=auth, register_key=key,
                population_scope='listed', source_key=key, reference_date=date,
                coverage=kind, presences=n))
            if k:
                self.c['series'].append(dict(key=key, authority=auth, register=key,
                    population='listed', date=date, total=n, rows=['PRIVATE'] * k))
            self.m['series'][key] = dict(date=date, cells=cells)

    def test_partition(self):
        counts, rows = partition(self.n, self.c, self.m)
        self.assertEqual((counts['national'], counts['documentary_only'], len(rows)), (20, 10, 4))
        output = dashboard(self.n, self.c, self.m)
        self.assertNotIn('PRIVATE', output)
        self.assertNotIn('withheld', output)
        self.assertIn('30 minimizzate', output)

    def test_compensating_errors(self):
        self.m['series']['a']['cells']['withheld'] -= 1
        self.m['series']['b']['cells']['listed'] += 1
        self.assertRaises(ValueError, partition, self.n, self.c, self.m)

    def test_date(self):
        self.m['series']['d']['date'] = '2026-01-01'
        self.assertRaises(ValueError, partition, self.n, self.c, self.m)

    def test_duplicate(self):
        self.c['series'].append(self.c['series'][0])
        self.assertRaises(ValueError, partition, self.n, self.c, self.m)

    def test_scope(self):
        self.c['series'][0]['population'] = 'applicant'
        self.assertRaises(ValueError, partition, self.n, self.c, self.m)

    def test_wrong_role(self):
        self.m['series']['d']['cells'] = {'documented_request': 10}
        self.assertRaises(ValueError, partition, self.n, self.c, self.m)

    def test_totals(self):
        self.m['minimal'] += 1
        self.assertRaises(ValueError, partition, self.n, self.c, self.m)
