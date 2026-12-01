"""The arithmetic: every partner's fee for a quarter, from the accepted terms and the books (check/RULES.md part A).

Exact fractions throughout; one rounding per partner per quarter, half a cent up; a catch-up is the sum of rounded
quarters; totals are sums of rounded lines. No input or output: the server passes in plain values.
"""
import datetime as dt
from fractions import Fraction as F
import math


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


def round_cents(x):
    """x is an exact amount in cents; half a cent rounds up (RULES.md A5.2). Never Python's round()."""
    return math.floor(x + F(1, 2))


def pct(s):
    """A percent string such as "2.25" as an exact fraction of one."""
    return F(s) / 100


class Terms:
    """The values the fee depends on, from accepted terms."""
    def __init__(self, first_close, years, rate_in, rate_after, cuts):
        self.first_close = first_close            # date
        self.years = years                        # whole years
        self.rate_in, self.rate_after = rate_in, rate_after   # percent strings
        self.cuts = cuts                          # {partner_id: cut percent string}
        anniv = first_close.replace(year=first_close.year + years) if not (
            first_close.month == 2 and first_close.day == 29) else dt.date(first_close.year + years, 2, 28)
        self.period_end = anniv - dt.timedelta(days=1)


class Books:
    """The plain books: partners (dicts with id, kind, commitment cents, close date), held_cost(day) in cents."""
    def __init__(self, partners, held_cost):
        self.partners = partners
        self.held_cost = held_cost
        self.c_all = sum(p['commitment'] for p in partners)


def pieces(terms, books, partner, q):
    """The pieces of quarter q for one partner, as if it were a partner from the first close (catch-ups use this too).
    Each piece: kind ('in' or 'after'), first day, last day, days, days in quarter, base (cents), rate (percent string),
    exact amount (cents)."""
    qs, qe = q_bounds(q)
    start = max(qs, terms.first_close)
    if start > qe:
        return []
    D = (qe - qs).days + 1
    cut = F(terms.cuts.get(partner['id'], '0'))
    out = []
    if start <= terms.period_end:
        last = min(terms.period_end, qe)
        n = (last - start).days + 1
        rate = F(terms.rate_in) - cut
        amount = rate / 100 * partner['commitment'] / 4 * F(n, D)
        out.append({'kind': 'in', 'first': start, 'last': last, 'days': n, 'days_in_quarter': D,
                    'base': partner['commitment'], 'rate': rate, 'amount': amount})
    a_start = max(start, terms.period_end + dt.timedelta(days=1))
    if qe >= a_start:
        n = (qe - a_start).days + 1
        rate = F(terms.rate_after) - cut
        held = books.held_cost(qs - dt.timedelta(days=1))
        share = F(partner['commitment'], books.c_all) * held
        amount = rate / 100 * share / 4 * F(n, D)
        out.append({'kind': 'after', 'first': a_start, 'last': qe, 'days': n, 'days_in_quarter': D,
                    'base': share, 'held_cost': held, 'rate': rate, 'amount': amount})
    return out


def quarter_fee(terms, books, partner, q):
    ps = pieces(terms, books, partner, q)
    return round_cents(sum((p['amount'] for p in ps), F(0))), ps


def lines(terms, books, q):
    """Every partner's line in quarter q: regular, catch_up or none (RULES.md A6). Returns a list of dicts in partner
    order: id, kind, line, fee (cents), and for each quarter it covers, its pieces."""
    fc = terms.first_close
    out = []
    for p in books.partners:
        close = p['close_date']
        row = {'id': p['id'], 'kind': p['kind'], 'line': 'none', 'fee': 0, 'quarters': []}
        if p['kind'] == 'gp':
            out.append(row)
            continue
        if close == fc or qof(close) < q:
            if qof(close) <= q and q_bounds(q)[1] >= fc:
                fee, ps = quarter_fee(terms, books, p, q)
                row.update(line='regular', fee=fee, quarters=[{'quarter': q, 'fee': fee, 'pieces': ps}])
        elif qof(close) == q:
            total, qs = 0, []
            k = qof(fc)
            while k <= q:
                fee, ps = quarter_fee(terms, books, p, k)
                qs.append({'quarter': k, 'fee': fee, 'pieces': ps})
                total += fee
                k = q_next(k)
            row.update(line='catch_up', fee=total, quarters=qs)
        out.append(row)
    return out


def total(rows):
    return sum(r['fee'] for r in rows)
