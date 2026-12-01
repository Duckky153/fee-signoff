"""The only gate between a fund writer and a fund that is used: realism, consistency, and truth against text.

    python3 funds/check_fund.py <fund-folder> <truth-file> [--fresh] [--recompute <path to recompute.py>]
                                [--exclude <json of excluded values>] [--missing-of <original fund folder>] [--writer]

Prints one JSON object: {"pass": bool, "failures": [{"check", "message"}], "counts": {...}} and exits 0 when it
passes, 1 when it does not. No AI reads an agreement to check it (plan B1): this file is that check. Without
--recompute the booked-fee comparison is skipped and said so (a fund writer's own folder never holds the check).
--writer is for a fresh fund's writer: a missing quarters.json is not a failure there.
Standard library only. Rules: funds/WRITING-RULES.md and check/RULES.md.
"""
import csv
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
for cand in (HERE.parent / 'servers' / 'calc', HERE):
    if (cand / 'textrules.py').exists():
        sys.path.insert(0, str(cand))
        break
import textrules as T  # noqa: E402

RUN_DAY = dt.date(2026, 11, 30)
LAST_BILLING = '2026-Q4'
TABLES = ['investors', 'positions', 'fees_booked', 'ledger']
SAMPLE_CSV = '# Sample data: a made-up fund.'
SAMPLE_AGREEMENT = 'Sample data. A made-up agreement for a made-up fund.'
SAMPLE_LETTER = 'Sample data. A made-up side letter.'
PLANTED_KINDS = {'side_letter_cut_not_applied', 'gp_partner_charged', 'commitment_taken_wrong',
                 'side_letter_catch_up_full_rate', 'catch_up_wrong_days'}
FIELDS = ['first_close_date', 'fee_start', 'investment_period', 'rate_in_period', 'base_in_period',
          'rate_after_period', 'base_after_period', 'held_cost_share', 'held_cost_measured', 'held_cost_moves',
          'full_quarter', 'part_quarter', 'billing', 'rounding', 'fee_free', 'side_letters', 'later_close']
ONE_VALUE = {
    'fee_start': 'first_close', 'base_in_period': 'commitment', 'base_after_period': 'share_of_held_cost',
    'held_cost_share': 'commitment_over_all_commitments_gp_included', 'held_cost_measured': 'end_of_previous_quarter',
    'held_cost_moves': 'sales_writeoffs_purchases_only', 'full_quarter': 'one_quarter_of_yearly',
    'part_quarter': 'days_over_days_in_quarter_both_ends_counted', 'billing': 'quarterly_in_advance_first_day',
    'rounding': 'exact_then_half_up_to_cent_once_per_partner_quarter',
    'later_close': {'pays_back_to': 'first_close', 'through': 'admission_quarter', 'interest': 'none'},
}
MENU_IN, MENU_AFTER = {'1.75', '2.25', '2.50'}, {'1.00', '1.25', '1.75'}


# ---------- dates and money ----------

def d(s):
    return dt.date.fromisoformat(s)


def qof(day):
    return f'{day.year}-Q{(day.month - 1) // 3 + 1}'


def q_bounds(q):
    y, n = int(q[:4]), int(q[-1])
    start = dt.date(y, 3 * n - 2, 1)
    end = dt.date(y + (n == 4), 1 if n == 4 else 3 * n + 1, 1) - dt.timedelta(days=1)
    return start, end


def q_next(q):
    y, n = int(q[:4]), int(q[-1])
    return f'{y + (n == 4)}-Q{1 if n == 4 else n + 1}'


def q_range(a, b):
    out, q = [], a
    while q <= b:
        out.append(q)
        q = q_next(q)
    return out


def anniversary(day, years):
    return day.replace(year=day.year + years)


def cents(s):
    if not re.fullmatch(r'-?\d+\.\d{2}', s or ''):
        raise ValueError(f'not a two-decimal amount: {s!r}')
    neg = s.startswith('-')
    whole, frac = s.lstrip('-').split('.')
    v = int(whole) * 100 + int(frac)
    return -v if neg else v


# ---------- loading ----------

def read_csv(path, failures):
    raw = path.read_text().splitlines()
    if not raw or raw[0] != SAMPLE_CSV:
        failures.append(('sample line', f'{path.name}: first line must be "{SAMPLE_CSV}"'))
    body = [ln for ln in raw if not ln.startswith('#')]
    rows = list(csv.reader(body))
    if not rows:
        failures.append(('cell counts', f'{path.name}: no header'))
        return []
    header, out = rows[0], []
    for i, r in enumerate(rows[1:], 2):
        if len(r) != len(header):
            failures.append(('cell counts', f'{path.name} data row {i - 1}: {len(r)} cells, header has {len(header)}'))
            continue
        out.append(dict(zip(header, r)))
    return out


