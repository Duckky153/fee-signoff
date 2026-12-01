# Fee Sign-off

A Claude skill for a fund CFO to sign off the management fee at quarter end. It reads a made-up venture fund's agreement and books through a small read-only data server, and code works out each investor's fee. Each fee shows the clause behind it. Each line and the total are compared with the fee on the books. One line says what changed from last quarter. Code drafts a sign-off note into `outbox/` for a person to send, or a question for the fund's accountants where a line does not tie.

Hanover Park's Forward Deployed Engineer posting asks for "building skills, prompts, and agents alongside" fund CFOs. This is one such skill, on a made-up fund. Every fund, investor, agreement and figure here is made up.

**The page:** https://duckky153.github.io/fee-signoff/

![The page: the run on the left, the sign-off file on the right](screenshots/page-run-1360.png)

## On a fund it had never seen

The test fund was written from fixed rules and sealed before the skill was built. Its sha256 was recorded at sealing (`sealed.sha256`). The builder's rule was not to open it before its run. That order was a rule the builder kept; `order.json` gives each step's date from the private build history.

It was written by OpenAI's Codex from `funds/WRITING-RULES.md`, so the test was not written by the skill's own model family. The skill runs on Claude Sonnet 5.5.

A right file means every investor's fee is right to the cent and every line's tie to the books matches the separate check.

- **Its first run gave a right file.** All 11 investors' fees were right to the cent, checked by a separate script. The total ties to the books, all 12 lines with it (the GP partner's $0.00 line is the twelfth).
- **The terms that set a fee in this quarter:** 4 of 4 read right. All 17 terms, and the clause each one cites, matched the true terms.
- **Time:** one unattended run took 1 minute (rounded up), after its prepared books were loaded, to write the file and the draft note: the calculator's result came about 13 seconds in. Prepared means already in the data server's format; that step is outside the clock.
- **The quarter of the final close:** 11 of 11 fees were right to the cent. The file showed Norvellow Holdings, LLC's booked fee, made to differ on purpose, as not tying to the books. The note is a question for the fund's accountants.
- **What changed:** the dollar change in the total was right to the cent, and the causes named matched the separate check, in both quarters.
- **Repeats:** the skill was run 3 more times on each quarter with nothing changed. 3 of 3 gave a right file on the main quarter, and 2 of 3 on the second. The second repeat on the final close quarter stopped at the run time limit before writing a file. The computer's lid was closed and it slept during that run: its transcript has a 963-second gap, and its record flags a sleep in the power log. The limit is checked when the command line prints, so it stopped about 16 minutes in. It counts as 0 right.
- **A missing term:** with one term's sentence taken out of the agreement, it stopped and asked, naming the yearly rate during the investment period.

The writing rules fixed the conventions: day count, billing, rounding and how held cost is measured. The books name the GP partner and the side-letter holder. So four terms set the fees: the period's length, the two rates and the side-letter cut.

**The no-AI comparison:** on this agreement, plain pattern rules with no AI read the terms and got the fees as well as the AI did. The writing rules put each term's key words in one sentence, which makes them easy to find by pattern. So this test does not show the AI reads terms better than pattern rules.

## Try it

With no model and no account (what the tests run):

```
./test.sh                                              # every test
./run.sh                                               # the page on this computer (127.0.0.1, port 5100 to 5199)
python3 signoff.py separate-check fresh-1 2026-Q3      # every fee from the raw books and the true terms
python3 signoff.py compare runs/fresh-1/2026-Q3-run-1  # that run's file scored by the separate check
python3 signoff.py true-terms fresh-1 2026-Q3          # the calculator given the true terms
python3 signoff.py no-ai fresh-1 2026-Q3               # pattern rules read the terms; the same calculator
python3 signoff.py verify                              # every locked file against lock.json
python3 signoff.py export --check                      # rebuilds the page data from the saved runs and compares
```

With Claude Code, on your own plan: open this folder in `claude`, approve the two servers when asked, and type `/fee-signoff Can I sign off this quarter's management fee for the statements?`. `.mcp.json` is the MCP config that starts both servers on practice fund A, as of Mar 31, 2026, so "this quarter" is Q1 2026. The file lands in `out/` and the note in `outbox/`. Your own `claude` keeps your own tools; the recorded runs had only the Skill tool and the two servers. Clear `out/` and `outbox/` before asking again in the same folder: the calculator accepts one set of terms per quarter.

## What it does

The CFO asks one question. The skill reads the agreement, the side letter and the partners list. It writes down each term with the sentence that states it. The calculator checks every quote against the agreement, reads the books itself, works out each investor's fee and compares it with the booked fee. It writes the sign-off file and drafts a note. Nothing in the books changes, and nothing is sent.

## How it works

