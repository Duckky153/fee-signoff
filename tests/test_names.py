"""Every made-up name comes from the cleared pool, no pool root repeats an earlier build's name, and no sample name
is a real person or firm from the company's pages (the private list, read at test time; skipped where it is absent)."""
import json, pathlib, re, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
POOL = json.loads((ROOT / 'funds' / 'name-pool.json').read_text())


def roots():
    return [x['root'] for k in ('funds', 'investors', 'companies') for x in POOL[k]]


class Names(unittest.TestCase):
    def test_roots_unique(self):
        r = roots()
        self.assertEqual(len(r), len(set(r)))

    def test_no_earlier_build_name(self):
        p = ROOT / 'local' / 'earlier-names.json'
        if not p.exists():
            self.skipTest('the earlier-names list is private and not in this copy')
        earlier = {w.lower() for w in json.loads(p.read_text())['words']}
        self.assertEqual([r for r in roots() if r.lower() in earlier], [])

    def test_funds_use_pool_names_only(self):
        allowed = {x['name'] for k in ('investors', 'companies') for x in POOL[k]}
        for f in POOL['funds']:
            allowed |= {f['fund'], f['gp_partner'], f['manager']}
        used = {}
        for inv in sorted((ROOT / 'funds').glob('*/investors.csv')):
            if inv.parent.name.endswith('-missing'):
                continue   # a missing-term copy is the same fund with one sentence removed
            import csv
            rows = csv.DictReader([ln for ln in inv.read_text().splitlines() if not ln.startswith('#')])
            names = [r['name'] for r in rows]
            for n in names:
                self.assertIn(n, allowed, f'{inv.parent.name}: {n}')
                self.assertNotIn(n, used, f'{n} is used in {used.get(n)} and {inv.parent.name}')
                used[n] = inv.parent.name

    def test_no_private_name_in_pool(self):
        p = ROOT / 'local' / 'private-words.json'
        if not p.exists():
            self.skipTest('the private list is not in this copy')
        cfg = json.loads(p.read_text())
        text = json.dumps(POOL)
        for w in cfg['words']:
            self.assertNotIn(w.lower(), text.lower(), w)
        for w in cfg['whole']:
            self.assertIsNone(re.search(r'(?<![A-Za-z0-9])' + re.escape(w) + r'(?![A-Za-z0-9])', text, re.I), w)


if __name__ == '__main__':
    unittest.main()
