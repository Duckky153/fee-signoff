"""Writes the sign-off file (HTML and CSV) and the note from result.json and note_sentences.json only. Every sentence is
a fixed one with blanks; the model writes none of them."""
import datetime as dt
import html
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
S = json.loads((HERE / 'note_sentences.json').read_text())
TEMPLATE = (HERE / 'signoff_template.html').read_text()
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+')
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
ORD = {1: 'first', 2: 'second', 3: 'third', 4: 'fourth', 5: 'fifth', 6: 'sixth'}


def fill(text, **kw):
    for k, v in kw.items():
        text = text.replace(f'[{k}]', str(v))
    return text


def usd(s):
    """A two-decimal amount string as $1,234.56 (negative: -$1,234.56)."""
    neg = s.startswith('-')
    whole, frac = s.lstrip('-').split('.')
    return f'{"-" if neg else ""}${int(whole):,}.{frac}'


def signed_usd(s):
    """A change with its sign in front: -$87,833.59, +$153,464.67, $0.00."""
    if s.startswith('-'):
        return '-' + usd(s[1:])
    return ('+' if s.strip('0.') else '') + usd(s)


def num(s):
    whole, frac = s.lstrip('-').split('.')
    return f'{"-" if s.startswith("-") else ""}{int(whole):,}.{frac}'


def day_words(iso):
    d = dt.date.fromisoformat(iso)
    return f'{MONTHS[d.month - 1]} {d.day}, {d.year}'


def quarter_words(q):
    return f'Q{q[-1]} {q[:4]}'


def rate_text(r):
    return f'{r}%'


def change_sentence(res, terms):
    """The fixed sentence of the shown cause, with its blanks filled from the result and the terms."""
    c = res['shown_cause']
    s = S['causes'][str(c)]['sentence']
    src = {f: terms[f]['source']['clause'] for f in terms}
    if c == 2:
        joined = [r for r in res['rows'] if r['line'] == 'catch_up']
        r = joined[0]
        return fill(s, investor=r['name'], nth=ORD.get(r['close_number'], f'{r["close_number"]}th'),
                    date=day_words(r['close_date']), clause=src['later_close'])
    if c == 3:
        q = res['last_quarter']['quarter']
        joined = [r for r in res['rows'] if r['line'] == 'regular' and r['close_date'] > res['rows'][0]['close_date']
                  and _qof(r['close_date']) == q]
        return fill(s, investor=joined[0]['name'] if joined else 'A later investor')
    if c == 4:
        fee_rows = [r for r in res['rows'] if r['kind'] == 'fee' and r['line'] == 'regular' and not r['side_letter']]
        p = fee_rows[0]['pieces'] if fee_rows else []
        pin = next((x for x in p if x['base_kind'] == 'commitment'), None)
        paf = next((x for x in p if x['base_kind'] == 'share_of_held_cost'), None)
        return fill(s, date=day_words(res['period_end']), d1=pin['days'] if pin else 0, r1=terms['rate_in_period']['value'],
                    d2=paf['days'] if paf else 0, r2=terms['rate_after_period']['value'],
                    clauses=f'{src["rate_in_period"]}, {src["rate_after_period"]}, {src["part_quarter"]}')
    if c == 5:
        return fill(s, r2=terms['rate_after_period']['value'], clause=src['rate_after_period'])
    if c == 6:
        return fill(s, a=usd(res['change_held']['from']), b=usd(res['change_held']['to']), events=res['change_held']['events'])
    return s


def _qof(iso):
    d = dt.date.fromisoformat(iso)
    return f'{d.year}-Q{(d.month - 1) // 3 + 1}'


def base_text(s):
    """A base for the table: whole dollars without cents, other amounts with them."""
    t = usd(s)
    return t[:-3] if t.endswith('.00') else t


def row_cells(r, show_days):
    """Base, rate and days for one row, in plain text. The base is the first piece's (the commitment during the
    period); the after-period base is in the row's working and the CSV."""
    if r['kind'] == 'gp':
        return S['file']['gp_row_base'], '', ''
    ps = r['pieces']
    if r['line'] == 'catch_up':
        return base_text(r['commitment']), ps[0]['rate'] + '%', ''
    if len(ps) == 2:
        return base_text(ps[0]['base']), f'{ps[0]["rate"]}% / {ps[1]["rate"]}%', f'{ps[0]["days"]} / {ps[1]["days"]}'
    p = ps[0]
    days = f'{p["days"]}' if show_days and p['days'] != p['days_in_quarter'] else ''
    return base_text(p['base']), f'{p["rate"]}%', days


