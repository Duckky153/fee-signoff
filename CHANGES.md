# Changes

## After the test fund's run

None of these moves a number, so none opened the second test fund. Each change to a locked file is logged in `lock.json` under `changed_after_run`, with its fingerprint before and after.

1. `harness/export.py`: the quoted words highlighted in a row's clause are listed in sorted order. Two builds of the page data had listed them in a different order.
2. `harness/export.py` and `harness/publish_record.py`: the folder paths in `runs/fresh-1/published.json` are written and read relative to the repo, so the page data rebuilds the same in any copy and holds no local path.
3. `harness/export.py`: the page data keeps only the summary fields the page shows.
4. `harness/export.py`: `export --check` builds in memory and compares without writing (a final AI review showed a check that rewrites before it compares can pass on a second try); each cited clause's words start on their own line.
5. The private word list gained allowances by file: the posting's title in the README, machine fields in transcripts, and the model names in the summary file. Only its fingerprint is in `lock.json`.
6. Tests (not locked): `tests/publish_scan.py` leaves published transcripts as recorded, checks the sample funds another way and honours the allow-list for prose words; `tests/test_names.py` skips the missing-term copy (the same fund with one sentence removed); `tests/test_order_words.py` and `tests/test_readme_numbers.py` were added.
7. After the film review: `harness/export.py` puts the README's reason beside the no-AI line on the How it was tested sheet; the page (not locked) keeps every fee column in place when a row opens, and closes the light seams between the dark header cells at fractional zoom (limited to the sheet's table with a header row, after the first version also darkened the other table's first row; each header cell now also covers the hairline to its left, which painting the row alone did not).
8. The page (not locked): Claude's reply keeps its line breaks; a long tool result wraps on a phone; each cited clause's words start on their own line in an open row; the practice view's headline names the practice fund; and the link-preview image `site/og.png` was added.
9. `harness/lock.py` (not itself locked): `verify` accepts a logged change's new fingerprint, skips the private list in a public copy, and gained the `log` command used for the entries above.
10. After a fresh AI reader's readability review:
    - `harness/summary_sentences.json` has a plainer intro and result line, with the minutes moved to a second sentence. It also rewords the separate check, the final close quarter's line and caption, and the How it was tested labels. The README and form sentences are unchanged.
    - `runs/fresh-1/summary.json` was rebuilt from them with no other change.
    - `harness/export.py` writes the run's steps in plain words.
    - `PROCEDURE.md` (not locked): steps 4 to 6 are now full sentences.
    - The page (not locked) shows:
      - larger text, with the result first;
      - a line saying why there is one fee fewer than partners;
      - a caption and a key above the file;
      - the separate check above the run, with the link to the final close quarter under it;
      - on the final close quarter, the way back on the line under the headline, and whether the skill's file flags the planted line;
      - only the reply's first line;
      - the file before the drafted question;
      - in the file, at display only: 14px text, a quiet commitments row, a strong tint on the line that does not tie, and a narrow clause column.

    No number changed.
11. Less crowded, after a fresh AI reader's density review (2026-12-02):
    - The page (not locked) now shows one headline, one sentence and one main view: the file's fee table.
    - On the page the file shows three columns (Investor, Fee, Booked) and six investors at a time, with the rest one click away. Rows are 40 px or taller and the table text is 16 px.
    - The rest of the file (terms, notes) opens as written from "Open the whole sign-off file".
    - The separate check, the draft note and the links sit below the first screen, with 64 px above the file and 112 px between sections.
    - The final close quarter leads with the line the skill flagged.
    - `harness/summary_sentences.json` has a shorter intro, and `runs/fresh-1/summary.json` was rebuilt from it.
    - The practice view no longer shows its note.
    - No number changed.
12. After the film remake's page review (2026-12-02):
    - The final close quarter leads with the fee result again. The planted line is never the headline and is never called an error (plan rules 46 and 47), and the earlier headline had used a word from the build's own word list. The sentence under the headline now reads "One booked fee was made to differ on purpose, and the skill's file shows it does not tie." That changes `harness/summary_sentences.json` (logged in `lock.json`), and `runs/fresh-1/summary.json` was rebuilt from it.
    - The link preview `site/og.png` is now a plain card with the page's headline.
    - The README screenshots show the current page.
    - Shaded rows (the flagged line, an open row) no longer show light seams between cells at fractional zoom.
    - The film hook can show all twelve investors.
    - The mark beside a line that does not tie reads as "!" (a bar with a dot under it), where a bare stroke could read as "i".
    - No number changed.

**Known limits, found after the run and not changed:**
- `timeline.json` cut each run's start time to the whole second, so its seconds read about one second short (12.5 against about 13.3 for the first right file). The minute is unaffected.
- The run time limits are checked whenever the command line prints, not on a timer, so a silent stall would run until its next output.

## Before the lock

1. **The rules, after a fresh AI read before sealing** (3 blockers, 10 majors). The fund check gained checks for:
   - a term stated twice;
   - values written outside the term's sentence;
   - duplicate booked lines;
   - the planted line's label and amounts;
   - the agreement's date;
   - stray files;
   - addresses.

   Key words now pin the catch-up's "without interest" and "quarter", and the side letter's "each". The missing-term copy carries its own fund id and lists every term its removed sentence stated. The sealing script reads names with commas correctly, never passes an error message or a path to the writer, and never passes the separate check's amounts in a fix round.
2. **The separate check** was written once, from `check/RULES.md` alone, and was not changed afterwards. Four sentences of `check/RULES.md` were made clearer after it was written: a worked case's starting point, the scored quarters' kinds, an example's figures, and the first quarter never being checked. Two file-format fields were also documented: `total_commitments` in `fund.json` and `fields` in a missing-term copy's truth file; the separate check reads neither.
3. **The skill, on practice funds only** (`.claude/skills/fee-signoff/CHANGELOG.md`):
   - Version 2 quotes the whole sentence and allows one fix of a refused quote.
   - Version 3 gives one reply at the end, the tie count first, and leaves the decision to the CFO.
   - A wording-only change then removed a word the public list forbids.
4. **The calculator:** a quote refusal now names every failing field at once, so one corrected call can fix them all. Found when practice fund B's side-letter quote was refused on the first call in three of three runs.
5. **The file and the page**, after a fresh AI design review and a fresh AI wording read:
   - Aspekta self-hosted, and darker green for small text;
   - phone rows that open, and keyboard access to rows;
   - a square sheet, and the mint input row inside the table;
   - totals with the sign in front, and "charged" in place of "paid";
   - the Notes and In short sections shortened (In short still runs to 67 words in the final close quarter's file, against 60);
   - "Test fund" and "final close" in place of builder words.
