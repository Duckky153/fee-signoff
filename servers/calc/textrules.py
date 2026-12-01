"""How a quoted sentence proves a term: one place for sentence splitting, quote matching, number forms and key words.

The calculator (quotes.py) and funds/check_fund.py both call it, so a fund writer and the skill are held to
the same words. Standard library only; no input or output beyond reading value_words.json.
"""
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
WORDS = json.loads((HERE / 'value_words.json').read_text())

MONTHS = {m: i for i, m in enumerate(['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august',
                                      'september', 'october', 'november', 'december'], 1)}
_ABBREV = ['L.P.', 'L.L.C.', 'Inc.', 'e.g.', 'i.e.', 'No.', 'Sec.', 'U.S.', 'Co.', 'Ltd.']


def normalize(text):
    """Fold runs of white space, straighten curly quotes, drop markdown bold marks. Case and punctuation stay."""
    text = text.replace('\u2018', "'").replace('\u2019', "'").replace('\u201c', '"').replace('\u201d', '"')
    text = text.replace('**', '')
    return re.sub(r'\s+', ' ', text).strip()


def sentences(text):
    """Split a clause's text into sentences. A sentence ends at . ! or ? followed by a space and a capital,
    a digit or an opening bracket or quote; the listed abbreviations never end one."""
    text = normalize(text)
    guard = {}
    for i, a in enumerate(_ABBREV):
        key = f'\x00{i}\x00'
        guard[key] = a
        text = text.replace(a, key)
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9("\'\x00])', text)
    out = []
    for p in parts:
        for key, a in guard.items():
            p = p.replace(key, a)
        if p.strip():
            out.append(p.strip())
    return out


def parse_dates(text):
    found = set()
    for m in re.finditer(r'\b([A-Z][a-z]+) (\d{1,2}), (\d{4})\b', text):
        mo = MONTHS.get(m.group(1).lower())
        if mo:
            found.add(f'{int(m.group(3)):04d}-{mo:02d}-{int(m.group(2)):02d}')
    for m in re.finditer(r'\b(\d{1,2}) ([A-Z][a-z]+) (\d{4})\b', text):
        mo = MONTHS.get(m.group(2).lower())
        if mo:
            found.add(f'{int(m.group(3)):04d}-{mo:02d}-{int(m.group(1)):02d}')
    return found


def parse_rates(text):
    return {m.group(1) for m in re.finditer(r'(?<![\d.])(\d{1,2}\.\d{2})\s*(?:%|percent\b)', text)}


def parse_cuts(text):
    found = {m.group(1) for m in re.finditer(r'(?<![\d.])(\d\.\d{2})\s*percentage points?\b', text)}
    for m in re.finditer(r'(?<![\d.])(\d{1,3})\s*basis points?\b', text):
        bp = int(m.group(1))
        found.add(f'{bp // 100}.{bp % 100:02d}')
    return found


def parse_periods(text):
    low = text.lower()
    found = set()
    for word, n in WORDS['ordinals'].items():
        if re.search(rf'\b{word} anniversary\b', low):
            found.add(n)
    for m in re.finditer(r'\b(\d{1,2})(?:st|nd|rd|th) anniversary\b', low):
        found.add(int(m.group(1)))
    for m in re.finditer(r'\b([a-z]+) \((\d{1,2})\) years?\b', low):
        if WORDS['numbers'].get(m.group(1)) == int(m.group(2)):
            found.add(int(m.group(2)))
    return found


_PARSERS = {'<date>': parse_dates, '<rate>': parse_rates, '<cut>': parse_cuts, '<period>': parse_periods}


def _has(sentence, phrase):
    if phrase in _PARSERS:
        return bool(_PARSERS[phrase](sentence))
    # A plural counts: "commitments" proves "commitment", "purchases" proves "purchase".
    return re.search(r'(?<![a-z])' + re.escape(phrase) + r'(?:s|es)?(?![a-z])', sentence.lower()) is not None


def groups_match(sentence, field):
    """True when every key word group of the field has a phrase in this one sentence."""
    return all(any(_has(sentence, p) for p in group) for group in WORDS['groups'][field])


def quote_in_clause(quote, clause_text):
    """The quote, after normalizing, sits inside one sentence of the clause, word for word."""
    q = normalize(quote)
    if len(q.split()) < 3:
        return False
    return any(q in s for s in sentences(clause_text))


def value_in_quote(field, value, quote):
    """The quote holds the field's key words and proves this value. Returns (ok, reason)."""
    q = normalize(quote)
    if not groups_match(q, field):
        return False, 'the quote lacks the words that state this term'
    if field == 'first_close_date':
        return (value in parse_dates(q)), 'the date is not in the quote'
    if field == 'investment_period':
        years = value.get('years_after_first_close') if isinstance(value, dict) else None
        return (years in parse_periods(q)), 'the period length is not in the quote'
    if field in ('rate_in_period', 'rate_after_period'):
        return (value in parse_rates(q)), 'the rate is not in the quote'
    if field == 'side_letters':
        cuts = parse_cuts(q)
        ok = isinstance(value, list) and value and all(v.get('cut_points') in cuts for v in value)
        return bool(ok), 'the cut is not in the quote'
    return True, ''


_CLAUSE_HEAD = re.compile(r'^\*\*(\d+(?:\.\d+)*)\.?\s+(.*?)\*\*\s*(.*)$', re.S)
_SUB = re.compile(r'^\(([a-z])\)\s+(.*)$', re.S)


def parse_document(text):
    """A document's markdown (check/RULES.md B3) as {title, dated, sections, clauses: [{clause, heading, text, section}]}.
    Paragraphs are split on blank lines; a paragraph that opens with a bold number is a clause, one that opens
    with (a) is a sub-clause of the clause above it."""
    lines = text.splitlines()
    title = lines[0][2:].strip() if lines and lines[0].startswith('# ') else ''
    dated = None
    for ln in lines[:5]:
        m = re.match(r'^Dated:\s*(\d{4}-\d{2}-\d{2})\s*$', ln.strip())
        if m:
            dated = m.group(1)
    clauses, section, last_main = [], '', None
    paras = re.split(r'\n\s*\n', text)
    for p in paras:
        p = p.strip()
        if not p or p.startswith('# '):
            continue
        if p.startswith('## '):
            section = p[3:].strip()
            continue
        joined = re.sub(r'\s*\n\s*', ' ', p)
        m = _CLAUSE_HEAD.match(joined)
        if m:
            last_main = m.group(1)
            clauses.append({'clause': m.group(1), 'heading': m.group(2).strip(), 'text': m.group(3).strip(),
                            'section': section})
            continue
        m = _SUB.match(joined)
        if m and last_main:
            clauses.append({'clause': f'{last_main}({m.group(1)})', 'heading': '', 'text': m.group(2).strip(),
                            'section': section})
    return {'title': title, 'dated': dated, 'clauses': clauses}


def key_sentence(field, clause_text):
    """The first sentence of a clause that holds all of a field's key words, or None."""
    for s in sentences(clause_text):
        if groups_match(s, field):
            return s
    return None