def html_file(res, terms):
    F = S['file']
    show_days = any(p['days'] != p['days_in_quarter'] for r in res['rows'] for p in r['pieces'] if r['line'] == 'regular')
    q, qe = res['quarter'], res['as_of']
    mint = []
    regs = [p for r in res['rows'] if r['line'] == 'regular' for p in r['pieces']]
    if any(p['base_kind'] == 'commitment' for p in regs):
        mint.append(fill(F['mint_in'], commitments=base_text(res['commitments_paying'])))
    if any(p['base_kind'] == 'share_of_held_cost' for p in regs):
        mint.append(fill(F['mint_after'], measured=day_words(res['held_cost_measured']), held=base_text(res['held_cost'])))
    cols = [c for c in F['columns'] if c != 'Days' or show_days]
    cls = {'Investor': 'c-name', 'Base': 'c-base num', 'Rate': 'c-rate', 'Days': 'c-days', 'Fee': 'c-fee num', 'Booked': 'c-bk num',
           'Clause': 'c-clause'}
    head = ''.join(f'<th class="{cls[c]}">{html.escape(c)}</th>' for c in cols)
    body = []
    for i, r in enumerate(res['rows'], 1):
        base, rate, days = row_cells(r, show_days)
        name = html.escape(r['name'])
        if r['line'] == 'catch_up':
            qs = [p['quarter'] for p in r['pieces']]
            name += f'<span class="sub">{html.escape(fill(F["later_label"], first_quarter=quarter_words(qs[0]), last_quarter=quarter_words(qs[-1])))}</span>'
        cents = int(r['fee'].replace('.', '').replace('-', ''))
        tie = ('<span class="tick" role="img" aria-label="ties to the books"></span>' if r['ties'] else
               '<span class="tick no" role="img" aria-label="does not tie to the books"></span>')
        cells = [f'<td class="name c-name">{name}</td>', f'<td class="num c-base">{base}</td>', f'<td class="num c-rate">{rate}</td>']
        if show_days:
            cells.append(f'<td class="num c-days">{days}</td>')
        cells += [f'<td class="num c-fee">{usd(r["fee"])}</td>', f'<td class="num c-bk">{usd(r["booked"])}{tie}</td>',
                  f'<td class="clause c-clause">{html.escape(r["clause"])}</td>']
        cls = '' if r['ties'] else ' class="miss"'
        body.append(f'<tr{cls} data-row="{i}" data-partner="{r["partner_id"]}" data-fee="{cents}">{"".join(cells)}</tr>')
    span = len(cols) - 4
    blanks = ''.join(f'<td class="{c}"></td>' for c in (['c-base', 'c-rate'] + (['c-days'] if show_days else [])))
    body.append(f'<tr class="total"><td class="c-name">{F["total"]}</td>{blanks}'
                f'<td class="num c-fee">{usd(res["total"]["fee"])}</td><td class="num c-bk">{usd(res["total"]["booked"])}</td><td class="c-clause"></td></tr>')
    short = []
    misses = [r for r in res['rows'] if not r['ties']]
    n = len(res['rows'])
    if not misses:
        short.append((F['short_ties_label'], fill(F['ties'], n=n, total=num(res['total']['fee']),
                                                 ledger_entry=res['total'].get('ledger_entry') or 'none')))
    elif len(misses) == 1:
        m = misses[0]
        short.append((F['short_not_label'], fill(F['not_tie_one'], j=1, n=n, investor=m['name'], booked=num(m['booked']),
                                                computed=num(m['fee']))))
    else:
        short.append((F['short_not_label'], fill(F['not_tie_more'], j=len(misses), n=n)))
    causes = ', '.join(S['causes'][str(c)]['name'] for c in res['causes'])
    ch = res['change_sentence'] + ' ' + fill(F['total_change'], change=signed_usd(res['total_change']))
    if len(res['causes']) > 1:
        ch += ' ' + fill(F['causes_list'], causes=causes)
    if res['unexplained_change']:
        ch += ' ' + F['unexplained']
    short.append((F['short_change_label'], ch))
    short.append((F['short_next_label'], F['next_signoff'] if not misses else F['next_question']))
    short_html = ''.join(f'<div class="srow"><div class="slabel">{html.escape(a)}</div><div class="stext">{html.escape(b)}</div></div>'
                         for a, b in short)
    fee_setting = set(res.get('fee_setting_terms', []))
    trows = []
    for f, (label, val) in S['terms_plain'].items():
        if f not in terms:
            continue
        v = terms[f]['value']
        if f == 'first_close_date':
            val = day_words(v)
        elif f == 'investment_period':
            val = fill(val, years=v['years_after_first_close'])
        elif f in ('rate_in_period', 'rate_after_period'):
            val = fill(val, value=v)
        elif f == 'fee_free':
            names = {r['partner_id']: r['name'] for r in res['rows']}
            val = fill(val, names=', '.join(names.get(x, x) for x in v))
        elif f == 'side_letters':
            names = {r['partner_id']: r['name'] for r in res['rows']}
            val = '; '.join(fill(val, name=names.get(s['partner_id'], s['partner_id']), cut=s['cut_points']) for s in v)
        mark = f' <span class="mark">{F["fee_setting_mark"]}</span>' if f in fee_setting else ''
        src = terms[f]['source']
        where = src['clause'] if src['doc_id'] == 'agreement' else f'{src["doc_id"].replace("-", " ")}, clause {src["clause"]}'
        trows.append(f'<tr><td>{html.escape(label)}{mark}</td><td>{html.escape(val)}</td><td class="clause">{html.escape(where)}</td>'
                     f'<td class="quote">{html.escape(terms[f]["quote"])}</td></tr>')
    names = sorted({t['source']['doc_id'] for t in terms.values()}, key=lambda x: (x != 'agreement', x))
    docs = ', '.join('the agreement' if x == 'agreement' else x.replace('-', ' ') for x in names)
    notes = [fill(F['note_rounding'], rounding_clause=terms['rounding']['source']['clause']),
             fill(F['note_books'], as_of=day_words(qe)), fill(F['note_docs'], documents=docs)]
    page = TEMPLATE
    for k, v in {'LABEL': F['label'], 'TITLE': html.escape(fill(F['title'], fund=res['fund_name'], quarter_words=quarter_words(q))),
                 'ITALIC': html.escape(fill(F['italic'], quarter_end=day_words(qe), as_of=day_words(qe))),
                 'BAND_FEES': F['band_fees'],
                 'MINTROW': f'<tr class="mintrow"><td colspan="{len(cols)}">' + ' &nbsp;·&nbsp; '.join(html.escape(m) for m in mint) + '</td></tr>',
                 'HEAD': head, 'BODY': ''.join(body), 'BAND_SHORT': F['band_short'], 'SHORT': short_html,
                 'BAND_TERMS': F['band_terms'], 'TERMS': ''.join(trows), 'BAND_NOTES': F['band_notes'],
                 'NOTES': ''.join(f'<p>{html.escape(x)}</p>' for x in notes)}.items():
        page = page.replace('{{' + k + '}}', v)
    return page


