#!/usr/bin/env python3
"""Separate check: recompute a made-up fund's management fees.

Written from check/RULES.md alone (part A rules, part B formats, part C1
interface). Standard library only. Every sum is an exact Fraction; each partner's
fee for a quarter is rounded once, half a cent up (A5).

    python3 check/recompute.py <fund-folder> <truth-file> <quarter> [--as-of YYYY-MM-DD] [--terms <terms-file>]
    python3 check/recompute.py <fund-folder> <truth-file> --all-lines [--terms <terms-file>]

Exit 0 on success, 2 on bad input (one plain line on stderr).
"""

import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import sys
from fractions import Fraction

# C1 and B2 fix where the books end: 2026-Q4's regular lines, billed 2026-10-01.
BOOKS_END_QUARTER = (2026, 4)
BOOKS_LAST_BILLING = dt.date(2026, 10, 1)

# A11 lists the four fee-setting terms in this order.
FEE_SETTING_ORDER = ["investment_period", "rate_in_period", "rate_after_period", "cut_points"]

# A10's priority list, flattened: 4 else 5, then 6, 2, 3, 1, and 7 last.
CAUSE_PRIORITY = [4, 5, 6, 2, 3, 1, 7]

HALF = Fraction(1, 2)
ONE_DAY = dt.timedelta(days=1)


class BadInput(Exception):
    """Input the check cannot work from. main() turns it into exit code 2."""


# ---------------------------------------------------------------- small parsers

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_QUARTER_RE = re.compile(r"^(\d{4})-Q([1-4])$")
_AMOUNT_RE = re.compile(r"^-?\d+\.\d{2}$")
_PERCENT_RE = re.compile(r"^\d+(\.\d+)?$")


def parse_date(text, what):
    # fromisoformat alone accepts more shapes than B1 allows, so check the shape first.
    if not isinstance(text, str) or not _DATE_RE.match(text.strip()):
        raise BadInput(f"{what} {text!r} is not a date like 2026-09-30")
    try:
        return dt.date.fromisoformat(text.strip())
    except ValueError:
        raise BadInput(f"{what} {text!r} is not a real calendar date")


def parse_quarter(text, what="quarter"):
    m = _QUARTER_RE.match(text.strip()) if isinstance(text, str) else None
    if not m:
        raise BadInput(f"{what} {text!r} is not a quarter like 2026-Q3")
    return (int(m.group(1)), int(m.group(2)))


def parse_amount(text, what):
    """A B1 amount string to whole cents."""
    if not isinstance(text, str) or not _AMOUNT_RE.match(text.strip()):
        raise BadInput(f"{what} {text!r} is not an amount with exactly two decimals like 1000000.00")
    text = text.strip()
    sign = -1 if text.startswith("-") else 1
    whole, frac = text.lstrip("-").split(".")
    return sign * (int(whole) * 100 + int(frac))


def amount_cents_or_none(value):
    """Lenient twin of parse_amount for run files: None instead of an error."""
    try:
        return parse_amount(value, "amount")
    except BadInput:
        return None


def parse_percent(text, what):
    # Fraction("2.25") is exact, which is why rates stay strings until here.
    if not isinstance(text, str) or not _PERCENT_RE.match(text.strip()):
        raise BadInput(f"{what} {text!r} is not a percent string like 2.25")
    return Fraction(text.strip())


def fmt_cents(cents):
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def round_half_up_cents(amount):
    """A5.2: cents = floor(100 x fee + 1/2). Never round(), which is half-even."""
    return math.floor(100 * amount + HALF)


# ---------------------------------------------------------------- quarters

def quarter_str(q):
    return f"{q[0]}-Q{q[1]}"


