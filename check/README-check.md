# The separate check

This check was written from `check/RULES.md` alone. No other file in the build folder was read, and nothing is imported from `servers/`, `harness/` or `comparison/`. It uses the Python 3 standard library only, works in exact fractions, rounds once per partner per quarter (half a cent up), makes no network calls and writes only to stdout and stderr.

Run every command from the build folder.

## recompute.py

Recompute one quarter, as of that quarter's last day:

    python3 check/recompute.py funds/<fund-id> truth/<fund-id>.json 2026-Q3

Options:
- `--as-of 2026-09-30` states the as-of date. It must be the quarter's last day.
- `--terms <terms-file>` uses a file in `terms.json`'s shape in place of the true terms' values.

Print every line the books should hold, from the first close through 2026-Q4's regular lines:

    python3 check/recompute.py funds/<fund-id> truth/<fund-id>.json --all-lines

It prints one JSON value. Exit 0 means success; exit 2 means bad input, with one plain line on stderr. It reads `fund.json`, `investors.csv`, `positions.csv` and `fees_booked.csv`. It never reads the agreement or a side letter, and it does not read `ledger.csv`, `quarters.json` or `manifest.json`.

## check_run.py

Score one calculator run for one quarter:

    python3 check/check_run.py runs/<fund>/<name> funds/<fund-id> truth/<fund-id>.json 2026-Q3

Add `--missing` for a missing-term run (the truth file must have `removed`). Add `--as-of` as above. It prints the check record as one JSON object. Exit 0 means the record was printed, whatever it says; exit 2 means bad input.

## Tests

    python3 -m unittest discover -s check/tests

The tests build small made-up funds and run folders in a temporary folder and run both scripts. They cover every worked case W1 to W20 and edge case E1 to E16 in A8 as exact cents, every cause in A10 and the priority list, the fee-setting terms of A11, the as-of rule of A9, planted lines, GP rows, `--all-lines`, `--terms` and the check record.

## Readings I chose

Where RULES.md was unclear, these are the readings the code follows.

1. First close. FC comes from `fund.json` `first_close`. A `first_close_date` in the truth or a `--terms` file that differs from it is bad input (exit 2), because A11 says it must equal the books.
2. Which term values are used. Only `investment_period`, `rate_in_period`, `rate_after_period` and `side_letters` (partner id and cut) are read from the terms. The other menu fields have one allowed value and A1 to A6 already fix what they mean, so a `--terms` file that gets them wrong still computes by the rules. The GP partner is the `investors.csv` row with kind `gp`, not the `fee_free` list. A side letter that names anyone other than a fee partner is bad input.
3. `--as-of`. A9 says X is a quarter's last day and X's quarter is the quarter checked, so any other date is bad input.
4. C_all. The total as of X serves every quarter worked in one run: the quarter checked, the quarter before it, and every quarter of a catch-up.
5. `--all-lines`. Each quarter is worked as a check as of that quarter's last day would work it, so its lines always match `recompute.py` for that quarter. It runs from the first close's quarter through 2026-Q4 and leaves out any line booked after 2026-10-01 (B2), so a catch-up for a partner admitted after that day is not listed. `last_quarter_on_books` is not read.
6. `tie_count`. `lines` counts every row (every partner admitted by the as-of date, GP included) and `tie` counts the rows whose `ties` is true, so a planted GP row shows as a row that does not tie.
7. Unexplained change. When no cause from 1 to 6 applies, `causes` is `[7]` and `shown_cause` is 7 (the table says 7 applies when no other cause does), and `unexplained_change` is true when the total change is not 0.00. The first close's own quarter always lands here: the quarter before has no lines (total 0.00) and no cause fits.
8. Cause 6. "P and Q both have an after-period piece" is judged by the quarters' dates (A3: the quarter's last day is after IPend), not by any one partner's line.
9. Fee-setting terms. They are named `investment_period`, `rate_in_period`, `rate_after_period` and `cut_points` (A11's bullet names) and listed in that order. `investment_period` is judged by the quarter's dates alone. When IPend is a quarter's last day, that quarter holds IPend but has no after-period piece, so the bullets give three terms (`investment_period`, `rate_in_period`, `cut_points`). The code follows the bullets, not the two summary sentences under them.
10. Booked entries belong to the quarter of their booked date ("dated in Q"). An entry whose `quarter` field is not its booked date's quarter, an entry for an unknown partner, and an entry booked before its partner's close date are bad input. The signs in `positions.csv` (B2) are checked the same way.
11. A first close on 29 February with an anniversary year that is not a leap year: the anniversary is taken as 28 February.
12. `file_exists` is true only when all four files exist (B6 says all four exist or none do).
13. `consistent` compares each partner's fee across the three files, over every partner any of them shows. CSV rows whose `partner_id` does not look like `P01` (a total line, say) are skipped. A partner shown twice in one file counts as not agreeing.
14. `books_misses`. Each item is `{what, partner_id, file, check}`, where `what` is `ties`, `extra_row`, `duplicate_row`, `total_fee` or `result.json`.
15. `clauses`. `rows` is the 17 terms-menu fields, and a field missing from `terms.json` counts as not right. The `doc_id` must match exactly; only the clause id is folded.
16. `change`. `causes_right` compares the sets only, because A10 says the total change and the set of causes are what is scored. The unexplained flag is shown under `file` and `check` but not scored.
17. `note`. `kind_file` is `result.json`'s `note.kind`. `right` needs it to equal the check's kind and needs the B6 outbox file for that kind to exist (`<quarter>-signoff-note.md` or `<quarter>-question.md`).
18. Dollar figures. A minus right after the `$` (`$-3,250.00`, the way A10 writes it) is also read. Figures compare by size, so "down $3,678.26" matches a total change of -3678.26. "Every amount in result.json" means every two-decimal string anywhere in it (rates such as 2.25 included) plus every dollar figure inside its strings, such as the change sentence. Only assistant text blocks are read, and lines that are not JSON are skipped. Each figure is listed once, as written.
19. `--missing`. The plain name matches ignoring case and spacing. The clause id matches after folding spaces and case, and not as part of a longer number (8.3 is not found inside 18.3 or 8.31). A truth file without `removed`, or whose removed field is not a menu field, is bad input.
20. Exit codes for `check_run.py` follow C1: 0 when a record is printed, 2 on bad input. A missing or broken run file makes the record show a wrong file; it is not bad input.
21. A terms file may hold the menu fields at the top level (B6) or inside a `terms` object.
22. Output details. Negative amounts print as `-3250.00`. `booked_entry` joins several ids with a comma and no space. Rows are in partner-id order.
