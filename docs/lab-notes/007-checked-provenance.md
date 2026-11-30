# Lab note 007 (C4, part 1): Checked provenance

- Date: 2026-11-30
- Increment: C4 (first half: provenance; the evaluation of ten real councils follows)
- Cost: $0
- Decision record: [0009](../decisions/0009-letters-only-chair-and-checked-provenance.md)

## What changed for you

The decision brief now ends with a line such as `Provenance: 7 of 8 quotes found word for word in the member's own text.` Each point in the brief carries the quote that supports it, and any quote the harness could not find is marked **[NOT FOUND]**. The chair's own points sit in their own section. A `brief.json` next to `brief.md` holds the same brief as data for the browser view.

## How it flows

```mermaid
flowchart TD
    Q[Question + context] --> B[One brief]
    B --> M1[Claude answers] & M2[ChatGPT answers]
    K["Secret key, shuffled per council: A = ChatGPT, B = Claude"]
    M1 & M2 --> C[Critiques: each sees the other as 'Member A/B']
    C --> CH["Chair sees letters only; replies in JSON with quotes"]
    K --> P
    CH --> P["Harness: letters back to names, check each quote against that member's text"]
    P --> BR["brief.md + brief.json, ending with 'Provenance: X of Y'"]
```

## Architecture walkthrough

- **Why letters for the chair too.** The chair is a model, and usually also a member. Hiding names stops it favouring itself or a brand, and moves attribution from the model's say-so to the harness's own record.
- **Why the harness checks quotes.** A model can misattribute or invent. A quote is either in that member's text or it is not, which code can check cheaply and exactly. This is the "trust, but verify" pattern: models generate, code verifies.
- **Why the key is shuffled.** If Claude were always "Member A", a model could learn the pattern across councils. Shuffling keeps the letter meaningless.
- **Failure handling.** If the chair's JSON is unreadable, you still get its text, marked as unchecked. A paid council is never thrown away.

## Experiment

Watch the check catch an invented quote, offline:

```bash
uv run pytest tests/test_council_provenance.py -v
```

`test_invented_and_misattributed_quotes_are_flagged` gives the checker a made-up quote and a quote that is real but belongs to the other member. Both score as not found (0 of 2). Then, after your first live council tonight, open its `brief.md` and look at the provenance line: that is the real chair's accuracy.

## Predicted versus seen

| | Predicted | Seen |
| --- | --- | --- |
| Stand-in council provenance | 4 of 4 | 4 of 4 |
| Invented or misattributed quote | flagged | flagged (test) |
| Letter "A" is the same member every time | no | no: across 8 seeds both members were "A" (test) |
| Real chair's provenance on a live council | 90% or more of quotes found | to be filled in after the first live run |