def quarter_of(d):
    return (d.year, (d.month - 1) // 3 + 1)


def q_next(q):
    return (q[0] + 1, 1) if q[1] == 4 else (q[0], q[1] + 1)


def q_prev(q):
    return (q[0] - 1, 4) if q[1] == 1 else (q[0], q[1] - 1)


def q_first(q):
    return dt.date(q[0], 3 * (q[1] - 1) + 1, 1)


def q_last(q):
    return q_first(q_next(q)) - ONE_DAY


def q_days(q):
    return (q_last(q) - q_first(q)).days + 1


def quarters_from_to(a, b):
    out = []
    q = a
    while q <= b:
        out.append(q)
        q = q_next(q)
    return out


def investment_period_end(fc, years):
    """A2: IPend is the day before the Nth anniversary of FC."""
    try:
        anniversary = fc.replace(year=fc.year + years)
    except ValueError:
        # FC on 29 February and a non-leap anniversary year: RULES.md is silent;
        # the anniversary is taken as 28 February (see README-check.md).
        anniversary = dt.date(fc.year + years, 2, 28)
    return anniversary - ONE_DAY


# ---------------------------------------------------------------- file reading

def read_json(path, what):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        raise BadInput(f"{what} not found: {path}")
    except OSError as e:
        raise BadInput(f"cannot read {what} {path}: {e.strerror}")
    except json.JSONDecodeError as e:
        raise BadInput(f"{what} {path} is not valid JSON (line {e.lineno}: {e.msg})")


def read_csv_rows(path, required, what):
    """B1: skip every line that starts with '#'; the next line is the header."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        raise BadInput(f"{what} not found: {path}")
    except OSError as e:
        raise BadInput(f"cannot read {what} {path}: {e.strerror}")
    lines = [ln for ln in text.splitlines(keepends=True) if not ln.startswith("#")]
    reader = csv.DictReader(lines)
    if not reader.fieldnames:
        raise BadInput(f"{what} {path} has no header line")
    header = [h.strip() for h in reader.fieldnames]
    missing = [c for c in required if c not in header]
    if missing:
        raise BadInput(f"{what} {path} lacks column(s): {', '.join(missing)}")
    rows = []
    for raw in reader:
        row = {}
        for key, value in raw.items():
            if key is None:
                raise BadInput(f"{what} {path} has a row with more fields than the header")
            row[key.strip()] = (value or "").strip()
        if not any(row.values()):
            continue
        rows.append(row)
    return rows


class Partner:
    def __init__(self, pid, kind, commitment, close_date):
        self.pid = pid
        self.kind = kind
        self.commitment = commitment  # cents
        self.close_date = close_date


class Entry:
    def __init__(self, entry_id, quarter, pid, amount, booked_date, kind):
        self.entry_id = entry_id
        self.quarter = quarter
        self.pid = pid
        self.amount = amount  # cents
        self.booked_date = booked_date
        self.kind = kind


class Fund:
    def __init__(self, fund_id, first_close, partners, events, entries):
        self.fund_id = fund_id
        self.first_close = first_close
        self.partners = partners
        self.events = events  # list of (date, cost_change cents)
        self.entries = entries


def partner_sort_key(pid):
    m = re.match(r"^(\D*)(\d+)$", pid)
    return (m.group(1), int(m.group(2)), pid) if m else (pid, -1, pid)


_SIGN_RULES = {
    "buy": lambda c: c > 0,
    "sale": lambda c: c < 0,
    "partial_sale": lambda c: c < 0,
    "write_off": lambda c: c < 0,
    "write_down": lambda c: c == 0,
}


def load_fund(fund_dir):
    """Reads fund.json, investors.csv, positions.csv and fees_booked.csv (C1:
    never the agreement or a side letter)."""
    if not os.path.isdir(fund_dir):
        raise BadInput(f"fund folder not found: {fund_dir}")
    fj = read_json(os.path.join(fund_dir, "fund.json"), "fund.json")
    if not isinstance(fj, dict):
        raise BadInput("fund.json is not a JSON object")
    fund_id = fj.get("fund_id")
    if not isinstance(fund_id, str) or not fund_id:
        raise BadInput("fund.json has no fund_id")
    fc = parse_date(fj.get("first_close"), "fund.json first_close")

    partners = []
    seen = set()
    path = os.path.join(fund_dir, "investors.csv")
    for row in read_csv_rows(path, ["partner_id", "kind", "commitment", "close_date"], "investors.csv"):
        pid = row["partner_id"]
        if not pid:
            raise BadInput("investors.csv has a row with no partner_id")
        if pid in seen:
            raise BadInput(f"investors.csv lists partner {pid} twice")
        seen.add(pid)
        kind = row["kind"]
        if kind not in ("fee", "gp"):
            raise BadInput(f"investors.csv partner {pid} has kind {kind!r}; it must be fee or gp")
        commitment = parse_amount(row["commitment"], f"investors.csv commitment of {pid}")
        if commitment <= 0:
            raise BadInput(f"investors.csv partner {pid} has a commitment that is not above 0.00")
        close = parse_date(row["close_date"], f"investors.csv close_date of {pid}")
        if close < fc:
            raise BadInput(f"investors.csv partner {pid} closes on {close}, before the first close {fc}")
        partners.append(Partner(pid, kind, commitment, close))
    gps = [p for p in partners if p.kind == "gp"]
    if len(gps) != 1:
        raise BadInput(f"investors.csv must have exactly one gp row; it has {len(gps)}")
    partners.sort(key=lambda p: partner_sort_key(p.pid))
    by_pid = {p.pid: p for p in partners}

    events = []
    seen = set()
    path = os.path.join(fund_dir, "positions.csv")
    for row in read_csv_rows(path, ["event_id", "date", "kind", "cost_change"], "positions.csv"):
        eid = row["event_id"]
        if not eid:
            raise BadInput("positions.csv has a row with no event_id")
        if eid in seen:
            raise BadInput(f"positions.csv lists event {eid} twice")
        seen.add(eid)
        kind = row["kind"]
        if kind not in _SIGN_RULES:
            raise BadInput(f"positions.csv event {eid} has unknown kind {kind!r}")
        cost = parse_amount(row["cost_change"], f"positions.csv cost_change of {eid}")
        if not _SIGN_RULES[kind](cost):
            raise BadInput(f"positions.csv event {eid}: a {kind} cannot have cost_change {fmt_cents(cost)} (B2 signs)")
        events.append((parse_date(row["date"], f"positions.csv date of {eid}"), cost))

    entries = []
    seen = set()
    path = os.path.join(fund_dir, "fees_booked.csv")
    cols = ["entry_id", "quarter", "partner_id", "amount", "booked_date", "kind"]
    for row in read_csv_rows(path, cols, "fees_booked.csv"):
        eid = row["entry_id"]
        if not eid:
            raise BadInput("fees_booked.csv has a row with no entry_id")
        if eid in seen:
            raise BadInput(f"fees_booked.csv lists entry {eid} twice")
        seen.add(eid)
        q = parse_quarter(row["quarter"], f"fees_booked.csv quarter of {eid}")
        booked = parse_date(row["booked_date"], f"fees_booked.csv booked_date of {eid}")
        # A6: the quarter field always equals the booked date's quarter.
        if quarter_of(booked) != q:
            raise BadInput(f"fees_booked.csv entry {eid}: quarter {quarter_str(q)} is not the quarter of its booked date {booked}")
        pid = row["partner_id"]
        if pid not in by_pid:
            raise BadInput(f"fees_booked.csv entry {eid} names partner {pid!r}, who is not in investors.csv")
        if booked < by_pid[pid].close_date:
            raise BadInput(f"fees_booked.csv entry {eid} is booked on {booked}, before partner {pid} closed")
        kind = row["kind"]
        if kind not in ("regular", "catch_up"):
            raise BadInput(f"fees_booked.csv entry {eid} has kind {kind!r}; it must be regular or catch_up")
        amount = parse_amount(row["amount"], f"fees_booked.csv amount of {eid}")
        entries.append(Entry(eid, q, pid, amount, booked, kind))

    return Fund(fund_id, fc, partners, events, entries)


# ---------------------------------------------------------------- terms

class Terms:
    def __init__(self, years, r_in, r_after, cuts):
        self.years = years
        self.r_in = r_in
        self.r_after = r_after
        self.cuts = cuts  # partner id -> cut in percentage points (Fraction)


def load_truth(path):
    truth = read_json(path, "truth file")
    if not isinstance(truth, dict) or not isinstance(truth.get("terms"), dict):
        raise BadInput(f"truth file {path} has no 'terms' object")
    for field, entry in truth["terms"].items():
        if field == "...":
            continue
        if not isinstance(entry, dict) or "value" not in entry:
            raise BadInput(f"truth file term {field!r} has no 'value'")
    return truth


def term_values_from_truth(truth):
    return {f: e["value"] for f, e in truth["terms"].items() if isinstance(e, dict) and "value" in e}


def term_values_from_terms_file(path):
    obj = read_json(path, "terms file")
    if not isinstance(obj, dict):
        raise BadInput(f"terms file {path} is not a JSON object")
    # B6 puts the menu fields at the top level; a file that wraps them in
    # "terms" (as the truth file does) is read the same way.
    if isinstance(obj.get("terms"), dict) and "rate_in_period" not in obj:
        obj = obj["terms"]
    values = {}
    for field, entry in obj.items():
        if isinstance(entry, dict) and "value" in entry:
            values[field] = entry["value"]
    return values


def build_terms(values, fund, source):
    """Takes only what the rules leave open: the four fee-setting terms of A11.
    The first close is read only to confirm it equals the books (A11)."""
    if values.get("first_close_date") is not None:
        fc = parse_date(values["first_close_date"], f"{source} first_close_date")
        if fc != fund.first_close:
            raise BadInput(f"{source} first_close_date {fc} does not equal the books' first close {fund.first_close}")

    ip = values.get("investment_period")
    years = ip.get("years_after_first_close") if isinstance(ip, dict) else None
    if not isinstance(years, int) or isinstance(years, bool) or years < 1:
        raise BadInput(f"{source} investment_period must be {{\"years_after_first_close\": <whole number of years>}}")

    if "rate_in_period" not in values:
        raise BadInput(f"{source} has no rate_in_period")
    if "rate_after_period" not in values:
        raise BadInput(f"{source} has no rate_after_period")
    r_in = parse_percent(values["rate_in_period"], f"{source} rate_in_period")
    r_after = parse_percent(values["rate_after_period"], f"{source} rate_after_period")

    letters = values.get("side_letters")
    if not isinstance(letters, list):
        raise BadInput(f"{source} side_letters must be a list")
    kinds = {p.pid: p.kind for p in fund.partners}
    cuts = {}
    for letter in letters:
        if not isinstance(letter, dict):
            raise BadInput(f"{source} side_letters holds something that is not an object")
        pid = letter.get("partner_id")
        if kinds.get(pid) != "fee":
            raise BadInput(f"{source} side letter names {pid!r}, who is not a fee partner in investors.csv")
        if pid in cuts:
            raise BadInput(f"{source} names partner {pid} in two side letters")
        cuts[pid] = parse_percent(letter.get("cut_points"), f"{source} cut_points for {pid}")
    return Terms(years, r_in, r_after, cuts)


def load_inputs(fund_dir, truth_path, terms_path=None):
    fund = load_fund(fund_dir)
    truth = load_truth(truth_path)
    if truth.get("fund_id") != fund.fund_id:
        raise BadInput(f"truth file is for fund {truth.get('fund_id')!r} but the fund folder is {fund.fund_id!r}")
    if terms_path:
        terms = build_terms(term_values_from_terms_file(terms_path), fund, "terms file")
    else:
        terms = build_terms(term_values_from_truth(truth), fund, "truth file")
    return fund, truth, terms


# ---------------------------------------------------------------- the rules

class Line:
    def __init__(self, partner, kind, quarters, cents, booked_date):
        self.partner = partner
        self.kind = kind  # "regular" or "catch_up"
        self.quarters = quarters  # the quarters whose A3 fee makes up this line
        self.cents = cents
        self.booked_date = booked_date


class AsOf:
    """The rows that exist as of X (A9), and the rules applied to them."""

    def __init__(self, fund, terms, as_of):
        self.terms = terms
        self.as_of = as_of
        self.fc = fund.first_close
        self.fcq = quarter_of(self.fc)
        self.ipend = investment_period_end(self.fc, terms.years)
        self.partners = [p for p in fund.partners if p.close_date <= as_of]
        self.fee_partners = [p for p in self.partners if p.kind == "fee"]
        # A2: C_all is everyone admitted by the as-of date, GP included, and it
        # serves every quarter computed in this run (Q, P and catch-up terms).
        self.c_all = Fraction(sum(p.commitment for p in self.partners), 100)
        self.events = [(d, c) for d, c in fund.events if d <= as_of]
        self.entries = [e for e in fund.entries if e.booked_date <= as_of]

    def held(self, d):
        """A4: H(d), the sum of cost_change up to and including day d. Never rounded."""
        return Fraction(sum(c for ed, c in self.events if ed <= d), 100)

    def pieces(self, q):
        """A3: (n_in, n_after) day counts; 0 means the piece does not exist."""
        start = max(q_first(q), self.fc)
        last = q_last(q)
        n_in = (min(self.ipend, last) - start).days + 1 if start <= self.ipend else 0
        n_after = 0
        if last > self.ipend:
            n_after = (last - max(start, self.ipend + ONE_DAY)).days + 1
        return n_in, n_after

    def fee_cents(self, partner, q):
        """A3 for one fee partner in one quarter, rounded once (A5)."""
        s = self.terms.cuts.get(partner.pid, Fraction(0))
        n_in, n_after = self.pieces(q)
        d_q = q_days(q)
        commitment = Fraction(partner.commitment, 100)
        fee = Fraction(0)
        if n_in:
            fee += (self.terms.r_in - s) / 100 * commitment / 4 * Fraction(n_in, d_q)
        if n_after:
            if self.c_all == 0:
                raise BadInput("total commitments as of the as-of date are 0.00")
            held = self.held(q_last(q_prev(q)))
            fee += (self.terms.r_after - s) / 100 * (commitment / self.c_all) * held / 4 * Fraction(n_after, d_q)
        return round_half_up_cents(fee)

    def lines(self, q):
        """A6: the regular lines and catch-ups of quarter q."""
        if q < self.fcq:
            return []
        out = []
        for p in self.fee_partners:
            pq = quarter_of(p.close_date)
            if p.close_date == self.fc or pq < q:
                booked = self.fc if q == self.fcq else q_first(q)
                out.append(Line(p, "regular", [q], self.fee_cents(p, q), booked))
            elif pq == q:
                # A1.5 / A6: every quarter from FC's through q, each rounded on its
                # own first, booked as one entry on the admission day.
                quarters = quarters_from_to(self.fcq, q)
                cents = sum(self.fee_cents(p, k) for k in quarters)
                out.append(Line(p, "catch_up", quarters, cents, p.close_date))
        return out

    def joined_in(self, q):
        return any(p.close_date > self.fc and quarter_of(p.close_date) == q for p in self.fee_partners)

    def causes(self, q, total_change):
        """A10: the set of causes, and whether the change is unexplained."""
        p = q_prev(q)
        found = set()
        if p == self.fcq and self.fc != q_first(p):
            found.add(1)
        if self.joined_in(q):
            found.add(2)
        if self.joined_in(p):
            found.add(3)
        if q_first(q) <= self.ipend < q_last(q):
            found.add(4)
        if q_first(q) > self.ipend and q_first(p) <= self.ipend:
            found.add(5)
        # P has an after-period piece exactly when its last day is after IPend,
        # and then so does Q.
        if q_last(p) > self.ipend and self.held(q_last(p)) != self.held(q_last(q_prev(p))):
            found.add(6)
        unexplained = False
        if not found:
            found.add(7)
            unexplained = total_change != 0
        return sorted(found), unexplained

    def fee_setting_terms(self, q, q_lines):
        """A11: which of the four fee-setting terms enter at least one line of q."""
        quarters = [k for line in q_lines for k in line.quarters]
        present = set()
        if any(self.pieces(k)[0] for k in quarters):
            present.add("rate_in_period")
        if any(self.pieces(k)[1] for k in quarters):
            present.add("rate_after_period")
        if q_first(q) <= self.ipend <= q_last(q) or q_first(q) > self.ipend:
            present.add("investment_period")
        if any(line.partner.pid in self.terms.cuts for line in q_lines):
            present.add("cut_points")
        return [f for f in FEE_SETTING_ORDER if f in present]


def shown_cause(causes):
    """A10's priority list: the one cause the file's sentence shows."""
    for c in CAUSE_PRIORITY:
        if c in causes:
            return c
    raise ValueError("no cause to show")


def resolve_as_of(q, as_of_text):
    last = q_last(q)
    if as_of_text is None:
        return last
    as_of = parse_date(as_of_text, "--as-of")
    # A9: X is the last day of a quarter, and X's quarter is the quarter checked.
    if as_of != last:
        raise BadInput(f"--as-of {as_of} must be the last day of {quarter_str(q)}, which is {last} (A9)")
    return as_of


def compute(fund, terms, q, as_of):
    """C1's JSON object for quarter q as of X."""
    ctx = AsOf(fund, terms, as_of)
    if q < ctx.fcq:
        raise BadInput(f"{quarter_str(q)} is before the first close's quarter {quarter_str(ctx.fcq)}; no fee falls before the first close")
    q_lines = ctx.lines(q)
    line_by_pid = {line.partner.pid: line for line in q_lines}
    booked_by_pid = {}
    for e in ctx.entries:
        # A6: "dated in Q" means the booked date.
        if quarter_of(e.booked_date) == q:
            booked_by_pid.setdefault(e.pid, []).append(e)

    rows = []
    for p in ctx.partners:
        entries = booked_by_pid.get(p.pid, [])
        booked = sum(e.amount for e in entries)
        line = line_by_pid.get(p.pid)
        fee = line.cents if (line and p.kind == "fee") else 0
        rows.append({
            "partner_id": p.pid,
            "kind": p.kind,
            "line": line.kind if (line and p.kind == "fee") else "none",
            "fee": fmt_cents(fee),
            "booked": fmt_cents(booked),
            "booked_entry": ",".join(e.entry_id for e in entries) or None,
            "ties": booked == fee,
        })

    total_fee = sum(line.cents for line in q_lines)
    total_booked = sum(e.amount for es in booked_by_pid.values() for e in es)
    p = q_prev(q)
    p_total = sum(line.cents for line in ctx.lines(p))
    total_change = total_fee - p_total
    causes, unexplained = ctx.causes(q, total_change)
    ties = sum(1 for r in rows if r["ties"])
    return {
        "fund_id": fund.fund_id,
        "quarter": quarter_str(q),
        "as_of": as_of.isoformat(),
        "rows": rows,
        "total": {"fee": fmt_cents(total_fee), "booked": fmt_cents(total_booked)},
        "tie_count": {"tie": ties, "lines": len(rows)},
        "last_quarter": {"quarter": quarter_str(p), "total": fmt_cents(p_total)},
        "total_change": fmt_cents(total_change),
        "causes": causes,
        "unexplained_change": unexplained,
        "shown_cause": shown_cause(causes),
        "fee_setting_terms": ctx.fee_setting_terms(q, q_lines),
        "note_kind": "signoff_note" if ties == len(rows) else "question_for_accountants",
    }


def all_lines(fund, terms):
    """C1 --all-lines: every line the books should hold, FC through 2026-Q4's
    regular lines, with no planted changes. Each quarter is worked as a check
    as of that quarter's last day would work it, so the two always agree."""
    out = []
    fcq = quarter_of(fund.first_close)
    for q in quarters_from_to(fcq, BOOKS_END_QUARTER):
        ctx = AsOf(fund, terms, q_last(q))
        for line in ctx.lines(q):
            if line.booked_date <= BOOKS_LAST_BILLING:
                out.append({
                    "quarter": quarter_str(q),
                    "partner_id": line.partner.pid,
                    "kind": line.kind,
                    "amount": fmt_cents(line.cents),
                    "booked_date": line.booked_date.isoformat(),
                })
    out.sort(key=lambda r: (r["quarter"], r["booked_date"], partner_sort_key(r["partner_id"])))
    return out


# ---------------------------------------------------------------- command line

class _Parser(argparse.ArgumentParser):
    # argparse would print a usage block and exit; C1 wants one plain line and exit 2.
    def error(self, message):
        raise BadInput(message)


def main(argv=None):
    parser = _Parser(prog="recompute.py", description="Recompute a made-up fund's management fees from check/RULES.md.")
    parser.add_argument("fund_folder")
    parser.add_argument("truth_file")
    parser.add_argument("quarter", nargs="?")
    parser.add_argument("--as-of", dest="as_of")
    parser.add_argument("--terms", dest="terms")
    parser.add_argument("--all-lines", dest="all_lines", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.all_lines:
            if args.quarter or args.as_of:
                raise BadInput("--all-lines takes no quarter and no --as-of")
            fund, _, terms = load_inputs(args.fund_folder, args.truth_file, args.terms)
            result = all_lines(fund, terms)
        else:
            if not args.quarter:
                raise BadInput("give a quarter like 2026-Q3, or --all-lines")
            q = parse_quarter(args.quarter)
            as_of = resolve_as_of(q, args.as_of)
            fund, _, terms = load_inputs(args.fund_folder, args.truth_file, args.terms)
            result = compute(fund, terms, q, as_of)
    except BadInput as e:
        print(f"recompute.py: {e}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
