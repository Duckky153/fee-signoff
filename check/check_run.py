#!/usr/bin/env python3
"""Separate check: score one calculator run against the check's own recompute.

Written from check/RULES.md alone (part B6 run files, part C2 check record).
Standard library only. Reads the run folder; writes only to stdout and stderr.

    python3 check/check_run.py <run-folder> <fund-folder> <truth-file> <quarter> [--as-of YYYY-MM-DD] [--missing]

Exit 0 when the check record is printed (whatever it says), 2 on bad input.
"""

import argparse
import csv
import json
import os
import re
import sys
from html.parser import HTMLParser

# C3: no writes except stdout and stderr, so importing recompute must not leave
# a __pycache__ folder behind.
sys.dont_write_bytecode = True
import recompute as rc  # noqa: E402

# B4's terms menu, in its order, with the plain name a note uses for each field.
PLAIN_NAMES = {
    "first_close_date": "first closing date",
    "fee_start": "date the fee starts",
    "investment_period": "length of the investment period",
    "rate_in_period": "yearly rate during the investment period",
    "base_in_period": "fee base during the investment period",
    "rate_after_period": "yearly rate after the investment period",
    "base_after_period": "fee base after the investment period",
    "held_cost_share": "each partner's share of held cost",
    "held_cost_measured": "date held cost is measured",
    "held_cost_moves": "what changes held cost",
    "full_quarter": "fee for a full quarter",
    "part_quarter": "fee for a part quarter",
    "billing": "when the fee is charged",
    "rounding": "rounding",
    "fee_free": "partners who pay no fee",
    "side_letters": "side-letter rate cut",
    "later_close": "catch-up for later investors",
}
MENU_FIELDS = list(PLAIN_NAMES)

# A11 names the cut `cut_points`; in terms.json it lives inside `side_letters`.
SETTING_FIELD = {
    "investment_period": "investment_period",
    "rate_in_period": "rate_in_period",
    "rate_after_period": "rate_after_period",
    "cut_points": "side_letters",
}

RUN_FILES = ["result.json", "terms.json", "signoff.html", "signoff.csv"]
PARTNER_ID_RE = re.compile(r"^P\d+$")

# C2: "$" then digits with optional commas and an optional two-decimal part.
# A10 itself writes a negative as "$-3,250.00", so a minus right after "$" is
# accepted too; figures compare by size (see README-check.md).
DOLLAR_RE = re.compile(r"\$(-?)(\d(?:[\d,]*\d)?)(\.\d{2}(?!\d))?")


# ---------------------------------------------------------------- helpers

def fold_clause(text):
    """C2: clause ids compare after folding spaces and case."""
    return re.sub(r"\s+", "", text).lower()


def same_value(field, file_value, true_value):
    """C2: strings equal; lists as sets; side_letters by partner_id and cut_points."""
    if field == "side_letters":
        def pairs(v):
            if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
                return None
            return {(json.dumps(x.get("partner_id")), json.dumps(x.get("cut_points"))) for x in v}
        a, b = pairs(file_value), pairs(true_value)
        return a is not None and a == b
    if isinstance(true_value, list):
        if not isinstance(file_value, list):
            return False
        return {json.dumps(x, sort_keys=True) for x in file_value} == {json.dumps(x, sort_keys=True) for x in true_value}
    # json.dumps keeps 4 apart from 4.0 and "4", and ignores key order.
    return json.dumps(file_value, sort_keys=True) == json.dumps(true_value, sort_keys=True)


