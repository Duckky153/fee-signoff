# How every made-up fund is written

Version 1, 2026-11-30. Every fund in this build is written from this file and from `check/RULES.md`, which holds the fee rules, the file formats (part B) and how to compute every booked line. `funds/check_fund.py` checks every rule here that code can check, and nothing is used until it passes. Nothing here is accounting, tax or legal advice: every term is a made-up fund's own.

## 1. Every fund

### 1.1 What a fund is made of

A folder `funds/<fund-id>/` with the files in `check/RULES.md` B2, and a true terms file `truth/<fund-id>.json` (B4).
- Write every table as JSON rows first, then turn them into CSV with `funds/to_csv.py`. Never hand-write a CSV.
- Write `manifest.json` last. (For the fresh funds, code writes `quarters.json` and `manifest.json` inside the seal; their writer writes neither.)
- A fund's folder holds only the files of `check/RULES.md` B2. Scripts and notes go elsewhere.
- Every name comes from `funds/name-pool.json`: the fund, its GP partner, its manager, the investors and the portfolio companies. Draw names with your own random seed, and record the seed in the truth file. No name may be used in two funds. Investors are entities, never people.
- No email addresses, phone numbers, web addresses or street addresses anywhere.

### 1.2 The agreement (`agreement.md`)

- Its shape follows `check/RULES.md` B3: a title, the sample line, the date line, then numbered sections and clauses. 1,200 to 2,500 words in all. The fee section is 500 to 700 words.
- The other sections are short and state no fee term. Use a definitions section with the terms the fee section uses, plus sections on closings, capital contributions and expenses.
- The fee section states every term below exactly once, in plain words, in your own wording and numbering. Do not copy any real fund's or template's wording, and do not copy practice fund A's sentences.
- No clause may contradict another, and no fee term may be left to judgment. None of these phrases may appear anywhere in the agreement or the side letter: "as the General Partner determines", "in its discretion", "in its sole discretion", "as it deems", "reasonable", "reasonably", "from time to time".
- The agreement is dated on or before the first close. Every term's clause sits in the fee section (the side-letter cut sits in the side letter).
- The only rates, cuts, periods and dates written in the fee section and the side letter are the true ones: the two rates, each less the cut, the cut, the period, the first closing date, the period's end date and the closing dates.
- Exactly one sentence, across the agreement and the side letter, holds the key words of each of: the first closing date, the investment period and each rate (1.3). Exactly one sentence in the side letter holds the cut's.
- The sentence that states a convention never says "not included", "excluding", "excluded", "with interest" or "except".
- No tax, legal or accounting-standard wording outside the fee clauses.
- No em dash or en dash. The only "$" figures are the terms' own.

### 1.3 The terms every agreement states, and the words each sentence must hold

These are the conventions, the same in every fund and stated in each fund's own words. **Each term is stated in one sentence that holds all of its key words.** The truth file's `sentence` is that whole sentence, copied exactly and written on one line of the document. Each group below must appear in that one sentence; any one word or phrase from a group is enough. Case does not matter. The sentence sits in the clause the true terms file names first. `servers/calc/value_words.json` holds the same table, and `check_fund.py` checks it.