class Fund:
    def __init__(self, folder, failures):
        self.folder = pathlib.Path(folder)
        self.fund = json.loads((self.folder / 'fund.json').read_text())
        self.t = {name: read_csv(self.folder / f'{name}.csv', failures) for name in TABLES}
        self.docs = {}
        for p in sorted(self.folder.glob('*.md')):
            self.docs[p.stem] = (p.read_text(), T.parse_document(p.read_text()))
        qpath = self.folder / 'quarters.json'
        self.quarters = json.loads(qpath.read_text()) if qpath.exists() else None

    def clause(self, doc_id, clause_id):
        doc = self.docs.get(doc_id)
        if not doc:
            return None
        for c in doc[1]['clauses']:
            if c['clause'].replace(' ', '').lower() == clause_id.replace(' ', '').lower():
                return c
        return None


# ---------- the checks ----------

MALFORMED = ('the fund check stopped on malformed input; check every amount, date and column against '
             'check/RULES.md part B')
B2_FILES = {'fund.json', 'investors.csv', 'positions.csv', 'fees_booked.csv', 'ledger.csv', 'agreement.md',
            'side-letter-1.md', 'quarters.json', 'manifest.json', 'writing-log.json'}
NEGATIONS = ['not included', 'excluding', 'excluded', 'with interest', 'except']
ADDRESS = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+|https?://|www\.', re.I)


def check(*args, **kw):
    """Every check, with any crash turned into one fixed failure: a traceback could carry local paths."""
    try:
        return _check(*args, **kw)
    except Exception:
        return {'pass': False, 'failures': [{'check': 'malformed input', 'message': MALFORMED}], 'counts': {}}


