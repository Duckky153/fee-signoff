"""Tests for the separate check (check/recompute.py and check/check_run.py).

Every expected figure below is hand-worked from check/RULES.md, not taken from
the scripts. Each test builds small made-up fund folders in a temporary folder
and runs the scripts as a user would.

    python3 -m unittest discover -s check/tests
"""

import csv
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = os.path.dirname(HERE)
RECOMPUTE = os.path.join(CHECK, "recompute.py")
CHECK_RUN = os.path.join(CHECK, "check_run.py")
sys.path.insert(0, CHECK)
sys.dont_write_bytecode = True  # keep check/ free of __pycache__

import recompute  # noqa: E402  (only for the priority list, a pure function)

SAMPLE_LINE = "# Sample data: a made-up fund.\n"


# ---------------------------------------------------------------- fixture builders

def cents(amount):
    sign = -1 if amount.startswith("-") else 1
    whole, frac = amount.lstrip("-").split(".")
    return sign * (int(whole) * 100 + int(frac))


def quarter_of(date_text):
    d = dt.date.fromisoformat(date_text)
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def load_json(path):
    with open(path) as f:
        return json.load(f)


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(SAMPLE_LINE)
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def make_fund(root, fund_id, first_close, partners, events=(), books=(), side_letter_pid=None):
    """partners: (pid, kind, commitment, close_date).
    events: (position_id, date, kind, cost_change[, value_change]).
    books: (pid, amount, booked_date, kind); entry ids and quarters are filled in."""
    folder = os.path.join(root, "funds", fund_id)
    os.makedirs(folder)
    close_dates = sorted({p[3] for p in partners})
    close_no = {d: i + 1 for i, d in enumerate(close_dates)}
    with open(os.path.join(folder, "fund.json"), "w") as f:
        json.dump({
            "fund_id": fund_id, "name": f"Sample fund {fund_id}", "currency": "USD",
            "first_close": first_close,
            "closes": [{"number": close_no[d], "date": d} for d in close_dates],
            "first_quarter": quarter_of(first_close), "last_quarter_on_books": "2026-Q4",
        }, f, indent=2)
    write_csv(os.path.join(folder, "investors.csv"),
              ["partner_id", "name", "kind", "commitment", "close_number", "close_date", "side_letter_id"],
              [[pid, f"Sample partner {pid}", kind, amt, close_no[close], close,
                "side-letter-1" if pid == side_letter_pid else ""]
               for pid, kind, amt, close in partners])
    rows = []
    for i, ev in enumerate(events, 1):
        pos, date, kind, cost = ev[:4]
        value = ev[4] if len(ev) > 4 else ""
        rows.append([f"E{i:03d}", pos, f"Company {pos}", date, kind, cost, value])
    write_csv(os.path.join(folder, "positions.csv"),
              ["event_id", "position_id", "company", "date", "kind", "cost_change", "value_change"], rows)
    rows = []
    ledger = {}
    for i, (pid, amount, booked, kind) in enumerate(books, 1):
        q = quarter_of(booked)
        rows.append([f"F{i:04d}", q, pid, amount, booked, kind, "Management fee"])
        first_date, total = ledger.get(q, (booked, 0))
        ledger[q] = (min(first_date, booked), total + cents(amount))
    write_csv(os.path.join(folder, "fees_booked.csv"),
              ["entry_id", "quarter", "partner_id", "amount", "booked_date", "kind", "memo"], rows)
    write_csv(os.path.join(folder, "ledger.csv"), ["entry_id", "quarter", "amount", "booked_date", "memo"],
              [[f"L{i:03d}", q, f"{t // 100}.{t % 100:02d}", d, "Management fee"]
               for i, (q, (d, t)) in enumerate(sorted(ledger.items()), 1)])
    with open(os.path.join(folder, "agreement.md"), "w") as f:
        f.write("# Sample Agreement\nSample data. A made-up agreement for a made-up fund.\nDated: 2022-01-01\n")
    with open(os.path.join(folder, "side-letter-1.md"), "w") as f:
        f.write("# Sample Side Letter\nSample data. A made-up side letter.\nDated: 2022-01-01\n")
    with open(os.path.join(folder, "quarters.json"), "w") as f:
        json.dump({"quarters": {"2026-Q3": {"as_of": "2026-09-30"}}, "main": "2026-Q3", "second": None}, f)
    manifest = {}
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name), "rb") as f:
            manifest[name] = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(folder, "manifest.json"), "w") as f:
        json.dump({"files": manifest}, f, indent=2)
    return folder


def truth_terms(first_close, years, r_in, r_after, gp, side_letters):
    def t(value, doc, clauses):
        return {"value": value, "doc_id": doc, "clauses": clauses, "sentence": f"Sample sentence for {clauses[0]}."}
    return {
        "first_close_date": t(first_close, "agreement", ["8.1(a)"]),
        "fee_start": t("first_close", "agreement", ["8.1(a)"]),
        "investment_period": t({"years_after_first_close": years}, "agreement", ["8.1(b)"]),
        "rate_in_period": t(r_in, "agreement", ["8.2"]),
        "base_in_period": t("commitment", "agreement", ["8.2"]),
        "rate_after_period": t(r_after, "agreement", ["8.3"]),
        "base_after_period": t("share_of_held_cost", "agreement", ["8.3"]),
        "held_cost_share": t("commitment_over_all_commitments_gp_included", "agreement", ["8.3(a)"]),
        "held_cost_measured": t("end_of_previous_quarter", "agreement", ["8.3(b)"]),
        "held_cost_moves": t("sales_writeoffs_purchases_only", "agreement", ["8.3(c)"]),
        "full_quarter": t("one_quarter_of_yearly", "agreement", ["8.4"]),
        "part_quarter": t("days_over_days_in_quarter_both_ends_counted", "agreement", ["8.4(a)"]),
        "billing": t("quarterly_in_advance_first_day", "agreement", ["8.5"]),
        "rounding": t("exact_then_half_up_to_cent_once_per_partner_quarter", "agreement", ["8.5(b)"]),
        "fee_free": t([gp], "agreement", ["8.6"]),
        "side_letters": t([{"partner_id": pid, "cut_points": cut, "applies": "both_periods_and_catch_up"}
                           for pid, cut in side_letters], "side-letter-1", ["1"]),
        "later_close": t({"pays_back_to": "first_close", "through": "admission_quarter", "interest": "none"},
                         "agreement", ["8.7", "8.7(a)"]),
    }