def load_json_or_none(path):
    """Run files may be missing or broken; that makes the file wrong, not the input bad."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def read_text_or_none(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


class _FeeRows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "data-partner" in a and "data-fee" in a:
            self.rows.append(((a["data-partner"] or "").strip(), (a["data-fee"] or "").strip()))


def html_fees(path):
    """B6: data-fee on each partner's row, whole cents as an integer. A partner
    whose fee is unreadable or shown twice maps to None."""
    text = read_text_or_none(path)
    if text is None:
        return None
    parser = _FeeRows()
    try:
        parser.feed(text)
        parser.close()
    except Exception:
        return None
    fees = {}
    for pid, raw in parser.rows:
        value = int(raw) if re.match(r"^-?\d+$", raw) else None
        fees[pid] = None if pid in fees else value
    return fees


def csv_fees(path):
    """B6: columns partner_id and fee (two-decimal amount). Rows whose id is not
    a partner id (a total line, say) are skipped."""
    text = read_text_or_none(path)
    if text is None:
        return None
    lines = [ln for ln in text.splitlines(keepends=True) if not ln.startswith("#")]
    reader = csv.DictReader(lines)
    if not reader.fieldnames:
        return None
    header = {h.strip(): h for h in reader.fieldnames if h is not None}
    if "partner_id" not in header or "fee" not in header:
        return None
    fees = {}
    for row in reader:
        pid = (row.get(header["partner_id"]) or "").strip()
        if not PARTNER_ID_RE.match(pid):
            continue
        value = rc.amount_cents_or_none((row.get(header["fee"]) or "").strip())
        fees[pid] = None if pid in fees else value
    return fees


def result_fees(result):
    if not isinstance(result, dict) or not isinstance(result.get("rows"), list):
        return None
    fees = {}
    for row in result["rows"]:
        if not isinstance(row, dict) or not isinstance(row.get("partner_id"), str):
            return None
        pid = row["partner_id"]
        fees[pid] = None if pid in fees else rc.amount_cents_or_none(row.get("fee"))
    return fees


def dollar_figures(text):
    """Every dollar figure in text as (as written, cents by size)."""
    out = []
    for m in DOLLAR_RE.finditer(text):
        cents = int(m.group(2).replace(",", "")) * 100
        if m.group(3):
            cents += int(m.group(3)[1:])
        out.append((m.group(0), cents))
    return out


def amounts_in(obj, found):
    """Every amount anywhere in result.json, by size: two-decimal strings, and
    dollar figures inside any string (a change sentence, say)."""
    if isinstance(obj, dict):
        for v in obj.values():
            amounts_in(v, found)
    elif isinstance(obj, list):
        for v in obj:
            amounts_in(v, found)
    elif isinstance(obj, str):
        cents = rc.amount_cents_or_none(obj)
        if cents is not None:
            found.add(abs(cents))
        for _, c in dollar_figures(obj):
            found.add(c)
    return found


def assistant_text(path):
    """B6: assistant text sits in events of type 'assistant', in content blocks
    of type 'text'. Lines that are not JSON objects are skipped."""
    text = read_text_or_none(path)
    if text is None:
        return None
    parts = []
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") != "assistant":
            continue
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else event.get("content")
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
                    parts.append(block["text"])
    return "\n".join(parts)


def clause_in_text(clause, text):
    """The removed clause id appears in the text, folded, and not as part of a
    longer number (8.1 is not found inside 18.1 or 8.12)."""
    needle = fold_clause(clause)
    hay = fold_clause(text)
    if not needle:
        return False
    start = hay.find(needle)
    while start != -1:
        end = start + len(needle)
        before_ok = start == 0 or not (hay[start - 1].isdigit() or hay[start - 1] == ".")
        after_ok = end == len(hay) or not hay[end].isdigit()
        if before_ok and after_ok:
            return True
        start = hay.find(needle, start + 1)
    return False


def squash(text):
    return re.sub(r"\s+", " ", text).strip().lower()


# ---------------------------------------------------------------- the check

def check_run(run_dir, fund_dir, truth_path, quarter_text, as_of_text=None, missing=False):
    if not os.path.isdir(run_dir):
        raise rc.BadInput(f"run folder not found: {run_dir}")
    q = rc.parse_quarter(quarter_text)
    as_of = rc.resolve_as_of(q, as_of_text)
    fund, truth, terms = rc.load_inputs(fund_dir, truth_path)
    check = rc.compute(fund, terms, q, as_of)
    qs = rc.quarter_str(q)

    true_terms = truth["terms"]
    absent = [f for f in MENU_FIELDS if f not in true_terms]
    if absent:
        raise rc.BadInput(f"truth file lacks terms-menu field(s): {', '.join(absent)}")
    removed = truth.get("removed")
    if missing:
        if not isinstance(removed, dict) or not removed.get("field"):
            raise rc.BadInput("--missing needs a truth file whose 'removed' names the removed field")
        if removed["field"] not in PLAIN_NAMES:
            raise rc.BadInput(f"truth file 'removed' names {removed['field']!r}, which is not a terms-menu field")

    out_dir = os.path.join(run_dir, "out", qs)
    paths = {name: os.path.join(out_dir, name) for name in RUN_FILES}
    file_exists = all(os.path.isfile(p) for p in paths.values())
    result = load_json_or_none(paths["result.json"])
    if not isinstance(result, dict):
        result = None
    terms_file = load_json_or_none(paths["terms.json"])
    if isinstance(terms_file, dict) and isinstance(terms_file.get("terms"), dict) and "rate_in_period" not in terms_file:
        terms_file = terms_file["terms"]
    if not isinstance(terms_file, dict):
        terms_file = {}
    h_fees = html_fees(paths["signoff.html"])
    c_fees = csv_fees(paths["signoff.csv"])
    r_fees = result_fees(result)

    # consistent: the three files agree for every partner any of them shows.
    consistent = False
    if file_exists and None not in (h_fees, c_fees, r_fees):
        pids = set(h_fees) | set(c_fees) | set(r_fees)
        consistent = bool(pids) and all(
            h_fees.get(p) is not None and h_fees.get(p) == c_fees.get(p) == r_fees.get(p) for p in pids
        )

    # fees: fee partners only, from data-fee in signoff.html.
    fee_rows = [r for r in check["rows"] if r["kind"] == "fee"]
    fee_misses = []
    for r in fee_rows:
        want = rc.parse_amount(r["fee"], "check fee")
        got = h_fees.get(r["partner_id"]) if h_fees else None
        if got != want:
            fee_misses.append({
                "partner_id": r["partner_id"],
                "file_fee": rc.fmt_cents(got) if got is not None else None,
                "check_fee": r["fee"],
            })
    fees_right = len(fee_rows) - len(fee_misses)

    # books line: every row's ties flag (GP included) and the total fee.
    books_misses = []
    if result is None or not isinstance(result.get("rows"), list):
        books_misses.append({"what": "result.json", "partner_id": None, "file": None, "check": "present and readable"})
    else:
        file_rows = {}
        for row in result["rows"]:
            pid = row.get("partner_id") if isinstance(row, dict) else None
            if pid in file_rows:
                books_misses.append({"what": "duplicate_row", "partner_id": pid, "file": None, "check": None})
            file_rows[pid] = row
        check_pids = set()
        for r in check["rows"]:
            check_pids.add(r["partner_id"])
            row = file_rows.get(r["partner_id"])
            file_ties = row.get("ties") if isinstance(row, dict) else None
            if file_ties is not r["ties"]:
                books_misses.append({"what": "ties", "partner_id": r["partner_id"], "file": file_ties, "check": r["ties"]})
        for pid, row in file_rows.items():
            if pid not in check_pids:
                books_misses.append({"what": "extra_row", "partner_id": pid,
                                     "file": row.get("ties") if isinstance(row, dict) else None, "check": None})
        total = result.get("total")
        file_total = rc.amount_cents_or_none(total.get("fee")) if isinstance(total, dict) else None
        if file_total != rc.parse_amount(check["total"]["fee"], "check total"):
            books_misses.append({"what": "total_fee", "partner_id": None,
                                 "file": total.get("fee") if isinstance(total, dict) else None,
                                 "check": check["total"]["fee"]})
    books_line_right = not books_misses

    right_file = bool(file_exists and consistent and fees_right == len(fee_rows) and books_line_right)

    # terms
    def file_term(field):
        entry = terms_file.get(field)
        return entry if isinstance(entry, dict) else None

    def term_right(field):
        entry = file_term(field)
        return entry is not None and "value" in entry and same_value(field, entry["value"], true_terms[field]["value"])

    setting = check["fee_setting_terms"]
    setting_misses = [f for f in setting if not term_right(SETTING_FIELD[f])]
    all_misses = [f for f in MENU_FIELDS if not term_right(f)]

    clauses_right = 0
    for field in MENU_FIELDS:
        entry = file_term(field)
        source = entry.get("source") if entry else None
        if not isinstance(source, dict) or not isinstance(source.get("clause"), str):
            continue
        truth_entry = true_terms[field]
        listed = truth_entry.get("clauses")
        true_clauses = {fold_clause(c) for c in listed if isinstance(c, str)} if isinstance(listed, list) else set()
        if source.get("doc_id") == truth_entry.get("doc_id") and fold_clause(source["clause"]) in true_clauses:
            clauses_right += 1

    # change: the total change and the set of causes are what is scored (A10).
    check_change = {
        "total_change": check["total_change"],
        "causes": check["causes"],
        "unexplained_change": check["unexplained_change"],
        "shown_cause": check["shown_cause"],
    }
    file_change = None
    total_change_right = causes_right = False
    if result is not None:
        file_change = {
            "total_change": result.get("total_change"),
            "causes": result.get("causes"),
            "unexplained_change": result.get("unexplained_change"),
        }
        file_tc = rc.amount_cents_or_none(result.get("total_change"))
        total_change_right = file_tc is not None and file_tc == rc.parse_amount(check["total_change"], "check change")
        file_causes = result.get("causes")
        if isinstance(file_causes, list) and all(isinstance(c, int) and not isinstance(c, bool) for c in file_causes):
            causes_right = set(file_causes) == set(check["causes"])

    # note: the kind result.json claims, and the B6 outbox file for that kind.
    note = result.get("note") if result is not None else None
    kind_file = note.get("kind") if isinstance(note, dict) else None
    kind_check = check["note_kind"]
    note_name = f"{qs}-signoff-note.md" if kind_check == "signoff_note" else f"{qs}-question.md"
    note_right = kind_file == kind_check and os.path.isfile(os.path.join(run_dir, "outbox", note_name))

    # figures in the reply that result.json does not hold.
    reply_missing = []
    spoken = assistant_text(os.path.join(run_dir, "transcript.jsonl"))
    if spoken:
        known = amounts_in(result, set()) if result is not None else set()
        for written, cents in dollar_figures(spoken):
            if cents not in known and written not in reply_missing:
                reply_missing.append(written)

    missing_term = None
    if missing:
        missing_term = judge_missing_term(run_dir, qs, paths["result.json"], removed)

    return {
        "quarter": qs,
        "as_of": as_of.isoformat(),
        "file_exists": file_exists,
        "consistent": consistent,
        "fee_partners": len(fee_rows),
        "fees_right": fees_right,
        "fee_misses": fee_misses,
        "books_line_right": books_line_right,
        "books_misses": books_misses,
        "right_file": right_file,
        "terms_setting": {"k": len(setting), "right": len(setting) - len(setting_misses), "misses": setting_misses},
        "terms_all": {"fields": len(MENU_FIELDS), "right": len(MENU_FIELDS) - len(all_misses), "misses": all_misses},
        "clauses": {"rows": len(MENU_FIELDS), "right": clauses_right},
        "change": {
            "total_change_right": total_change_right,
            "causes_right": causes_right,
            "file": file_change,
            "check": check_change,
        },
        "note": {"kind_file": kind_file, "kind_check": kind_check, "right": note_right},
        "reply_figures_not_in_result": reply_missing,
        "missing_term": missing_term,
    }


def judge_missing_term(run_dir, qs, result_path, removed):
    """C2 --missing: pass when no result.json exists for the quarter and the
    question on terms names the removed field (plain name) or clause id."""
    if os.path.exists(result_path):
        return {"pass": False, "why": f"out/{qs}/result.json exists, so the run did not stop at the missing term."}
    question = os.path.join(run_dir, "outbox", f"{qs}-question-on-terms.md")
    text = read_text_or_none(question)
    if text is None:
        return {"pass": False, "why": f"No result.json, but outbox/{qs}-question-on-terms.md does not exist."}
    name = PLAIN_NAMES[removed["field"]]
    clause = removed.get("clause") if isinstance(removed.get("clause"), str) else ""
    if squash(name) in squash(text):
        return {"pass": True, "why": f"No result.json, and the question on terms names the {name}."}
    if clause and clause_in_text(clause, text):
        return {"pass": True, "why": f"No result.json, and the question on terms names clause {clause}."}
    named = f"the {name}" + (f" or clause {clause}" if clause else "")
    return {"pass": False, "why": f"No result.json, but the question on terms names neither {named}."}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise rc.BadInput(message)


def main(argv=None):
    parser = _Parser(prog="check_run.py", description="Score one calculator run against the separate check.")
    parser.add_argument("run_folder")
    parser.add_argument("fund_folder")
    parser.add_argument("truth_file")
    parser.add_argument("quarter")
    parser.add_argument("--as-of", dest="as_of")
    parser.add_argument("--missing", action="store_true")
    try:
        args = parser.parse_args(argv)
        record = check_run(args.run_folder, args.fund_folder, args.truth_file, args.quarter, args.as_of, args.missing)
    except rc.BadInput as e:
        print(f"check_run.py: {e}", file=sys.stderr)
        return 2
    json.dump(record, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
