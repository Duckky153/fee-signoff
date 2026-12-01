# Quarter-end management fee sign-off

For a fund's CFO and the fund's accountants.

## When

Each quarter, once the fund's accountants have booked the quarter's management fee, and before capital account statements go out.

## Who does what

The fund's accountants: book the fee, answer questions, and rebook if needed.

CFO: run the skill, read the file and the note, and send the note.

The skill reads the agreement and the books, and it cannot change them. Code works out each fee, compares it with the books, writes the file and drafts the note. The skill sends nothing.

## Each quarter

1. In Claude, ask: "Can I sign off this quarter's management fee for the statements?"
2. Read the file in out/: each fee with its clause, the total against the books, and what changed from last quarter.
3. The first time, and after any later close or side letter, check the terms in section 3 of the file against the agreement.
4. If every line ties, read the note in outbox/, change it if you want, and send it yourself.
5. If a line does not tie, send the question in outbox/ to the fund's accountants. When they reply or rebook, ask again.
6. If the skill stops to ask about the agreement, its question is in outbox/. Settle it with the fund's accountants before you ask again.
7. Keep the file and the sent note with the quarter's records.

## What it does not check

Whether the documents are the signed versions, cash received, the capital part of a later investor's catch-up, and anything outside the books.

## Never

The skill never books, changes or sends anything, and states each fee only from this fund's own agreement. It gives no accounting, tax or legal advice.
