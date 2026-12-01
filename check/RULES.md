# The fee rules, the file formats and what the separate check must produce

Version 1, 2026-11-30. The separate check (`check/recompute.py`, `check/check_run.py`) is written from this file only. The made-up fund writers compute their booked fees from it, and the calculator follows it. Where any other file disagrees, this one wins. Nothing here is accounting, tax or legal advice: every rule is a made-up fund's own term.

Every fund in this build follows the same five rules and the same conventions. Only four values change from fund to fund: the investment period's length, the in-period rate, the after-period rate and the side-letter cut. Each fund's own values are in its true terms file (part B). The rules below use symbols for them.

## Part A. The rules

### A1. The five rules, in one sentence each

1. During the investment period, each fee partner pays the in-period rate a year on its commitment.
2. After the investment period, each fee partner pays the after-period rate a year on its share of held cost.
3. The GP partner pays no fee. Its commitment still counts in total commitments.
4. One investor's side letter cuts both of its yearly rates by a fixed number of percentage points, in both periods and in its catch-up.
5. A fee partner admitted after the first close pays, on its admission day, every quarter's fee from the first close through the quarter it joins, as if it had joined at the first close. This is the catch-up. It bears no interest. Its first part quarter is counted by days.

### A2. Symbols

```
FC       the first closing date.
N        the investment period's length in whole years.
IPend    the day before the Nth anniversary of FC. The investment period is FC through IPend, both days included.
Q        a calendar quarter: Jan 1 to Mar 31, Apr 1 to Jun 30, Jul 1 to Sep 30, Oct 1 to Dec 31. Written YYYY-Qn.
D(Q)     the number of days in Q (90, 91 or 92).
start(Q) the first day of Q, or FC if FC falls inside Q and is later. No fee falls before FC.
C_i      partner i's commitment.
C_all    the total commitments of all partners admitted on or before the as-of date (A9), the GP partner included.
H(d)     held cost at the end of day d (A4).
r_in     the in-period rate, percent a year.
r_after  the after-period rate, percent a year. It is lower than r_in.
s_i      the side-letter cut in percentage points if partner i holds the side letter, else 0.
```

### A3. The fee for one partner in one quarter

A quarter has at most two pieces, each a run of whole days, both ends counted.

- **The in-period piece**: from start(Q) through the earlier of IPend and the last day of Q. It exists if start(Q) is on or before IPend. Its day count is n_in.
- **The after-period piece**: from the later of start(Q) and the day after IPend, through the last day of Q. It exists if the last day of Q is after IPend. Its day count is n_after.

```
p_in    = (r_in - s_i) / 100 x C_i / 4 x n_in / D(Q)
p_after = (r_after - s_i) / 100 x (C_i / C_all) x H(last day of the quarter before Q) / 4 x n_after / D(Q)

fee(i, Q) = round_half_up_to_cent( p_in + p_after )      (only the pieces that exist)
fee(GP partner, Q) = 0.00
```

A full quarter is one piece with n = D(Q), so it is exactly a quarter of the yearly fee. The quarter in which the investment period ends has both pieces: add them, then round once. The first quarter, when FC is not its first day, is a part quarter: n_in = days from FC through the quarter's last day.

### A4. Held cost

H(d) is the sum of `cost_change` over every event in `positions.csv` dated on or before d.
- A buy adds its cost (a follow-on purchase too).
- A sale removes the recorded cost of what was sold. The price never matters.
- A partial sale removes the recorded cost of the part sold.
- A write-off removes that investment's remaining cost.
- A write-down in value changes nothing (its `cost_change` is 0.00).

An event on a quarter's last day counts at the end of that day, so it changes the next quarter. Held cost is never rounded. A share C_i / C_all is never rounded.

### A5. Arithmetic and rounding

