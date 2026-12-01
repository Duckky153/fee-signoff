"""The calculator: checks the terms the model read, reads the books itself, works out every fee, and writes the
sign-off file and the note. It writes only into the run's out/ and outbox/ folders and never sends anything.

Environment: FUND_DIR, AS_OF (a quarter's last day), OUT_DIR, OUTBOX_DIR, CALL_LOG.
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from mcp_stdio import Refusal, Tool, env, serve  # noqa: E402
import fundfiles as FF  # noqa: E402
import terms as TM  # noqa: E402
import quotes  # noqa: E402
import core  # noqa: E402
import render  # noqa: E402

WRITES = {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False}
STATE = {}   # quarter -> {'done': bool, 'refusals': int, 'asked': bool}


def state(q):
    return STATE.setdefault(q, {'done': False, 'refusals': 0, 'asked': False})


def out_dirs():
    return pathlib.Path(env('OUT_DIR')), pathlib.Path(env('OUTBOX_DIR'))


def write_new(path, text):
    """Write a file that does not exist yet, after the email check. A second note gets -2, never an overwrite."""
    if render.has_email(text):
        raise Refusal('email_in_output', 'The file would hold an email address, so it was not written.')
    path.parent.mkdir(parents=True, exist_ok=True)
    k, p = 2, path
    while p.exists():
        p = path.with_name(f'{path.stem}-{k}{path.suffix}')
        k += 1
    p.write_text(text)
    return p


def refuse(st, reason, sentence, **extra):
    st['refusals'] += 1
    raise Refusal(reason, sentence, **extra)


def compute_fees(args):
    f = FF.Fund(env('FUND_DIR'), env('AS_OF'))
    q, t = args['quarter'], args['terms']
    st = state(q)
    if st['done'] or st['asked']:
        raise Refusal('already_done', 'This quarter already has a result or a question in this run; terms are accepted once.')
    if st['refusals'] >= 2:
        raise Refusal('too_many_refusals', 'Two refused calls for this quarter: stop and ask about the terms instead.')
    if q != f.quarter():
        refuse(st, 'not_this_quarter', f'The books are as of {f.as_of.isoformat()}; the quarter to check is {f.quarter()}.')
    try:
        TM.check_menu(t)
        TM.check_books(t, f.partners, f.meta['first_close'])
    except TM.Problem as p:
        refuse(st, p.reason, p.sentence, field=p.field)
    bad = quotes.check(t, f)
    if bad:
        refuse(st, bad[0], bad[2], field=bad[1])
    res = core.compute(t, f, q)
    out, outbox = out_dirs()
    qdir = out / q
    if (qdir / 'result.json').exists():
        raise Refusal('already_done', 'This quarter already has a result in this run.')
    res['files'] = {'html': f'out/{q}/signoff.html', 'csv': f'out/{q}/signoff.csv', 'terms': f'out/{q}/terms.json'}
    suffix = 'signoff-note' if res['note_kind'] == 'signoff_note' else 'question'
    note_text = render.note(res, t, res['files']['html'])
    texts = {'terms.json': json.dumps(t, indent=1, ensure_ascii=False), 'signoff.html': render.html_file(res, t),
             'signoff.csv': render.csv_file(res)}
    for name, text in list(texts.items()) + [('note', note_text)]:
        if render.has_email(text):
            raise Refusal('email_in_output', 'The file would hold an email address, so nothing was written.')
    note_path = write_new(outbox / f'{q}-{suffix}.md', note_text)
    res['note'] = {'kind': res['note_kind'], 'path': f'outbox/{note_path.name}'}
    for name, text in texts.items():
        write_new(qdir / name, text)
    write_new(qdir / 'result.json', json.dumps(res, indent=1, ensure_ascii=False))
    st['done'] = True
    rows = [{'partner_id': r['partner_id'], 'name': r['name'], 'line': r['line'],
             'base': ' / '.join(p['base'] for p in r['pieces']) or None,
             'rate': ' / '.join(p['rate'] for p in r['pieces']) or None,
             'pieces': [{k: p[k] for k in ('quarter', 'base_kind', 'days', 'days_in_quarter', 'clauses')} for p in r['pieces']],
             'fee': r['fee'], 'booked': r['booked'], 'ties': r['ties']} for r in res['rows']]
    return {'result_id': res['result_id'], 'quarter': q, 'as_of': res['as_of'], 'rows': rows, 'total': res['total'],
            'tie_count': f'{res["tie_count"]["tie"]} of {res["tie_count"]["lines"]} lines tie to the books',
            'change_sentence': res['change_sentence'], 'total_change': res['total_change'],
            'note': res['note'], 'files': res['files']}


def ask_about_terms(args):
    f = FF.Fund(env('FUND_DIR'), env('AS_OF'))
    q = args['quarter']
    st = state(q)
    if st['done']:
        raise Refusal('already_done', 'This quarter already has a result in this run.')
    if st['asked']:
        raise Refusal('already_done', 'A question for this quarter is already in outbox/.')
    if q != f.quarter():
        raise Refusal('not_this_quarter', f'The quarter to check is {f.quarter()}.')
    if args['field'] not in TM.FIELDS:
        raise Refusal('unknown_field', 'That is not one of the terms fields.')
    known = set()
    for doc in f.documents():
        known |= {c['clause'] for c in f.document(doc['doc_id'])['clauses']}
    clauses = args.get('clauses', [])
    if any(c not in known for c in clauses):
        raise Refusal('unknown_clause', 'A clause id is not one the documents hold.')
    text = render.terms_question(q, TM.PLAIN[args['field']], args['reason'], clauses, f.as_of.isoformat())
    _, outbox = out_dirs()
    p = write_new(outbox / f'{q}-question-on-terms.md', text)
    st['asked'] = True
    return {'quarter': q, 'note': {'kind': 'question_on_terms', 'path': f'outbox/{p.name}'},
            'message': 'The question is in outbox/. No fee was worked out for this quarter.'}


QUARTER = {'type': 'string', 'pattern': r'\d{4}-Q[1-4]'}
TOOLS = [
    Tool('compute_fees', 'Work out the fees',
         'Checks the terms you read against the agreement (each quote word for word in its clause, each value in its '
         'quote) and the books, reads the books itself, works out every partner\'s fee for the quarter, compares each '
         'with the booked fee, and writes the sign-off file and the note (a sign-off note when every line ties, else '
         'the question for the fund\'s accountants). Accepts one set of terms per quarter per run. Pass every field, '
         'each as {"value", "source": {"doc_id", "clause"}, "quote"}; the quote is one sentence or less copied exactly. '
         'Allowed values: ' + TM.menu_text(),
         {'type': 'object', 'properties': {'quarter': QUARTER, 'terms': TM.schema()}, 'required': ['quarter', 'terms'],
          'additionalProperties': False}, {'type': 'object'}, compute_fees, WRITES),
    Tool('ask_about_terms', 'Ask about the terms',
         'When a term cannot be filled from the documents\' own words, two clauses disagree, a value is not an allowed '
         'one, a side letter names someone the books do not list, a term is left to judgment, or a quote was refused '
         'twice: writes a question on the terms into outbox/. No fee is worked out for that quarter.',
         {'type': 'object', 'properties': {
             'quarter': QUARTER, 'field': {'type': 'string', 'enum': TM.FIELDS},
             'reason': {'type': 'string', 'enum': ['not_stated', 'clauses_disagree', 'not_an_allowed_value',
                                                   'partner_not_in_books', 'left_to_judgment', 'quote_refused_twice']},
             'clauses': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 2}},
          'required': ['quarter', 'field', 'reason'], 'additionalProperties': False},
         {'type': 'object'}, ask_about_terms, WRITES, log_args=('field', 'reason', 'clauses')),
]

if __name__ == '__main__':
    serve('calc', '1.0', 'Checks the terms read from the agreement, works out each fee and writes the sign-off file and '
          'note. Writes only into out/ and outbox/. Sends nothing.', TOOLS, env('CALL_LOG'))