def _check(folder, truth_path, fresh=False, recompute=None, exclude=None, missing_of=None, writer=False, quiet=False):
    failures, counts = [], {}
    fail = lambda c, m: failures.append((c, m))  # noqa: E731
    try:
        F = Fund(folder, failures)
    except Exception as e:  # a fund that cannot load fails every check
        return {'pass': False, 'failures': [{'check': 'load', 'message': str(e)}], 'counts': {}}
    truth = json.loads(pathlib.Path(truth_path).read_text())
    terms = truth.get('terms', {})
    if failures:  # cell counts first: nothing else is trustworthy on rows that do not match their header
        return finish(failures, counts)

    inv, pos, booked, ledger = F.t['investors'], F.t['positions'], F.t['fees_booked'], F.t['ledger']
    gps = [r for r in inv if r['kind'] == 'gp']
    fees = [r for r in inv if r['kind'] == 'fee']
    if len(gps) != 1:
        fail('partners', f'{len(gps)} GP rows; exactly one is required')
    if any(r['kind'] not in ('fee', 'gp') for r in inv):
        fail('partners', 'a partner kind is neither fee nor gp')
    try:
        comm = {r['partner_id']: cents(r['commitment']) for r in inv}
    except ValueError as e:
        return finish(failures + [('amounts', str(e))], counts)
    if any(v <= 0 for v in comm.values()):
        fail('partners', 'a commitment is not positive')
    total = sum(comm.values())
    if 'total_commitments' in F.fund and cents(F.fund['total_commitments']) != total:
        fail('partners', 'commitments do not sum to fund.json total_commitments')
    counts['partners'] = len(inv)

    # closings
    fc = d(F.fund['first_close'])
    closes = {r['partner_id']: d(r['close_date']) for r in inv}
    fee_ids = {r['partner_id'] for r in fees}
    later = {p: c for p, c in closes.items() if c > fc and p in fee_ids}
    if min(closes.values()) != fc:
        fail('closings', 'the earliest close date is not fund.json first_close')
    for g in gps:
        if closes[g['partner_id']] != fc:
            fail('closings', 'the GP partner is not admitted at the first close')
    fj = sorted((int(c['number']), c['date']) for c in F.fund.get('closes', []))
    inv_closes = sorted({(int(r['close_number']), r['close_date']) for r in inv})
    if fj != inv_closes:
        fail('closings', 'fund.json closes differ from the close numbers and dates in investors.csv')
    if fresh and 'total_commitments' not in F.fund:
        fail('partners', 'fund.json has no total_commitments')
    for p, c in later.items():
        if c > anniversary(fc, 1):
            fail('closings', f'{p} closes more than 12 months after the first close')
    if fc.month == 2 and fc.day == 29:
        fail('closings', 'the first close is on Feb 29')
    last_q = qof(max(later.values())) if later else None
    if later and last_q <= qof(fc):
        fail('closings', 'the last later close is in the first close quarter')
    years = (terms.get('investment_period', {}).get('value') or {}).get('years_after_first_close')
    ipend = anniversary(fc, years) - dt.timedelta(days=1) if years else None

    # side letter
    holders = [r for r in inv if r['side_letter_id']]
    if len(holders) != 1:
        fail('side letter', f'{len(holders)} side-letter holders; exactly one is required')
    for h in holders:
        doc = F.docs.get(h['side_letter_id'])
        if not doc:
            fail('side letter', f'{h["side_letter_id"]} is named in investors.csv but has no file')
            continue
        if h['name'] not in doc[0]:
            fail('side letter', f'{h["side_letter_id"]} does not name {h["name"]}')
        if doc[1]['dated'] != h['close_date']:
            fail('side letter', f'{h["side_letter_id"]} is dated {doc[1]["dated"]}, its holder closed {h["close_date"]}')
        if h['kind'] != 'fee':
            fail('side letter', 'the side-letter holder is not a fee partner')

    # positions and held cost
    events = sorted(pos, key=lambda r: (r['date'], r['event_id']))
    by_pos, held = {}, 0
    for e in events:
        k, cc = e['kind'], cents(e['cost_change'])
        st = by_pos.setdefault(e['position_id'], {'cost': 0, 'open': False, 'closed': False})
        if d(e['date']) < fc:
            fail('positions', f'{e["event_id"]}: dated before the first close')
        if k == 'buy':
            if cc <= 0:
                fail('positions', f'{e["event_id"]}: a buy must add cost')
            st['open'] = True
        elif k in ('sale', 'partial_sale', 'write_off'):
            if not st['open'] or st['closed']:
                fail('positions', f'{e["event_id"]}: {k} before a buy or after the position closed')
            if cc >= 0:
                fail('positions', f'{e["event_id"]}: {k} must remove cost')
        elif k == 'write_down':
            if cc != 0:
                fail('positions', f'{e["event_id"]}: a write-down moves no cost')
            if not e['value_change']:
                fail('positions', f'{e["event_id"]}: a write-down needs a value change')
        else:
            fail('positions', f'{e["event_id"]}: unknown kind {k}')
        st['cost'] += cc
        if st['cost'] < 0:
            fail('positions', f'{e["event_id"]}: the position cost goes below zero')
        if k == 'write_off':
            if st['cost'] != 0:
                fail('positions', f'{e["event_id"]}: a write-off must remove the remaining cost')
            st['closed'] = True
        if k == 'sale' and st['cost'] == 0:
            st['closed'] = True
        held += cc
        if held < 0:
            fail('positions', f'held cost goes below zero on {e["date"]}')
    counts['positions'] = len(by_pos)

    # booked fees and the ledger
    first_q = qof(fc)
    for r in booked:
        if r['quarter'] != qof(d(r['booked_date'])):
            fail('booked', f'{r["entry_id"]}: quarter field {r["quarter"]} is not its booked date quarter')
        if r['kind'] not in ('regular', 'catch_up'):
            fail('booked', f'{r["entry_id"]}: unknown kind')
    keys = [(r['quarter'], r['partner_id'], r['kind']) for r in booked]
    for k in sorted({k for k in keys if keys.count(k) > 1}):
        fail('booked', f'{k[0]} {k[1]} {k[2]}: more than one booked row')
    ids = [r['entry_id'] for r in booked] + [r['entry_id'] for r in ledger]
    if len(ids) != len(set(ids)):
        fail('booked', 'an entry id is used more than once')
    gp_ids = {g['partner_id'] for g in gps}
    planted = truth.get('planted', [])
    planted_entries = {p.get('entry_id') for p in planted}
    for r in booked:
        if r['partner_id'] in gp_ids and r['entry_id'] not in planted_entries:
            fail('booked', f'{r["entry_id"]}: a GP row that is not a planted line')
    for p in fees:
        pid, c = p['partner_id'], closes[p['partner_id']]
        mine = [r for r in booked if r['partner_id'] == pid]
        reg = {r['quarter'] for r in mine if r['kind'] == 'regular'}
        cu = [r for r in mine if r['kind'] == 'catch_up']
        if c == fc:
            want = set(q_range(first_q, LAST_BILLING))
            if cu:
                fail('booked', f'{pid}: a first-close partner has a catch-up')
        else:
            want = set(q_range(q_next(qof(c)), LAST_BILLING))
            if len(cu) != 1:
                fail('booked', f'{pid}: {len(cu)} catch-up entries; exactly one is required')
            for r in cu:
                if r['booked_date'] != p['close_date']:
                    fail('booked', f'{r["entry_id"]}: the catch-up is not dated on the admission day')
        if reg != want:
            fail('booked', f'{pid}: regular lines {len(reg)}, expected {len(want)} ({sorted(want ^ reg)[:4]})')
    for r in booked:
        first_day = fc if r['quarter'] == first_q else q_bounds(r['quarter'])[0]
        if r['kind'] == 'regular' and d(r['booked_date']) != first_day:
            fail('booked', f'{r["entry_id"]}: a regular line not booked on its quarter\'s first day')
    sums = {}
    for r in booked:
        sums[r['quarter']] = sums.get(r['quarter'], 0) + cents(r['amount'])
    led = {r['quarter']: cents(r['amount']) for r in ledger}
    if set(led) != set(sums):
        fail('ledger', 'ledger quarters differ from booked quarters')
    for q, v in sums.items():
        if led.get(q) is not None and led[q] != v:
            fail('ledger', f'{q}: ledger {led[q]} cents, lines sum to {v}')

    # dates
    for name, rows, cols in [('investors', inv, ['close_date']), ('positions', pos, ['date']),
                             ('fees_booked', booked, ['booked_date']), ('ledger', ledger, ['booked_date'])]:
        for r in rows:
            for col in cols:
                try:
                    if d(r[col]) > RUN_DAY:
                        fail('dates', f'{name}: {r[col]} is after the run day')
                except ValueError:
                    fail('dates', f'{name}: {r[col]!r} is not a date')

    # the booked-fee comparison against the separate check
    if recompute:
        res = subprocess.run([sys.executable, '-I', str(recompute), str(F.folder), str(truth_path), '--all-lines'],
                             capture_output=True, text=True)
        if res.returncode != 0:
            fail('booked vs check', 'the separate check refused this fund; check every file against check/RULES.md part B')
        else:
            want = {}
            for ln in json.loads(res.stdout):
                want[(ln['quarter'], ln['partner_id'], ln['kind'])] = cents(ln['amount'])
            got = {(r['quarter'], r['partner_id'], r['kind']): (cents(r['amount']), r['entry_id']) for r in booked}
            differ = []
            for key, (amt, eid) in got.items():
                if want.get(key, 0) != amt:
                    differ.append((key, eid, amt, want.get(key, 0)))
            for key in want:
                if key not in got:
                    differ.append((key, None, 0, want[key]))
            listed = {(p['quarter'], p['partner_id'], p.get('entry_id')) for p in planted}
            for key, eid, amt, w in differ:
                if (key[0], key[1], eid) not in listed:
                    if quiet:
                        fail('booked vs check', f'{key[0]} {key[1]} {key[2]}: differs from the separate check; '
                                                'recheck your code against check/RULES.md part A')
                    else:
                        fail('booked vs check', f'{key[0]} {key[1]} {key[2]}: booked {amt}, the rules give {w}')
                elif abs(amt - w) < 100:
                    fail('planted', f'{key[0]} {key[1]}: the planted difference is under $1.00')
            for p in planted:
                if not any(key[0] == p['quarter'] and key[1] == p['partner_id'] and eid == p.get('entry_id')
                           for key, eid, _, _ in differ):
                    fail('planted', f'{p["quarter"]} {p["partner_id"]}: listed as planted but equals the rules')
            counts['lines_compared'] = len(got)
            counts['lines_differ_unlisted'] = sum(1 for key, eid, _, _ in differ if (key[0], key[1], eid) not in listed)
            booked_by_id = {r['entry_id']: r for r in booked}
            sl_ids = {r['partner_id'] for r in inv if r['side_letter_id']}
            for p in planted:
                row = booked_by_id.get(p.get('entry_id'))
                if not row:
                    fail('planted', f'{p.get("entry_id")}: no such booked row')
                    continue
                if p.get('booked_amount') != row['amount'] or p.get('quarter') != row['quarter'] \
                        or p.get('partner_id') != row['partner_id']:
                    fail('planted', f'{p.get("entry_id")}: the truth file\'s quarter, partner or booked amount differs from the books')
                true_amt = want.get((row['quarter'], row['partner_id'], row['kind']), 0)
                try:
                    if cents(p.get('true_amount', '')) != true_amt:
                        fail('planted', f'{p.get("entry_id")}: true_amount differs from the rules\' amount')
                except ValueError:
                    fail('planted', f'{p.get("entry_id")}: true_amount is not a two-decimal amount')
                kind, pid, lk = p.get('kind'), row['partner_id'], row['kind']
                fits = {'gp_partner_charged': pid in gp_ids,
                        'side_letter_cut_not_applied': pid in sl_ids and lk == 'regular',
                        'side_letter_catch_up_full_rate': pid in sl_ids and lk == 'catch_up',
                        'catch_up_wrong_days': lk == 'catch_up' and pid not in gp_ids,
                        'commitment_taken_wrong': lk == 'regular' and pid not in gp_ids}.get(kind)
                if fits is False:
                    fail('planted', f'{p.get("entry_id")}: the kind {kind} does not fit this partner and line')
    else:
        counts['booked_vs_check'] = 'skipped: no --recompute given'
    for p in planted:
        if p.get('kind') not in PLANTED_KINDS:
            fail('planted', f'unknown planted kind {p.get("kind")}')

    # the true terms against the books and the text
    for f in FIELDS:
        if f not in terms:
            if f not in removed_fields(truth):
                fail('true terms', f'{f} is missing from the true terms')
    for f, v in ONE_VALUE.items():
        if f in terms and terms[f].get('value') != v:
            fail('true terms', f'{f} must be {v!r}')
    if terms.get('first_close_date', {}).get('value') not in (None, F.fund['first_close']):
        fail('true terms', 'first_close_date differs from the books')
    if 'fee_free' in terms and sorted(terms['fee_free']['value']) != sorted(gp_ids):
        fail('true terms', 'fee_free differs from the books\' GP partner')
    sl = terms.get('side_letters', {}).get('value') or []
    if holders and [s.get('partner_id') for s in sl] != [h['partner_id'] for h in holders]:
        fail('true terms', 'side_letters names a partner other than the books\' side-letter holder')
    r_in = terms.get('rate_in_period', {}).get('value')
    r_after = terms.get('rate_after_period', {}).get('value')
    if r_in and r_after and float(r_after) >= float(r_in):
        fail('true terms', 'the after-period rate is not lower than the in-period rate')
    for s in sl:
        if r_after and float(s.get('cut_points', '0')) >= float(r_after):
            fail('true terms', 'the cut leaves a rate at or below zero')
    removed = truth.get('removed')
    for f, t in terms.items():
        if f not in FIELDS:
            continue
        if f in removed_fields(truth):
            continue
        clauses = t.get('clauses') or []
        if not clauses:
            fail('truth and text', f'{f}: no clause given')
            continue
        c = F.clause(t.get('doc_id', ''), clauses[0])
        if not c:
            fail('truth and text', f'{f}: clause {clauses[0]} not found in {t.get("doc_id")}')
            continue
        sent = t.get('sentence', '')
        if not T.quote_in_clause(sent, c['text']):
            fail('truth and text', f'{f}: its sentence is not word for word one sentence of clause {clauses[0]}')
        elif T.normalize(sent) not in T.sentences(c['text']):
            fail('truth and text', f'{f}: its sentence is part of a sentence, not the whole sentence')
        raw = F.docs[t.get('doc_id')][0]
        if raw.count(sent) != 1:
            fail('truth and text', f'{f}: its sentence must appear exactly once, on one line, in {t.get("doc_id")}.md')
        if f in ONE_VALUE or f in ('fee_free', 'later_close'):
            for neg in NEGATIONS:
                if re.search(r'(?<![a-z])' + re.escape(neg) + r'(?![a-z])', sent.lower()):
                    fail('truth and text', f'{f}: its sentence says "{neg}"')
        if not T.groups_match(sent, f):
            fail('truth and text', f'{f}: its sentence lacks the key words of WRITING-RULES 1.3')
        ok, why = T.value_in_quote(f, t.get('value'), sent)
        if not ok:
            fail('truth and text', f'{f}: {why}')

    # the agreement's shape and words
    agr = F.docs.get('agreement')
    if not agr:
        fail('agreement', 'agreement.md is missing')
    else:
        lines = agr[0].splitlines()
        if len(lines) < 3 or not lines[0].startswith('# ') or lines[1].strip() != SAMPLE_AGREEMENT or not agr[1]['dated']:
            fail('agreement', 'the first three lines must be the title, the sample line and the Dated line')
        words = len(re.findall(r"[A-Za-z0-9'%$.-]+", agr[0]))
        counts['agreement_words'] = words
        if not 1200 <= words <= 2500:
            fail('agreement', f'{words} words; 1,200 to 2,500 required')
        # The fee section is the section of the first fee term whose clause is still in the agreement (a
        # missing-term copy may have lost the rate's whole clause).
        sec = None
        for f in ('rate_in_period', 'rate_after_period', 'investment_period', 'full_quarter', 'part_quarter', 'billing'):
            main = (terms.get(f, {}).get('clauses') or [None])[0]
            sec = next((c['section'] for c in agr[1]['clauses'] if c['clause'] == main), None)
            if sec:
                break
        fee_text = ' '.join(c['heading'] + ' ' + c['text'] for c in agr[1]['clauses'] if c['section'] == sec)
        fee_words = len(re.findall(r"[A-Za-z0-9'%$.-]+", fee_text)) + len(re.findall(r'\S+', sec or ''))
        counts['fee_section_words'] = fee_words
        if not 500 <= fee_words <= 700:
            fail('agreement', f'the fee section is {fee_words} words; 500 to 700 required')
        body = '\n'.join(agr[0].splitlines()[3:])
        check_words(body, 'agreement', fail)
        if '$' in agr[0]:
            fail('agreement', 'a "$" figure in the agreement')
        if agr[1]['dated'] and agr[1]['dated'] > F.fund['first_close']:
            fail('agreement', 'the agreement is dated after the first close')
        for f, t in terms.items():
            if f in FIELDS and t.get('doc_id') == 'agreement' and f not in removed_fields(truth):
                c = F.clause('agreement', (t.get('clauses') or [''])[0])
                if c and c['section'] != sec:
                    fail('agreement', f'{f}: its clause is outside the fee section')
        stated_values(F, terms, truth, sec, fc, ipend, inv, fail)
    for doc_id, (raw, parsed) in F.docs.items():
        if doc_id.startswith('side-letter'):
            lines = raw.splitlines()
            if len(lines) < 3 or lines[1].strip() != SAMPLE_LETTER or not parsed['dated']:
                fail('side letter', f'{doc_id}: the first three lines must be the title, the sample line and the Dated line')
            check_words('\n'.join(raw.splitlines()[3:]), doc_id, fail)
            if '$' in raw:
                fail('side letter', f'{doc_id}: a "$" figure')
            low = raw.lower()
            after_clause = (terms.get('rate_after_period', {}).get('clauses') or ['@@'])[0].lower()
            later_clause = (terms.get('later_close', {}).get('clauses') or ['@@'])[0].lower()
            if 'side_letters' in removed_fields(truth):
                pass  # the copy removed the cut's own sentence, which named the periods it covers
            elif 'after the investment period' not in low and after_clause not in low:
                fail('side letter', f'{doc_id}: does not say the cut applies after the investment period')
            if 'catch-up' not in low and later_clause not in low:
                fail('side letter', f'{doc_id}: does not say the cut applies to the catch-up')
    for p in sorted(F.folder.iterdir()):
        if p.is_file() and p.suffix in ('.md', '.csv', '.json'):
            text = p.read_text()
            if re.search('[\u2013\u2014]', text):
                fail('dashes', f'{p.name} holds an em or en dash')
            if ADDRESS.search(text):
                fail('addresses', f'{p.name} holds an email or web address')
        if fresh and not writer and p.name not in B2_FILES:
            fail('stray files', f'{p.name} is not a fund file')

    # names from the pool only
    pool_path = HERE / 'name-pool.json'
    if pool_path.exists():
        pool = json.loads(pool_path.read_text())
        allowed = {x['name'] for x in pool.get('investors', [])} | {x['name'] for x in pool.get('companies', [])}
        for fam in pool.get('funds', []):
            allowed |= {fam['fund'], fam['gp_partner'], fam['manager']}
        for r in inv:
            if r['name'] not in allowed:
                fail('names', f'{r["partner_id"]}: {r["name"]!r} is not in the name pool')
        for r in pos:
            if r['company'] not in allowed:
                fail('names', f'{r["position_id"]}: {r["company"]!r} is not in the name pool')
        if F.fund['name'] not in allowed:
            fail('names', 'the fund name is not in the name pool')
    else:
        counts['names'] = 'skipped: no name-pool.json beside this file'

    # quarters.json
    if F.quarters is None:
        if not writer:  # a fresh fund's writer never writes quarters.json; code writes it inside the seal
            fail('quarters', 'quarters.json is missing')
    else:
        qs = F.quarters.get('quarters', {})
        for q, v in qs.items():
            if v.get('as_of') != q_bounds(q)[1].isoformat():
                fail('quarters', f'{q}: as_of must be the quarter\'s last day')
        if ipend and F.quarters.get('main') and F.quarters['main'] != qof(ipend):
            fail('quarters', 'main is not the quarter the investment period ends in')
        if last_q and F.quarters.get('second') and F.quarters['second'] != last_q:
            fail('quarters', 'second is not the last later close\'s quarter')

    # fresh-fund constraints
    if fresh:
        fresh_checks(F, terms, truth, inv, fees, gps, comm, total, fc, later, ipend, pos, planted, last_q, exclude, fail, counts)

    # the missing-term copy
    if missing_of:
        missing_checks(F, pathlib.Path(missing_of), truth, fail)

    # the manifest
    man = F.folder / 'manifest.json'
    if man.exists():
        import hashlib
        files = json.loads(man.read_text()).get('files', {})
        present = {p.name for p in F.folder.iterdir() if p.is_file() and p.name != 'manifest.json'}
        if set(files) != present:
            fail('manifest', f'manifest lists {sorted(set(files) ^ present)} differently from the folder')
        for name, h in files.items():
            p = F.folder / name
            if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() != h:
                fail('manifest', f'{name}: fingerprint differs from the manifest')
    return finish(failures, counts)


