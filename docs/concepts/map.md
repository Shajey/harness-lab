# Concept map (one page)

A learning aid, not a class hierarchy. Change it only when a lab note gives a reason. Each concept should point to the file that owns it; if a concept has no file, or a file holds several concepts, something is wrong.

```mermaid
flowchart LR
    U[User: CLI or web] --> K[Kernel loop]
    E[Eval runner] --> K
    K --> C[Context compiler]
    C --> P[Provider adapter]
    P --> K
    K --> G[Policy gate]
    G --> T[Tools]
    T --> S[State boundary]
    S --> M[(Memory)]
    S --> CAL[(Calendar)]
    U --> CO[Council]
    CO --> CM[call_model]
    CM --> P
    CM --> B
    CM --> TR
    CO --> S
    S --> DL[(Decision log)]
    K --> B[Budget ledger]
    K --> TR[(Trace)]
    G --> TR
    S --> TR
```

| Concept | Question it answers | Owner file | Increment |
| --- | --- | --- | --- |
| Model catalogue | Which model, at what price? | `config/models.toml`, `src/harness/config.py` | 0 |
| Kernel loop | What happens in one turn, in what order? | `src/harness/kernel.py` | 1 |
| Provider adapter | How does our message format become an API call? | `src/harness/providers/` | 1 |
| Trace | What exactly happened, and what did it cost? | `src/harness/trace.py` | 1 |
| Clock | What time does the harness think it is? | `src/harness/clock.py` | 1 |
| Tools | What can the agent do in the world? | `src/harness/tools/` | 2 |
| State boundary | How do changes to the world happen safely and visibly? | `src/harness/state.py` | 2 |
| Policy gate | What is the agent allowed to do, and who confirms it? | `src/harness/gate.py` | 2 |
| Budget ledger | Can we afford this call? | `src/harness/budget.py` | 2 |
| Memory | What does the harness know about the user, and since when? | `src/harness/memory.py` | 3 |
| Context compiler | What does the model see on this call, and why? | `src/harness/context.py` | 3 |
| Shared model call | How does any capability call a model with budget and trace? | `src/harness/calls.py` | 4 |
| Council | How do several models advise, and how does Shajey decide? | `src/harness/council/` | 4 |
| Provenance check | Did each member really say what the synthesis claims? | `src/harness/council/synthesis.py` | 4 |
| Decision log | What has Shajey decided, when, why, and from whom? | `src/harness/council/decisions.py` | 4 |
| Scenarios and graders | Did it work, judged by state rather than words? | `evals/` | later |