def csv_file(res):
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n')
    buf.write(f'# {res["fund_name"]} management fee, {res["quarter"]}, books as of {res["as_of"]}\n')
    w.writerow(['partner_id', 'name', 'kind', 'commitment', 'close_number', 'close_date', 'side_letter', 'line', 'base_kind',
                'base', 'rate', 'piece_start', 'piece_end', 'days', 'days_in_quarter', 'fee', 'booked', 'booked_entry',
                'difference', 'ties', 'clauses', 'working'])
    for r in res['rows']:
        ps = r['pieces']
        j = lambda k: ' / '.join(str(p[k]) for p in ps)  # noqa: E731
        diff = (int(r['booked'].replace('.', '')) - int(r['fee'].replace('.', '')))
        working = ' + '.join(f'{p["quarter"]} {p["base_kind"]} {p["base"]} x {p["rate"]}% / 4 x {p["days"]}/{p["days_in_quarter"]}'
                             for p in ps) or 'no fee'
        w.writerow([r['partner_id'], r['name'], r['kind'], r['commitment'], r['close_number'], r['close_date'],
                    'yes' if r['side_letter'] else 'no', r['line'], j('base_kind'), j('base'), j('rate'), j('first_day'),
                    j('last_day'), j('days'), j('days_in_quarter'), r['fee'], r['booked'], r['booked_entry'] or '',
                    f'{"-" if diff < 0 else ""}{abs(diff) // 100}.{abs(diff) % 100:02d}', 'yes' if r['ties'] else 'no',
                    ' | '.join(sorted({c for p in ps for c in p['clauses']})) or r['clause'], working])
    buf.write(f'# last quarter {res["last_quarter"]["quarter"]} total {res["last_quarter"]["total"]}; this quarter total '
              f'{res["total"]["fee"]}; total change {res["total_change"]}; causes: '
              f'{", ".join(S["causes"][str(c)]["name"] for c in res["causes"])}\n')
    return buf.getvalue()