| Term (field) | What the agreement says | Key word groups, all in one sentence |
|---|---|---|
| First closing date (`first_close_date`) | the date of the first closing | a date (1.4); "first closing" or "initial closing" |
| When the fee starts (`fee_start`) | the fee starts at the first closing; the first fee quarter runs from the first closing date to that quarter's end | "first closing" or "initial closing"; "fee" |
| Investment period (`investment_period`) | the period runs from the first closing date through the day before its Nth anniversary | "investment period"; a period form (1.4); "day before" or "day preceding" |
| Rate during the period (`rate_in_period`) | each fee partner's yearly fee during the period is the rate on its commitment | a rate form (1.4); "year", "yearly", "annual", "annum"; "commitment" |
| Base during the period (`base_in_period`) | the commitment | "commitment"; "fee" |
| Rate after the period (`rate_after_period`) | each fee partner's yearly fee after the period is the rate on its share of held cost | a rate form; "year", "yearly", "annual", "annum"; "held cost" or "cost of the investments" |
| Base after the period (`base_after_period`) | its share of held cost | "share"; "held cost" or "cost of the investments" |
| Share of held cost (`held_cost_share`) | its commitment over the total commitments of all partners, the GP partner included | "commitment"; "total" or "all"; "general partner" or "gp partner"; "included" or "including" |
| When held cost is measured (`held_cost_measured`) | at the end of the previous fee quarter | "held cost" or "cost of the investments"; "end of"; "previous", "preceding" or "prior"; "quarter" |
| What moves held cost (`held_cost_moves`) | only a sale (by the recorded cost of the part sold), a write-off (by the remaining cost) or a purchase (by its cost) | "sale" or "sold"; "write-off" or "written off"; "purchase"; "only" or "nothing else" |
| A full quarter (`full_quarter`) | one quarter of the yearly fee | "full"; "quarter"; "one quarter of", "one-fourth of" or "a quarter of"; "yearly", "annual" or "year" |
| A part quarter (`part_quarter`) | the full-quarter fee times the days in the part over the days in that calendar quarter, counting the first and last day | "days"; "first and last day", "both days" or "inclusive"; "calendar quarter" or "days in that quarter" |
| Billing (`billing`) | charged in advance on the first day of each fee quarter | "advance"; "first day" |
| Rounding (`rounding`) | worked out exactly, then rounded once to the nearest cent, half a cent up | "exactly" or "exact"; "once"; "nearest cent"; "half a cent up" or "half cent up" or "half up" |
| No fee for the GP partner (`fee_free`) | the GP partner pays no fee | "general partner" or "gp partner"; "no fee" or "no management fee" or "pays no" |
| Side-letter cut (`side_letters`), in the side letter | each yearly rate is reduced by the cut | a cut form (1.4); "reduced", "reduce", "lowered" or "less"; "each", "every" or "both" |
| Later closings (`later_close`) | a fee partner admitted after the first closing pays, without interest, the fees it would have paid from the first closing through its admission quarter, as if admitted at the first closing | "admitted after" or "later closing"; "as if"; "without interest", "no interest" or "interest-free"; "quarter" |

The side letter also says that the reduced rates apply after the investment period (the words "after the investment period" or the after-period clause's number) and to the catch-up (the word "catch-up" or the later-close clause's number). The agreement says, in its section on side letters, that no partner may claim another's side-letter terms.

### 1.4 The only number forms allowed in the fee section and the side letter

- **Rates:** "2.25%", "2.25 percent", or words with the figure: "two and one-quarter percent (2.25%)". Always two decimals in the figure.
- **The cut:** "0.15 percentage point" (or "points"), "15 basis points", or "fifteen basis points (0.15 percentage point)".
- **The period:** "third anniversary", "3rd anniversary", or "three (3) years" (for 3, 4 or 5).
- **Dates:** "August 10, 2023" or "10 August 2023".

No other form.

### 1.5 The books

- `investors.csv`: exactly one GP partner, admitted at the first close. Every other partner is a fee partner. `fund.json`'s closes match the close numbers and dates in `investors.csv`. Commitments are positive whole cents.
- `positions.csv`: nothing is dated before the first close. Every position is bought before it is sold or written off. Held cost is never below zero. A write-down moves no cost. Cost changes are whole cents.
- `fees_booked.csv`: one row per line, each entry id used once, every line from the first close through the billing on 2026-10-01, by `check/RULES.md` A6. Compute them with your own code from RULES.md. A catch-up is one entry dated on its admission day, with its `quarter` field that quarter. There are no GP rows, except a planted "GP partner charged" row.
- `ledger.csv`: one entry per quarter, equal to the sum of that quarter's booked lines.
- There are no defaults, excused investors, transfers, fee waivers or offsets. No existing investor raises its commitment. The first close is not on Feb 29. Every later close is within 12 months of the first close. Every date is real and on or before 2026-11-30.
- Planted lines follow section 3 only. The truth file records each one's entry id, quarter, partner, kind, the booked amount as booked and the true amount by the rules. Every other booked line must equal `check/recompute.py`'s line exactly.

## 2. The fresh funds (fresh 1 and fresh 2)