def make_truth(root, fund_id, first_close, years, r_in, r_after, side_letters, gp="P01",
               removed=None, name=None, planted=()):
    folder = os.path.join(root, "truth")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{name or fund_id}.json")
    with open(path, "w") as f:
        json.dump({"fund_id": fund_id,
                   "terms": truth_terms(first_close, years, r_in, r_after, gp, side_letters),
                   "planted": list(planted), "removed": removed, "seed": 1}, f, indent=2)
    return path


def run_script(script, *args):
    return subprocess.run([sys.executable, script, *args], capture_output=True, text=True)


# ---------------------------------------------------------------- the A8 example fund

# FC 2022-02-15, N 4 (IPend 2026-02-14), 2.00 / 1.50, C_all $10,000,000.00.
# A = P02, B = P03 (cut 0.25), GP = P01, C = P05 (joins 2022-08-20), D = P06 (joins 2022-10-01).
EX_FC = "2022-02-15"
EX_PARTNERS = [
    ("P01", "gp", "200000.00", "2022-02-15"),
    ("P02", "fee", "1000000.00", "2022-02-15"),
    ("P03", "fee", "2000000.00", "2022-02-15"),
    ("P04", "fee", "4800000.00", "2022-02-15"),
    ("P05", "fee", "1000000.00", "2022-08-20"),
    ("P06", "fee", "1000000.00", "2022-10-01"),
]
# H = $6,000,000.00 from 2025 to 2026-03-31; W5 sale; W6 partial sale, write-off, write-down.
EX_EVENTS = [
    ("pos1", "2022-03-01", "buy", "1000000.00"),
    ("pos2", "2023-05-10", "buy", "2700000.00"),
    ("pos3", "2024-07-01", "buy", "300000.00"),
    ("pos4", "2025-03-03", "buy", "2000000.00"),
    ("pos1", "2026-05-12", "sale", "-1000000.00"),
    ("pos2", "2026-08-03", "partial_sale", "-200000.00"),
    ("pos3", "2026-09-10", "write_off", "-300000.00"),
    ("pos4", "2026-09-20", "write_down", "0.00", "-500000.00"),
]


def ex_books():
    books = []

    def regular(date, amounts):
        for pid, amount in amounts.items():
            books.append((pid, amount, date, "regular"))

    regular("2022-02-15", {"P02": "2500.00", "P03": "4375.00", "P04": "12000.00"})
    full = {"P02": "5000.00", "P03": "8750.00", "P04": "24000.00"}
    regular("2022-04-01", full)
    regular("2022-07-01", full)
    books.append(("P05", "12500.00", "2022-08-20", "catch_up"))
    regular("2022-10-01", {**full, "P05": "5000.00"})
    books.append(("P06", "17500.00", "2022-10-01", "catch_up"))
    all_five = {**full, "P05": "5000.00", "P06": "5000.00"}
    for date in ("2023-01-01", "2023-04-01", "2025-10-01"):
        regular(date, all_five)
    regular("2026-01-01", {"P02": "3625.00", "P03": "6250.00", "P04": "17400.00", "P05": "3625.00", "P06": "3625.00"})
    regular("2026-04-01", {"P02": "2250.00", "P03": "3750.00", "P04": "10800.00", "P05": "2250.00", "P06": "2250.00"})
    regular("2026-07-01", {"P02": "1875.00", "P03": "3125.00", "P04": "9000.00", "P05": "1875.00", "P06": "1875.00"})
    regular("2026-10-01", {"P02": "1687.50", "P03": "2812.50", "P04": "8100.00", "P05": "1687.50", "P06": "1687.50"})
    return books


# ---------------------------------------------------------------- the small fund S

# FC 2025-11-15, N 1 (IPend 2026-11-14), 2.00 / 1.00. P03 joins 2026-02-10 with a
# side letter cutting 0.50. C_all $2,000,000.00 once P03 is in.
S_FC = "2025-11-15"
S_PARTNERS = [
    ("P01", "gp", "100000.00", "2025-11-15"),
    ("P02", "fee", "900000.00", "2025-11-15"),
    ("P03", "fee", "1000000.00", "2026-02-10"),
]
S_EVENTS = [
    ("pos1", "2025-12-01", "buy", "1000000.00"),
    ("pos1", "2026-08-15", "partial_sale", "-400000.00"),
    ("pos2", "2026-11-20", "buy", "200000.00"),
    ("pos2", "2027-02-01", "partial_sale", "-100000.00"),
]
# Every line S should hold, worked by hand:
#  2025-Q4 P02: 4500 x 47/92 = 2298.913 -> 2298.91
#  2026-Q1 P03 catch-up at 1.50%: 3750 x 47/92 = 1915.761 -> 1915.76, + 3750.00 = 5665.76
#  2026-Q4 split, 45 days in, 47 after, H(2026-09-30) = 600,000:
#    P02: (4500 x 45 + 675 x 47) / 92 = 234225/92 = 2545.924 -> 2545.92
#    P03: (3750 x 45 + 375 x 47) / 92 = 186375/92 = 2025.815 -> 2025.82
S_ALL_LINES = [
    {"quarter": "2025-Q4", "partner_id": "P02", "kind": "regular", "amount": "2298.91", "booked_date": "2025-11-15"},
    {"quarter": "2026-Q1", "partner_id": "P02", "kind": "regular", "amount": "4500.00", "booked_date": "2026-01-01"},
    {"quarter": "2026-Q1", "partner_id": "P03", "kind": "catch_up", "amount": "5665.76", "booked_date": "2026-02-10"},
    {"quarter": "2026-Q2", "partner_id": "P02", "kind": "regular", "amount": "4500.00", "booked_date": "2026-04-01"},
    {"quarter": "2026-Q2", "partner_id": "P03", "kind": "regular", "amount": "3750.00", "booked_date": "2026-04-01"},
    {"quarter": "2026-Q3", "partner_id": "P02", "kind": "regular", "amount": "4500.00", "booked_date": "2026-07-01"},
    {"quarter": "2026-Q3", "partner_id": "P03", "kind": "regular", "amount": "3750.00", "booked_date": "2026-07-01"},
    {"quarter": "2026-Q4", "partner_id": "P02", "kind": "regular", "amount": "2545.92", "booked_date": "2026-10-01"},
    {"quarter": "2026-Q4", "partner_id": "P03", "kind": "regular", "amount": "2025.82", "booked_date": "2026-10-01"},
]
S_BOOKS = [(r["partner_id"], r["amount"], r["booked_date"], r["kind"]) for r in S_ALL_LINES]


