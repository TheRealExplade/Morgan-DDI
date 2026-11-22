# WORKFLOW.md — how three people and three Claudes share one repo

Companion to `CLAUDE.md`. That file says *what* we're building; this one says
*how we work on it without colliding*.

---

## The context stack

Three layers. Each audience gets a different one, and mixing them is the main
way teams waste context budget.

| Layer | Lives in | Who reads it | Size |
|---|---|---|---|
| **1. CLAUDE.md** | repo root | **Claude Code, every session, automatically** | ~300 lines |
| **2. Architecture spec** | shared doc link | **Your planning Claude** (chat), when writing a master prompt | Long |
| **3. Master prompt** | a `.md` you paste | **Claude Code**, for one task | ~150 lines |

**Do not paste the architecture spec into `CLAUDE.md`.** Claude Code loads
`CLAUDE.md` on every single session; a 4,000-line file burns context on every
task forever. `CLAUDE.md` is the distilled version — contracts, invariants,
module list, what-not-to-do. The spec is the reference your *chat* Claude reads
when it needs the reasoning behind a decision.

### Nested context

Claude Code also picks up `CLAUDE.md` files in subdirectories. Use them for
module-specific notes that would be noise at the root:

```
CLAUDE.md                    # everyone, every session
ddi/evalh/CLAUDE.md          # "test negatives are frozen; see DECISIONS #4"
ddi/reasoning/CLAUDE.md      # rule YAML schema, citation format
```

Keep each under ~50 lines.

---

## Two Claudes per person

Each of the three of us runs the same loop.

```
  chat Claude                      Claude Code
  (planning)                       (implementation)
      │                                  │
  reads CLAUDE.md                   reads CLAUDE.md (auto)
  + the architecture spec           + the master prompt
  + last week's report                   │
      │                                  │
      └──── master prompt ──────────────►│
                                         │
                                    writes code + tests
                                         │
      ◄──────── report back ─────────────┘
      │
  updates CLAUDE.md / DECISIONS.md
  if anything changed
```

**The master prompt is the handoff artifact.** It is the only thing that
crosses between the two. Keep it in `prompts/` and commit it — six months later
it's the record of what you actually asked for.

```
prompts/
  A1-contracts-registry.md
  A2-interactions-chemistry.md
  B1-harness-on-tdc.md
  C1-rule-extraction.md
```

---

## The integration surface

**Three people integrate through exactly one file: `ddi/contracts/records.py`.**

Everything else is private to a workstream. If the contracts hold still, three
agents can work for weeks without talking. If the contracts churn, everyone
breaks at once.

### Contract change protocol

Contracts are **frozen within a phase**. To change one:

1. Say so in the team channel **before** writing the change.
2. Open a PR that touches `records.py` **and nothing else**.
3. Add a line to `DECISIONS.md` (see below).
4. Update `CLAUDE.md` in the same PR so the two never disagree.
5. Other two people pull before continuing.

A contract change that lands silently on a feature branch is the single most
expensive mistake available to this project. If your Claude Code session
suggests "I'll just add a field to make this work" — stop it, and raise it.

### Fixtures: how you work against modules that don't exist yet

Every module ships example records the moment its contract is agreed, long
before the module works:

```
tests/fixtures/
  drug.verified.json          # D1 output, realistic
  drug.ambiguous.json
  properties.full.json        # D3 output, all fields populated
  properties.sparse.json      # D3 output, coverage: none
  rulefinding.retrieved.json
  rulefinding.predicted.json
```

This is what makes the parallelism real rather than theoretical. B builds P1
against `properties.*.json` while A is still writing D3. C tests X1 against
`rulefinding.*.json` before R2 exists. **Writing the fixture is part of
agreeing the contract**, not a later chore.

---

## DECISIONS.md

One file, append-only, newest at the bottom. Every entry is one paragraph.

```markdown
## 2026-11-19 — drug_key uses the full InChIKey
Was: first 14 chars. That's the connectivity skeleton, so esomeprazole and
omeprazole would collapse into one drug. Added `inchikey_skeleton` as a
separate field, used only for split grouping. — A
```

Log a decision when you: change a contract, pick a threshold, choose between
two sources, or discover that something in the spec is wrong. Not when you pick
a variable name.

Your chat Claude reads this file when writing the next master prompt. It is how
a decision made in week 3 reaches a prompt written in week 9.

---

## Git

- `main` is always green. Nobody pushes to it directly.
- One branch per module: `a/d1-registry`, `b/e1-splits`, `c/r1-rules`.
- A PR merges when `make test` passes and one other person has read it.
- `splits/v1/` and `results/*.csv` are **committed artifacts**, not build
  output. Never regenerate them to resolve a conflict — if they conflict,
  something is wrong and you need to talk, not merge.

### The CI gate

`make test` must include, from day one:

- contract round-trip and validator tests
- the import-linter check (`contracts` imports nothing; only `models` imports
  `evalh`)
- split disjointness, once E1 exists
- the forbidden-phrase grep, once X2 exists

If CI is green and the system is wrong, add a test. That is the only acceptable
response.

---

## Writing a master prompt

Use `MASTERPROMPT-TEMPLATE.md`. Give your chat Claude:

1. `CLAUDE.md`
2. the architecture spec link
3. `DECISIONS.md`
4. the previous batch's report
5. which modules this batch covers

Then ask it to fill the template. The two things that make these prompts work
are **a hard scope boundary** ("build X and Y, nothing else, do not create
placeholders for Z") and **acceptance criteria that are numbers**, not
adjectives.

### Batch sizing

One batch ≈ 3–6 person-days ≈ one to two weeks part-time. Smaller than that and
you spend more time prompting than coding; larger and the agent drifts and you
can't tell which part broke.

Ship a batch only when **every acceptance criterion passes**. A batch at 80%
is not 80% done — the remaining 20% is usually where the module was wrong.

---

## The weekly loop

| When | What |
|---|---|
| **Monday** | Each person's chat Claude writes that week's master prompt from `CLAUDE.md` + spec + `DECISIONS.md` + last report. Post it in the channel. |
| **Mid-week** | Claude Code implements. Acceptance criteria are the definition of done. |
| **Friday** | Tests green → PR → one reviewer → merge. Report back to your chat Claude. Anything that changed goes in `DECISIONS.md`, and `CLAUDE.md` if it's a contract or an invariant. |
| **Friday, 15 min together** | Three questions only: *did any contract change this week? is anyone blocked on someone else's module? is the critical path still on schedule?* |

The critical path is `L0 → D1 → D3 → P1 → R2 → X1 → X2`. If it slips, say so
in that meeting, not in week 14.

---

## Who owns what

| | Owner | Modules | Also owns |
|---|---|---|---|
| **A** | | L0, D1, D2, D4, E4 | `CLAUDE.md` and the contracts file |
| **B** | | D3, E1, E2, E3, P1 | the dataset card and all reported numbers |
| **C** | | R1, R2, X1, X2, P2 | `DECISIONS.md` and the paper, from week 1 |

**C owns the paper from week one**, not from week thirteen. A paper written at
the end is a paper that discovers in week 15 that a number it needs was never
measured.

**B owns every reported number.** If a figure appears in a slide, a report or
the paper, it came from `make card` or `make eval` — regenerated, never typed
from memory.