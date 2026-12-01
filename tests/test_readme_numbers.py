"""Every number the README states about the test fund matches runs/fresh-1/summary.json and check.json."""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ReadmeNumbers(unittest.TestCase):
    def test_numbers(self):
        rec = ROOT / 'runs' / 'fresh-1'
        if not (rec / 'summary.json').exists():
            self.skipTest('no scored record yet')
        s = json.loads((rec / 'summary.json').read_text())
        v = s['values']
        readme = (ROOT / 'README.md').read_text()
        self.assertIn(f"All {v['B']} investors' fees were right to the cent", readme)
        self.assertIn(f"{v['k1']} of {v['k']} read right", readme)
        self.assertIn(f"all {v['B'] + 1} lines with it", readme)
        self.assertIn(f"took {v['N']} minute", readme)
        self.assertIn(f"{v['Xa']} of 3 gave a right file on the main quarter, and {v['Xb']} of 3 on the second", readme)
        self.assertIn(f"{v['A2']} of {v['B2']} fees were right to the cent", readme)
        self.assertIn(s['result_line'], (ROOT / 'site' / 'data' / 'page.json').read_text())
        ck = json.loads((rec / 'check.json').read_text())
        self.assertTrue(ck['main_runs'][0]['score']['right_file'])
        self.assertTrue((ck['missing']['score'] or {}).get('missing_term', {}).get('pass'))


if __name__ == '__main__':
    unittest.main()