- **A small read-only data server** serves the fund's documents, partners and investments. It never shows a booked fee, so the model cannot see the answer before it reads the terms.
- **The calculator** is plain code. It refuses any term that is not quoted word for word from its clause, does every sum in exact fractions, rounds each investor's fee once a quarter to the cent (a catch-up adds each quarter's rounded fee), and writes the file and the note from fixed sentences.
- **The model** reads the documents, supplies each term's value with the sentence that states it, and writes one short reply. Code checks every value against its sentence and computes every figure in the file and the note.
- **Each run is run as of its quarter's end**, so the books show nothing later.
- **In the quarter the period ended**, the file's Base column shows each investor's commitment; the held-cost base of the days after the period is in each row's working and in the CSV.
- The recorded runs had only the Skill tool and the two servers: no shell, no file tools, no web.

## The five fee rules

As the test fund's own agreement states them (the practice funds use other rates):

1. During the investment period, each fee partner pays 2.25% a year on its commitment.
2. After it, 1.75% a year on its share of the cost of investments still held.
3. The GP partner pays no fee.
4. One investor's side letter cuts both of its rates by 0.15 percentage point.
5. A partner admitted at a later close pays the fees back to the first close, as if admitted then, with no interest.

The period runs five years from the first close (Aug 17, 2021), so it ended inside Q3 2026, the main quarter tested.

## How it was tested

The protocol (`tests/PROTOCOL.md`), the rules (`check/RULES.md`, `funds/WRITING-RULES.md`) and the bars (`tests/BARS.json`) were fixed before the test fund was opened.

- **Models.** The skill runs on Claude Sonnet 5.5. The check, the practice funds and the no-AI comparison were written by other AI helpers, and the test funds by OpenAI's Codex. The separate check was written from `check/RULES.md` alone, before the calculator existed.
- **The test funds** were checked only by code (`funds/check_fund.py`); no AI read them to check them. The test fund's wording was changed once before sealing, only after a failed code check (a word the build's word list does not allow).
- **The lock.** Every deciding file was fingerprinted in `lock.json` before the test fund was unpacked. Each change made after the run is listed in `CHANGES.md`, and changes to locked files are also logged in `lock.json`; none moved a number.
- **The rehearsal.** The whole scored sequence ran once first on practice fund B, packed the same way, so a fault in the run script would show on practice first. It showed none; the two known limits below got through and changed no score.
- **The scored sequence** (`harness/scored_run.py`): a no-model check of the start event; the fund unpacked and checked; the clock started; run 1 on the main quarter; the final close quarter; the repeats; the missing-term copy; the calculator given the true terms; the no-AI comparison; the check.
- **The clock** measures one unattended run from loading the prepared books to the first right file. Outside it: writing the fund, putting its books into the data server's format, the checks before loading, and everything after the first right file.
- **The calculator given the true terms:** with the true terms given in place of the model's reading, the calculator matched the separate check on 11 of 11 lines in the quarter the period ended. It matched 11 of 11 in the quarter of the final close.
- **A second test fund** was sealed with the first, to be opened only after a change that can move a number. None was made, so it was deleted unread; its fingerprint stays in `sealed.sha256`.
- **Transcripts** (`runs/*/transcript.jsonl`) are the runs as recorded, with the run folder's path replaced by `.` and temporary paths by `[temp path]`. The model's thinking blocks are left out: they arrived with empty text, and the command line puts the signed-in account's email into the model's context.
- **Model use:** 30 counted runs of the command line (29 called the model; 5 start checks that call no model are not counted), 1,967,885 tokens, on a flat-rate plan; at list prices that is about $2.63.
- **Practice:** on the practice funds, which the skill was built on, 33 of 33 fees were right to the cent in the last version's three practice runs, which are kept privately. That is not a test.

**A test, not a score** (these hold by construction): every term in the file quotes the agreement word for word; the note is drafted from fixed sentences, only into `outbox/`, and its kind follows from the result; the books were unchanged in every run (`books-hashes.json`); no data server tool returns a booked fee; no server serves a row dated after the run's as-of date; every run's start event listed only the Skill tool and the build's seven tools.

**Known limits:** the run time limits are checked whenever the command line prints, not on a timer. `timeline.json` cut each run's start time to the whole second, so its seconds read about one second short; the minute is unaffected.

## What it does not do

It gives no accounting, tax or legal advice. No real fund, investor or agreement is used. It does not cover offsets, the capital part of a later investor's catch-up, interest, defaults or fund extensions. It drafts; a person sends.

## Files

- `.claude/skills/fee-signoff/SKILL.md`: the skill; `CHANGELOG.md` beside it lists every change and why.
- `servers/`: the read-only data server and the calculator.
- `check/`: the separate check and the rules it was written from.
- `funds/`, `truth/`: the practice funds, the test fund and its missing-term copy, each with its true terms.
- `runs/`: every recorded run, its files, note and transcript; `runs/fresh-1/check.json` and `timeline.json` hold every score.
- `harness/`: the run script, the scored sequence, the lock and the page data.
- `PROCEDURE.md`: the one-page procedure for a fund's team.

## Fonts

Aspekta, SIL Open Font License 1.1 (`site/fonts/OFL.txt`).
