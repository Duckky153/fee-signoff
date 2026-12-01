#!/usr/bin/env python3
"""Score the no-AI reader (comparison/read_terms.py) on the two practice funds.

Usage: python3 comparison/score_practice.py

For each practice fund it:
1. runs the reader and compares each terms-menu field's value with the true
   terms (truth/<fund>.json), the way check/RULES.md C2 compares values:
   strings equal, lists as sets, side letters by partner id and cut. It also
   counts cited clauses that are in the true clauses list (doc id included)
   and quotes that equal the true sentence, as extra detail;
2. runs `check/recompute.py <fund> <truth> <quarter> --terms <reader's terms>`
   for the fund's scored quarters and compares each partner's fee, the fund
   total, the total change and the causes with the same command run without
   --terms. recompute.py refuses only when a fee-setting value is missing;
   the calculator refuses when any field is missing, so a quarter counts as
   refused (no fee right) whenever the reader left any field out.

The truth files are read here only to score. The reader never sees them.
Writes nothing but a temporary terms file, removed at the end.
"""

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MENU = [
    "first_close_date", "fee_start", "investment_period", "rate_in_period",
    "base_in_period", "rate_after_period", "base_after_period",
    "held_cost_share", "held_cost_measured", "held_cost_moves",
    "full_quarter", "part_quarter", "billing", "rounding", "fee_free",
    "side_letters", "later_close",
]

FUNDS = [
    ("practice-a", ["2026-Q1"]),
    ("practice-b", ["2026-Q3", "2023-Q1"]),
]


def fold(s):
    return "".join(str(s).split()).lower()


def same_value(field, got, want):
    if field == "side_letters":
        if not isinstance(got, list) or not isinstance(want, list):
            return False
        g = {(str(x.get("partner_id")), str(x.get("cut_points"))) for x in got
             if isinstance(x, dict)}
        w = {(str(x.get("partner_id")), str(x.get("cut_points"))) for x in want}
        return g == w and len(got) == len(want)
    if isinstance(want, list):
        return isinstance(got, list) and set(map(str, got)) == set(map(str, want))
    return got == want


def run(cmd):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def score_terms(fund, terms, truth):
    rows = []
    for field in MENU:
        t = truth["terms"].get(field)
        got = terms.get(field)
        if got is None:
            rows.append((field, "missing", False, False))
            continue
        value_ok = t is not None and same_value(field, got.get("value"), t["value"])
        src = got.get("source") or {}
        clause_ok = (t is not None and src.get("doc_id") == t.get("doc_id")
                     and fold(src.get("clause", "")) in {fold(c) for c in t.get("clauses", [])})
        quote_ok = t is not None and got.get("quote") == t.get("sentence")
        rows.append((field, "right" if value_ok else "wrong", clause_ok, quote_ok))
    return rows


def score_fees(fund, truth_path, terms_path, quarter, missing):
    fund_dir = os.path.join("funds", fund)
    base = [sys.executable, "check/recompute.py", fund_dir, truth_path, quarter]
    rc_t, out_t, err_t = run(base)
    if rc_t != 0:
        return {"error": "recompute with the true terms failed: " + err_t.strip()}
    want = json.loads(out_t)
    rc_r, out_r, err_r = run(base + ["--terms", terms_path])
    fee_partners = [r for r in want["rows"] if r["kind"] == "fee"]
    # recompute.py itself refuses only when a fee-setting value is missing.
    # The calculator refuses when any field is missing, so a missing field
    # counts as a refusal here too.
    if missing and rc_r == 0:
        rc_r, err_r = 2, "calculator would refuse: no " + ", ".join(missing)
    if rc_r != 0:
        return {"quarter": quarter, "refused": err_r.strip(),
                "fee_partners": len(fee_partners), "fees_right": 0,
                "gp_right": False, "total_right": False,
                "change_right": False, "causes_right": False, "misses": []}
    got = json.loads(out_r)
    got_fee = {r["partner_id"]: r["fee"] for r in got["rows"]}
    misses = []
    right = 0
    for r in fee_partners:
        g = got_fee.get(r["partner_id"])
        if g == r["fee"]:
            right += 1
        else:
            misses.append({"partner_id": r["partner_id"], "reader": g,
                           "true": r["fee"]})
    gp = [r for r in want["rows"] if r["kind"] == "gp"]
    gp_right = all(got_fee.get(r["partner_id"]) == r["fee"] for r in gp)
    return {"quarter": quarter, "refused": None,
            "fee_partners": len(fee_partners), "fees_right": right,
            "gp_right": gp_right,
            "total_right": got["total"]["fee"] == want["total"]["fee"],
            "change_right": got["total_change"] == want["total_change"],
            "causes_right": got["causes"] == want["causes"],
            "misses": misses}