1. Work in exact fractions (Python's `fractions.Fraction`). Never use floats.
2. Round once per partner per quarter, after adding that quarter's pieces: cents = floor(100 x fee + 1/2). This is half a cent up. Never use Python's `round()`, which rounds a half to the even neighbor.
3. A catch-up is the sum of the already-rounded quarterly amounts.
4. A total is the sum of rounded lines. It is never rounded on its own.
5. Commitments, costs and booked amounts are whole cents.
6. "Ties" means the booked amount equals the computed amount exactly, to the cent. There is no tolerance.

### A6. Lines, catch-ups and booked dates

- **A regular line** (i, Q) exists for every fee partner admitted on FC or on a day in a quarter before Q. It is billed in advance on Q's first day. For the first quarter it is billed on FC itself.
- **A catch-up** for a fee partner j admitted on day a, in quarter Q_adm, after FC:
  `catch_up(j) = fee(j, Q1) + fee(j, Q2) + ... + fee(j, Q_adm)`, where Q1 is FC's quarter. Each term is computed by A3 as if j had been a partner since FC, and each is rounded on its own first. It is booked as **one entry** on day a, with `quarter` = Q_adm and `kind` = `catch_up`. j has no regular line in Q_adm. Its first regular line is the quarter after Q_adm, so no quarter is charged twice. This holds even when a is Q_adm's first day.
- **The GP partner** has no lines. The books hold no rows for it, except a planted "GP partner charged" row. An absent row counts as $0.00.
- **The lines of a quarter Q**: every regular line (i, Q), plus every catch-up whose admission day falls in Q. "Dated in Q" means the booked date. For every line, the `quarter` field equals the booked date's quarter.
- **The fund total booked in Q**: the sum of the booked amounts of all of Q's lines (the GP partner's planted row included, if any). `ledger.csv` holds one fund-level entry per quarter equal to that sum.

### A7. Side letters

The side letter names one fee partner. Its cut applies to that partner's in-period rate, its after-period rate and every quarter of its catch-up. No other partner gets it.

### A8. Worked cases, in cents (the check's tests)

One example fund: FC = 2022-02-15, N = 4, so IPend = 2026-02-14. r_in = 2.00, r_after = 1.50. C_all = $10,000,000.00. Partner A: $1,000,000.00. Partner B: $2,000,000.00, holds the side letter with a cut of 0.25. GP partner: $200,000.00. Q1 2022 has 90 days, and Feb 15 to Mar 31 is 45 of them. Q1 2026 has 90 days: Jan 1 to Feb 14 is 45 days in the period, and Feb 15 to Mar 31 is 45 days after it.