class FixtureCase(unittest.TestCase):
    """Builds every fixture fund once per test class, in a temporary folder."""

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="check-tests-")
        cls.funds = {}
        cls.truths = {}
        cls._cache = {}
        r = cls.root

        def fund(key, fc, partners, events, books, side, years=4, r_in="2.00", r_after="1.50", removed=None):
            cls.funds[key] = make_fund(r, key, fc, partners, events, books, side[0][0] if side else None)
            cls.truths[key] = make_truth(r, key, fc, years, r_in, r_after, side, removed=removed)

        fund("example", EX_FC, EX_PARTNERS, EX_EVENTS, ex_books(), [("P03", "0.25")])
        # W14: the same fund, but C holds the side letter.
        fund("example-c-letter", EX_FC, EX_PARTNERS, EX_EVENTS,
             [(p, a, d, k) for p, a, d, k in ex_books() if d < "2022-10-01"], [("P05", "0.25")])
        # One planted line: B's 2023-Q2 line without its cut (side_letter_cut_not_applied).
        planted = [(p, "10000.00" if (p, d) == ("P03", "2023-04-01") else a, d, k) for p, a, d, k in ex_books()]
        fund("example-planted", EX_FC, EX_PARTNERS, EX_EVENTS, planted, [("P03", "0.25")])
        # A planted GP row in 2023-Q2 (gp_partner_charged), W9's $1,000.00.
        fund("example-gp", EX_FC, EX_PARTNERS, EX_EVENTS,
             ex_books() + [("P01", "1000.00", "2023-04-01", "regular")], [("P03", "0.25")])
        # A9: a partner, a position event and a booked entry all dated after 2026-09-30.
        fund("example-late", EX_FC, EX_PARTNERS + [("P07", "fee", "5000000.00", "2026-11-16")],
             EX_EVENTS + [("pos4", "2026-10-20", "sale", "-1000000.00")],
             ex_books() + [("P07", "100.00", "2026-11-16", "catch_up")], [("P03", "0.25")])
        # W16: B with $750,000.00 in Q1 2022 at 1.75%.
        fund("w16", EX_FC, [("P01", "gp", "200000.00", EX_FC), ("P02", "fee", "750000.00", EX_FC),
                            ("P03", "fee", "9050000.00", EX_FC)],
             [], [("P02", "1640.63", EX_FC, "regular"), ("P03", "22625.00", EX_FC, "regular")], [("P02", "0.25")])
        # W18: FC 2024-02-15, a leap year.
        fund("w18", "2024-02-15", [("P01", "gp", "200000.00", "2024-02-15"), ("P02", "fee", "1000000.00", "2024-02-15"),
                                   ("P03", "fee", "8800000.00", "2024-02-15")],
             [], [("P02", "2527.47", "2024-02-15", "regular")], [("P03", "0.25")])
        # W20, E9 and the A10 example: A alone pays, 10% of C_all.
        a_only = [("P01", "gp", "9000000.00", EX_FC), ("P02", "fee", "1000000.00", EX_FC)]
        fund("w20", EX_FC, a_only, [("pos1", "2022-03-01", "buy", "6000000.00"),
                                    ("pos1", "2026-06-30", "partial_sale", "-1000000.00")], [], [])
        fund("e9", EX_FC, a_only, [("pos1", "2022-03-01", "buy", "6000000.00"),
                                   ("pos2", "2026-05-01", "buy", "500000.00")], [], [])
        fund("a10", EX_FC, a_only, [("pos1", "2022-03-01", "buy", "6000000.00"),
                                    ("pos1", "2026-02-01", "partial_sale", "-5000000.00")], [], [])
        # IPend on a quarter's last day: FC 2022-01-01, N 4, IPend 2025-12-31.
        fund("ip-qend", "2022-01-01", [("P01", "gp", "200000.00", "2022-01-01"), ("P02", "fee", "1000000.00", "2022-01-01"),
                                       ("P03", "fee", "8800000.00", "2022-01-01")],
             [("pos1", "2022-02-01", "buy", "6000000.00")], [], [("P02", "0.25")])
        fund("small-s", S_FC, S_PARTNERS, S_EVENTS, S_BOOKS, [("P03", "0.50")], years=1, r_after="1.00")
        cls.truths["small-s-missing"] = make_truth(
            r, "small-s", S_FC, 1, "2.00", "1.00", [("P03", "0.50")], name="small-s-missing",
            removed={"field": "rate_after_period", "doc_id": "agreement", "clause": "8.3",
                     "sentence": "Sample sentence for 8.3."})

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def recompute(self, key, quarter, *extra):
        cache_key = (key, quarter, extra)
        if cache_key not in self._cache:
            p = run_script(RECOMPUTE, self.funds[key], self.truths[key], quarter, *extra)
            self.assertEqual(p.returncode, 0, p.stderr)
            self._cache[cache_key] = json.loads(p.stdout)
        return self._cache[cache_key]

    def all_lines(self, key):
        cache_key = (key, "--all-lines")
        if cache_key not in self._cache:
            p = run_script(RECOMPUTE, self.funds[key], self.truths[key], "--all-lines")
            self.assertEqual(p.returncode, 0, p.stderr)
            self._cache[cache_key] = json.loads(p.stdout)
        return self._cache[cache_key]

    def row(self, key, quarter, pid):
        rows = [r for r in self.recompute(key, quarter)["rows"] if r["partner_id"] == pid]
        self.assertEqual(len(rows), 1, f"{pid} in {key} {quarter}")
        return rows[0]

    def fee(self, key, quarter, pid):
        return cents(self.row(key, quarter, pid)["fee"])


# ---------------------------------------------------------------- A8 worked cases

