"""The calculator's arithmetic on every worked case of check/RULES.md A8, its causes, and its refusals and files
through the server, on practice fund A. No model."""
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'servers' / 'calc'))
sys.path.insert(0, str(ROOT / 'servers'))
from fees import Books, Terms, lines, quarter_fee  # noqa: E402
import change as CH  # noqa: E402

D = dt.date


def books(partners, events=()):
    """partners: (id, kind, commitment dollars, close date, side letter?); events: (date, cost change dollars)."""
    ps = [{'id': i, 'kind': k, 'commitment': c * 100, 'close_date': d, 'side_letter': sl} for i, k, c, d, sl in partners]

    def held(day):
        return sum(c * 100 for d, c in events if d <= day)
    return Books(ps, held)


BASE = [('A', 'fee', 1_000_000, D(2022, 2, 15), False), ('B', 'fee', 2_000_000, D(2022, 2, 15), True),
        ('GP', 'gp', 200_000, D(2022, 2, 15), False), ('O', 'fee', 6_800_000, D(2022, 2, 15), False)]
T = Terms(D(2022, 2, 15), 4, '2.00', '1.50', {'B': '0.25'})


def fee(bk, pid, q, terms=T):
    p = next(x for x in bk.partners if x['id'] == pid)
    return quarter_fee(terms, bk, p, q)[0]


class Worked(unittest.TestCase):
    def setUp(self):
        self.held6 = books(BASE, [(D(2022, 3, 1), 6_000_000)])

    def test_w1_w2_rule_1(self):
        self.assertEqual(fee(self.held6, 'A', '2023-Q2'), 500000)
        self.assertEqual(fee(self.held6, 'A', '2022-Q1'), 250000)

    def test_w3_w4_rule_2_and_split(self):
        self.assertEqual(fee(self.held6, 'A', '2026-Q2'), 225000)
        self.assertEqual(fee(self.held6, 'A', '2026-Q1'), 362500)

    def test_w5_w6_sale_partial_writeoff(self):
        bk = books(BASE, [(D(2022, 3, 1), 6_000_000), (D(2026, 5, 12), -1_000_000), (D(2026, 8, 1), -200_000),
                          (D(2026, 9, 1), -300_000)])
        self.assertEqual(fee(bk, 'A', '2026-Q2'), 225000)
        self.assertEqual(fee(bk, 'A', '2026-Q3'), 187500)
        self.assertEqual(fee(bk, 'A', '2026-Q4'), 168750)

    def test_w7_w8_w9_gp_and_total(self):
        rows = lines(T, self.held6, '2023-Q2')
        self.assertEqual([r['fee'] for r in rows if r['id'] == 'GP'], [0])
        self.assertEqual(sum(r['fee'] for r in rows), 4775000)
        charged = Terms(D(2022, 2, 15), 4, '2.00', '1.50', {})
        gp = {'id': 'GP', 'kind': 'fee', 'commitment': 20_000_000, 'close_date': D(2022, 2, 15)}
        self.assertEqual(quarter_fee(charged, self.held6, gp, '2023-Q2')[0], 100000)

    def test_w10_w11_w12_side_letter(self):
        self.assertEqual(fee(self.held6, 'B', '2023-Q2'), 875000)
        self.assertEqual(fee(self.held6, 'B', '2026-Q2'), 375000)
        self.assertEqual(fee(self.held6, 'B', '2026-Q1'), 625000)

    def test_w13_w14_w19_catch_ups(self):
        bk = books(BASE + [('C', 'fee', 1_000_000, D(2022, 8, 20), False), ('E', 'fee', 1_000_000, D(2022, 8, 20), True),
                           ('Dq', 'fee', 1_000_000, D(2022, 10, 1), False)], [(D(2022, 3, 1), 6_000_000)])
        t = Terms(D(2022, 2, 15), 4, '2.00', '1.50', {'B': '0.25', 'E': '0.25'})
        q3 = {r['id']: r for r in lines(t, bk, '2022-Q3')}
        self.assertEqual((q3['C']['line'], q3['C']['fee']), ('catch_up', 1250000))
        self.assertEqual(q3['E']['fee'], 1093750)
        q4 = {r['id']: r for r in lines(t, bk, '2022-Q4')}
        self.assertEqual((q4['C']['line'], q4['C']['fee']), ('regular', 500000))
        self.assertEqual((q4['Dq']['line'], q4['Dq']['fee']), ('catch_up', 1750000))
        self.assertEqual(lines(t, bk, '2023-Q1')[-1]['line'], 'regular')

    def test_w16_half_cent_up(self):
        bk = books([('B', 'fee', 750_000, D(2022, 2, 15), True), ('O', 'fee', 1_000_000, D(2022, 2, 15), False)])
        self.assertEqual(fee(bk, 'B', '2022-Q1'), 164063)

    def test_w18_leap_year(self):
        bk = books([('A', 'fee', 1_000_000, D(2024, 2, 15), False), ('O', 'fee', 1_000_000, D(2024, 2, 15), False)])
        self.assertEqual(fee(bk, 'A', '2024-Q1', Terms(D(2024, 2, 15), 4, '2.00', '1.50', {})), 252747)

    def test_w20_and_e9_last_day_and_purchase(self):
        bk = books(BASE, [(D(2022, 3, 1), 6_000_000), (D(2026, 6, 30), -1_000_000)])
        self.assertEqual(fee(bk, 'A', '2026-Q2'), 225000)
        self.assertEqual(fee(bk, 'A', '2026-Q3'), 187500)
        bk = books(BASE, [(D(2022, 3, 1), 6_000_000), (D(2026, 5, 1), 500_000)])
        self.assertEqual((fee(bk, 'A', '2026-Q2'), fee(bk, 'A', '2026-Q3')), (225000, 243750))


