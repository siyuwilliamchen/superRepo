# The discovery and correction loop

LIFE-004, minimum prototype. Built 2026-11-30 on the Interpreter (`system/agents/interpreter.md`),
the claim map (`tools/claimmap.py`), research tickets (`system/methods/coordinator.md`) and the
Conversationalist (`system/methods/conversationalist.md`).
Code: `tools/discovery.py`. Tests: `tools/tests/test_discovery.py` (30 tests).
Runnable evidence: `python tools/discovery_demo.py`; its transcript of 2026-11-30 is
`docs/evidence/LIFE-004-discovery-loop-run.txt`.

**Source.** The 2026-11-28 bilingual research record *From Artificial Intelligence to Cognitive
Systems*. Its LIFE-004 entry (page 9): "Minimum prototype. Pending. Deliverable: executable loop
for unknown detection, structural inference, counterexample retrieval and framework revision,
with human approval." Pages 5-8 describe proposing a reusable rule, predicting, seeking new
evidence, and revising at the appropriate level. This text was supplied by William in the
assignment; the PDF itself was not read by the builder.

## The rule

The model that plays the Interpreter supplies every sentence. `tools/discovery.py` is ordinary
code around it: it keeps the steps in order, shows what is still unknown, refuses the shortcuts
below, and writes the result where the other roles already look. It makes no model call and
fetches nothing.

## The trace: seven slots

One observation, one trace, at `topics/<topic>/discovery/D-NN.json`.

| # | Slot | Command | The source's word for it |
|---|---|---|---|
| 1 | The observation, with where it was seen and its evidence tag | `open` | unknown detection |
| 2 | What decision or outcome it is supposed to predict | `open` | |
| 3 | The reusable rule and the hidden assumption that carries the observation to the prediction | `infer` | structural inference |
| 4 | The strongest plausible rival | `rival` | |
| 5 | A case where the rule and the rival predict different things | `rival` | |
| 6 | One bounded evidence request, answered by Research | `request`, `filed`, `evidence` | counterexample retrieval |
| 7 | What survives and what changes, and at which level | `resolve`, `propose`, `apply-decision` | framework revision, with human approval |

`unknowns` lists every slot, framing question and condition that has no answer yet. `open` also
asks whether an adopted rule already covers the observation (`--coverage covered --covered-by
FR-01` closes the trace at once: no loop is needed) or is contradicted by it (`--coverage
contradicts`, which leads to a `revise-rule` proposal).

## General mode

No profile is needed. A topic index with a governing question is the only requirement, so the
loop works in a field the system has never seen. The claim map it writes names its profile as
`general (no domain profile)`.

## What the tool refuses

| Shortcut | What happens |
|---|---|
| A rival whose prediction matches the rule's | Refused: the case cannot tell them apart |
| An evidence request with no bound or no done-when test | Refused |
| Evidence typed in by the Interpreter | Impossible: `evidence` reads the result from a **research** ticket the ledger shows completed or failed. A ticket of another kind, with another question, or still queued is refused |
| Declaring a survivor when the evidence does not tell the readings apart | Refused. The only resolution is `unresolved`: both readings stay open, the claim map keeps the rival `open`, the request is carried, and nothing can be proposed |
| `rule-survives` on evidence read for the rival (and the reverse) | Refused |
| A framework change without William's decision | Refused: `apply-decision` needs the decision record |
| The partner's turn used as approval | Refused by `conversationalist.py decide` |
| A decision applied to a proposal edited after William saw it | Refused: the decision carries a digest of the proposal |
| A proposal against a framework that has since moved | Marked stale; propose again and ask again |

## Retrieval is Research's

`request` prints the `conversationalist.py ask --kind research` command. The Conversationalist
files it; the Coordinator issues the receipt; `filed` records the receipt in the trace; a research
worker returns the result; `evidence` copies the summary, sources, uncertainty and output revision
from the ledger and adds only the Interpreter's reading: `rule`, `rival`, `both-scoped`,
`against-both` or `neither`. A search that failed, or found nothing inside the bound, reads
`neither`.

## Revising at the appropriate level

| Level | What changes | Who decides |
|---|---|---|
| `case` | The conclusion about this observation, in the claim map | The Interpreter, as before |
| `rule` | A reusable rule of the topic's framework: added, revised or retired | William |
| `distinction` | Something the topic must keep apart from now on | William |
| `question` | The governing question | William, through `conversationalist.py revise-question`; the trace only records the recommendation |

A proposal must match a change the resolution names at that level. The framework is
`topics/<topic>/framework/framework-r<N>.json`. Revision 0 is "nothing adopted" and has no file.
Every later revision carries the approval that made it: session, decision id, William's turn, his
words, and the digest of the proposal he was shown. Earlier revisions are kept.

## Human approval

```
python tools/discovery.py propose --topic <t> D-01 --op add-rule --statement "..." --scope "..." --changes-if "..."
python tools/conversationalist.py open --session <S>            # framework_proposals lists it, with the words to put to William
python tools/conversationalist.py decide --session <S> --turn <William's turn> --proposal <t>/D-01/P-1 --verdict approve|reject --reason "..."
python tools/discovery.py apply-decision --topic <t> D-01 --session <S> --decision DC-1
```