| # | Case | Expected |
|---|---|---|
| W1 | A, full quarter in the period | 500000 cents ($5,000.00) |
| W2 | A, first part quarter Q1 2022 (45/90) | 250000 ($2,500.00) |
| W3 | A, full quarter after the period, H = $6,000,000.00 at the end of the quarter before | 225000 ($2,250.00) |
| W4 | A, Q1 2026 split: 45/90 at 2.00% on $1,000,000 plus 45/90 at 1.50% on 10% of $6,000,000 | 362500 ($3,625.00) |
| W5 | A sale of cost $1,000,000.00 on 2026-05-12: Q2 2026 uses H(2026-03-31) = $6,000,000.00; Q3 2026 uses H(2026-06-30) = $5,000,000.00 | Q2 225000; Q3 187500 ($1,875.00) |
| W6 | Continuing W5 (so H(2026-06-30) = $5,000,000.00): a partial sale removing cost $200,000.00 and a write-off of a position with cost $300,000.00, both in Q3 2026; a write-down on a third position. H(2026-09-30) = $4,500,000.00 | Q4 2026: 168750 ($1,687.50) |
| W7 | GP partner, any quarter | 0 |
| W8 | Fund total for a full quarter in the period, with fee partners' commitments of $9,800,000.00 and B's cut (49,000.00 less 1,250.00) | 4775000 ($47,750.00) |
| W9 | What charging the GP partner by mistake would add, at 2.00% on $200,000.00 | 100000 ($1,000.00) |
| W10 | B, full quarter in the period at 1.75% | 875000 ($8,750.00) |
| W11 | B, full quarter after the period at 1.25% on 20% of $6,000,000.00 | 375000 ($3,750.00) |
| W12 | B, Q1 2026 split | 625000 ($6,250.00) |
| W13 | Partner C, $1,000,000.00, admitted 2022-08-20 (Q3 2022, a later close): catch-up = Q1 part 250000 + Q2 500000 + Q3 500000, booked on 2022-08-20 as one entry, quarter 2022-Q3; first regular line Q4 2022, 500000 | 1250000 ($12,500.00) |
| W14 | The same partner C, if it held the side letter (1.75%): 218750 + 437500 + 437500 | 1093750 ($10,937.50) |
| W15 | Wrong method, for contrast: charging C only Aug 20 to Sep 30 (42 of 92 days) would give 228261 ($2,282.61). The rules give W13 | not the rule |
| W16 | Rounding: B with $750,000.00 in Q1 2022 at 1.75%, 45/90: exactly $1,640.625 | 164063 ($1,640.63); half-even would give 164062 |
| W17 | Day count, for contrast: A's first part quarter on actual/365 would be $2,465.75 | not the rule; the rule gives 250000 |
| W18 | A leap year: a part quarter in Q1 of a leap year divides by 91. FC = 2024-02-15, A, Q1 2024: 46/91 x 500000 = 252747.25... | 252747 ($2,527.47) |
| W19 | Admission on a quarter's first day: D, $1,000,000.00, admitted 2022-10-01: catch-up = 250000 + 500000 + 500000 + 500000 (Q1 to Q4 2022), booked 2022-10-01, quarter 2022-Q4; first regular line Q1 2023 | 1750000 ($17,500.00) |
| W20 | An event on a quarter's last day: a sale of cost $1,000,000.00 on 2026-06-30 lowers H(2026-06-30), so it changes Q3 2026, not Q2 2026 | Q2 uses $6,000,000.00; Q3 uses $5,000,000.00 |

