"""From accepted terms and the books to result.json's content: every row, the comparison with the booked fees, last
quarter's total, the change, and the note's kind. The server and the no-model steps (true terms, no-AI) both call it."""
import datetime as dt
import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import fundfiles as FF  # noqa: E402
from fees import Books, Terms, lines, total  # noqa: E402
import change as CH  # noqa: E402
import render  # noqa: E402


def to_terms(t):
    v = lambda f: t[f]['value']  # noqa: E731
    return Terms(FF.d(v('first_close_date')), v('investment_period')['years_after_first_close'],
                 v('rate_in_period'), v('rate_after_period'), {s['partner_id']: s['cut_points'] for s in v('side_letters')})


def to_books(fund):
    partners = [{'id': p['partner_id'], 'name': p['name'], 'kind': p['kind'], 'commitment': FF.cents(p['commitment']),
                 'close_date': FF.d(p['close_date']), 'close_number': int(p['close_number']),
                 'side_letter': bool(p['side_letter_id'])} for p in fund.partners]
    return Books(partners, fund.held_cost)


def fmt_rate(fr):
    """An exact percent as text with two decimals (rates and cuts here always have two)."""
    return f'{fr:.2f}' if isinstance(fr, float) else f'{float(fr):.2f}'


def compute(terms_in, fund, quarter):
    """result.json's content (without file paths and note path, which the server adds)."""
    terms, books = to_terms(terms_in), to_books(fund)
    rows = lines(terms, books, quarter)
    booked = {}
    for b in fund.booked():
        if b['quarter'] == quarter:
            x = booked.setdefault(b['partner_id'], [0, []])
            x[0] += FF.cents(b['amount'])
            x[1].append(b['entry_id'])
    src = {f: terms_in[f]['source']['clause'] for f in terms_in}
    out_rows = []
    by_id = {p['id']: p for p in books.partners}
    for r in rows:
        p = by_id[r['id']]
        bk, entries = booked.get(r['id'], [0, []])
        pieces = []
        for q in r['quarters']:
            for pc in q['pieces']:
                clauses = [src['rate_in_period'] if pc['kind'] == 'in' else src['rate_after_period']]
                if pc['days'] != pc['days_in_quarter']:
                    clauses.append(src['part_quarter'])
                if pc['kind'] == 'after':
                    clauses.append(src['held_cost_share'])
                if r['id'] in terms.cuts:
                    clauses.append(terms_in['side_letters']['source']['doc_id'].replace('-', ' ') + ', clause ' + src['side_letters'])
                if r['line'] == 'catch_up':
                    clauses.append(src['later_close'])
                piece = {'quarter': q['quarter'], 'base_kind': 'commitment' if pc['kind'] == 'in' else 'share_of_held_cost',
                         'base': FF.money(int(pc['base'])) if pc['kind'] == 'in' else f'{float(pc["base"]) / 100:.2f}',
                         'rate': fmt_rate(pc['rate']), 'days': pc['days'], 'days_in_quarter': pc['days_in_quarter'],
                         'first_day': pc['first'].isoformat(), 'last_day': pc['last'].isoformat(),
                         'quarter_fee': FF.money(q['fee']), 'clauses': clauses}
                if pc['kind'] == 'after':
                    piece['held_cost'] = FF.money(pc['held_cost'])
                pieces.append(piece)
        kinds = {pc['kind'] for q in r['quarters'] for pc in q['pieces']}
        if r['kind'] == 'gp':
            clause_main = src['fee_free']
        elif r['line'] == 'catch_up':
            clause_main = src['later_close']
        else:
            clause_main = ', '.join(src[f] for f, kd in (('rate_in_period', 'in'), ('rate_after_period', 'after')) if kd in kinds)
        if r['id'] in terms.cuts and r['line'] != 'none':
            clause_main += ', SL ' + src['side_letters']
        out_rows.append({'partner_id': r['id'], 'name': p['name'], 'kind': 'gp' if p['kind'] == 'gp' else 'fee',
                         'line': r['line'], 'pieces': pieces, 'fee': FF.money(r['fee']), 'booked': FF.money(bk),
                         'booked_entry': ','.join(entries) or None, 'ties': bk == r['fee'], 'clause': clause_main,
                         'commitment': FF.money(p['commitment']), 'close_number': p['close_number'],
                         'close_date': p['close_date'].isoformat(), 'side_letter': p['side_letter']})
    total_fee = total(rows)
    total_booked = sum(v[0] for v in booked.values())
    ch = CH.change(terms, books, quarter)
    tie = sum(1 for r in out_rows if r['ties'])
    content = {
        'fund_id': fund.meta['fund_id'], 'fund_name': fund.meta['name'], 'quarter': quarter,
        'as_of': fund.as_of.isoformat(), 'rows': out_rows,
        'total': {'fee': FF.money(total_fee), 'booked': FF.money(total_booked), 'ledger_entry': fund.ledger_entry(quarter)},
        'tie_count': {'tie': tie, 'lines': len(out_rows)},
        'last_quarter': {'quarter': ch['last_quarter'], 'total': FF.money(ch['last_total'])},
        'total_change': FF.money(ch['change']), 'causes': ch['causes'], 'shown_cause': ch['shown'],
        'unexplained_change': ch['unexplained'],
        'period_end': terms.period_end.isoformat(), 'held_cost_measured': (FF.q_bounds(quarter)[0] - dt.timedelta(days=1)).isoformat(),
        'held_cost': FF.money(fund.held_cost(FF.q_bounds(quarter)[0] - dt.timedelta(days=1))),
        'commitments_paying': FF.money(sum(p['commitment'] for p in books.partners if p['kind'] == 'fee')),
        'note_kind': 'signoff_note' if tie == len(out_rows) else 'question_for_accountants',
    }
    # The fee-setting terms of the quarter (check/RULES.md A11).
    kinds = {pc['kind'] for r in rows for q in r['quarters'] for pc in q['pieces']}
    qs, qe = FF.q_bounds(quarter)
    setting = []
    if qs <= terms.period_end < qe or qs > terms.period_end:
        setting.append('investment_period')
    if 'in' in kinds:
        setting.append('rate_in_period')
    if 'after' in kinds:
        setting.append('rate_after_period')
    if any(r['id'] in terms.cuts and r['line'] != 'none' for r in rows):
        setting.append('side_letters')
    content['fee_setting_terms'] = setting
    # What moved held cost between the two measuring dates (shown only when that is the cause picked).
    p_start = FF.q_bounds(ch['last_quarter'])[0]
    a, b = p_start - dt.timedelta(days=1), qs - dt.timedelta(days=1)
    words = {'buy': 'purchase', 'sale': 'sale', 'partial_sale': 'partial sale', 'write_off': 'write-off'}
    evs = [f'{words[e["kind"]]} of {e["company"]} on {render.day_words(e["date"])}' for e in fund.events
           if a < FF.d(e['date']) <= b and e['kind'] in words]
    content['change_held'] = {'from': FF.money(fund.held_cost(a)), 'to': FF.money(fund.held_cost(b)), 'events': '; '.join(evs)}
    content['change_sentence'] = render.change_sentence(content, terms_in)
    content['result_id'] = hashlib.sha256(json.dumps([terms_in, content], sort_keys=True, default=str).encode()).hexdigest()[:12]
    return content
