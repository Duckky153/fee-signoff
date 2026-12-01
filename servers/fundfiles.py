"""Read one made-up fund's files, as of one date. Read-only; standard library only.

Both servers use it. As of a date, only rows dated on or before it exist (check/RULES.md A9): partners whose close
date is on or before it, position events dated on or before it, documents dated on or before it. Booked fees are
read only by booked(), which the books server never calls.
"""
import csv
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'calc'))
import textrules as T  # noqa: E402


def d(s):
    return dt.date.fromisoformat(s)


def qof(day):
    return f'{day.year}-Q{(day.month - 1) // 3 + 1}'


def q_bounds(q):
    y, n = int(q[:4]), int(q[-1])
    start = dt.date(y, 3 * n - 2, 1)
    end = dt.date(y + (n == 4), 1 if n == 4 else 3 * n + 1, 1) - dt.timedelta(days=1)
    return start, end


def q_prev(q):
    y, n = int(q[:4]), int(q[-1])
    return f'{y - (n == 1)}-Q{4 if n == 1 else n - 1}'


def q_next(q):
    y, n = int(q[:4]), int(q[-1])
    return f'{y + (n == 4)}-Q{1 if n == 4 else n + 1}'


def read_csv(path):
    lines = [ln for ln in pathlib.Path(path).read_text().splitlines() if not ln.startswith('#')]
    return list(csv.DictReader(lines))


def cents(s):
    neg = s.startswith('-')
    whole, frac = s.lstrip('-').split('.')
    v = int(whole) * 100 + int(frac)
    return -v if neg else v


def money(c):
    sign = '-' if c < 0 else ''
    c = abs(c)
    return f'{sign}{c // 100}.{c % 100:02d}'


class Fund:
    def __init__(self, folder, as_of):
        self.folder = pathlib.Path(folder)
        self.as_of = d(as_of)
        self.meta = json.loads((self.folder / 'fund.json').read_text())
        self.first_close = d(self.meta['first_close'])
        self.partners = [r for r in read_csv(self.folder / 'investors.csv') if d(r['close_date']) <= self.as_of]
        self.events = sorted((r for r in read_csv(self.folder / 'positions.csv') if d(r['date']) <= self.as_of),
                             key=lambda r: (r['date'], r['event_id']))

    def quarter(self):
        """The as-of quarter: the quarter that ends on the as-of date (the last closed quarter)."""
        q = qof(self.as_of)
        if q_bounds(q)[1] != self.as_of:
            raise ValueError('the as-of date is not a quarter end')
        return q

    def held_cost(self, day):
        """Held cost in cents at the end of a day (RULES.md A4), from events on or before both that day and as-of."""
        return sum(cents(e['cost_change']) for e in self.events if d(e['date']) <= day)

    def documents(self):
        """Every document dated on or before the as-of date: id, title, kind, date, and the side letter's partner."""
        holders = {r['side_letter_id']: r['partner_id'] for r in self.partners if r['side_letter_id']}
        out = []
        for p in sorted(self.folder.glob('*.md')):
            parsed = T.parse_document(p.read_text())
            if not parsed['dated'] or d(parsed['dated']) > self.as_of:
                continue
            kind = 'side_letter' if p.stem.startswith('side-letter') else 'agreement'
            entry = {'doc_id': p.stem, 'title': parsed['title'], 'kind': kind, 'date': parsed['dated']}
            if kind == 'side_letter':
                entry['partner_id'] = holders.get(p.stem)
            out.append(entry)
        return out

    def document(self, doc_id):
        if doc_id not in {x['doc_id'] for x in self.documents()}:
            return None
        return T.parse_document((self.folder / f'{doc_id}.md').read_text())

    def booked(self):
        """Booked fee lines dated on or before the as-of date. The calculator's only; the books server never calls it."""
        return [r for r in read_csv(self.folder / 'fees_booked.csv') if d(r['booked_date']) <= self.as_of]

    def ledger_entry(self, q):
        for r in read_csv(self.folder / 'ledger.csv'):
            if r['quarter'] == q and d(r['booked_date']) <= self.as_of:
                return r['entry_id']
        return None