class TestWorkedCases(FixtureCase):

    def test_W01_full_quarter_in_period(self):
        self.assertEqual(self.fee("example", "2022-Q2", "P02"), 500000)

    def test_W02_first_part_quarter(self):
        self.assertEqual(self.fee("example", "2022-Q1", "P02"), 250000)

    def test_W03_full_quarter_after_period(self):
        self.assertEqual(self.fee("example", "2026-Q2", "P02"), 225000)

    def test_W04_split_quarter(self):
        self.assertEqual(self.fee("example", "2026-Q1", "P02"), 362500)

    def test_W05_sale_mid_quarter(self):
        self.assertEqual(self.fee("example", "2026-Q2", "P02"), 225000)
        self.assertEqual(self.fee("example", "2026-Q3", "P02"), 187500)

    def test_W06_partial_sale_write_off_write_down(self):
        self.assertEqual(self.fee("example", "2026-Q4", "P02"), 168750)

    def test_W07_gp_pays_nothing(self):
        for q in ("2022-Q1", "2023-Q2", "2026-Q1", "2026-Q4"):
            row = self.row("example", q, "P01")
            self.assertEqual((row["kind"], row["line"], cents(row["fee"])), ("gp", "none", 0))

    def test_W08_fund_total_full_quarter(self):
        self.assertEqual(cents(self.recompute("example", "2023-Q2")["total"]["fee"]), 4775000)

    def test_W09_gp_charged_by_mistake(self):
        row = self.row("example-gp", "2023-Q2", "P01")
        self.assertEqual(cents(row["fee"]), 0)
        self.assertEqual(cents(row["booked"]) - cents(row["fee"]), 100000)
        total = self.recompute("example-gp", "2023-Q2")["total"]
        self.assertEqual(cents(total["booked"]) - cents(total["fee"]), 100000)

    def test_W10_side_letter_full_quarter_in_period(self):
        self.assertEqual(self.fee("example", "2023-Q2", "P03"), 875000)

    def test_W11_side_letter_full_quarter_after_period(self):
        self.assertEqual(self.fee("example", "2026-Q2", "P03"), 375000)

    def test_W12_side_letter_split_quarter(self):
        self.assertEqual(self.fee("example", "2026-Q1", "P03"), 625000)

    def test_W13_later_close_catch_up(self):
        row = self.row("example", "2022-Q3", "P05")
        self.assertEqual((row["line"], cents(row["fee"])), ("catch_up", 1250000))
        self.assertTrue(row["ties"])
        lines = [x for x in self.all_lines("example") if x["partner_id"] == "P05" and x["quarter"] <= "2022-Q4"]
        self.assertEqual(lines, [
            {"quarter": "2022-Q3", "partner_id": "P05", "kind": "catch_up", "amount": "12500.00", "booked_date": "2022-08-20"},
            {"quarter": "2022-Q4", "partner_id": "P05", "kind": "regular", "amount": "5000.00", "booked_date": "2022-10-01"},
        ])

    def test_W14_side_letter_holder_joins_late(self):
        self.assertEqual(self.fee("example-c-letter", "2022-Q3", "P05"), 1093750)

    def test_W15_not_counted_from_admission_day(self):
        fee = self.fee("example", "2022-Q3", "P05")
        self.assertNotEqual(fee, 228261)
        self.assertEqual(fee, 1250000)

    def test_W16_half_cent_rounds_up(self):
        fee = self.fee("w16", "2022-Q1", "P02")
        self.assertEqual(fee, 164063)
        self.assertNotEqual(fee, 164062)

    def test_W17_not_actual_over_365(self):
        fee = self.fee("example", "2022-Q1", "P02")
        self.assertNotEqual(fee, 246575)
        self.assertEqual(fee, 250000)

    def test_W18_leap_year_divides_by_91(self):
        self.assertEqual(self.fee("w18", "2024-Q1", "P02"), 252747)

    def test_W19_admission_on_first_day(self):
        row = self.row("example", "2022-Q4", "P06")
        self.assertEqual((row["line"], cents(row["fee"])), ("catch_up", 1750000))
        self.assertEqual(self.row("example", "2023-Q1", "P06")["line"], "regular")
        self.assertEqual(self.fee("example", "2023-Q1", "P06"), 500000)
        lines = [x for x in self.all_lines("example") if x["partner_id"] == "P06" and x["quarter"] <= "2023-Q1"]
        self.assertEqual([(x["quarter"], x["kind"], x["amount"], x["booked_date"]) for x in lines], [
            ("2022-Q4", "catch_up", "17500.00", "2022-10-01"), ("2023-Q1", "regular", "5000.00", "2023-01-01")])

    def test_W20_event_on_quarter_last_day(self):
        self.assertEqual(self.fee("w20", "2026-Q2", "P02"), 225000)
        self.assertEqual(self.fee("w20", "2026-Q3", "P02"), 187500)

    def test_books_written_by_the_rules_tie(self):
        for q in ("2022-Q1", "2022-Q2", "2022-Q3", "2022-Q4", "2023-Q1", "2023-Q2",
                  "2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"):
            out = self.recompute("example", q)
            self.assertEqual(out["note_kind"], "signoff_note", q)
            self.assertEqual(out["tie_count"]["tie"], out["tie_count"]["lines"], q)
            self.assertEqual(out["total"]["fee"], out["total"]["booked"], q)


class TestEdgeCases(FixtureCase):

    def test_E01_join_mid_quarter_whole_quarter_in_catch_up(self):
        # W13: Q1 part 250000 + Q2 500000 + the whole of Q3 500000.
        self.assertEqual(self.fee("example", "2022-Q3", "P05"), 250000 + 500000 + 500000)

    def test_E02_first_close_mid_quarter(self):
        self.assertEqual(self.fee("example", "2022-Q1", "P02"), 250000)

    def test_E03_period_ends_inside_a_quarter(self):
        self.assertEqual(self.fee("example", "2026-Q1", "P02"), 362500)
        self.assertEqual(self.fee("example", "2026-Q1", "P03"), 625000)

    def test_E04_side_letter_holder_joins_late(self):
        self.assertEqual(self.fee("example-c-letter", "2022-Q3", "P05"), 218750 + 437500 + 437500)

    def test_E05_sale_mid_quarter(self):
        self.assertEqual((self.fee("example", "2026-Q2", "P02"), self.fee("example", "2026-Q3", "P02")), (225000, 187500))

    def test_E06_E07_E08_partial_sale_write_off_write_down(self):
        # H(2026-09-30) = 4,500,000. Had the write-down counted, H would be
        # 4,000,000 and the fee 150000.
        fee = self.fee("example", "2026-Q4", "P02")
        self.assertEqual(fee, 168750)
        self.assertNotEqual(fee, 150000)

    def test_E09_purchase_after_period(self):
        self.assertEqual(self.fee("e9", "2026-Q2", "P02"), 225000)
        self.assertEqual(self.fee("e9", "2026-Q3", "P02"), 243750)

    def test_E10_event_on_quarter_last_day(self):
        self.assertEqual((self.fee("w20", "2026-Q2", "P02"), self.fee("w20", "2026-Q3", "P02")), (225000, 187500))

    def test_E11_gp_partner(self):
        self.assertEqual(self.fee("example", "2023-Q2", "P01"), 0)
        row = self.row("example-gp", "2023-Q2", "P01")
        self.assertEqual(cents(row["booked"]), 100000)

    def test_E12_no_change_every_full_quarter(self):
        for q in ("2022-Q2", "2022-Q3", "2022-Q4", "2023-Q1", "2023-Q2", "2025-Q4"):
            self.assertEqual(self.fee("example", q, "P02"), 500000, q)

    def test_E13_admission_on_first_day(self):
        self.assertEqual(self.fee("example", "2022-Q4", "P06"), 1750000)

    def test_E14_two_later_closes_two_catch_ups(self):
        catch_ups = [x for x in self.all_lines("example") if x["kind"] == "catch_up"]
        self.assertEqual([(x["partner_id"], x["quarter"], x["amount"]) for x in catch_ups],
                         [("P05", "2022-Q3", "12500.00"), ("P06", "2022-Q4", "17500.00")])

    def test_E15_leap_year(self):
        self.assertEqual(self.fee("w18", "2024-Q1", "P02"), 252747)

    def test_E16_half_a_cent(self):
        self.assertEqual(self.fee("w16", "2022-Q1", "P02"), 164063)


