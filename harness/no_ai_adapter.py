"""The no-AI comparison's output adapter: format only (plan 10.3). It may reshape the pattern reader's output into the
calculator's terms shape. It never changes a value, a quote or a clause. Empty at the start; one logged change is
allowed before the lock if the rehearsal finds a pure format mismatch."""


def adapt(terms):
    if isinstance(terms, dict) and isinstance(terms.get('terms'), dict):
        terms = terms['terms']
    return terms