`decide` writes `sessions/<S>/decisions.jsonl` and nothing else. `apply-decision` checks that the
decision names this proposal and this version of it, and that the turn was spoken by William. On
`approve` it writes the next framework revision. On `reject` it writes nothing to the framework;
the proposal, its evidence and William's reason stay in the trace, and the case-level reading in
the claim map stands.

What this does and does not establish: the record ties an approval to a turn stored with
`speaker: william`. Whoever runs the Conversationalist tool writes that turn. The tool cannot
prove a human typed it; it makes a forged approval a durable, attributable record.

## Into the claim map

`emit-map` writes the next `claims/map-r<N>.json`: the rule and the rival as two important claims
joined by `competes with`, one rival entry (open, or settled with the reading it settled for), one
gap per condition still unknown or only assumed, and the unanswered request under `requests`. The
ids are kept from round to round. `claimmap.py` gained one claim status, `refuted`, for a reading
kept on record after the evidence went against it. The Conversationalist's `open` shows the open
rival and the important claims as before.

## Profiles

A profile (`system/profiles/<id>.json`) holds questions and distinctions, never facts. It adds:

- **framing questions** that must be answered (`frame`) before any rule is proposed;
- **layers**: the observation and the prediction must each name one;
- **bridges**: the conditions between two layers. When the observation and the prediction sit on
  different layers, each condition on the way is unknown until it is assumed in so many words
  (`infer --assume`, which then shows in the map as a gap), answered by evidence
  (`evidence --answers`), or named in the evidence request (`request --covers`). A request that
  leaves one out is refused.

### AI competition (`ai-competition`), the first profile

Framing: what competition, for whom, over what time horizon.

| Layer | Measures | Does not establish |
|---|---|---|
| Frontier training | Who can train the next largest model | That the model is better at a given job |
| Capability | What a released model does on a stated test, and when | What a successful job costs, or whether a buyer can get access |
| Deployment economics | What one successful job costs a stated buyer once quality and latency are cleared | That buyers actually move |
| Adoption | What buyers run in production | Which model is more capable |

Bridge conditions from capability to adoption: quality threshold, latency threshold, retries
(cost per successful job), access, switching.

### The worked case (hypothetical)

`system/methods/examples/deployment-case.json`; every figure is invented. Run it with
`python tools/discovery.py case --file system/methods/examples/deployment-case.json`.

Model A reaches the benchmark on day 0. Model B reaches it on day 75 and is available on day 90.
The buyer needs 97% of jobs done inside 45 seconds, 2,000 jobs a day; a failed job costs 2.00.

| | A | B |
|---|---|---|
| Price per attempt | 0.50 | 0.15 |
| Chance one attempt succeeds | 92% | 80% |
| Attempts that fit the latency budget | 3 | 3 (its retry limit is 4; the budget caps it) |
| Jobs that succeed | 99.95% | 99.2% |
| **Cost per successful job** | **0.5445** | **0.2036** |

Cost per successful job = (price × average attempts + chance of failure × cost of a failed job) ÷
chance of success, with attempts made one after another inside the latency budget.

The buyer is on A, locked until day 120; moving to B costs 60,000 once and saves 681.75 a day,
so it is repaid after 88 days.

| Horizon | Best plan | "First to the benchmark wins" |
|---|---|---|
| 90 days | Stay on A (B is not usable yet) | agrees |
| 180 days | Stay on A (60 days after the lock do not repay switching) | agrees |
| 365 days | Switch to B on day 120 | predicts the wrong model |

With a 25-second latency budget B gets one attempt, succeeds 80% of the time, misses the quality
requirement, and A wins at every horizon. The answer depends on which competition, for which
buyer, over which horizon. That is what the profile makes the Interpreter ask first.

## Where things live

| Path | Written by | In this repository? |
|---|---|---|
| `tools/discovery.py`, `tools/discovery_demo.py`, `system/profiles/`, `system/methods/examples/` | developer | yes |
| `topics/<topic>/discovery/D-NN.json`, `topics/<topic>/framework/framework-r<N>.json`, `topics/<topic>/claims/map-r<N>.json` | the Interpreter, through `tools/discovery.py` | no: domain content, in the vault that owns the topic |
| `sessions/<S>/decisions.jsonl` | the Conversationalist, through `decide` | no: `sessions/` is ignored |
| `workflow/` | the Coordinator only | yes |

## Limits of the prototype

- The tool checks structure, not truth. It cannot tell whether the rival is really the strongest
  one, or whether a result was read fairly; it makes each of those a named line a reviewer can
  challenge.
- "Strongest plausible rival" and the reading of evidence are the Interpreter model's judgment.
  No model has run this loop on a real topic yet: the demonstration and the tests script the
  Interpreter's sentences, the research results and William's turns.
- A research ticket filed with `--after-success interpret` hands its answer to the follow-on
  ticket; `evidence` reads the research ticket's own result, which is where the retrieval is.
- One profile exists. The AI competition bridges are a first list; the worked case's own surviving
  objection is that compliance and integration risk are missing from it.
- Unknown detection sees only what is declared: empty slots, unanswered framing questions,
  unbridged layers, and what the Interpreter names with `--unknown`. It does not read the evidence.