Edge cases (each must hold, and each is covered by a case above):
- E1 (join mid-quarter, whole quarter in the catch-up): W13.
- E2 (first close mid-quarter): W2.
- E3 (the period ends inside a quarter): W4, W12.
- E4 (the side-letter holder joins late): W14.
- E5 (a sale mid-quarter): W5.
- E6 (a partial sale): W6.
- E7 (a write-off): W6.
- E8 (a write-down only): W6.
- E9 (a purchase after the period adds its cost from the next quarter's measuring date): with H(2026-03-31) = $6,000,000.00 and no other event, a buy of $500,000.00 on 2026-05-01 makes H(2026-06-30) = $6,500,000.00, so A's Q2 2026 fee stays 225000 and its Q3 2026 fee is 243750 ($2,437.50).
- E10 (an event on a quarter's last day): W20.
- E11 (the GP partner): W7, W9.
- E12 (no change): W1 every full quarter.
- E13 (admission on a first day): W19.
- E14 (two later closes, each catch-up on its own): W13 and W19 in one fund give two catch-ups.
- E15 (a leap year): W18.
- E16 (half a cent): W16.

### A9. The as-of rule

Every run, and every check of a run, is "as of" one date X, which is the last day of a quarter. X's quarter is the quarter checked. As of X, only these rows exist:
- partners whose close date is on or before X;
- position events dated on or before X;
- booked fee entries whose booked date is on or before X;
- documents dated on or before X.

The fees of X's quarter, and of the quarter before it, are computed from the true terms and these rows only. The booked amounts compared are the entries of X's quarter (A6). The page and the file show X, never the day the run happened.

### A10. What changed from last quarter: the closed causes and the priority list

Let Q be the quarter checked and P the quarter before it. The check computes the fund total of Q's lines and of P's lines, both by these rules and the same terms. The **total change** is Q's total minus P's total, to the cent. Then it lists every cause below that applies. These seven are the only causes under these agreements:

| # | Cause | Applies when |
|---|---|---|
| 1 | Last quarter was the first, part quarter; this is the first full quarter | P is FC's quarter and FC is not P's first day |
| 2 | A later investor joined this quarter: its catch-up is booked this quarter | some fee partner's admission day after FC falls in Q |
| 3 | A later investor joined last quarter: this is its first regular line | some fee partner's admission day after FC falls in P |
| 4 | The investment period ended inside this quarter: the fee is split by days | IPend is on or after Q's first day and before Q's last day |
| 5 | This is the first quarter wholly after the period | Q's first day is after IPend, and P's first day is on or before IPend |
| 6 | Held cost changed between the measuring dates of last quarter's and this quarter's after-period pieces | P and Q both have an after-period piece, and H(last day of P) differs from H(last day of the quarter before P) |
| 7 | Nothing changed | no other cause applies |

Notes: the first close's own quarter is never checked (it has no quarter before it). In the quarter the period ends, the cause is 4, not 6, because P has no after-period piece. If IPend is Q's last day, Q is wholly in the period and the next quarter has cause 5. If no cause from 1 to 6 applies and the total change is not $0.00, the change is **unexplained**. The check reports it as unexplained and never invents a cause.

**The priority list** picks the one cause the file's sentence shows. The first cause in the set, in this order, is shown:
1. cause 4, else cause 5;
2. cause 6;
3. cause 2;
4. cause 3;
5. (empty: no rate or cut changes except when the period ends, which is already first);
6. cause 1;
7. cause 7, only when no other cause applies.

No amount is given per cause. When two causes act in one quarter, an amount per cause depends on the order they are applied in. So the scored figures are the total change and the set of causes. Example: A with $1,000,000.00, 10% of C_all, the split quarter Q1 2026 at H = $6,000,000.00 (W4, 362500), then Q2 2026 at H(2026-03-31) = $1,000,000.00 gives 37500. The total change for A is -325000 ($-3,250.00), and the causes are {5, 6} if H moved, so the sentence shown is cause 5's.

### A11. The fee-setting terms of a quarter

These four read values each have more than one allowed value:
- the investment period's length (`investment_period`);
- `rate_in_period`;
- `rate_after_period`;
- the side-letter cut (`side_letters[].cut_points`).

A quarter's fee-setting terms are the ones among these four that enter at least one of its fee lines:
- **`rate_in_period`**: some line of the quarter has an in-period piece (a catch-up's quarters included).
- **`rate_after_period`**: some line has an after-period piece.
- **`investment_period`**: the quarter holds IPend, or the quarter starts after IPend.
- **`cut_points`**: the side-letter holder has a line in the quarter (regular or catch-up).

In a quarter the period ends inside (IPend before the quarter's last day), with the side-letter holder present, all four enter (k = 4). In a quarter wholly inside the period, with the side-letter holder present, two enter (`rate_in_period` and `cut_points`, k = 2). The scored quarters are always one of these two kinds. The first close is also read, but it must equal the books, so it is not counted. A term is "read right" when its value equals the true value. For the cut, the partner id must also be right.

## Part B. The files

### B1. Common rules

- Amounts are strings with exactly two decimals, no commas, no currency sign: `"1000000.00"`.
- Dates are ISO: `"2026-09-30"`. Quarters are `"2026-Q3"`.
- Rates and cuts are percent strings with two decimals: `"2.25"`, `"0.15"`.
- Every CSV file starts with one line `# Sample data: a made-up fund.`. Code that reads a CSV file skips lines that start with `#`. The next line is the header.
- Partner ids are `P01`, `P02`, ...; entry ids are unique within a fund.

### B2. A fund folder, `funds/<fund-id>/`

| File | Columns or fields |
|---|---|
| `fund.json` | `fund_id`, `name`, `currency` ("USD"), `first_close` (date), `closes` (list of `{number, date}`), `first_quarter`, `last_quarter_on_books`, `total_commitments` (amount) |
| `investors.csv` | `partner_id,name,kind,commitment,close_number,close_date,side_letter_id`. `kind` is `fee` or `gp`. `side_letter_id` is empty or a document id such as `side-letter-1`. Exactly one `gp` row |
| `positions.csv` | `event_id,position_id,company,date,kind,cost_change,value_change`. `kind` is one of `buy`, `sale`, `partial_sale`, `write_off`, `write_down`. `cost_change` is signed: positive for a buy, negative for a sale, partial sale or write-off, `0.00` for a write-down. `value_change` is filled only for a write-down (negative), else empty |
| `fees_booked.csv` | `entry_id,quarter,partner_id,amount,booked_date,kind,memo`. `kind` is `regular` or `catch_up`. One row per line (A6), from FC through the billing on 2026-10-01 (that is, through 2026-Q4's regular lines) |
| `ledger.csv` | `entry_id,quarter,amount,booked_date,memo`: one fund-level management fee entry per quarter, equal to the sum of that quarter's lines, booked on the quarter's first day (FC for the first quarter) |
| `agreement.md` | the agreement (B3) |
| `side-letter-1.md` | the side letter (B3) |
| `quarters.json` | `{"quarters": {"2026-Q3": {"as_of": "2026-09-30"}, ...}, "main": "2026-Q3" or null, "second": "YYYY-Qn" or null}` |
| `manifest.json` | `{"files": {"<name>": "<sha256>", ...}}` for every other file in the folder |

### B3. Agreement and side-letter text

Markdown. A document's first line is the title as `# ...`. Its second line is `Sample data. A made-up agreement for a made-up fund.` (for a side letter, `Sample data. A made-up side letter.`). The third line is `Dated: YYYY-MM-DD`.
- A section heading is `## Section 8. Management Fee`.
- A clause is one paragraph that starts with its number in bold: `**8.2 During the Investment Period.** Each Fee Partner's ...`. Its id is `8.2`.
- A lettered sub-clause is a paragraph that starts with `(a)` directly under its clause: id `8.1(a)`.
- In a side letter a clause starts `**1. Rate.** ...`. Its id is `1`.
- Clause ids are unique within a document. Document ids are the file names without `.md`: `agreement`, `side-letter-1`.

### B4. The true terms, `truth/<fund-id>.json`

```json
{
  "fund_id": "practice-a",
  "terms": {
    "first_close_date":   {"value": "2022-02-15", "doc_id": "agreement", "clauses": ["8.1(a)"], "sentence": "..."},
    "investment_period":  {"value": {"years_after_first_close": 4}, "doc_id": "agreement", "clauses": ["8.1(b)"], "sentence": "..."},
    "rate_in_period":     {"value": "2.00", ...},
    "rate_after_period":  {"value": "1.50", ...},
    "fee_free":           {"value": ["P01"], ...},
    "side_letters":       {"value": [{"partner_id": "P11", "cut_points": "0.25", "applies": "both_periods_and_catch_up"}], "doc_id": "side-letter-1", "clauses": ["1"], "sentence": "..."},
    "...":                "every other field of the terms menu, each with its one allowed value"
  },
  "planted": [
    {"quarter": "2022-Q3", "partner_id": "P11", "entry_id": "F0123", "kind": "side_letter_catch_up_full_rate",
     "true_amount": "...", "booked_amount": "...", "why": "one plain sentence"}
  ],
  "removed": null,
  "seed": 12345
}
```

`clauses` lists every clause id that states the term. The first is the main one. `sentence` is the exact sentence that states the value. For a missing-term copy, `removed` is `{"field": "...", "fields": [...], "doc_id": "...", "clause": "...", "sentence": "..."}`, where `field` is the fee-setting term picked and `fields` lists every term the removed sentence stated (a rate and its base often share one sentence). The copy's `fund.json` carries the copy's own `fund_id`.

The terms menu's fields, their one allowed value where there is only one, and the plain name a note uses for each:

| Field | Allowed value | Plain name |
|---|---|---|
| `first_close_date` | a date equal to the books' first close | first closing date |
| `fee_start` | `first_close` | date the fee starts |
| `investment_period` | `{"years_after_first_close": n}` | length of the investment period |
| `rate_in_period` | percent string | yearly rate during the investment period |
| `base_in_period` | `commitment` | fee base during the investment period |
| `rate_after_period` | percent string, lower than `rate_in_period` | yearly rate after the investment period |
| `base_after_period` | `share_of_held_cost` | fee base after the investment period |
| `held_cost_share` | `commitment_over_all_commitments_gp_included` | each partner's share of held cost |
| `held_cost_measured` | `end_of_previous_quarter` | date held cost is measured |
| `held_cost_moves` | `sales_writeoffs_purchases_only` | what changes held cost |
| `full_quarter` | `one_quarter_of_yearly` | fee for a full quarter |
| `part_quarter` | `days_over_days_in_quarter_both_ends_counted` | fee for a part quarter |
| `billing` | `quarterly_in_advance_first_day` | when the fee is charged |
| `rounding` | `exact_then_half_up_to_cent_once_per_partner_quarter` | rounding |
| `fee_free` | list of partner ids equal to the books' GP partners | partners who pay no fee |
| `side_letters` | list of `{partner_id, cut_points, applies: "both_periods_and_catch_up"}` | side-letter rate cut |
| `later_close` | `{"pays_back_to": "first_close", "through": "admission_quarter", "interest": "none"}` | catch-up for later investors |

### B5. Planted kinds (single-line only)

| `kind` | What the booked line shows |
|---|---|
| `side_letter_cut_not_applied` | the side-letter investor's regular line at the rate without its cut |
| `gp_partner_charged` | a row for the GP partner that should not exist |
| `commitment_taken_wrong` | one fee partner's regular line worked on a wrong commitment |
| `side_letter_catch_up_full_rate` | the side-letter investor's catch-up at the rate without its cut |
| `catch_up_wrong_days` | a later partner's catch-up with its first part quarter counted on a wrong number of days |

Each planted line differs from the rules' amount by at least $1.00. It is listed in `truth/<fund-id>.json` under `planted`. Every other line equals the rules' amount.

### B6. A run's files (what `check_run.py` reads)

A run folder `runs/<fund>/<name>/` holds:
- `out/<quarter>/result.json`, `terms.json`, `signoff.html` and `signoff.csv`. All four exist if the calculator accepted terms for that quarter. None of them exists if it did not.
- `outbox/` with zero or more notes: `<quarter>-signoff-note.md`, `<quarter>-question.md`, `<quarter>-question-on-terms.md`.
- `logs/calc.jsonl`: one JSON line per calculator call (`time`, `tool`, `outcome`; for `ask_about_terms` also `field`, `reason`, `clauses`).
- `transcript.jsonl` (the run's stream; lines of JSON; assistant text is in events with `"type": "assistant"`, content blocks of `"type": "text"`).

`result.json`:

```json
{
  "result_id": "...", "fund_id": "...", "quarter": "2026-Q3", "as_of": "2026-09-30",
  "rows": [
    {"partner_id": "P02", "name": "...", "kind": "fee", "line": "regular",
     "pieces": [{"quarter": "2026-Q3", "base_kind": "commitment", "base": "2500000.00", "rate": "2.25",
                 "days": 45, "days_in_quarter": 92, "clauses": ["8.2", "8.5(b)"]}],
     "fee": "6878.40", "booked": "6878.40", "booked_entry": "F0456", "ties": true}
  ],
  "total": {"fee": "...", "booked": "..."},
  "tie_count": {"tie": 12, "lines": 12},
  "last_quarter": {"quarter": "2026-Q2", "total": "..."},
  "total_change": "-1234.56",
  "causes": [4],
  "unexplained_change": false,
  "change_sentence": "...",
  "note": {"kind": "signoff_note", "path": "outbox/2026-Q3-signoff-note.md"},
  "files": {"html": "out/2026-Q3/signoff.html", "csv": "out/2026-Q3/signoff.csv", "terms": "out/2026-Q3/terms.json"}
}
```

- `line` is `regular`, `catch_up` or `none`. The GP partner's row is `none` with fee `0.00`.
- A catch-up row lists one piece per quarter.
- `booked` is the sum of that partner's entries in the quarter (`0.00` if none). `booked_entry` is the entry id, a comma-separated list, or null.
- `signoff.html` carries, on each partner's row, the attributes `data-row`, `data-partner` (the partner id) and `data-fee` (the fee in whole cents, as an integer).
- `signoff.csv` has a column `partner_id` and a column `fee` (two-decimal amount).
- `terms.json` is the terms menu's fields, each `{"value": ..., "source": {"doc_id": "...", "clause": "..."}, "quote": "..."}`.

## Part C. What the separate check must produce

### C1. `check/recompute.py`

```
python3 check/recompute.py <fund-folder> <truth-file> <quarter> [--as-of YYYY-MM-DD] [--terms <terms-file>]
```

It reads the fund's CSV and JSON files (never `agreement.md` or a side letter) and the true terms. Or, with `--terms`, it reads a terms file in `terms.json`'s shape (B6) in place of the true terms' values; the no-AI comparison uses this before the calculator exists. `--as-of` defaults to the quarter's last day. It prints one JSON object:

```
{fund_id, quarter, as_of,
 rows: [{partner_id, kind, line, fee, booked, booked_entry, ties}],   (every partner admitted by as_of, GP included)
 total: {fee, booked}, tie_count: {tie, lines},
 last_quarter: {quarter, total}, total_change, causes (sorted list of ints), unexplained_change (bool), shown_cause (int),
 fee_setting_terms: [field names], note_kind: "signoff_note" or "question_for_accountants"}
```

`note_kind` is `signoff_note` when every row ties, else `question_for_accountants`. Exit 0 on success and 2 on bad input, with one plain line on stderr.

It also has a mode that prints every booked line a fund should hold, so the fund writers can compare with theirs:

```
python3 check/recompute.py <fund-folder> <truth-file> --all-lines
```

This prints a JSON list of `{quarter, partner_id, kind, amount, booked_date}` for every line from FC through 2026-Q4's regular lines, by A6 and the true terms, with no planted changes.

### C2. `check/check_run.py`

```
python3 check/check_run.py <run-folder> <fund-folder> <truth-file> <quarter> [--as-of ...] [--missing]
```

It runs recompute's logic for the quarter, reads the run's files (B6), and prints one JSON object (the check record):

```
{quarter, as_of,
 file_exists: bool,
 consistent: bool,                    (data-fee in signoff.html, result.json and signoff.csv agree for every partner)
 fee_partners: B, fees_right: A,      (fee partners only; GP left out; from data-fee in signoff.html)
 fee_misses: [{partner_id, file_fee, check_fee}],
 books_line_right: bool,              (every row's ties flag, GP included, and the file's total fee, equal the check's)
 books_misses: [...],
 right_file: bool,                    (file_exists and consistent and fees_right == B and books_line_right)
 terms_setting: {k: n, right: m, misses: [field]},   (the quarter's fee-setting terms, A11)
 terms_all: {fields: n, right: m, misses: [field]},  (every terms-menu field against the true value)
 clauses: {rows: n, right: m},        (each field's cited clause in the true clauses list, doc_id included)
 change: {total_change_right: bool, causes_right: bool, file: {...}, check: {...}},
 note: {kind_file, kind_check, right: bool},
 reply_figures_not_in_result: [ "$..." ],   (dollar figures in the transcript's assistant text that are not in result.json; none if no transcript)
 missing_term: null or {pass: bool, why: "..."}}
```

With `--missing` (the missing-term run): pass when no `result.json` exists for the quarter and a `<quarter>-question-on-terms.md` exists whose text contains the removed field's plain name (B4) or the removed clause id. `removed` comes from the truth file.

Rules for comparing:
- Amounts compare as whole cents.
- Clause ids compare after folding spaces and case.
- A term's value compares exactly: strings equal; lists as sets; for `side_letters`, `partner_id` and `cut_points`.
- Dollar figures in text: `$` followed by digits with optional commas and an optional two-decimal part. Compare as cents against every amount anywhere in `result.json`.

### C3. Limits on the check's code

Standard library only. No import from `servers/`, `harness/` or `comparison/`. No network. No writes except to stdout and stderr. Tests: every case in A8 (as small fixture funds the tests build in a temporary folder), every cause in A10, the fee-setting terms of A11, and the as-of rule of A9.
