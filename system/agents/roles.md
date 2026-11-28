# Agent roles

A role is a responsibility, not a model or a tool. The active user request and
host permissions determine which actions are actually allowed.

The machine-readable list is [`workflow/roster.json`](../../workflow/roster.json). This page
explains it. `tools/tests/test_roster.py` fails when the two disagree, when a role sits in no
category or in two, or when a category changes what the Coordinator routes.

## The four categories

Every role sits in exactly one of four categories. A category is for reading and finding; it
never routes work. The Coordinator still routes a ticket by capability (`research`, `interpret`,
`write`, `diagnose`, `build`) and scope, never by name or category.

Each role also has one **kind**, which says whether work can be sent to it:

| Kind | What it is | Can the Coordinator dispatch it? |
|---|---|---|
| agent | A model-run role with canonical role text that advertises a capability | Yes: tickets of that capability |
| human-facing | The model-run role that talks with the user and files requests | No: it asks, it never claims |
| service | Ordinary code with no model call, run as a process | No |
| adjunct | A model-run role with canonical role text that a method starts inside another run | No: no ticket kind reaches it |

### Research

Establish the evidence that can settle one bounded question, and say what is still missing.

Research has two layers, and only one of them is a roster role:

- **Supervision and scoping** decides what is asked. It turns a question into bounded research
  tickets (the question, the competing explanations, the evidence that would tell them apart,
  the done-when test), chooses between the general worker and a specialist, keeps waves small
  and checks what comes back. It is a function, not a dispatchable agent: no role text exists for
  a research supervisor. Whoever files the ticket does it: the Conversationalist in a
  conversation, or the session that runs a batch of research cards.
- **Research workers** each take one scoped ticket and return findings with tagged evidence and
  a source manifest. The two legal workers are research workers with a specialism, not a
  category of their own: all three advertise `research`, and each specialist falls back to the
  general worker.

| Role | Kind | Takes | Returns |
|---|---|---|---|
| `research-agent` | agent | One research ticket | [Findings file and source manifest](research-agent.md) |
| `law-boundary-research` | agent | A ticket naming one rule or regime | [Boundary card](law-boundary-research.md) with enforcement and workarounds |
| `legal-document-breakdown` | agent | A ticket naming one document | [Six-layer breakdown card](legal-document-breakdown.md) |

### Interpreter

Work out what follows from gathered evidence in its domain, and under which conditions the
conclusion changes.

| Role | Kind | Takes | Returns |
|---|---|---|---|
| `interpreter` | agent | An interpret ticket, with the evidence already gathered | [Claim map](interpreter.md): conclusions, relationships, rival readings, boundaries |

**Domain selection.** There is one Interpreter and it is selected per topic, not per agent. A
topic names its domain in its profile, `topics/<topic>/profile.md`, which lists what that domain
must keep apart. The Interpreter records the domain and the profile in the first fields of every
claim map and stops when the topic has no profile. A compound question with two domains gets one
explicit question per domain.

| Status | Domain | What it keeps apart |
|---|---|---|
| Available | corporate-law | Formal authority, practical ability to act or block, who can enforce, the remedy, what observed enforcement establishes. Profile written and applied 2026-11-26; a profile is a topic file in the vault that owns the topic, and this repository ships none. |
| Planned | quantitative-research | What was known at decision time, how the signal was built, which assumptions drove the test, whether costs or another sample change the result. No profile written. |
| Planned | formal-mathematics | The exact statement, hypotheses, dependencies and proof status. No profile written. |

A planned specialist is a domain named in the design
(`docs/design/LiveOS_Research_Conversation_Spec.md`, section 3) for which nothing has been
written. It is not a role, has no adapter and cannot be dispatched.

### Conversationalist

Carry the conversation with the user and move every request and result between roles.