def check_words(text, where, fail):
    low = text.lower()
    for ph in T.WORDS['judgment_phrases']:
        if re.search(r'(?<![a-z])' + re.escape(ph) + r'(?![a-z])', low):
            fail('judgment', f'{where}: "{ph}" leaves a term to judgment')
    # every number form must be a listed one (WRITING-RULES 1.4)
    for m in re.finditer(r'%', text):
        if not re.search(r'(?<![\d.])\d{1,2}\.\d{2}$', text[:m.start()]):
            fail('number forms', f'{where}: a percent sign without a two-decimal figure: "{text[max(0, m.start() - 20):m.end()]}"')
    for m in re.finditer(r'\bpercent\b', text):
        before, after = text[:m.start()], text[m.end():]
        if not (re.search(r'(?<![\d.])\d{1,2}\.\d{2}\s$', before) or re.match(r'\s\(\d{1,2}\.\d{2}%\)', after)):
            fail('number forms', f'{where}: "percent" not in a listed form: "{text[max(0, m.start() - 30):m.end() + 12]}"')
    for m in re.finditer(r'\bpercentage points?\b', text):
        if not re.search(r'(?<![\d.])\d\.\d{2}\s$', text[:m.start()]):
            fail('number forms', f'{where}: "percentage point" without a two-decimal figure')
    for m in re.finditer(r'\bbasis points?\b', text):
        before, after = text[:m.start()].lower(), text[m.end():]
        if not (re.search(r'(?<![\d.])\d{1,3}\s$', before) or
                (re.search(r'[a-z-]+\s$', before) and re.match(r'\s\(\d\.\d{2} percentage points?\)', after))):
            fail('number forms', f'{where}: "basis points" not in a listed form')
    for m in re.finditer(r'\banniversary\b', text.lower()):
        before = text.lower()[:m.start()]
        if not re.search(r'(\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)|\b\d{1,2}(st|nd|rd|th))\s$', before):
            fail('number forms', f'{where}: "anniversary" not in a listed form')
    for m in re.finditer(r'\b(\d{1,2})\s*(/|-)\s*(\d{1,2})\s*(/|-)\s*(\d{2,4})\b', text):
        fail('number forms', f'{where}: a date in a form that is not listed: "{m.group(0)}"')
    if re.search(r'\bper cent\b|\bbps\b', text, re.I):
        fail('number forms', f'{where}: "per cent" or "bps" is not a listed form')