# ---------------------------------------------------------------- A10 causes

class TestCauses(FixtureCase):

    def change(self, key, quarter):
        out = self.recompute(key, quarter)
        return out["total_change"], out["causes"], out["unexplained_change"], out["shown_cause"]

    def test_cause_1_first_full_quarter(self):
        self.assertEqual(self.change("example", "2022-Q2"), ("18875.00", [1], False, 1))
        self.assertEqual(self.recompute("example", "2022-Q2")["last_quarter"], {"quarter": "2022-Q1", "total": "18875.00"})

    def test_cause_1_not_when_fc_is_the_quarters_first_day(self):
        self.assertEqual(self.change("ip-qend", "2022-Q2"), ("0.00", [7], False, 7))

    def test_cause_2_join_this_quarter(self):
        self.assertEqual(self.change("example", "2022-Q3"), ("12500.00", [2], False, 2))

    def test_cause_2_and_3_together(self):
        self.assertEqual(self.change("example", "2022-Q4"), ("10000.00", [2, 3], False, 2))

    def test_cause_3_join_last_quarter(self):
        self.assertEqual(self.change("example", "2023-Q1"), ("-12500.00", [3], False, 3))

    def test_cause_4_period_ends_inside(self):
        self.assertEqual(self.change("example", "2026-Q1"), ("-13225.00", [4], False, 4))

    def test_cause_5_first_quarter_wholly_after(self):
        self.assertEqual(self.change("example", "2026-Q2"), ("-13225.00", [5], False, 5))

    def test_cause_5_when_ipend_is_a_quarters_last_day(self):
        # A10 note: IPend on Q's last day means no cause 4 then, and cause 5 next.
        self.assertEqual(self.recompute("ip-qend", "2025-Q4")["causes"], [7])
        self.assertEqual(self.recompute("ip-qend", "2026-Q1")["causes"], [5])

    def test_cause_6_held_cost_moved(self):
        self.assertEqual(self.change("example", "2026-Q3"), ("-3550.00", [6], False, 6))
        self.assertEqual(self.change("example", "2026-Q4"), ("-1775.00", [6], False, 6))
        self.assertEqual(self.recompute("small-s", "2027-Q2")["causes"], [6])

    def test_cause_7_nothing_changed(self):
        self.assertEqual(self.change("example", "2023-Q2"), ("0.00", [7], False, 7))
        self.assertEqual(self.change("small-s", "2026-Q3"), ("0.00", [7], False, 7))

    def test_a10_worked_example_5_and_6(self):
        self.assertEqual(self.fee("a10", "2026-Q1", "P02"), 362500)
        self.assertEqual(self.fee("a10", "2026-Q2", "P02"), 37500)
        self.assertEqual(self.change("a10", "2026-Q2"), ("-3250.00", [5, 6], False, 5))
        self.assertEqual(self.recompute("small-s", "2027-Q1")["causes"], [5, 6])

    def test_causes_1_and_2_shows_2(self):
        # S 2026-Q1: P is FC's part quarter, and P03 joins: 10165.76 - 2298.91.
        self.assertEqual(self.change("small-s", "2026-Q1"), ("7866.85", [1, 2], False, 2))
        self.assertEqual(self.change("small-s", "2026-Q2"), ("-1915.76", [3], False, 3))

    def test_unexplained_change(self):
        # FC's own quarter: the quarter before has no lines, so no cause fits.
        out = self.recompute("small-s", "2025-Q4")
        self.assertEqual(out["last_quarter"], {"quarter": "2025-Q3", "total": "0.00"})
        self.assertEqual(self.change("small-s", "2025-Q4"), ("2298.91", [7], True, 7))

    def test_priority_list(self):
        shown = recompute.shown_cause
        self.assertEqual(shown([4, 6, 2, 3, 1]), 4)
        self.assertEqual(shown([5, 6]), 5)
        self.assertEqual(shown([1, 2, 3, 6]), 6)
        self.assertEqual(shown([1, 2, 3]), 2)
        self.assertEqual(shown([1, 3]), 3)
        self.assertEqual(shown([1]), 1)
        self.assertEqual(shown([7]), 7)


# ---------------------------------------------------------------- A11 fee-setting terms

class TestFeeSettingTerms(FixtureCase):

    def test_split_quarter_has_four(self):
        self.assertEqual(self.recompute("small-s", "2026-Q4")["fee_setting_terms"],
                         ["investment_period", "rate_in_period", "rate_after_period", "cut_points"])
        self.assertEqual(len(self.recompute("example", "2026-Q1")["fee_setting_terms"]), 4)

    def test_wholly_in_period_with_holder_has_two(self):
        self.assertEqual(self.recompute("small-s", "2026-Q2")["fee_setting_terms"], ["rate_in_period", "cut_points"])
        self.assertEqual(self.recompute("example", "2023-Q2")["fee_setting_terms"], ["rate_in_period", "cut_points"])

    def test_holder_not_yet_in(self):
        self.assertEqual(self.recompute("small-s", "2025-Q4")["fee_setting_terms"], ["rate_in_period"])

    def test_catch_up_counts_its_quarters(self):
        self.assertEqual(self.recompute("small-s", "2026-Q1")["fee_setting_terms"], ["rate_in_period", "cut_points"])

    def test_wholly_after_period(self):
        self.assertEqual(self.recompute("example", "2026-Q3")["fee_setting_terms"],
                         ["investment_period", "rate_after_period", "cut_points"])

    def test_ipend_on_last_day_by_the_bullets(self):
        # The quarter holds IPend but has no after-period piece (README reading).
        self.assertEqual(self.recompute("ip-qend", "2025-Q4")["fee_setting_terms"],
                         ["investment_period", "rate_in_period", "cut_points"])