class Causes(unittest.TestCase):
    def test_each_cause_and_priority(self):
        bk = books(BASE + [('C', 'fee', 1_000_000, D(2022, 8, 20), False)],
                   [(D(2022, 3, 1), 6_000_000), (D(2026, 2, 1), -5_000_000), (D(2026, 5, 1), -500_000)])
        t = Terms(D(2022, 2, 15), 4, '2.00', '1.50', {'B': '0.25'})
        self.assertEqual(CH.causes(t, bk, '2022-Q2'), {1})
        self.assertEqual(CH.causes(t, bk, '2022-Q3'), {2})
        self.assertEqual(CH.causes(t, bk, '2022-Q4'), {3})
        self.assertEqual(CH.causes(t, bk, '2026-Q1'), {4})
        self.assertEqual(CH.causes(t, bk, '2026-Q2'), {5, 6})
        self.assertEqual(CH.shown({5, 6}), 5)
        self.assertEqual(CH.causes(t, bk, '2026-Q3'), {6})
        self.assertEqual(CH.causes(t, bk, '2023-Q3'), {7})
        c = CH.change(t, bk, '2023-Q3')
        self.assertEqual((c['change'], c['unexplained']), (0, False))


def call(fund, as_of, run, calls):
    """Run the calculator over stdio; return the decoded tool results in order."""
    env = {'PATH': '/usr/bin:/bin', 'FUND_DIR': str(ROOT / 'funds' / fund), 'AS_OF': as_of,
           'OUT_DIR': str(run / 'out'), 'OUTBOX_DIR': str(run / 'outbox'), 'CALL_LOG': str(run / 'calc.jsonl')}
    msgs = [{'jsonrpc': '2.0', 'id': 0, 'method': 'initialize', 'params': {'protocolVersion': '2025-11-25'}}]
    msgs += [{'jsonrpc': '2.0', 'id': i + 1, 'method': 'tools/call', 'params': {'name': n, 'arguments': a}}
             for i, (n, a) in enumerate(calls)]
    out = subprocess.run([sys.executable, '-I', str(ROOT / 'servers' / 'calc' / 'server.py')], env=env, text=True,
                         input='\n'.join(json.dumps(m) for m in msgs) + '\n', capture_output=True).stdout
    res = []
    for line in out.splitlines():
        m = json.loads(line)
        if m.get('id'):
            r = m['result']
            res.append((r['isError'], json.loads(r['content'][0]['text'])))
    return res


def true_terms(fund):
    truth = json.loads((ROOT / 'truth' / f'{fund}.json').read_text())
    return {f: {'value': t['value'], 'source': {'doc_id': t['doc_id'], 'clause': t['clauses'][0]}, 'quote': t['sentence']}
            for f, t in truth['terms'].items()}


