"""Each term's quote must sit word for word in one sentence of the clause it cites, and its value must be proved by
that quote (servers/calc/textrules.py and value_words.json: the same rule the fund writers were held to)."""
import textrules as T


def find_clause(doc, clause_id):
    want = clause_id.replace(' ', '').lower()
    for c in doc['clauses']:
        if c['clause'].replace(' ', '').lower() == want:
            return c
    return None


def check(terms, fund):
    """Returns None when every quote passes, else (reason, field, sentence) for the first failure, with every failing
    field named in the sentence so that one corrected call can fix them all. fund is a fundfiles.Fund."""
    docs, problems = {}, []
    for f, t in terms.items():
        src = t['source']
        if src['doc_id'] not in docs:
            docs[src['doc_id']] = fund.document(src['doc_id'])
        doc = docs[src['doc_id']]
        if doc is None:
            problems.append(('quote_not_found', f, f'{f}: {src["doc_id"]} is not one of the fund\'s documents.'))
            continue
        clause = find_clause(doc, src['clause'])
        if clause is None:
            problems.append(('quote_not_found', f, f'{f}: clause {src["clause"]} is not in {src["doc_id"]}.'))
            continue
        if not T.quote_in_clause(t['quote'], clause['text']):
            problems.append(('quote_not_found', f, f'{f}: the quote is not word for word one sentence (or part of one) '
                                                  f'of clause {src["clause"]}. Copy the whole sentence character for character.'))
            continue
        ok, why = T.value_in_quote(f, t['value'], t['quote'])
        if not ok:
            problems.append(('value_not_in_quote', f, f'{f}: {why}; quote the whole sentence that states it.'))
    if not problems:
        return None
    reason, field, _ = problems[0]
    return reason, field, ' '.join(p[2] for p in problems)
