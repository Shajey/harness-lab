# 0009: Letters-only chair and checked provenance

Date: 2026-11-30. Status: accepted. Revises part of [0007](0007-council-round-design.md): the chair no longer sees members' names.

## Context

In C2 the chair saw members' names and tagged each point [Claude] or [ChatGPT] itself. That has two weaknesses. First, the chair is usually also a member (Claude chairs and sits on the council), so it can favour its own answer or a brand. Second, the attribution is only as good as the chair's honesty: nothing checked that a member actually said what the brief credits to them. Provenance is the product's core promise ("where each contribution came from"), so it should be checked by code, not trusted.

The parallel Council build (PR #7) solved both. This decision brings its approach into the main line.

## Decision

1. **One shuffled letter key per council.** Members appear to every model, critics and chair alike, as "Member A", "Member B". The key is shuffled for each council and recorded in the trace, never sent to a model.
2. **The chair replies in a fixed JSON shape**: summary, agreements, disagreements (each member's position), options with pros, cons and sources, a recommendation, open questions, and the chair's own points kept separately. Every attributed point carries a short exact quote.
3. **The harness restores names and checks every quote** word for word (ignoring case, spacing and punctuation marks) against that member's own answer and critique. Unfound quotes are marked [NOT FOUND]; the brief ends with "Provenance: X of Y quotes found". A letter that is no member is reported.
4. **Graceful failure.** If the chair's reply is not readable JSON, the brief shows its text as written, clearly marked, so a paid council is never lost.
5. **The brief is also saved as data** (`brief.json`), the contract the browser view reads.

## Alternatives considered

- **Keep names for the chair** (C2). Simpler prompts, but self-favouritism and unchecked attribution.
- **Provider structured-output features** (JSON schema enforcement). More reliable JSON, but each provider does it differently and the chair can change provider; the tolerant parser plus fallback works for all. Can be added inside an adapter later without changing this design.
- **Fuzzy quote matching.** Would forgive small paraphrases but also let invented quotes through. Exact matching after normalisation is stricter and easy to explain.

## Consequences

- Provenance becomes measurable, so C4's evaluation can grade it (target: every quote found).
- Prompts are a little longer, and a chair may occasionally return malformed JSON; the fallback covers it and the trace records `parse_error`.