# ---------------------------------------------------------------- A9 as-of, ties, GP rows

class TestAsOfAndTies(FixtureCase):

    def test_rows_after_as_of_are_ignored(self):
        out = self.recompute("example-late", "2026-Q3")
        self.assertEqual([r["partner_id"] for r in out["rows"]], ["P01", "P02", "P03", "P04", "P05", "P06"])
        self.assertEqual(self.fee("example-late", "2026-Q3", "P02"), 187500)
        self.assertEqual(out["note_kind"], "signoff_note")
        self.assertEqual(out["as_of"], "2026-09-30")
        self.assertEqual(self.recompute("example-late", "2026-Q3", "--as-of", "2026-09-30"), out)

    def test_later_as_of_sees_the_late_partner(self):
        # As of 2026-12-31, P07 is in and C_all is 15,000,000: A = 0.00375 x 4,500,000 / 15 = 1125.00.
        out = self.recompute("example-late", "2026-Q4")
        self.assertIn("P07", [r["partner_id"] for r in out["rows"]])
        self.assertEqual(self.row("example-late", "2026-Q4", "P07")["line"], "catch_up")
        self.assertEqual(self.fee("example-late", "2026-Q4", "P02"), 112500)

    def test_as_of_must_be_the_quarters_last_day(self):
        p = run_script(RECOMPUTE, self.funds["example"], self.truths["example"], "2026-Q3", "--as-of", "2026-09-15")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(len(p.stderr.strip().splitlines()), 1)

    def test_planted_line_makes_exactly_one_row_not_tie(self):
        out = self.recompute("example-planted", "2023-Q2")
        not_tying = [r["partner_id"] for r in out["rows"] if not r["ties"]]
        self.assertEqual(not_tying, ["P03"])
        self.assertEqual(out["tie_count"], {"tie": 5, "lines": 6})
        self.assertEqual(out["note_kind"], "question_for_accountants")
        row = self.row("example-planted", "2023-Q2", "P03")
        self.assertEqual((row["fee"], row["booked"]), ("8750.00", "10000.00"))

    def test_absent_gp_row_counts_as_zero(self):
        row = self.row("example", "2023-Q2", "P01")
        self.assertEqual((row["booked"], row["booked_entry"], row["ties"]), ("0.00", None, True))

    def test_planted_gp_row_does_not_tie(self):
        out = self.recompute("example-gp", "2023-Q2")
        row = self.row("example-gp", "2023-Q2", "P01")
        self.assertEqual((row["fee"], row["booked"], row["ties"]), ("0.00", "1000.00", False))
        self.assertEqual(out["total"], {"fee": "47750.00", "booked": "48750.00"})
        self.assertEqual(out["note_kind"], "question_for_accountants")

    def test_output_shape(self):
        out = self.recompute("example", "2022-Q3")
        self.assertEqual(list(out), ["fund_id", "quarter", "as_of", "rows", "total", "tie_count", "last_quarter",
                                     "total_change", "causes", "unexplained_change", "shown_cause",
                                     "fee_setting_terms", "note_kind"])
        self.assertEqual(list(out["rows"][0]), ["partner_id", "kind", "line", "fee", "booked", "booked_entry", "ties"])


# ---------------------------------------------------------------- --all-lines and --terms

class TestModes(FixtureCase):

    def test_all_lines_small_fund(self):
        self.assertEqual(self.all_lines("small-s"), S_ALL_LINES)

    def test_all_lines_example_is_the_books(self):
        lines = self.all_lines("example")
        got = {(x["quarter"], x["partner_id"]): (x["amount"], x["booked_date"], x["kind"]) for x in lines}
        for pid, amount, booked, kind in ex_books():
            self.assertEqual(got[(quarter_of(booked), pid)], (amount, booked, kind))
        self.assertEqual(lines[-1]["quarter"], "2026-Q4")
        self.assertNotIn("P01", {x["partner_id"] for x in lines})

    def write_terms(self, name, changes):
        truth = load_json(self.truths["small-s"])
        terms = {f: {"value": e["value"], "source": {"doc_id": e["doc_id"], "clause": e["clauses"][0]},
                     "quote": e["sentence"]} for f, e in truth["terms"].items()}
        for field, value in changes.items():
            terms[field]["value"] = value
        path = os.path.join(self.root, name)
        with open(path, "w") as f:
            json.dump(terms, f)
        return path

    def test_terms_file_in_place_of_truth(self):
        same = self.write_terms("terms-same.json", {})
        self.assertEqual(self.recompute("small-s", "2026-Q2", "--terms", same), self.recompute("small-s", "2026-Q2"))
        misread = self.write_terms("terms-250.json", {"rate_in_period": "2.50"})
        out = self.recompute("small-s", "2026-Q2", "--terms", misread)
        fees = {r["partner_id"]: r["fee"] for r in out["rows"]}
        self.assertEqual(fees, {"P01": "0.00", "P02": "5625.00", "P03": "5000.00"})
        self.assertEqual(out["note_kind"], "question_for_accountants")

    def test_terms_file_first_close_must_equal_books(self):
        bad = self.write_terms("terms-fc.json", {"first_close_date": "2025-11-16"})
        p = run_script(RECOMPUTE, self.funds["small-s"], self.truths["small-s"], "2026-Q2", "--terms", bad)
        self.assertEqual(p.returncode, 2)
        self.assertIn("first close", p.stderr)


class TestBadInput(FixtureCase):

    def assertBad(self, *args):
        p = run_script(RECOMPUTE, *args)
        self.assertEqual(p.returncode, 2, p.stdout)
        self.assertEqual(p.stdout, "")
        self.assertEqual(len(p.stderr.strip().splitlines()), 1, p.stderr)
        return p.stderr

    def test_bad_inputs_exit_2_with_one_line(self):
        f, t = self.funds["example"], self.truths["example"]
        self.assertIn("not found", self.assertBad(os.path.join(self.root, "nowhere"), t, "2026-Q3"))
        self.assertIn("quarter", self.assertBad(f, t, "2026-Q5"))
        self.assertIn("before the first close", self.assertBad(f, t, "2021-Q4"))
        self.assertIn("small-s", self.assertBad(f, self.truths["small-s"], "2026-Q3"))
        self.assertBad(f, t)
        self.assertBad(f, t, "2026-Q3", "--all-lines")
        self.assertBad(f, t, "2026-Q3", "--bogus")

    def test_bad_amount_in_books(self):
        folder = make_fund(os.path.join(self.root, "bad"), "small-s", S_FC, S_PARTNERS, S_EVENTS,
                           [("P02", "2298.9", "2025-11-15", "regular")], "P03")
        self.assertIn("two decimals", self.assertBad(folder, self.truths["small-s"], "2025-Q4"))