| Role | Kind | Takes | Returns |
|---|---|---|---|
| `conversationalist` | human-facing | The user's turns, the Interpreter's map, delivered results | [Durable turns, working outline, tickets, frozen writing brief](conversationalist.md) |
| `coordinator` | service | Submit, claim, progress, complete and fail calls; the clock | [Tickets, receipts, lifecycle events, leases, delivery](../methods/coordinator.md) |

The Conversationalist is the one role that talks with the user. The Coordinator is listed beside
it because it is the durable half of the same job, and it is a **service, not an agent**:
`tools/coordinator.py` is ordinary code, makes no model call, is the only writer of `workflow/`,
and never claims a ticket. Nothing can be dispatched to it.

### Miscellaneous

Everything that supports the three categories above: writing the result up, reviewing it, keeping
the store clean, watching the machinery and building it.

| Role | Group | Kind | Takes | Returns |
|---|---|---|---|---|
| `report-writer` | Writing | agent | A frozen writing brief | [Publication sources](report-writer.md) that build to HTML and PDF |
| `rev-technical` | Reviewing | adjunct | The fleet brief for one article | [`technical.md`](rev-technical.md): ranked structural list |
| `rev-reader` | Reviewing | adjunct | Only the boxed core path, then its own synopsis and the technical review | [`reader-blind.md`, `reader-compare.md`](rev-reader.md) |
| `rev-plain-format` | Reviewing | adjunct | The fleet brief for one article | [`plain-format.md`](rev-plain-format.md) with exact fixes |
| `rev-editor` | Reviewing | adjunct | The brief and the reviewers' reports | [Edited content, rebuilt pages, decision log](rev-editor.md) |
| `structure-evaluator` | Reviewing | agent | A diagnose ticket naming a handoff to verify | [Pass, fail or unverified verdict](evaluator.md) |
| `vault-cleanup` | Housekeeping | agent | A diagnose ticket | [Cleanup proposal](vault-cleanup.md); applies only approved groups |
| `watchdog` | Watchdog | service | The heartbeats and leases on disk | [Reconcile runs, one diagnose ticket per overdue attempt](../methods/watchdog.md) |
| `developer` | Development | agent | A build ticket | Code, tests, canonical definitions and [a handoff](../coordination.md) |

The four `rev-*` roles are adjuncts of the [revision fleet](../methods/revision-fleet.md): the
session that runs the fleet starts them in waves, and no ticket kind reaches them. The watchdog
is a service like the Coordinator, and independent of it. The group "other supporting roles" is
empty today.

## Responsibility names in handoffs

Older handoffs and worker profiles name a responsibility instead of a roster role. Each maps to
one place above.

| Name | Responsibility | Where it sits now | Default write scope |
|---|---|---|---|
| Researcher | Inspect evidence, test competing explanations, propose findings | Research, the workers | Assigned new research entries and own handoff |
| Integrator | Reconcile findings, preserve disagreements, update shared cards | Miscellaneous, other supporting. A responsibility an assigned worker holds for one task ([coordination](../coordination.md)); no role text, no roster entry | Explicitly assigned cards, module state, decisions |
| Reviewer, Reviser, Editor | Check support, scope, contradictions and reproducibility; read an article for one purpose; apply the advice | Miscellaneous, reviewing: the `rev-*` roles | Review files in the run folder; the editor also owns the article's content files |
| Structure-use evaluator | Evaluate actual memory, skill and evidence use from traces and task results | Miscellaneous, reviewing: `structure-evaluator` | Assigned evaluation records and own handoff |
| Maintainer | Maintain routing, indexes, builds and storage conventions | Miscellaneous, development: `developer` | Assigned system and tool files and own handoff |

One worker may hold several roles for an authorized task. Separate worker IDs are
required for concurrent instances. Ownership is recorded in a worker profile
under `system/agents/instances/` or its task handoff. Avoid a global registry that
every worker must rewrite whenever it starts.

To add a role: write its canonical text, add one roster entry with its category, group and kind,
add one row to the matching table above, then one adapter per host
([skills and adapters](../skills/README.md)).
