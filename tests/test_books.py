"""The books server: no write tool, no fee amount in any output, nothing dated after the as-of date, documents only
from its list; and neither server can reach the network or run a program."""
import json
import pathlib
import re
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def books_calls(fund, as_of, calls):
    env = {'PATH': '/usr/bin:/bin', 'FUND_DIR': str(ROOT / 'funds' / fund), 'AS_OF': as_of}
    msgs = [{'jsonrpc': '2.0', 'id': 0, 'method': 'initialize', 'params': {'protocolVersion': '2025-11-25'}},
            {'jsonrpc': '2.0', 'id': 99, 'method': 'tools/list'}]
    msgs += [{'jsonrpc': '2.0', 'id': i + 1, 'method': 'tools/call', 'params': {'name': n, 'arguments': a}}
             for i, (n, a) in enumerate(calls)]
    out = subprocess.run([sys.executable, '-I', str(ROOT / 'servers' / 'books' / 'server.py')], env=env, text=True,
                         input='\n'.join(json.dumps(m) for m in msgs) + '\n', capture_output=True).stdout
    by_id = {json.loads(ln)['id']: json.loads(ln) for ln in out.splitlines()}
    return by_id


def booked_amounts(fund):
    rows = [ln.split(',') for ln in (ROOT / 'funds' / fund / 'fees_booked.csv').read_text().splitlines()[2:] if ln.strip()]
    led = [ln.split(',') for ln in (ROOT / 'funds' / fund / 'ledger.csv').read_text().splitlines()[2:] if ln.strip()]
    amounts = {r[3] for r in rows} | {r[2] for r in led}
    return {a for a in amounts if re.fullmatch(r'\d+\.\d{2}', a)}


class Books(unittest.TestCase):
    def test_tools_are_read_only_and_known(self):
        r = books_calls('practice-a', '2026-03-31', [])
        tools = r[99]['result']['tools']
        self.assertEqual([t['name'] for t in tools],
                         ['fund_overview', 'list_investors', 'list_positions', 'list_documents', 'get_document', 'settings_probe'])
        self.assertTrue(all(t['annotations']['readOnlyHint'] for t in tools))
        self.assertEqual(r[0]['result']['protocolVersion'], '2025-11-25')

    def test_no_fee_amount_in_any_output(self):
        for fund in ('practice-a', 'practice-b'):
            amounts = booked_amounts(fund)
            quarters = json.loads((ROOT / 'funds' / fund / 'quarters.json').read_text())['quarters']
            for q, v in quarters.items():
                docs = books_calls(fund, v['as_of'], [('list_documents', {})])[1]
                ids = [d['doc_id'] for d in json.loads(docs['result']['content'][0]['text'])['documents']]
                calls = [('fund_overview', {}), ('list_investors', {}), ('list_positions', {})] + \
                        [('get_document', {'doc_id': i}) for i in ids]
                r = books_calls(fund, v['as_of'], calls)
                text = ' '.join(r[i]['result']['content'][0]['text'] for i in range(1, len(calls) + 1))
                found = {a for a in amounts if re.search(r'(?<![\d.])' + re.escape(a) + r'(?![\d])', text)}
                self.assertEqual(found, set(), (fund, q))
                self.assertNotRegex(text, r'"(fee|booked|amount)[a-z_]*"\s*:')

    def test_as_of_filter(self):
        r = books_calls('practice-a', '2022-09-30', [('list_investors', {}), ('list_positions', {}), ('fund_overview', {})])
        inv = json.loads(r[1]['result']['content'][0]['text'])
        self.assertTrue(all(p['close_date'] <= '2022-09-30' for p in inv['partners']))
        self.assertNotIn('2023-01-10', json.dumps(inv))
        pos = json.loads(r[2]['result']['content'][0]['text'])
        self.assertTrue(all(e['date'] <= '2022-09-30' for p in pos['positions'] for e in p['events']))
        self.assertEqual(json.loads(r[3]['result']['content'][0]['text'])['last_closed_quarter'], '2022-Q3')
        late = books_calls('practice-a', '2022-09-30', [('list_positions', {'on': '2023-01-01'})])
        self.assertTrue(late[1]['result']['isError'])

    def test_documents_only_from_the_list(self):
        r = books_calls('practice-a', '2026-03-31', [('get_document', {'doc_id': 'fees_booked'}),
                                                      ('get_document', {'doc_id': 'agreement'})])
        self.assertTrue(r[1]['result']['isError'])
        self.assertFalse(r[2]['result']['isError'])

    def test_no_write_no_network_no_programs(self):
        for f in (ROOT / 'servers').rglob('*.py'):
            src = f.read_text()
            self.assertNotRegex(src, r'^\s*(import|from)\s+(socket|urllib|http|smtplib|subprocess|requests)\b', f.name)
            self.assertNotIn('os.system', src)
        books = (ROOT / 'servers' / 'books' / 'server.py').read_text()
        self.assertNotRegex(books, r"\.write_text|\.unlink|\.rename|open\([^)]*['\"][wa]")
        self.assertNotIn('booked(', books)
        self.assertNotIn('fees_booked', books)


if __name__ == '__main__':
    unittest.main()
