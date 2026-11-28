# superRepo: the LiveOS agent layer

The shared operating layer for William's vaults: agent roles, their host adapters, the methods they
follow, the Coordinator that routes work between them, the Conversationalist that talks with
William, the watchdog, the ledger pilot and the publication handoff, with their tests. Started
2026-11-26 from the components finished that day in the SiyuJournal worktree
`.claude/worktrees/conversationalist`.

What this repository is not: it holds no domain content (no field folders, research cards,
pages, claim maps or ledger inventories of a vault) and no private session data
(`sessions/` is ignored). Those stay in each vault; this repository is the machinery.

## The roster

**Purpose.** The roster says who can do which kind of work, so that a request reaches a role able
to do it and the user never has to manage the hand-offs. Every role sits in exactly one of four
categories. The categories are for reading; work is still routed by capability, never by name.

| Category | What it does | Who is in it |
|---|---|---|
| **Research** | Establishes the evidence for one bounded question and says what is missing. Supervision and scoping (deciding what to ask, and of which worker) is done by whoever files the request; it is a function, not an agent. Research workers each take one scoped ticket. | `research-agent`, and two legal research workers: `law-boundary-research`, `legal-document-breakdown` |
| **Interpreter** | Works out what follows from the evidence in its domain, and when the conclusion would change. The domain is selected per topic, through the topic's profile. Available profile: corporate law. Planned specialists, not yet written: quantitative research, formal mathematics. | `interpreter` |
| **Conversationalist** | Talks with the user, decides what to raise, files every request and brings results back. Behind it the Coordinator persists, routes and recovers the work. | `conversationalist` (the one human-facing role); `coordinator` (a service: ordinary code, no model, never dispatched) |
| **Miscellaneous** | Supports the other three: writing, reviewing, housekeeping, watching and development. | `report-writer`; reviewers `rev-technical`, `rev-reader`, `rev-plain-format`, `rev-editor` (adjuncts a review run starts) and `structure-evaluator`; `vault-cleanup`; `watchdog` (a service, independent of the Coordinator); `developer` |

**One example.** A user asks who can stop a company from borrowing. Research finds the board
provision and the investor-consent clause. The Interpreter, applying the corporate-law profile,
keeps apart who may authorise the loan, whose consent the contract requires and what remedy
follows if someone goes ahead without it. The Conversationalist talks this through with the user;
when the user disputes one step it files a ticket and carries on, and the Coordinator returns the
answer to the same conversation later. When the user says "write it", the Miscellaneous roles
write the report and review it.

The machine-readable list is `workflow/roster.json`; each role's category, group and kind are
explained in `system/agents/roles.md`, and `tools/tests/test_roster.py` checks that every role is
listed exactly once.

## Supporting tools

These are tools the roles use, not roles.

| Tool | What it is | Where |
|---|---|---|
| Conversation state | The Conversationalist's durable turns, outline, tickets and workspace: a fresh session finds the current topic, decisions, pending work and next action. | `system/methods/conversationalist.md`, `tools/conversationalist.py` |
| Ticket ledger | The Coordinator's records: one ticket per request key, receipts, leases, exactly-once follow-on, delivery to the session inbox, stall guard. It is the only writer of `workflow/`. | `system/methods/coordinator.md`, `tools/coordinator.py` |
| Watchdog | Notices a dead or late Coordinator service, dead relays, interrupted jobs and overdue attempts; escalates through the Coordinator only. | `system/methods/watchdog.md`, `tools/watchdog.py` |
| Ledger and Housekeeper (pilot) | Stable ids and required-input chains for durable material; eligible / held / unresolved; verified retire and restore. Fixture-tested only. | `system/methods/ledger.md`, `tools/ledger.py` |
| Publication | A frozen brief becomes a package of sources and a deterministic HTML and PDF edition outside git. | `system/methods/publication.md`, `tools/publish.py` |
| Model check and usage accounting | Which model was asked for, which the host selected, which the provider reported; token counts per agent, child against parent, by role, stage and outcome. Local and untracked. | `system/methods/usage.md`, `tools/modelcheck.py`, `tools/usage.py` |

Start with `system/README.md`, then `system/methods/README.md`. The two designs this
implements are in `docs/design/`.

## Running it

```
python -m unittest discover -s tools/tests -p "test_*.py" -v     # 122 tests
python tools/coordinator.py status                                # the ticket ledger
python tools/conversationalist.py workspace                       # where things stand, for a session that starts cold
python tools/conversationalist.py open --session <S> --topic <topic>
python tools/watchdog.py serve --once                             # one independent tick
python tools/modelcheck.py run --host claude --model haiku        # one tiny worker: asked against reported
python tools/usage.py report                                      # what each agent used
```

Every tool takes `LIVEOS_ROOT` to point at another root (the tests use a scratch one). Runtime
state (`.local/`, which holds the usage logs and model checks), sessions (with the workspace
pointer), generated editions and audio are ignored by git.

## Where it sits against a vault

A vault (a domain repository) keeps its field folders, topics, claim maps and pages. It is an
explicit external input: registered in `config/vaults.json`, resolved by `tools/vaults.py`, never
assumed. A ticket's `scope_ref` such as `topics/<topic>/index.md` is looked up under this
repository first, then under each registered vault; role texts write a vault path as
`<vault>/...`. With no vault registered the tools and all tests still run (the ledger baseline and
the real-map tests skip and say why). `python tools/vaults.py list` shows what this machine has.