| Item | Constraint |
|---|---|
| Partners | 10 to 14: exactly one GP partner (1% to 3% of total commitments), exactly one side-letter investor, one or two later-close investors (at least one admitted mid-quarter, not on a quarter's first day), and the rest first-close investors |
| Commitments | total between $30,000,000.00 and $150,000,000.00; each fee partner between 2% and 20% of the total, in steps of $250,000.00 |
| Rates | in-period rate from {1.75, 2.25, 2.50}%; after-period rate from {1.00, 1.25, 1.75}%, lower than the in-period rate; side-letter cut a whole multiple of 0.05 point between 0.10 and 0.50, not 0.25, leaving every rate above zero. **Each of the three differs from the values given to you as excluded** (practice A's and practice B's) |
| Period and dates | period 3 or 5 years. **The investment period ends inside Q3 2026, not on its first or last day:** so the first close falls between Jul 3 and Sep 29 of 2023 (3 years) or of 2021 (5 years). The first close is not a quarter's first or last day, not Feb 15, not Feb 29 |
| Closings | every later close within 12 months of the first close; **the last later close falls at least one quarter after the first close's quarter** |
| Rules used | all five; the two scored quarters together use all five (section 3) |
| Positions | 8 to 14, bought from the first close on. **A sale and a write-off dated in Q2 2026.** One partial sale, one write-down in value only, and one follow-on purchase (a second buy of a position already held), at any dates that keep the other rules. Held cost on 2026-06-30 above zero |
| Size | the two scored quarters together: 18 to 26 fee partners' lines (9 to 13 in each), plus the GP partner's line and the total in each |
| Two funds | fresh 1 and fresh 2 are written at the same time with different seeds and different values where the menus allow; no name is shared between them |

## 3. The scored quarters and the planted line

- **The main quarter** is the quarter in which the investment period ends: Q3 2026 in the fresh funds and in practice B. Every booked line in it is right.
- **The second quarter** is the quarter of the last later close. **Exactly one booked line in it is made to differ.** Draw its kind with your own seed from the kinds in `check/RULES.md` B5 that can occur in that quarter:
  - `side_letter_cut_not_applied` only if the side-letter investor was admitted before this quarter;
  - `side_letter_catch_up_full_rate` only if the side-letter investor was admitted in this quarter;
  - `gp_partner_charged`, `commitment_taken_wrong` and `catch_up_wrong_days` are always possible (the last needs a catch-up in the quarter, which the last later close always gives).
- The planted line differs from the rules' amount by at least $1.00. Record it in the truth file's `planted` list with its kind, both amounts and one plain sentence of why. Nothing else in the books differs.
- `quarters.json` names both quarters (`main`, `second`), each with its as-of date (the quarter's last day). For the fresh funds, code writes it inside the seal.

## 4. The practice funds

### 4.1 Practice fund A

- The agreement's fee section follows `plan` section 5.2's excerpt (it is restated in the helper's brief). It may be reworded only as far as needed to meet 1.3's one-sentence rule and 1.4's forms, and every change is logged in the truth file's `notes`.
- **Partners:** 12. One GP partner at $1,000,000.00, 2% of the $50,000,000.00 total, and 11 investors, each between $1,000,000.00 and $10,000,000.00 in steps of $250,000.00.
- **Closings:** first close Feb 15, 2022 (the GP partner and 9 investors). Second close Aug 20, 2022 (the side-letter investor). Third close Jan 10, 2023 (one investor with no side letter).
- **Rates:** in-period 2.00%, after-period 1.50%, side-letter cut 0.25. The period is 4 years, so it ends Feb 14, 2026, and Q1 2026 is the split quarter.
- **Booked:** every line from Feb 15, 2022 through the billing on Oct 1, 2026.
- **Positions:** 10, bought between Mar 2022 and Dec 2025, each cost between $500,000.00 and $4,000,000.00 in steps of $50,000.00.
- **Events:** one full sale in Q4 2025; one follow-on purchase in Q1 2026; one write-off and one partial sale in Q2 2026; one write-down in value with no write-off.
- **Planted:** P1, the side-letter investor's catch-up booked at the full rate (Q3 2022). P2, the GP partner charged in Q3 2026 (one GP row that should not exist). Nothing else.
- **`quarters.json`:** every quarter from 2022-Q1 to 2026-Q3 with its as-of date; `main` is 2026-Q1; `second` is null.

### 4.2 Practice fund B

- Its own names, wording and clause numbering, different from A's.
- **Partners:** 10 to 14, with one or two later closes. Its rates and its cut are drawn from the fresh menus in section 2.
- **Period:** 4 years. Its first close falls between Jul 3 and Sep 29, 2022, so its period ends inside Q3 2026.
- **Positions and events:** as the fresh funds (section 2).
- **Scored quarters:** its main quarter is Q3 2026, with every line right. Its second quarter is its last later close's quarter, with one planted line (section 3).
- **`quarters.json`:** names both quarters and every quarter from its first to 2026-Q3.
