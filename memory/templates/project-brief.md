# Project brief format (`project-brief/1`)

This file is the format, not a brief. The brief is private: copy the block at the end to
`sessions/project-reentry.md` (a folder git ignores) and fill it in there. Never fill it in here;
everything under `memory/` is tracked and readable by every reader of the repository. The
procedure that reads and writes the brief is [`system/methods/new-chat.md`](../../system/methods/new-chat.md).

One brief per checkout. It covers the whole project, across topics, tickets, pull requests and
workers. It is what the next chat reads first, so it must stand on its own after an abrupt end.

## Rules

| Rule | Why |
|---|---|
| The headings below, in this order, always all present. Under a heading with nothing to record write `none`; where it was not looked at write `not checked`. | A reader on any host finds the same part in the same place, and "nothing" is never confused with "unknown". |
| About 60 lines at most, one line per item. Detail goes in a linked note. An item that is finished and has been told to the user is removed. | The brief is read at the start of every chat; it must stay cheap to read. |
| Every item carries its date and where it comes from: a decision id and session (`D-3` in `S-...`), a ticket id (`T-0012`), a pull request number, or `user, this chat`. | A later chat can check the item instead of trusting it. |
| Approved decisions and proposals stay under separate headings. A proposal moves only on the user's word. A decision that replaces another names the one it replaces. | A suggestion made by a chat is never read back later as the user's decision. |
| Outstanding work is named by reference only, with one last-known state, its date, and how it was known: `seen live`, `reported`, or `from the ledger`. No ticket text, result text or event history. | The ticket ledger (`workflow/`) is the record; the brief points into it and is re-checked against it at every start. |
| Paths inside the checkout are relative. Evidence outside it is written as the path on this machine. | The brief stays on this machine; the checkout may sit anywhere. |
| No credentials, tokens or raw transcripts. | Private is not the same as protected. |

`Updated` is rewritten on every write. Its last part says why: `close`, or `material change:` and
what changed. A brief whose last write was not a close tells the next chat that the previous one
ended without a closeout.

## The block to copy

```markdown
# Project brief: <project name>

Format: project-brief/1
Updated: <YYYY-MM-DD HH:MM and time zone> | by <host and worker id> | at <close | material change: what changed>
Checkout: <branch> at <short revision> | conversation session <S-... at cp-N | none>

## Next action
<One sentence: the first thing the next chat should do or ask.>

## Priorities
1. <What matters most now, in the user's words.>

## Decisions (approved by the user)
- <date> <decision> [<source>]

## Proposals (not approved)
- <date> <proposal> [<who proposed it>]

## Outstanding work
- <T-0000 | PR #0 | branch | worker id>: <what it is for>. Last known: <state>, <date>, <seen live | reported | from the ledger>.

## Blockers and unresolved decisions
- <What is stuck or undecided, and whose word it needs.>

## Owed to the user
- <A result or answer that exists and has not yet been told to the user.>

## Deferred
- <What was set aside, and until when or until what.>

## Links
- <relative path or reference>: <what it holds; read only when relevant>
```
