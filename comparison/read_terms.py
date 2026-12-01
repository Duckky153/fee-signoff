#!/usr/bin/env python3
"""The no-AI comparison: read a made-up fund's terms with fixed pattern rules.

Usage: python3 comparison/read_terms.py <fund-folder>

Prints one JSON object: every field of the terms menu (check/RULES.md B4) in
the shape of terms.json (B6), {"value": ..., "source": {"doc_id", "clause"},
"quote": "..."}. A field whose sentence cannot be found is left out.

Written from check/RULES.md (B3, B4, B6) and funds/WRITING-RULES.md (1.3, 1.4)
only. Standard library only, no network, no model.
"""

import csv
import glob
import json
import os
import re
import sys

# ---------------------------------------------------------------------------
# Number forms (WRITING-RULES 1.4)
# ---------------------------------------------------------------------------

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}
_MONTH_RE = "(" + "|".join(m.capitalize() for m in MONTHS) + ")"
# "August 10, 2023" or "10 August 2023"
DATE_MDY = re.compile(r"\b" + _MONTH_RE + r"\s+(\d{1,2}),\s*(\d{4})\b", re.I)
DATE_DMY = re.compile(r"\b(\d{1,2})\s+" + _MONTH_RE + r"\s+(\d{4})\b", re.I)

# "2.25%", "2.25 percent", "two and one-quarter percent (2.25%)".
# "percent" must not be the start of "percentage".
RATE_RE = re.compile(r"(\d+\.\d{2})\s*(?:%|percent\b)", re.I)

# "0.15 percentage point(s)", "15 basis points",
# "fifteen basis points (0.15 percentage point)"
CUT_PP_RE = re.compile(r"(\d+\.\d{2})\s*percentage\s+points?\b", re.I)
CUT_BP_RE = re.compile(r"\b(\d+)\s*basis\s+points?\b", re.I)
CUT_ANY_RE = re.compile(
    r"(\d+\.\d{2})\s*percentage\s+points?\b|\b\d+\s*basis\s+points?\b", re.I)

# "third anniversary", "3rd anniversary", "three (3) years"
ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
}
PERIOD_ORD_RE = re.compile(
    r"\b(" + "|".join(ORDINALS) + r")\s+anniversary\b", re.I)
PERIOD_NTH_RE = re.compile(r"\b(\d+)(?:st|nd|rd|th)\s+anniversary\b", re.I)
PERIOD_YEARS_RE = re.compile(r"\b[a-z]+\s*\((\d+)\)\s*years?\b", re.I)


def find_date(text):
    m = DATE_MDY.search(text)
    if m:
        month, day, year = MONTHS[m.group(1).lower()], int(m.group(2)), int(m.group(3))
        return "%04d-%02d-%02d" % (year, month, day)
    m = DATE_DMY.search(text)
    if m:
        day, month, year = int(m.group(1)), MONTHS[m.group(2).lower()], int(m.group(3))
        return "%04d-%02d-%02d" % (year, month, day)
    return None


def find_rate(text, base_words=None):
    """The rate figure in a sentence. When the sentence holds more than one
    figure (both rates in one sentence), take the one nearest a word of the
    rate's own base: "commitment" for the in-period rate, "held cost" for the
    after-period rate (WRITING-RULES 1.3)."""
    figures = [(m.group(1), m.start(), m.end()) for m in RATE_RE.finditer(text)]
    if not figures:
        return None
    if len({f[0] for f in figures}) == 1 or not base_words:
        return figures[0][0]
    spots = []
    for w in base_words:
        spots += [(m.start(), m.end()) for m in _word_re(w).finditer(text)]
    if not spots:
        return figures[0][0]

    def distance(fig):
        _, fs, fe = fig
        return min(ws - fe if ws >= fe else fs - we if fs >= we else 0
                   for ws, we in spots)

    return min(figures, key=distance)[0]