def fresh_checks(F, terms, truth, inv, fees, gps, comm, total, fc, later, ipend, pos, planted, last_q, exclude, fail, counts):
    if not 10 <= len(inv) <= 14:
        fail('fresh', f'{len(inv)} partners; 10 to 14 required')
    if gps:
        share = comm[gps[0]['partner_id']] / total
        if not 0.01 <= share <= 0.03:
            fail('fresh', 'the GP partner is not 1% to 3% of total commitments')
    if not 3_000_000_000 <= total <= 15_000_000_000:
        fail('fresh', 'total commitments are not between $30,000,000 and $150,000,000')
    for p in fees:
        v = comm[p['partner_id']]
        if v % 25_000_000 or not 0.02 <= v / total <= 0.20:
            fail('fresh', f'{p["partner_id"]}: commitment not a step of $250,000 between 2% and 20% of the total')
    if not 1 <= len(later) <= 2:
        fail('fresh', f'{len(later)} later-close partners; one or two required')
    if later and not any(c != q_bounds(qof(c))[0] for c in later.values()):
        fail('fresh', 'no later close falls mid-quarter')
    first_day, last_day = q_bounds(qof(fc))
    if fc in (first_day, last_day) or (fc.month, fc.day) in ((2, 15), (2, 29)):
        fail('fresh', 'the first close is a quarter\'s first or last day, Feb 15 or Feb 29')
    years = (terms.get('investment_period', {}).get('value') or {}).get('years_after_first_close')
    if years not in (3, 5):
        fail('fresh', 'the period is not 3 or 5 years')
    if ipend:
        s, e = q_bounds('2026-Q3')
        if not s < ipend < e:
            fail('fresh', f'the investment period ends {ipend}, not inside Q3 2026 away from its first and last day')
    r_in = terms.get('rate_in_period', {}).get('value')
    r_after = terms.get('rate_after_period', {}).get('value')
    cut = ((terms.get('side_letters', {}).get('value') or [{}])[0]).get('cut_points')
    if r_in not in MENU_IN:
        fail('fresh', f'in-period rate {r_in} is not on the menu')
    if r_after not in MENU_AFTER:
        fail('fresh', f'after-period rate {r_after} is not on the menu')
    try:
        cv = round(float(cut) * 100)
        if cv % 5 or not 10 <= cv <= 50 or cv == 25:
            fail('fresh', f'cut {cut} is not a multiple of 0.05 between 0.10 and 0.50 other than 0.25')
    except (TypeError, ValueError):
        fail('fresh', 'no side-letter cut')
    if exclude:
        ex = json.loads(pathlib.Path(exclude).read_text())
        if r_in in ex.get('rate_in_period', []):
            fail('fresh', 'the in-period rate equals an excluded value')
        if r_after in ex.get('rate_after_period', []):
            fail('fresh', 'the after-period rate equals an excluded value')
        if cut in ex.get('cut_points', []):
            fail('fresh', 'the cut equals an excluded value')
        used = {x['name'] for x in inv} | {e['company'] for e in pos} | {F.fund['name']}
        if used & set(ex.get('names', [])):
            fail('fresh', 'a name is used in a practice fund')
    ids = {e['position_id'] for e in pos}
    if not 8 <= len(ids) <= 14:
        fail('fresh', f'{len(ids)} positions; 8 to 14 required')
    q2s, q2e = q_bounds('2026-Q2')
    kinds_q2 = {e['kind'] for e in pos if q2s <= d(e['date']) <= q2e}
    if not {'sale', 'write_off'} <= kinds_q2:
        fail('fresh', 'no sale and write-off dated in Q2 2026')
    kinds = {e['kind'] for e in pos}
    for k in ('partial_sale', 'write_down'):
        if k not in kinds:
            fail('fresh', f'no {k}')
    if sum(1 for e in pos if e['kind'] == 'buy') <= len(ids):
        fail('fresh', 'no purchase beyond the first buy of each position')
    held = sum(cents(e['cost_change']) for e in pos if d(e['date']) <= q2e)
    if held <= 0:
        fail('fresh', 'held cost on 2026-06-30 is not above zero')
    second = [p for p in planted if p.get('quarter') == last_q]
    if len(planted) != 1 or len(second) != 1:
        fail('fresh', f'{len(planted)} planted lines; exactly one, in the second quarter, is required')
    lines_main = sum(1 for p in fees if p['close_date'] <= '2026-06-30')
    lines_second = sum(1 for p in fees if last_q and qof(d(p['close_date'])) <= last_q)
    counts['lines_main'], counts['lines_second'] = lines_main, lines_second
    if not (9 <= lines_main <= 13 and 9 <= lines_second <= 13):
        fail('fresh', 'each scored quarter needs 9 to 13 fee partners\' lines')


