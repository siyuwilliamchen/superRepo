# New chat: start here

The entry point for a chat that has just been opened on this project and remembers nothing of the
last one. It serves any host that can read the files of this checkout (Claude Code, Codex, or
another). Every path below is relative to the folder that holds this file, so it reads the same in
any checkout on any machine.

| To do this | Say this in the chat |
|---|---|
| Start or resume | `Read NEW-CHAT.md and brief me.` |
| Close, or move to another chat | `Close out with NEW-CHAT.md.` |

A host that loads `AGENTS.md` by itself is sent here from it. A host that loads nothing must be
given this file's name once, as above.

## What the chat does

1. Read `AGENTS.md`, then [the procedure](system/methods/new-chat.md). The procedure is the
   canonical text; this page only routes to it.
2. Find the case. Check in this order and stop at the first row that fits.

| What is found | Case | Go to |
|---|---|---|
| The private project brief `sessions/project-reentry.md` exists | Resume | [Resume](system/methods/new-chat.md#resume) |
| No brief, but earlier state exists: `python tools/conversationalist.py workspace` loads a checkpoint, a folder under `sessions/` exists, or `python tools/coordinator.py status` lists tickets | Resume without a brief. Say that the brief is missing; do not call it a first use. | [Resume](system/methods/new-chat.md#resume) |
| Neither | First use | [First use](system/methods/new-chat.md#first-use) |

3. Open with a fresh briefing in the [fixed order](system/methods/new-chat.md#the-opening-briefing):
   what is new or blocked first, then the next action.
4. Keep the private brief current [while the chat runs](system/methods/new-chat.md#while-the-chat-runs),
   in the [stable format](memory/templates/project-brief.md).
5. On the closing words, follow [Closeout](system/methods/new-chat.md#closeout).

## Four rules that hold in every case

- **Say only what was checked.** Each status in a briefing is marked `live` (read in this chat,
  now), `last known` (with its date and source) or `not checked` (with the reason). A worker that
  cannot be reached is last known, never "running" and never "done".
- **A missing tool or file is reported, not worked around in silence.** What to do in each case is
  in [When a tool or state is missing](system/methods/new-chat.md#when-a-tool-or-state-is-missing).
- **The brief is private.** It lives under `sessions/`, which git ignores. It is never copied into
  a tracked file, a commit, a pull request, a ticket or an outside service.
- **Closing a chat changes nothing else.** It cancels no worker, approves no pending change, and
  commits and pushes nothing.