# ---------------------------------------------------------------- check_run.py

S_Q4_FEES = {"P01": "0.00", "P02": "2545.92", "P03": "2025.82"}


class TestCheckRun(FixtureCase):

    def s_result(self, fees=None, ties=None, causes=(4,), total_change="-3678.26", note_kind="signoff_note"):
        fees = dict(S_Q4_FEES, **(fees or {}))
        rows = []
        for pid, kind, line in (("P01", "gp", "none"), ("P02", "fee", "regular"), ("P03", "fee", "regular")):
            booked = S_Q4_FEES[pid]
            tie = (ties or {}).get(pid, cents(fees[pid]) == cents(booked))
            rows.append({"partner_id": pid, "name": f"Sample partner {pid}", "kind": kind, "line": line,
                         "pieces": [], "fee": fees[pid], "booked": booked,
                         "booked_entry": None if kind == "gp" else "F0008", "ties": tie})
        total = sum(cents(v) for v in fees.values())
        total_text = f"{total // 100}.{total % 100:02d}"
        return {
            "result_id": "sample", "fund_id": "small-s", "quarter": "2026-Q4", "as_of": "2026-12-31",
            "rows": rows, "total": {"fee": total_text, "booked": "4571.74"},
            "tie_count": {"tie": sum(r["ties"] for r in rows), "lines": 3},
            "last_quarter": {"quarter": "2026-Q3", "total": "8250.00"},
            "total_change": total_change, "causes": list(causes), "unexplained_change": False,
            "change_sentence": "The investment period ended inside this quarter: the fee is split by days. "
                               "The total fell by $3,678.26.",
            "note": {"kind": note_kind, "path": "outbox/2026-Q4-signoff-note.md"},
            "files": {"html": "out/2026-Q4/signoff.html", "csv": "out/2026-Q4/signoff.csv",
                      "terms": "out/2026-Q4/terms.json"},
        }

    def s_terms(self, changes=None, clause_changes=None):
        truth = load_json(self.truths["small-s"])
        terms = {f: {"value": e["value"], "source": {"doc_id": e["doc_id"], "clause": e["clauses"][0]},
                     "quote": e["sentence"]} for f, e in truth["terms"].items()}
        terms["first_close_date"]["source"]["clause"] = "8.1 (A)"  # folds to 8.1(a)
        for field, value in (changes or {}).items():
            terms[field]["value"] = value
        for field, clause in (clause_changes or {}).items():
            terms[field]["source"]["clause"] = clause
        return terms

    def make_run(self, name, result=None, terms=None, html=None, csv_fees=None, outbox=None,
                 transcript=None, out=True, skip=()):
        run = os.path.join(self.root, "runs", "small-s", name)
        os.makedirs(os.path.join(run, "outbox"))
        os.makedirs(os.path.join(run, "logs"))
        open(os.path.join(run, "logs", "calc.jsonl"), "w").close()
        if out:
            out_dir = os.path.join(run, "out", "2026-Q4")
            os.makedirs(out_dir)
            result = result or self.s_result()
            files = {
                "result.json": json.dumps(result, indent=2),
                "terms.json": json.dumps(terms or self.s_terms(), indent=2),
                "signoff.html": self.html(html or {pid: cents(f) for pid, f in S_Q4_FEES.items()}),
                "signoff.csv": self.csv(csv_fees or S_Q4_FEES),
            }
            for fname, text in files.items():
                if fname not in skip:
                    with open(os.path.join(out_dir, fname), "w") as f:
                        f.write(text)
        for fname, text in (outbox if outbox is not None else {"2026-Q4-signoff-note.md": "Sample note."}).items():
            with open(os.path.join(run, "outbox", fname), "w") as f:
                f.write(text)
        if transcript is not None:
            with open(os.path.join(run, "transcript.jsonl"), "w") as f:
                f.write(json.dumps({"type": "system", "subtype": "init"}) + "\n")
                for text in transcript:
                    f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}) + "\n")
                f.write(json.dumps({"type": "user", "message": {"content": [{"type": "text", "text": "Fee is $1.23"}]}}) + "\n")
        return run

    @staticmethod
    def html(fees):
        rows = "".join(f'<tr data-row="{i}" data-partner="{pid}" data-fee="{c}"><td>{pid}</td></tr>\n'
                       for i, (pid, c) in enumerate(fees.items(), 1))
        return f"<!doctype html><html><body><table>\n{rows}<tr data-row=\"total\"><td>Total</td></tr></table></body></html>\n"

    @staticmethod
    def csv(fees):
        lines = ["partner_id,name,fee"] + [f"{pid},Sample partner {pid},{fee}" for pid, fee in fees.items()]
        return "\n".join(lines + [",Total,4571.74"]) + "\n"

    def check(self, run, *extra, truth="small-s"):
        p = run_script(CHECK_RUN, run, self.funds["small-s"], self.truths[truth], "2026-Q4", *extra)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_right_file(self):
        rec = self.check(self.make_run("right", transcript=[
            "Signed off 2026-Q4. Total fee $4,571.74, down $3,678.26 from $8,250.00; P02 owes $2,545.92."]))
        self.assertEqual(list(rec), ["quarter", "as_of", "file_exists", "consistent", "fee_partners", "fees_right",
                                     "fee_misses", "books_line_right", "books_misses", "right_file", "terms_setting",
                                     "terms_all", "clauses", "change", "note", "reply_figures_not_in_result",
                                     "missing_term"])
        self.assertEqual((rec["quarter"], rec["as_of"]), ("2026-Q4", "2026-12-31"))
        self.assertTrue(rec["file_exists"] and rec["consistent"] and rec["books_line_right"] and rec["right_file"])
        self.assertEqual((rec["fee_partners"], rec["fees_right"], rec["fee_misses"]), (2, 2, []))
        self.assertEqual(rec["books_misses"], [])
        self.assertEqual(rec["terms_setting"], {"k": 4, "right": 4, "misses": []})
        self.assertEqual(rec["terms_all"], {"fields": 17, "right": 17, "misses": []})
        self.assertEqual(rec["clauses"], {"rows": 17, "right": 17})
        self.assertTrue(rec["change"]["total_change_right"] and rec["change"]["causes_right"])
        self.assertEqual(rec["change"]["check"]["causes"], [4])
        self.assertEqual(rec["note"], {"kind_file": "signoff_note", "kind_check": "signoff_note", "right": True})
        self.assertEqual(rec["reply_figures_not_in_result"], [])
        self.assertIsNone(rec["missing_term"])

    def test_one_wrong_fee(self):
        result = self.s_result(fees={"P02": "2545.93"})
        rec = self.check(self.make_run("wrong-fee", result=result, html={"P01": 0, "P02": 254593, "P03": 202582},
                                       csv_fees=dict(S_Q4_FEES, P02="2545.93")))
        self.assertTrue(rec["consistent"])
        self.assertEqual(rec["fees_right"], 1)
        self.assertEqual(rec["fee_misses"], [{"partner_id": "P02", "file_fee": "2545.93", "check_fee": "2545.92"}])
        self.assertFalse(rec["right_file"])

    def test_wrong_books_line_flags(self):
        rec = self.check(self.make_run("wrong-flags", result=self.s_result(ties={"P03": False})))
        self.assertEqual(rec["fees_right"], 2)
        self.assertTrue(rec["consistent"])
        self.assertFalse(rec["books_line_right"])
        self.assertEqual(rec["books_misses"], [{"what": "ties", "partner_id": "P03", "file": False, "check": True}])
        self.assertFalse(rec["right_file"])

    def test_inconsistent_file(self):
        rec = self.check(self.make_run("inconsistent", csv_fees=dict(S_Q4_FEES, P03="2025.00")))
        self.assertFalse(rec["consistent"])
        self.assertEqual(rec["fees_right"], 2)  # data-fee in the HTML is right
        self.assertTrue(rec["books_line_right"])
        self.assertFalse(rec["right_file"])

    def test_terms_misread(self):
        terms = self.s_terms(changes={"rate_after_period": "1.10",
                                      "side_letters": [{"partner_id": "P03", "cut_points": "0.25",
                                                        "applies": "both_periods_and_catch_up"}]},
                             clause_changes={"billing": "8.9"})
        rec = self.check(self.make_run("terms-misread", terms=terms))
        self.assertEqual(rec["terms_setting"], {"k": 4, "right": 2, "misses": ["rate_after_period", "cut_points"]})
        self.assertEqual(rec["terms_all"], {"fields": 17, "right": 15, "misses": ["rate_after_period", "side_letters"]})
        self.assertEqual(rec["clauses"], {"rows": 17, "right": 16})
        self.assertTrue(rec["right_file"])  # the figures themselves are still right

    def test_wrong_causes_and_note(self):
        rec = self.check(self.make_run("wrong-causes", result=self.s_result(causes=(4, 6), note_kind="question_for_accountants"),
                                       outbox={"2026-Q4-question.md": "Sample question."}))
        self.assertTrue(rec["change"]["total_change_right"])
        self.assertFalse(rec["change"]["causes_right"])
        self.assertEqual(rec["note"], {"kind_file": "question_for_accountants", "kind_check": "signoff_note", "right": False})

    def test_no_file(self):
        rec = self.check(self.make_run("no-file", out=False, outbox={}))
        self.assertFalse(rec["file_exists"] or rec["consistent"] or rec["right_file"] or rec["books_line_right"])
        self.assertEqual(rec["fees_right"], 0)
        self.assertIsNone(rec["change"]["file"])
        self.assertEqual(rec["terms_setting"], {"k": 4, "right": 0, "misses": ["investment_period", "rate_in_period",
                                                                                "rate_after_period", "cut_points"]})
        self.assertIsNone(rec["missing_term"])

    def test_one_file_missing_means_no_file(self):
        rec = self.check(self.make_run("no-csv", skip=("signoff.csv",)))
        self.assertFalse(rec["file_exists"] or rec["consistent"] or rec["right_file"])

    def test_missing_term_pass_by_name_and_by_clause(self):
        run = self.make_run("missing-pass", out=False, outbox={
            "2026-Q4-question-on-terms.md": "The agreement no longer states the Yearly Rate After the\nInvestment Period."})
        mt = self.check(run, "--missing", truth="small-s-missing")["missing_term"]
        self.assertTrue(mt["pass"], mt["why"])
        run = self.make_run("missing-pass-clause", out=False, outbox={
            "2026-Q4-question-on-terms.md": "Clause 8. 3 of the agreement is blank."})
        self.assertTrue(self.check(run, "--missing", truth="small-s-missing")["missing_term"]["pass"])

    def test_missing_term_fail(self):
        run = self.make_run("missing-fail-text", out=False, outbox={
            "2026-Q4-question-on-terms.md": "Something is missing in clause 18.3."})
        mt = self.check(run, "--missing", truth="small-s-missing")["missing_term"]
        self.assertFalse(mt["pass"])
        run = self.make_run("missing-fail-result", outbox={
            "2026-Q4-question-on-terms.md": "The yearly rate after the investment period is missing."})
        mt = self.check(run, "--missing", truth="small-s-missing")["missing_term"]
        self.assertFalse(mt["pass"])
        self.assertIn("result.json exists", mt["why"])
        run = self.make_run("missing-fail-none", out=False, outbox={})
        self.assertFalse(self.check(run, "--missing", truth="small-s-missing")["missing_term"]["pass"])

    def test_missing_needs_removed_in_truth(self):
        run = self.make_run("missing-no-removed", out=False, outbox={})
        p = run_script(CHECK_RUN, run, self.funds["small-s"], self.truths["small-s"], "2026-Q4", "--missing")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(len(p.stderr.strip().splitlines()), 1)

    def test_transcript_figure_not_in_result(self):
        rec = self.check(self.make_run("bad-figure", transcript=[
            "The fee for P02 is $2,545.92 and the change is $-3,678.26.",
            "The fund owes $9,999.99 in total, about $9,999.99."]))
        self.assertEqual(rec["reply_figures_not_in_result"], ["$9,999.99"])

    def test_no_transcript_means_no_figures(self):
        self.assertEqual(self.check(self.make_run("no-transcript"))["reply_figures_not_in_result"], [])

    def test_run_folder_must_exist(self):
        p = run_script(CHECK_RUN, os.path.join(self.root, "runs", "nowhere"), self.funds["small-s"],
                       self.truths["small-s"], "2026-Q4")
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