def missing_checks(F, orig, truth, fail):
    rem = truth.get('removed')
    if not rem:
        fail('missing copy', 'the truth file has no "removed" entry')
        return
    for p in sorted(orig.iterdir()):
        if not p.is_file() or p.name in ('manifest.json', 'quarters.json'):
            continue
        q = F.folder / p.name
        if not q.exists():
            fail('missing copy', f'{p.name} is missing from the copy')
            continue
        if p.read_bytes() == q.read_bytes():
            continue
        if p.name == 'fund.json':
            fa, fb = json.loads(p.read_text()), json.loads(q.read_text())
            fa['fund_id'] = fb.get('fund_id')
            if fa != fb:
                fail('missing copy', 'fund.json differs by more than its fund_id')
            continue
        a, b = p.read_text(), q.read_text()
        sent = rem.get('sentence', '')
        if a.count(sent) != 1 or a.replace(sent, '', 1).replace('  ', ' ') not in (b, b.replace('  ', ' ')):
            # allow the single space after the removed sentence to go with it
            if a.replace(sent + ' ', '', 1) != b and a.replace(' ' + sent, '', 1) != b and a.replace(sent, '', 1) != b:
                fail('missing copy', f'{p.name} differs by more than the one removed sentence')


def removed_fields(truth):
    rem = truth.get('removed') or {}
    return set(rem.get('fields') or ([rem['field']] if rem.get('field') else []))


