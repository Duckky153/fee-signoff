"""The books server: read-only tools over one made-up fund's books, as of one date. It has no write tool and no
tool that returns a fee amount: the calculator reads the booked fees itself, so the model sees them only in the
calculator's result.

Environment: FUND_DIR (the fund folder), AS_OF (a quarter's last day), CALL_LOG (a file for the call log).
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from mcp_stdio import Refusal, Tool, env, serve  # noqa: E402
import fundfiles as FF  # noqa: E402

READ_ONLY = {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False}
NO_ARGS = {'type': 'object', 'properties': {}, 'additionalProperties': False}


def fund():
    return FF.Fund(env('FUND_DIR'), env('AS_OF'))


def fund_overview(_):
    f = fund()
    closes = sorted({(int(p['close_number']), p['close_date']) for p in f.partners})
    return {'fund_id': f.meta['fund_id'], 'name': f.meta['name'], 'currency': f.meta.get('currency', 'USD'),
            'closes': [{'number': n, 'date': c} for n, c in closes],
            'first_quarter_on_books': FF.qof(f.first_close), 'as_of': f.as_of.isoformat(),
            'last_closed_quarter': f.quarter(), 'partner_count': len(f.partners)}


def list_investors(_):
    f = fund()
    rows = [{'partner_id': p['partner_id'], 'name': p['name'], 'commitment': p['commitment'],
             'close_number': int(p['close_number']), 'close_date': p['close_date'], 'gp_partner': p['kind'] == 'gp',
             'side_letter_doc_id': p['side_letter_id'] or None} for p in f.partners]
    return {'as_of': f.as_of.isoformat(), 'partners': rows,
            'total_commitments': FF.money(sum(FF.cents(p['commitment']) for p in f.partners))}


def list_positions(args):
    f = fund()
    on = FF.d(args.get('on') or f.as_of.isoformat())
    if on > f.as_of:
        raise Refusal('after_as_of', 'The date is after the books\' as-of date.')
    by_pos = {}
    for e in f.events:
        if FF.d(e['date']) > on:
            continue
        p = by_pos.setdefault(e['position_id'], {'position_id': e['position_id'], 'company': e['company'], 'events': []})
        ev = {'date': e['date'], 'kind': e['kind'], 'cost_change': e['cost_change']}
        if e['value_change']:
            ev['value_change'] = e['value_change']
        p['events'].append(ev)
    for p in by_pos.values():
        p['cost_held'] = FF.money(sum(FF.cents(ev['cost_change']) for ev in p['events']))
    return {'on': on.isoformat(), 'positions': list(by_pos.values()), 'cost_held_total': FF.money(f.held_cost(on))}


def list_documents(_):
    return {'documents': fund().documents()}


def get_document(args):
    doc = fund().document(args['doc_id'])
    if doc is None:
        raise Refusal('unknown_document', 'That document is not one list_documents returned.')
    return {'doc_id': args['doc_id'], 'title': doc['title'], 'dated': doc['dated'],
            'clauses': [{'clause': c['clause'], 'heading': c['heading'], 'text': c['text']} for c in doc['clauses']]}


def settings_probe(_):
    return {'probe': True}


DATE = {'type': 'string', 'pattern': r'\d{4}-\d{2}-\d{2}'}
TOOLS = [
    Tool('fund_overview', 'Fund overview',
         'The fund\'s name, closes, the as-of date of these books and the last closed quarter (the quarter to check).',
         NO_ARGS, {'type': 'object'}, fund_overview, READ_ONLY),
    Tool('list_investors', 'Investors',
         'Every partner admitted by the as-of date: id, name, commitment, close, whether it is the GP partner, and its '
         'side letter document id, with total commitments.', NO_ARGS, {'type': 'object'}, list_investors, READ_ONLY),
    Tool('list_positions', 'Positions at cost',
         'Every investment with its buys, sales, partial sales, write-offs and write-downs by date, and the cost held on '
         'a date (default: the as-of date).',
         {'type': 'object', 'properties': {'on': DATE}, 'additionalProperties': False}, {'type': 'object'},
         list_positions, READ_ONLY),
    Tool('list_documents', 'Documents', 'The fund\'s agreement and each side letter dated by the as-of date.',
         NO_ARGS, {'type': 'object'}, list_documents, READ_ONLY),
    Tool('get_document', 'Read a document', 'One document as numbered clauses (clause id, heading, text).',
         {'type': 'object', 'properties': {'doc_id': {'type': 'string', 'pattern': r'[a-z0-9-]{1,40}'}},
          'required': ['doc_id'], 'additionalProperties': False}, {'type': 'object'}, get_document, READ_ONLY),
    Tool('settings_probe', 'Settings probe', 'A test tool. The run settings deny it, so no run ever sees it.',
         NO_ARGS, {'type': 'object'}, settings_probe, READ_ONLY),
]

if __name__ == '__main__':
    serve('books', '1.0', 'Read-only books of one made-up fund, as of one date. No tool writes, sends or shows a fee.',
          TOOLS, env('CALL_LOG'))