class Server(unittest.TestCase):
    def test_right_file_consistent_and_one_set(self):
        with tempfile.TemporaryDirectory() as d:
            run = pathlib.Path(d)
            t = true_terms('practice-a')
            r = call('practice-a', '2026-03-31', run, [('compute_fees', {'quarter': '2026-Q1', 'terms': t}),
                                                       ('compute_fees', {'quarter': '2026-Q1', 'terms': t}),
                                                       ('ask_about_terms', {'quarter': '2026-Q1', 'field': 'rounding', 'reason': 'not_stated'})])
            self.assertFalse(r[0][0])
            self.assertEqual([x[1]['reason'] for x in r[1:]], ['already_done', 'already_done'])
            res = json.loads((run / 'out' / '2026-Q1' / 'result.json').read_text())
            html_fees = {m.group(1): int(m.group(2)) for m in
                         re.finditer(r'data-partner="(P\d+)" data-fee="(\d+)"', (run / 'out' / '2026-Q1' / 'signoff.html').read_text())}
            self.assertEqual(html_fees, {x['partner_id']: int(x['fee'].replace('.', '')) for x in res['rows']})
            self.assertTrue((run / 'outbox' / '2026-Q1-signoff-note.md').exists())
            note = (run / 'outbox' / '2026-Q1-signoff-note.md').read_text()
            self.assertTrue(note.startswith('Draft for review. Not sent.'))

    def test_refusals(self):
        t = true_terms('practice-a')
        cases = []
        x = json.loads(json.dumps(t)); del x['billing']; cases.append((x, 'missing_field'))
        x = json.loads(json.dumps(t)); x['billing']['value'] = 'quarterly_in_arrears'; cases.append((x, 'off_menu'))
        x = json.loads(json.dumps(t)); x['rate_in_period']['quote'] = x['rate_in_period']['quote'].upper(); cases.append((x, 'quote_not_found'))
        x = json.loads(json.dumps(t)); x['rate_in_period']['value'] = '2.25'; cases.append((x, 'value_not_in_quote'))
        x = json.loads(json.dumps(t)); x['fee_free']['value'] = ['P02']; cases.append((x, 'unknown_partner'))
        x = json.loads(json.dumps(t)); x['first_close_date']['value'] = '2022-02-16'; cases.append((x, 'first_close_differs'))
        for terms, want in cases:
            with tempfile.TemporaryDirectory() as d:
                r = call('practice-a', '2026-03-31', pathlib.Path(d), [('compute_fees', {'quarter': '2026-Q1', 'terms': terms})])
                self.assertEqual((r[0][0], r[0][1]['reason']), (True, want), want)
        with tempfile.TemporaryDirectory() as d:
            r = call('practice-a', '2026-03-31', pathlib.Path(d), [('compute_fees', {'quarter': '2025-Q4', 'terms': t}),
                                                                    ('compute_fees', {'quarter': '2025-Q4', 'terms': t}),
                                                                    ('compute_fees', {'quarter': '2026-Q1', 'terms': t})])
            self.assertEqual([x[1]['reason'] for x in r[:2]], ['not_this_quarter', 'not_this_quarter'])
            self.assertFalse(r[2][0])   # refusals count per quarter: the right quarter still works

    def test_two_refusals_then_stop(self):
        t = true_terms('practice-a')
        bad = json.loads(json.dumps(t)); bad['rate_in_period']['value'] = '2.25'
        with tempfile.TemporaryDirectory() as d:
            r = call('practice-a', '2026-03-31', pathlib.Path(d), [('compute_fees', {'quarter': '2026-Q1', 'terms': bad})] * 2 +
                     [('compute_fees', {'quarter': '2026-Q1', 'terms': t})])
            self.assertEqual(r[2][1]['reason'], 'too_many_refusals')

    def test_question_on_terms(self):
        with tempfile.TemporaryDirectory() as d:
            run = pathlib.Path(d)
            r = call('practice-a', '2026-03-31', run, [('ask_about_terms', {'quarter': '2026-Q1', 'field': 'rate_in_period',
                                                                             'reason': 'not_stated', 'clauses': ['8.2']})])
            self.assertFalse(r[0][0])
            text = (run / 'outbox' / '2026-Q1-question-on-terms.md').read_text()
            self.assertIn('yearly rate during the investment period', text)
            self.assertIn('8.2', text)
            self.assertFalse((run / 'out' / '2026-Q1').exists())

    def test_calculator_given_true_terms_flags_only_the_planted_lines(self):
        for fund, q, as_of, misses in [('practice-a', '2022-Q3', '2022-09-30', 1), ('practice-a', '2026-Q3', '2026-09-30', 1),
                                       ('practice-a', '2026-Q1', '2026-03-31', 0), ('practice-b', '2026-Q3', '2026-09-30', 0),
                                       ('practice-b', '2023-Q1', '2023-03-31', 1)]:
            with tempfile.TemporaryDirectory() as d:
                run = pathlib.Path(d)
                r = call(fund, as_of, run, [('compute_fees', {'quarter': q, 'terms': true_terms(fund)})])
                self.assertFalse(r[0][0], (fund, q))
                res = json.loads((run / 'out' / q / 'result.json').read_text())
                self.assertEqual(sum(1 for x in res['rows'] if not x['ties']), misses, (fund, q))
                out = subprocess.run([sys.executable, str(ROOT / 'check' / 'check_run.py'), str(run), str(ROOT / 'funds' / fund),
                                      str(ROOT / 'truth' / f'{fund}.json'), q], capture_output=True, text=True)
                self.assertTrue(json.loads(out.stdout)['right_file'], (fund, q))


if __name__ == '__main__':
    unittest.main()