def stated_values(F, terms, truth, sec, fc, ipend, inv, fail):
    """Every rate, cut, period and date written in the fee section or a side letter is a true value, and each of the
    first closing date and the four fee-setting terms is stated by exactly one sentence across the documents."""
    v = lambda f: (terms.get(f) or {}).get('value')  # noqa: E731
    r_in, r_after = v('rate_in_period'), v('rate_after_period')
    cut = ((v('side_letters') or [{}])[0]).get('cut_points')
    years = (v('investment_period') or {}).get('years_after_first_close')
    from fractions import Fraction as Fr

    def minus(a, b):
        x = Fr(a) - Fr(b)
        return f'{x.numerator * 100 // x.denominator // 100}.{x.numerator * 100 // x.denominator % 100:02d}'
    rates = {r for r in (r_in, r_after) if r}
    if cut:
        rates |= {minus(r, cut) for r in list(rates)}
    dates = {fc.isoformat()} | ({ipend.isoformat()} if ipend else set()) | {r['close_date'] for r in inv}
    texts = []
    agr = F.docs.get('agreement')
    if agr:
        texts.append(('agreement fee section', ' '.join(c['heading'] + ' ' + c['text'] for c in agr[1]['clauses']
                                                         if c['section'] == sec)))
    for doc_id, (raw, parsed) in F.docs.items():
        if doc_id.startswith('side-letter'):
            texts.append((doc_id, ' '.join(c['text'] for c in parsed['clauses'])))
    removed = removed_fields(truth)
    for where, text in texts:
        if T.parse_rates(text) - rates and 'rate_in_period' not in removed and 'rate_after_period' not in removed:
            fail('stated values', f'{where}: a rate that is not one of the true rates')
        if cut and T.parse_cuts(text) - {cut}:
            fail('stated values', f'{where}: a cut that is not the true cut')
        if years and T.parse_periods(text) - {years}:
            fail('stated values', f'{where}: a period that is not the true period')
        if T.parse_dates(text) - dates:
            fail('stated values', f'{where}: a date that is not a closing date or the period end')
    for f in ('first_close_date', 'investment_period', 'rate_in_period', 'rate_after_period', 'side_letters'):
        if f in removed:
            continue
        n = 0
        for doc_id, (raw, parsed) in F.docs.items():
            for c in parsed['clauses']:
                n += sum(1 for s in T.sentences(c['text']) if T.groups_match(s, f))
        if n != 1:
            fail('stated values', f'{f}: {n} sentences hold its key words; exactly one must')


def finish(failures, counts):
    return {'pass': not failures, 'failures': [{'check': c, 'message': m} for c, m in failures], 'counts': counts}


if __name__ == '__main__':
    args = sys.argv[1:]
    if len(args) < 2:
        print('usage: check_fund.py <fund-folder> <truth-file> [--fresh] [--recompute PATH] [--exclude FILE] [--missing-of FOLDER]',
              file=sys.stderr)
        sys.exit(2)

    def opt(name):
        return args[args.index(name) + 1] if name in args else None
    out = check(args[0], args[1], fresh='--fresh' in args, recompute=opt('--recompute'), exclude=opt('--exclude'),
                missing_of=opt('--missing-of'), writer='--writer' in args, quiet='--quiet' in args)
    print(json.dumps(out, indent=1))
    sys.exit(0 if out['pass'] else 1)
