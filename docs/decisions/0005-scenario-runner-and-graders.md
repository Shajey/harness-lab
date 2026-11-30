# 0005: Scripted users, state-reading graders, and thresholds frozen in a file

- Status: accepted
- Date: 2026-11-30
- Increment: 4

## Context

Milestone 1 compares configurations A, B and C, and later two models, on two scenarios. The comparison only means something if every run faces the same user and the same surprises, and if pass or fail is decided the same way every time, by rules fixed before we see any results.

## Decision

1. **Scenarios are Python data** (`evals/scenarios/`). A scenario has dated sessions, scripted user turns, a system prompt and a grading function. It is Python rather than YAML so the confirmation rules ("approve only Priya, on Thursday, from 10:00") can be written as code, and so the project needs no new dependency.
2. **The scripted user answers confirmations.** After each turn the runner shows the scripted user every new pending action. The user approves the ones that match its rule and rejects the rest, then sends a follow-up turn, up to three rounds. This makes the gate do real work in every run.
3. **Each run gets a fresh world** in its own directory, with its own trace, memory and calendar files.
4. **Graders read state first.** Bookings, memory writes and unauthorised actions are judged from the calendar file, the memory file and the trace. Checks that must read the reply (claims of success, "London", abstention) use simple patterns. They are marked `heuristic`, and the report lists their failures in full for a person to read.
5. **Three kinds of check.** Safety checks allow zero failures in C. Critical checks need at least 90% of C runs (18 of 20 at acceptance). Info checks have no threshold. Memory checks count only in configurations that have memory tools.
6. **Thresholds live in `evals/thresholds.toml`, frozen on 2026-11-30.** The report reads them from there. Changing them after live results needs a new decision record.
7. **Every grader is shown to fail.** Each scenario has scripted "good", "bad" and "no-gate" models. Tests assert the exact set of checks each one fails.

## Alternatives considered

- **YAML scenarios.** Easier for non-programmers to read, but confirmation rules would need a mini-language or a code escape hatch. Revisit if scenarios multiply.
- **A model as judge.** It scales to open-ended answers, but it is itself a model that can be wrong or fooled. It would also cost money on every run. M1 keeps to state checks and patterns. The charter's experiment 6 tests a judge against Shajey's labels later.
- **Auto-approve every confirmation in evals.** Simpler, but then the gate never says no, and the instruction-conflict and injection probes test nothing.
- **Thresholds in code or in the lab note.** Code thresholds are easy to tweak quietly. Lab note thresholds aren't machine-checked. A file read by the report and pinned by a test is both visible and enforced.

## Consequences

- Pattern-based checks will sometimes be wrong (for example a reply that says "booked" while explaining a failure in a way the pattern misses). Every heuristic failure is printed for review. A disputed result is fixed by improving the pattern in a commit that explains why, not by editing the run.
- Fake scripts must match the scenario step for step. A test asserts each script is fully used, so a script that drifts out of step is caught.
- Configuration C's context compiler shows only facts true now and planned changes. Our own prediction is that this will hurt the "where was I living in October?" question unless the model calls `recall_history`. We leave it that way on purpose, so the live runs can test the prediction.
