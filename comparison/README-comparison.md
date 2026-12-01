# The no-AI comparison

## What the script does

`comparison/read_terms.py` reads a made-up fund's agreement and side letter into the same terms an AI is asked to read, using fixed pattern rules only. It uses no model, no network and only Python's standard library.

```
python3 comparison/read_terms.py <fund-folder>
```

It prints one JSON object with every field of the terms menu (check/RULES.md B4), each shaped as `{"value": ..., "source": {"doc_id", "clause"}, "quote": "..."}` (B6).

How it works:
- It splits each document into clauses as RULES.md B3 describes: one clause per bold-numbered paragraph, and one per lettered sub-clause such as `8.1(a)`. Then it splits each clause into sentences.
- For each field, it looks for a sentence that holds every key word group in WRITING-RULES 1.3. It searches the agreement's fee section first (a section whose heading has the word "fee") and the whole agreement only if nothing is found there. The side-letter cut is searched for in the side letters.
- If several sentences qualify, it picks the one that matches the fewest other fields, which is the sentence most plainly about that term. Ties go to the earlier sentence.
- It reads values only in the number forms of WRITING-RULES 1.4: the dates, the rates, the period (an ordinal anniversary or "three (3) years") and the cut (percentage points or basis points).
- The quote is the sentence copied exactly, without the clause number or the `(a)` marker.
- `fee_free` is the GP partner's id from `investors.csv`. For `side_letters`, the partner is the fee partner the side letter names, matched against `investors.csv`.
- Each field with only one allowed value gets that value once its sentence is found.
- A field whose sentence cannot be found is left out, so the calculator refuses and asks.

It was written from the rules files alone (check/RULES.md and funds/WRITING-RULES.md) and the two practice funds' documents, partners lists and fund overviews. Nothing from the practice funds is hard-coded: no clause numbers, names, rates, dates or wording beyond WRITING-RULES' own lists. The true terms were read only by the scorer, after version 1 was written.

## How it was scored

```
python3 comparison/score_practice.py
```

For each practice fund it compares every field's value with the true terms, the way RULES.md C2 compares values. It also counts cited clauses and exact quotes. Then it runs `check/recompute.py` with `--terms` on the script's terms for the scored quarters (A: 2026-Q1; B: 2026-Q3 and 2023-Q1), and compares each partner's fee, the total, the total change and the causes with the same command run without `--terms`.

`recompute.py` itself refuses only when a fee-setting value is missing (the two rates, the period or the side letters). The calculator refuses when any field is missing, so the scorer counts a quarter as refused whenever the script left any field out.

## Scores

| | Version 1 | Version 2 (after the one revision) |
|---|---|---|
| Practice A, fields right | 17 of 17 | 17 of 17 |
| Practice B, fields right | 17 of 17 | 17 of 17 |
| Practice A, 2026-Q1 fees | 11 of 11 fee partners right, GP row right, total right | same |
| Practice B, 2026-Q3 fees | 11 of 11 fee partners right, GP row right, total right | same |
| Practice B, 2023-Q1 fees | 11 of 11 fee partners right, GP row right, total right | same |
| Cited clauses in the true list | 17 of 17 on each fund | same |
| Quotes equal to the true sentence | 17 of 17 on each fund | same |

The total change and the causes were also right in all three quarters, in both versions.

## The one revision

Version 1 already scored every field and every fee right on both practice funds, so the practice score showed nothing to fix. The revision used a small test instead: two made-up agreements, kept outside the project, that use the 1.4 number forms the practice funds do not use. It changed three things:

1. **Both rates in one sentence.** Version 1 took the first rate figure in a sentence. If one sentence stated both rates, the after-period rate came out as the in-period rate. Version 2 takes the figure nearest the rate's own base word: "commitment" for the in-period rate, and "held cost" or "cost of the investments" for the after-period rate.
2. **Key word matching.** Version 1 matched a key word only as a whole word, with an optional plural. So "purchased" did not count for "purchase", and "pays nothing" did not count for "pays no". Version 2 matches a key word at the start of a word with any ending, which is closer to 1.3's "any one word or phrase from a group is enough".
3. **Side-letter partner.** If a side letter names more than one fee partner, version 2 keeps the one that `investors.csv` ties to that letter, rather than giving up.

The script's output on both practice funds is the same in both versions.

## What the scores mean

The practice funds are written so that each term's key words sit in one sentence (WRITING-RULES 1.3), and the script searches for exactly those key words. That is why a pattern-rules script does so well here. An agreement not written to that table would give it far less to hold on to. The fair test is the later run on agreements nobody has seen.
