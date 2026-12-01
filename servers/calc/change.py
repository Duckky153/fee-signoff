"""What changed from last quarter: the closed list of causes (check/RULES.md A10), the priority list that picks the one
sentence shown, and the total change. No amount per cause: with two causes in one quarter it depends on the order."""
import datetime as dt

from fees import lines, q_bounds, q_prev, qof, total

PRIORITY = [4, 5, 6, 2, 3, 1, 7]   # the empty fifth slot (a rate or cut change) cannot occur under these agreements


def has_after_piece(terms, q):
    return q_bounds(q)[1] > terms.period_end


def causes(terms, books, q):
    """The set of causes that apply in quarter q, from the dates and the books only."""
    fc, ipend = terms.first_close, terms.period_end
    p = q_prev(q)
    qs, qe = q_bounds(q)
    ps, pe = q_bounds(p)
    later = [x for x in books.partners if x['kind'] == 'fee' and x['close_date'] > fc]
    found = set()
    if p == qof(fc) and fc != ps:
        found.add(1)
    if any(qof(x['close_date']) == q for x in later):
        found.add(2)
    if any(qof(x['close_date']) == p for x in later):
        found.add(3)
    if qs <= ipend < qe:
        found.add(4)
    if qs > ipend and ps <= ipend:
        found.add(5)
    if has_after_piece(terms, p) and has_after_piece(terms, q):
        if books.held_cost(pe) != books.held_cost(ps - dt.timedelta(days=1)):
            found.add(6)
    if not found:
        found.add(7)
    return found


def shown(found):
    return next(c for c in PRIORITY if c in found)


def change(terms, books, q):
    """Last quarter's total, the total change, the set of causes, the shown cause, and whether the change is
    unexplained (no cause from 1 to 6 while the total moved)."""
    rows_q, rows_p = lines(terms, books, q), lines(terms, books, q_prev(q))
    t_q, t_p = total(rows_q), total(rows_p)
    found = causes(terms, books, q)
    return {'last_quarter': q_prev(q), 'last_total': t_p, 'total': t_q, 'change': t_q - t_p,
            'causes': sorted(found), 'shown': shown(found), 'unexplained': found == {7} and t_q != t_p}
