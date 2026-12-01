"""The README's order words hold only if, in the private build history, the commit that added sealed.sha256 came before
the first commit adding SKILL.md and before the commit adding lock.json. publish.sh checks that history before it copies
anything and writes order.json; here we check order.json. The git-history check itself is skipped in this copy."""
import datetime as dt
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Order(unittest.TestCase):
    def test_order_json(self):
        p = ROOT / 'order.json'
        if not p.exists():
            self.skipTest('order.json is written by the publish step from the private history')
        o = json.loads(p.read_text())
        t = {k: dt.datetime.fromisoformat(o[k]['date']) for k in ('sealed', 'skill', 'lock')}
        self.assertLess(t['sealed'], t['skill'])
        self.assertLess(t['sealed'], t['lock'])
        for k in ('sealed', 'skill', 'lock'):
            self.assertRegex(o[k]['commit'], r'^[0-9a-f]{7,40}$')


if __name__ == '__main__':
    unittest.main()