def main():
    grand = {"fields": 0, "right": 0, "quarters": 0, "quarters_all_right": 0}
    for fund, quarters in FUNDS:
        truth_path = os.path.join("truth", fund + ".json")
        with open(os.path.join(ROOT, truth_path), encoding="utf-8") as f:
            truth = json.load(f)
        rc, out, err = run([sys.executable, "comparison/read_terms.py",
                            os.path.join("funds", fund)])
        if rc != 0:
            print("%s: reader failed: %s" % (fund, err.strip()))
            continue
        terms = json.loads(out)

        print("=" * 72)
        print(fund)
        print("-" * 72)
        rows = score_terms(fund, terms, truth)
        n_right = sum(1 for r in rows if r[1] == "right")
        n_clause = sum(1 for r in rows if r[2])
        n_quote = sum(1 for r in rows if r[3])
        n_found = sum(1 for r in rows if r[1] != "missing")
        for field, verdict, clause_ok, quote_ok in rows:
            extra = []
            if verdict != "missing":
                extra.append("clause " + ("in true list" if clause_ok else "NOT in true list"))
                extra.append("quote " + ("exact" if quote_ok else "differs"))
            print("  %-20s %-8s %s" % (field, verdict, "; ".join(extra)))
            if verdict == "wrong":
                print("      reader: %s" % json.dumps(terms[field]["value"]))
                print("      true:   %s" % json.dumps(truth["terms"][field]["value"]))
            if verdict != "missing" and not clause_ok:
                t = truth["terms"][field]
                print("      reader cites %s %s; true clauses %s %s" % (
                    terms[field]["source"]["doc_id"], terms[field]["source"]["clause"],
                    t.get("doc_id"), t.get("clauses")))
        print("  fields found %d of %d; fields right %d of %d; clauses right %d; quotes exact %d"
              % (n_found, len(MENU), n_right, len(MENU), n_clause, n_quote))
        grand["fields"] += len(MENU)
        grand["right"] += n_right

        with tempfile.TemporaryDirectory() as tmp:
            terms_path = os.path.join(tmp, "terms.json")
            with open(terms_path, "w", encoding="utf-8") as f:
                json.dump(terms, f, indent=1)
            for q in quarters:
                missing = [f for f in MENU if f not in terms]
                res = score_fees(fund, truth_path, terms_path, q, missing)
                grand["quarters"] += 1
                if "error" in res:
                    print("  %s: %s" % (q, res["error"]))
                    continue
                if res["refused"]:
                    print("  %s fees: refused (%s); fees right 0 of %d"
                          % (q, res["refused"], res["fee_partners"]))
                    continue
                all_right = (res["fees_right"] == res["fee_partners"] and res["gp_right"]
                             and res["total_right"])
                if all_right:
                    grand["quarters_all_right"] += 1
                print("  %s fees: fee partners right %d of %d; GP row %s; total %s; "
                      "total change %s; causes %s"
                      % (q, res["fees_right"], res["fee_partners"],
                         "right" if res["gp_right"] else "wrong",
                         "right" if res["total_right"] else "wrong",
                         "right" if res["change_right"] else "wrong",
                         "right" if res["causes_right"] else "wrong"))
                for m in res["misses"]:
                    print("      %s reader %s, true %s" % (m["partner_id"], m["reader"], m["true"]))
    print("=" * 72)
    print("Overall: fields right %d of %d; quarters with every fee right %d of %d"
          % (grand["right"], grand["fields"], grand["quarters_all_right"], grand["quarters"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
