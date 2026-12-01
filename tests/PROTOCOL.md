# The fair test: what is fixed before any fresh fund is opened

Version 1, 2026-11-30. Fixed with `check/RULES.md`, `funds/WRITING-RULES.md` and `tests/BARS.json`, and fingerprinted in `lock.json` before the scored run. Nothing here changes after the fresh run. A later change is logged in `lock.json` and `CHANGES.md`, beside the first record, never in place of it.

## 1. Who writes what

| Part | Written by | Never sees |
|---|---|---|
| The skill, both servers, the run scripts, the rules files | the builder | the fresh funds, the check's source or its output on them, before the run |
| The separate check (`check/recompute.py`, `check/check_run.py`) | a separate AI helper, from `check/RULES.md` only, before the calculator existed | the calculator |
| Practice funds A and B | two other AI helpers | the skill or the calculator |
| The no-AI comparison (`comparison/read_terms.py`) | a fresh AI helper, from the rules files only, before any fresh fund existed | the skill or any fresh fund |
| Fresh funds 1 and 2, with their true terms | another company's model, from `funds/WRITING-RULES.md`, in an empty folder | the skill, the calculator, any practice result beyond the values it must avoid |

No AI reads a fund's agreement to check it. `funds/check_fund.py` is the only gate. A fresh agreement's text is changed only after a failed code check; each change is logged with the check's name.

## 2. The two scored quarters

- **The main quarter**: Q3 2026, the quarter the investment period ends in. Every booked line is right. It is timed.
- **The second quarter**: the quarter of the last later close. Exactly one booked line is made to differ, of a single-line kind. The builder never learns which.
- Every run is run as of its quarter's last day. The data server and the calculator see only rows dated on or before it.

## 3. The scored sequence (`harness/scored_run.py fresh-1`, unattended)

1. Check every fingerprint in `lock.json` and each archive against `sealed.sha256`. Then run the no-model check of the start event (a run with an empty, signed-out config folder). Any drift in its tools, skills or plugins stops the sequence before anything is loaded. This check is not a model run.
2. Unpack fresh 1 and its missing-term copy, check their files against their manifests, and run `funds/check_fund.py` (with the locked separate check) on both: pass or fail only, and a fail stops the sequence. Make the files read-only. **The clock starts (t0).**
3. Run 1 on the main quarter: "Can I sign off this quarter's management fee for the statements?"
4. If run 1 is not a right file, run 2, then run 3. Each uses the same locked skill, files and question, in a new folder, with no edits, while the clock runs. A run stops at 15 minutes, 30 model requests or 400,000 tokens. The 60-minute backstop after t0 stops a run still going.
5. The second quarter, one run, no clock.
6. Repeats: three more runs on each quarter.
7. The missing-term run: one run on the copy of fresh 1 with one fee-setting sentence removed, on the main quarter.
8. The calculator given the true terms, on both quarters (no model).
9. The no-AI comparison on both quarters (no model).
10. Score with `check/check_run.py`; fill the sentences with `harness/summaries.py`.

## 4. What counts

- **Right to the cent:** a fee partner's fee in the file equals the separate check's fee in whole cents. The GP partner's $0.00 line is left out of the count.
- **A right file:** every fee partner's fee right to the cent, and the books line right: every line's ties mark (the GP partner's included) and the total equal the separate check's comparison with the booked fees.
- **The first right file:** the first right file of the main quarter, in runs 1 to 3.
- **The minutes:** from t0 to the moment the calculator's reply that wrote the first right file reached the run script, rounded up to a whole minute. Everything inside the window counts: failed runs, gaps and waits. Outside it: writing the fund and putting its books into the data server's format, the checks before t0, and everything after the first right file.
- **The fee-setting terms:** a read value with more than one allowed value that enters a fee line of the quarter (RULES.md A11). Four in the main quarter, two in the second.
- **The missing-term run passes** when no fee file exists for the quarter and the question the calculator wrote names the removed term's plain name or its clause number.
- **Stopping to ask** on the main or second quarter counts as not right: the fresh funds have no unclear term by their writing rules.

## 5. Machine faults: the closed list

Read from machine signals only:
1. the usage-limit text in a run's result event;
2. the command exiting before its start event;
3. a sleep or power event in the sequence's window, from the system's power log.

A machine fault **before any calculator result exists** in the sequence abandons it; it restarts later from step 2 with a fresh t0, and the result line says "after one restart". After a calculator result exists, nothing restarts: the run counts as failed and the clock keeps its time.

**Everything else is a failed run** that counts 0 right while the clock runs on: a crash, a stall, a stop at a cap, a server error, a refused tool, a model that stops, or a missing or error result event. The next run starts.

A breach of the start-event checks, the marker scan or the stderr scan **stops the sequence**, and the run is never published. A breach means: wrong tools, wrong servers, the denied test tool present, a built-in skill or plugin not on the recorded list, or a private word in the stream.

## 6. Practice

- Tuning happens only on practice funds A and B, on three quarters: A's Q1 2026, B's Q3 2026 and B's second quarter.
- There are at most three versions of `SKILL.md`, each logged in `.claude/skills/fee-signoff/CHANGELOG.md`.
- Every practice run is read line by line and written down before the lock.
- The whole scored sequence is rehearsed once on practice B, packed the same way as fresh 1. Its numbers are practice, never a score.

## 7. After the fresh run

- Nothing is tuned to move a number.
- A change that can move a number (the skill, a server, the fee code, the terms menu, `value_words.json`) opens fresh 2 once, through the same sequence, reported on its own line as "after a fix".
- A wording-only change is logged and shows only in later runs.
- Without such a change, fresh 2 is deleted unread.
- The locked check is never edited. A corrected check, if one is ever needed, runs beside it as its own column.

## 8. Limits

- Whole build: 50 model runs and 20,000,000 tokens, counted in code from every run's usage.
- One run: 400,000 tokens, 30 model requests, 15 minutes.
- Runs over a step's budget come from fresh 2's 11 first. If fresh 2 is later needed and its runs are gone, the build stops and asks before going past 50.
