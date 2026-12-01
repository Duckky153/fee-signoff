"""Every public sentence about a result, from check.json and timeline.json only (plan section 11).

    python3 harness/summaries.py <record folder>     e.g. runs/fresh-1

Writes summary.json beside them (the page, the README paragraphs, the form sentences, the sheet) and prints
"finished". A number found in neither file is said nowhere.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
S = json.loads((ROOT / 'harness' / 'summary_sentences.json').read_text())


def fill(text, **kw):
    for k, v in kw.items():
        text = text.replace(f'[{k}]', str(v))
    return re.sub(r'\b1 minutes\b', '1 minute', text)


def qw(q):
    return f'Q{q[-1]} {q[:4]}'


def usd(s):
    neg = str(s).startswith('-')
    whole, frac = str(s).lstrip('-').split('.')
    return f'{"-" if neg else ""}{int(whole):,}.{frac}'


def fees(sc):
    return (sc or {}).get('fees_right', 0), (sc or {}).get('fee_partners', 0)


def summarize(record):
    record = pathlib.Path(record)
    ck = json.loads((record / 'check.json').read_text())
    tl = json.loads((record / 'timeline.json').read_text())
    runs = ck['main_runs']
    first = runs[0]['score'] or {}
    a1, b = fees(first)
    k_terms = (first.get('terms_setting') or {}).get('k', 4)
    k1 = (first.get('terms_setting') or {}).get('right', 0)
    right = tl.get('first_right_file')
    K = right['run_number'] if right else None
    N = tl.get('minutes')
    R = len(runs)
    best = max((fees(r['score'])[0] for r in runs), default=0)
    restart = bool(tl.get('restart'))
    first_called_ask = bool(runs[0].get('asked'))
    if right and K == 1:
        outcome = 'A'
    elif first.get('fees_right') == b and b and not first.get('books_line_right'):
        outcome = 'B' if right else 'E'
    elif right:
        outcome = 'F_right' if first_called_ask else 'C'
    else:
        outcome = 'F_none' if first_called_ask else 'E'
    rs = (S['restart_first'] if outcome == 'A' else S['restart_other']) if restart else ''
    page_line = fill(S['result'][outcome], restart=rs, B=b, N=N, K=K, A1=a1, R=R, A=best, c=', '.join(runs[0].get('asked_clauses') or []))
    # the separate check rows (measured only)
    rows = []
    if a1 == b and b:
        rows.append({'ok': True, 'text': fill(S['check_rows']['fees_all'], B=b)})
    else:
        rows.append({'ok': False, 'text': fill(S['check_rows']['fees_some'], A=a1, B=b)})
    misses = first.get('books_misses') or []
    if first.get('books_line_right'):
        rows.append({'ok': True, 'text': fill(S['check_rows']['books_ties'], id=runs[0].get('ledger_entry') or '')})
    else:
        rows.append({'ok': False, 'text': S['check_rows']['books_differs']})
    rows.append({'ok': k1 == k_terms, 'text': fill(S['check_rows']['terms' if k1 == k_terms else 'terms_some'], k=k_terms, k1=k1)})
    # README paragraphs
    rd = S['readme']
    para = [rd['fresh_A'], rd['writer'], rd['order'], rd['model'], rd['right_file'],
            fill(rd['first_run_all' if a1 == b else 'first_run_some'], B=b, A1=a1), fill(rd['terms'], k=k_terms, k1=k1)]
    if right:
        para.append(fill(rd['minutes'] if K == 1 else rd['minutes_runs'], N=N, K=K))
        para.append(rd['prepared'])
    if first.get('books_line_right'):
        para.append(rd['books_ties'])
    else:
        who = ', '.join(m.get('partner_id', '') for m in (first.get('books_misses') or [])) or 'one line'
        para.append(fill(rd['books_differs'], investor=who))
    xa = sum(1 for r in ck['repeats_main'] if (r.get('score') or {}).get('right_file'))
    xb = sum(1 for r in ck['repeats_second'] if (r.get('score') or {}).get('right_file'))
    para.append(fill(rd['repeats'], Xa=xa, Xb=xb))
    readme = {'result': ' '.join(para), 'conventions': rd['conventions']}
    sec = (ck['second'] or {}).get('score') or {}
    a2, b2 = fees(sec)
    second = [fill(rd['second'], A=a2, B=b2)]
    planted = ((ck['second'] or {}).get('not_tying') or [])
    who = planted[0]['name'] if planted else 'the planted line'
    if sec.get('books_line_right'):
        second.append(fill(rd['second_flagged'], investor=who))
    else:
        second.append(fill(rd['second_missed'], investor=who))
    readme['second'] = ' '.join(second)
    miss = planted[0] if planted else None
    if miss:
        d = abs(int(miss['booked'].replace('.', '')) - int(miss['fee'].replace('.', '')))
        sec_line = {'line': fill(S['second_page_line'], A=a2, B=b2),
                    'miss_line': fill(S['second_line'], investor=miss['name'], b=usd(miss['booked']), a=usd(miss['fee']),
                                      d=f'{d // 100:,}.{d % 100:02d}'),
                    'caption': S['second_caption']}
    else:
        sec_line = {'line': fill(S['second_page_line'], A=a2, B=b2), 'miss_line': '', 'caption': S['second_caption']}
    ch = first.get('change') or {}
    readme['change'] = (rd['change_right'] if ch.get('total_change_right') else rd['change_off']) + ' ' + \
        (rd['causes_right'] if ch.get('causes_right') else rd['causes_off'])
    mi = (ck.get('missing') or {}).get('score') or {}
    mt = mi.get('missing_term') or {}
    mrec = ck.get('missing') or {}
    sys.path.insert(0, str(ROOT / 'servers' / 'calc'))
    import terms as TM
    named = (f'the {TM.PLAIN[mrec["asked_field"]]}' if mrec.get('asked_field') in TM.PLAIN else
             'clause ' + ', '.join(mrec.get('asked_clauses') or []))
    readme['missing'] = fill(rd['missing_pass'], named=named) if mt.get('pass') else rd['missing_fail']
    tt = ck.get('true_terms', {})
    mq, sq = ck['main_quarter'], ck['second_quarter']
    readme['true_terms'] = fill(rd['true_terms'], n=fees(tt.get(mq, {}).get('score'))[0], B=b,
                                m=fees(tt.get(sq, {}).get('score'))[0], B2=b2)
    na = ck.get('no_ai', {})
    p1 = ((na.get(mq, {}).get('score') or {}).get('terms_setting') or {}).get('right', 0)
    p2 = ((na.get(sq, {}).get('score') or {}).get('terms_setting') or {}).get('right', 0)
    n2 = fees(na.get(mq, {}).get('score'))[0] + fees(na.get(sq, {}).get('score'))[0]
    k2 = (sec.get('terms_setting') or {}).get('right', 0)
    n1 = a1 + a2
    m = b + b2
    if (p1, n2) == (k1, n1):
        readme['no_ai'] = rd['no_ai_same'] + ' ' + rd['no_ai_same_more']
        sheet_line = rd['no_ai_same']
    elif n1 > n2 or k1 > p1:
        readme['no_ai'] = sheet_line = fill(rd['no_ai_ai_better'], p1=p1, n2=n2, m=m, k1=k1, n1=n1)
    else:
        readme['no_ai'] = sheet_line = fill(rd['no_ai_rules_better'], p1=p1, n2=n2, m=m, k1=k1, n1=n1)
    figs = sorted({f for r in runs for f in ((r.get('score') or {}).get('reply_figures_not_in_result') or [])})
    if figs:
        readme['reply_figures'] = fill(rd['reply_figures'], U=len(figs), which=', '.join(figs))
    fk = 'A' if outcome == 'A' else 'B' if outcome == 'B' else 'C' if right else 'E'
    form = [S['form']['lead'], fill(S['form'][fk], B=b, K=K, A=best)]
    sheet = {'rows': [[S['sheet']['row_terms_main'], f'{k1} of {k_terms}', f'{p1} of {k_terms}'],
                      [S['sheet']['row_terms_second'], f'{k2} of 2', f'{p2} of 2'],
                      [S['sheet']['row_fees'], f'{n1} of {m}', f'{n2} of {m}']],
             'line': sheet_line,
             'quarters': [[fill(S['sheet']['row_main'], quarter=qw(mq)),
                           S['sheet']['cell_right'] if right else S['sheet']['cell_not_right'],
                           fill(S['sheet']['cell_minutes'], N=N, K=K) if right else ''],
                          [fill(S['sheet']['row_second'], quarter=qw(sq)),
                           S['sheet']['cell_shown'] if sec.get('books_line_right') else S['sheet']['cell_not_shown'], '']]}
    out = {'outcome': outcome, 'intro': S['intro'], 'result_line': page_line, 'check_label': S['check_label'],
           'check_rows': rows, 'readme': readme, 'form': form, 'sheet': sheet, 'second': sec_line,
           'values': {'B': b, 'A1': a1, 'K': K, 'N': N, 'R': R, 'k': k_terms, 'k1': k1, 'Xa': xa, 'Xb': xb, 'A2': a2, 'B2': b2,
                      'p1': p1, 'p2': p2, 'n1': n1, 'n2': n2, 'm': m}}
    (record / 'summary.json').write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n')
    return out


if __name__ == '__main__':
    summarize(sys.argv[1])
    print('finished')