def find_cut(text):
    m = CUT_PP_RE.search(text)
    if m:
        return m.group(1)
    m = CUT_BP_RE.search(text)
    if m:
        bp = int(m.group(1))
        return "%d.%02d" % (bp // 100, bp % 100)
    return None


def find_period(text):
    m = PERIOD_ORD_RE.search(text)
    if m:
        return ORDINALS[m.group(1).lower()]
    m = PERIOD_NTH_RE.search(text)
    if m:
        return int(m.group(1))
    m = PERIOD_YEARS_RE.search(text)
    if m:
        return int(m.group(1))
    return None


# ---------------------------------------------------------------------------
# Key word groups (WRITING-RULES 1.3): every group must appear in one sentence
# ---------------------------------------------------------------------------

YEAR = ["year", "yearly", "annual", "annum"]
HELD = ["held cost", "cost of the investments"]
FIRST_CLOSING = ["first closing", "initial closing"]
GP = ["general partner", "gp partner"]

# Each group is a list of words or phrases, or a callable form test.
FIELDS = {
    "first_close_date": [find_date, FIRST_CLOSING],
    "fee_start": [FIRST_CLOSING, ["fee"]],
    "investment_period": [["investment period"], find_period,
                          ["day before", "day preceding"]],
    "rate_in_period": [find_rate, YEAR, ["commitment"]],
    "base_in_period": [["commitment"], ["fee"]],
    "rate_after_period": [find_rate, YEAR, HELD],
    "base_after_period": [["share"], HELD],
    "held_cost_share": [["commitment"], ["total", "all"], GP,
                        ["included", "including"]],
    "held_cost_measured": [HELD, ["end of"], ["previous", "preceding", "prior"],
                           ["quarter"]],
    "held_cost_moves": [["sale", "sold"], ["write-off", "written off"],
                        ["purchase"], ["only", "nothing else"]],
    "full_quarter": [["full"], ["quarter"],
                     ["one quarter of", "one-fourth of", "a quarter of"],
                     ["yearly", "annual", "year"]],
    "part_quarter": [["days"], ["first and last day", "both days", "inclusive"],
                     ["calendar quarter", "days in that quarter"]],
    "billing": [["advance"], ["first day"]],
    "rounding": [["exactly", "exact"], ["once"], ["nearest cent"],
                 ["half a cent up", "half cent up", "half up"]],
    "fee_free": [GP, ["no fee", "no management fee", "pays no"]],
    "side_letters": [lambda s: CUT_ANY_RE.search(s),
                     ["reduced", "reduce", "lowered", "less"]],
    "later_close": [["admitted after", "later closing"], ["as if"],
                    ["interest"]],
}

# Fields with one allowed value (RULES.md B4).
SINGLE_VALUES = {
    "fee_start": "first_close",
    "base_in_period": "commitment",
    "base_after_period": "share_of_held_cost",
    "held_cost_share": "commitment_over_all_commitments_gp_included",
    "held_cost_measured": "end_of_previous_quarter",
    "held_cost_moves": "sales_writeoffs_purchases_only",
    "full_quarter": "one_quarter_of_yearly",
    "part_quarter": "days_over_days_in_quarter_both_ends_counted",
    "billing": "quarterly_in_advance_first_day",
    "rounding": "exact_then_half_up_to_cent_once_per_partner_quarter",
    "later_close": {"pays_back_to": "first_close",
                    "through": "admission_quarter", "interest": "none"},
}
SIDE_LETTER_APPLIES = "both_periods_and_catch_up"

MENU = list(FIELDS)


def _word_re(word):
    # Case does not matter, and any one word or phrase of a group is enough
    # (WRITING-RULES 1.3). A word must start at a word start but may take any
    # ending: "purchase" also finds "purchased", "pays no" finds "pays nothing".
    w = re.escape(word).replace(r"\ ", r"\s+")
    return re.compile(r"(?<![A-Za-z])" + w, re.I)


_WORD_CACHE = {}


def has_word(sentence, word):
    rx = _WORD_CACHE.get(word)
    if rx is None:
        rx = _WORD_CACHE[word] = _word_re(word)
    return rx.search(sentence) is not None


def group_hit(sentence, group):
    if callable(group):
        return bool(group(sentence))
    return any(has_word(sentence, w) for w in group)


def matches(field, sentence):
    return all(group_hit(sentence, g) for g in FIELDS[field])


# ---------------------------------------------------------------------------
# Documents (RULES.md B3)
# ---------------------------------------------------------------------------

CLAUSE_RE = re.compile(r"^\*\*(\d+(?:\.\d+)*)\.?\s*(.*?)\*\*\.?\s*", re.S)
SUB_RE = re.compile(r"^\(([a-z]{1,3})\)\s*")
HEADING_RE = re.compile(r"^#{2,}\s+(.*)$")

ABBREVIATIONS = ("L.P.", "Inc.", "Co.", "Ltd.", "No.", "e.g.", "i.e.",
                 "U.S.", "Corp.", "St.")


def split_sentences(text):
    """Split a clause's text into sentences, keeping each one's exact text."""
    out = []
    start = 0
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch in ".?!":
            j = i + 1
            while j < n and text[j] in "\"')]”’":
                j += 1
            if j >= n:
                break
            if text[j].isspace():
                k = j
                while k < n and text[k].isspace():
                    k += 1
                nxt = text[k] if k < n else ""
                before = text[start:i + 1]
                is_abbrev = any(before.endswith(a) for a in ABBREVIATIONS)
                if nxt and (nxt.isupper() or nxt in "\"(“" or nxt.isdigit()) \
                        and not is_abbrev:
                    out.append(text[start:j])
                    start = k
                    i = k
                    continue
        i += 1
    last = text[start:].rstrip()
    if last:
        out.append(last)
    return [s.strip() for s in out if s.strip()]


def parse_document(path):
    """Return the document's clauses as a list of dicts:
    {clause, section, text}. One clause per bold-numbered paragraph, one per
    lettered sub-clause, ids such as "8.2", "8.1(a)" or "1"."""
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    paragraphs = re.split(r"\n\s*\n", raw)
    section = ""
    current = None
    clauses = []
    for para in paragraphs:
        para = para.strip("\n")
        if not para.strip():
            continue
        lines = para.split("\n")
        # A heading may share a paragraph with the title lines.
        rest = []
        for line in lines:
            hm = HEADING_RE.match(line.strip())
            if hm:
                section = hm.group(1).strip()
                current = None
                rest = []
            elif line.startswith("# "):
                rest = []
            else:
                rest.append(line)
        if not rest:
            continue
        body = "\n".join(rest).strip()
        cm = CLAUSE_RE.match(body)
        if cm:
            current = cm.group(1)
            text = body[cm.end():]
            clauses.append({"clause": current, "section": section,
                            "text": text})
            continue
        sm = SUB_RE.match(body)
        if sm and current is not None:
            clauses.append({"clause": "%s(%s)" % (current, sm.group(1)),
                            "section": section, "text": body[sm.end():]})
            continue
        if current is not None:
            # A plain paragraph under a clause continues that clause.
            clauses.append({"clause": current, "section": section,
                            "text": body})
    return clauses


def sentences_of(doc_id, clauses):
    out = []
    for c in clauses:
        for s in split_sentences(c["text"]):
            out.append({"doc_id": doc_id, "clause": c["clause"],
                        "section": c["section"], "sentence": s})
    return out


def read_investors(path):
    with open(path, encoding="utf-8", newline="") as f:
        lines = [ln for ln in f if not ln.startswith("#")]
    return list(csv.DictReader(lines))


# ---------------------------------------------------------------------------
# Finding each field's sentence
# ---------------------------------------------------------------------------

AGREEMENT_FIELDS = [f for f in MENU if f != "side_letters"]


def is_fee_section(title):
    return re.search(r"\bfees?\b", title, re.I) is not None


def pick(field, candidates, pool_fields, pool):
    """Among sentences that hold every key word group, pick the one most
    plainly about this term: the one that fully matches the fewest other
    fields. Ties go to the first in the document."""
    best = None
    best_key = None
    for idx, s in enumerate(candidates):
        others = sum(1 for g in pool_fields
                     if g != field and matches(g, s["sentence"]))
        key = (others, idx)
        if best_key is None or key < best_key:
            best, best_key = s, key
    return best


def find_sentence(field, sentences, pool_fields):
    fee = [s for s in sentences if is_fee_section(s["section"])]
    for pool in (fee, sentences):
        cands = [s for s in pool if matches(field, s["sentence"])]
        if cands:
            return pick(field, cands, pool_fields, pool)
    return None


def entry(value, s):
    return {"value": value,
            "source": {"doc_id": s["doc_id"], "clause": s["clause"]},
            "quote": s["sentence"]}


def side_letter_partner(doc_id, text, sentence, investors):
    fee_rows = [r for r in investors if r.get("kind") == "fee"]
    tagged = [r for r in investors if (r.get("side_letter_id") or "") == doc_id]
    tagged_ids = {r["partner_id"] for r in tagged}

    def named_in(t):
        hits = [r for r in fee_rows if r["name"] and r["name"] in t]
        # A name that is part of a longer name found here does not count.
        hits = [r for r in hits
                if not any(o is not r and r["name"] in o["name"] for o in hits)]
        ids = {r["partner_id"] for r in hits}
        if len(ids) == 1:
            return ids.pop()
        # Several partners named: keep the one the books tie to this letter.
        both = ids & tagged_ids
        return both.pop() if len(both) == 1 else None

    title = text.split("\n", 1)[0]
    for t in (sentence, title, text):
        pid = named_in(t)
        if pid:
            return pid
    if len(tagged) == 1:
        return tagged[0]["partner_id"]
    return None


def read_fund(folder):
    agreement_path = os.path.join(folder, "agreement.md")
    investors = read_investors(os.path.join(folder, "investors.csv"))
    terms = {}

    agreement = sentences_of("agreement", parse_document(agreement_path))
    for field in AGREEMENT_FIELDS:
        s = find_sentence(field, agreement, AGREEMENT_FIELDS)
        if s is None:
            continue
        text = s["sentence"]
        if field == "first_close_date":
            terms[field] = entry(find_date(text), s)
        elif field == "investment_period":
            terms[field] = entry({"years_after_first_close": find_period(text)}, s)
        elif field == "rate_in_period":
            terms[field] = entry(find_rate(text, ["commitment"]), s)
        elif field == "rate_after_period":
            terms[field] = entry(find_rate(text, HELD), s)
        elif field == "fee_free":
            gp_ids = [r["partner_id"] for r in investors if r.get("kind") == "gp"]
            if gp_ids:
                terms[field] = entry(gp_ids, s)
        else:
            terms[field] = entry(SINGLE_VALUES[field], s)

    # Side letters: one entry per side letter that states a cut.
    letters = []
    first_source = None
    for path in sorted(glob.glob(os.path.join(folder, "side-letter-*.md"))):
        doc_id = os.path.splitext(os.path.basename(path))[0]
        with open(path, encoding="utf-8") as f:
            text = f.read()
        sents = sentences_of(doc_id, parse_document(path))
        cands = [s for s in sents if matches("side_letters", s["sentence"])]
        if not cands:
            continue
        s = cands[0]
        cut = find_cut(s["sentence"])
        pid = side_letter_partner(doc_id, text, s["sentence"], investors)
        if cut is None or pid is None:
            continue
        letters.append({"partner_id": pid, "cut_points": cut,
                        "applies": SIDE_LETTER_APPLIES})
        if first_source is None:
            first_source = s
    if letters:
        terms["side_letters"] = entry(letters, first_source)

    return {f: terms[f] for f in MENU if f in terms}


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("usage: python3 comparison/read_terms.py <fund-folder>\n")
        return 2
    folder = argv[1]
    if not os.path.isfile(os.path.join(folder, "agreement.md")):
        sys.stderr.write("no agreement.md in %s\n" % folder)
        return 2
    print(json.dumps(read_fund(folder), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