def note(res, terms, file_rel):
    """The drafted note: a sign-off when every line ties, else the question for the fund's accountants."""
    N = S['note_kinds']
    qw = quarter_words(res['quarter'])
    head = [fill(h, as_of=day_words(res['as_of']), file=file_rel) for h in N['head']]
    misses = [r for r in res['rows'] if not r['ties']]
    n, tie = len(res['rows']), res['tie_count']['tie']
    body = [N['checked'].replace('[quarter_words]', qw), fill(N['total_line'], total=num(res['total']['fee']), tie=tie, n=n),
            res['change_sentence']]
    if not misses:
        subject = fill(N['signoff_subject'], quarter_words=qw)
        body.append(N['signoff_close'])
    else:
        subject = fill(N['question_subject'] if len(misses) == 1 else N['questions_subject'], quarter_words=qw, j=len(misses))
        src = {f: terms[f]['source']['clause'] for f in terms}
        sl_ref = f'{terms["side_letters"]["source"]["doc_id"].replace("-", " ")}, clause {src["side_letters"]}'
        for m in misses:
            plus = f', {sl_ref}' if m.get('side_letter') else ''
            diff = abs(int(m['booked'].replace('.', '')) - int(m['fee'].replace('.', '')))
            body.append(fill(N['question_line'], investor=m['name'], computed=num(m['fee']), booked=num(m['booked']),
                             entry=m['booked_entry'] or 'none', difference=f'{diff // 100:,}.{diff % 100:02d}'))
            ps = m['pieces']
            if m['kind'] == 'gp':
                body.append(fill(N['terms_gp'], gp=m['name'], clause=src['fee_free']))
            elif m['line'] == 'catch_up':
                body.append(fill(N['terms_late'], rate=ps[0]['rate'], base=base_text(m['commitment'])[1:],
                                 clauses=f'{src["later_close"]}, {src["rate_in_period"]}{plus}'))
                for p in ps:
                    if p['days'] != p['days_in_quarter']:
                        body.append(fill(N['late_part'], quarter=quarter_words(p['quarter']), amount=num(p['quarter_fee']),
                                         d=p['days'], D=p['days_in_quarter']))
                    else:
                        body.append(fill(N['late_quarter'], quarter=quarter_words(p['quarter']), amount=num(p['quarter_fee'])))
            elif len(ps) == 2:
                body.append(fill(N['terms_split'], d1=ps[0]['days'], r1=ps[0]['rate'], base=base_text(ps[0]['base'])[1:], d2=ps[1]['days'],
                                 r2=ps[1]['rate'], share=num(ps[1]['base']),
                                 clauses=f'{src["rate_in_period"]}, {src["rate_after_period"]}, {src["part_quarter"]}{plus}'))
            else:
                p = ps[0]
                cl = src['rate_in_period'] if p['base_kind'] == 'commitment' else src['rate_after_period']
                body.append(fill(N['terms_regular'], base=base_text(p['base'])[1:], rate=p['rate'], days=p['days'],
                                 days_in_quarter=p['days_in_quarter'], clauses=cl + plus))
            body.append(N['ask_how'])
    lines = head + ['', subject, ''] + body + ['', N['sign']]
    return '\n'.join(lines) + '\n'


def terms_question(quarter, field_plain, reason, clauses, as_of):
    Q = S['terms_questions']
    qw = quarter_words(quarter)
    if reason == 'clauses_disagree' and len(clauses) >= 2:
        q = fill(Q['clauses_disagree'], c1=clauses[0], c2=clauses[1], plain=field_plain)
    elif reason == 'not_stated' and not clauses:
        q = fill(Q['not_stated_none'], plain=field_plain)
    else:
        many = len(clauses) > 1
        sections = (f'Sections {clauses[0]} and {clauses[1]}' if many else f'Section {clauses[0]}') if clauses else 'The agreement'
        q = fill(Q[reason], sections=sections, plain=field_plain, does='do' if many else 'does',
                 states='state' if many else 'states', names='name' if many else 'names', leaves='leave' if many else 'leaves')
    head = [fill(h, as_of=day_words(as_of), file='the agreement') for h in S['note_kinds']['head']]
    lines = head + ['', fill(Q['subject'], quarter_words=qw), '', q, fill(Q['close'], quarter_words=qw), '', S['note_kinds']['sign']]
    return '\n'.join(lines) + '\n'


def has_email(text):
    return bool(EMAIL.search(text))
