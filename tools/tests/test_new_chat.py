"""Gate for the new-chat procedure: NEW-CHAT.md, system/methods/new-chat.md and the project
brief format (memory/templates/project-brief.md).

The procedure is text that a chat host follows in whatever checkout it is opened in, so the
thing to check is that the text is true of the checkout and carries nothing of one machine:

- the entry point is at the root, and AGENTS.md and the landing README point to it;
- every link, section anchor and repository path the three documents name exists;
- none of them holds a machine path (a drive letter, a home folder);
- every tool command they give is a real command of that tool, with real flags;
- the commands the procedure calls read-only change no file, in a root that looks like a fresh
  clone of a working ledger (a claimed ticket, no lease), and report an empty root as empty;
- the private brief's path is ignored by git, while the format is tracked and holds only
  placeholders;
- the format keeps its headings, in order.

It does not check what a host says to the user. All content is invented for the test.

    python -m unittest tools/tests/test_new_chat.py -v
"""
from pathlib import Path
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, unittest

REPO = Path(__file__).resolve().parents[2]
TOOLS = REPO / "tools"
ENTRY = REPO / "NEW-CHAT.md"
METHOD = REPO / "system" / "methods" / "new-chat.md"
FORMAT = REPO / "memory" / "templates" / "project-brief.md"
DOCS = (ENTRY, METHOD, FORMAT)
BRIEF = "sessions/project-reentry.md"

HEADINGS = ["Next action", "Priorities", "Decisions (approved by the user)", "Proposals (not approved)",
            "Outstanding work", "Blockers and unresolved decisions", "Owed to the user", "Deferred", "Links"]
# what a path in the documents may start with; anything else in backticks is not read as a path
TRACKED = ("system/", "tools/", "memory/", "workflow/", "config/", "topics/", "docs/")
PRIVATE = ("sessions/", ".local/")                       # named by the documents, never in a checkout
ROOT_FILES = ("AGENTS.md", "CLAUDE.md", "README.md", "NEW-CHAT.md")
MACHINE_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|/Users/|/home/|\\Users\\|(?<![\w.])~[\\/]")
COMMAND = re.compile(r"python\s+tools/(\w+\.py)((?:\s+[^\s`|]+)*)")


def text(p):
    return p.read_text(encoding="utf-8")


def slug(heading):
    """The anchor a markdown host gives a heading: lower case, punctuation dropped, spaces to hyphens."""
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", heading.strip().lower()))


def anchors(p):
    return {slug(m.group(1)) for m in re.finditer(r"^#{1,6}\s+(.+?)\s*$", text(p), re.M)}


def links(p):
    return [m.group(1) for m in re.finditer(r"\]\(<?([^)>\s]+)>?\)", text(p))]


def tree(root):
    """Every file under root with the hash of its bytes."""
    return {f.relative_to(root).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(root.rglob("*")) if f.is_file()}


class Documents(unittest.TestCase):
    def test_entry_point_is_at_the_root_and_the_landing_files_point_to_it(self):
        self.assertTrue(ENTRY.is_file(), "NEW-CHAT.md must sit at the repository root")
        for name in ("AGENTS.md", "README.md"):
            self.assertIn("](NEW-CHAT.md)", text(REPO / name), f"{name} does not link to NEW-CHAT.md")
        entry = text(ENTRY)
        for needed in ("system/methods/new-chat.md", "memory/templates/project-brief.md", BRIEF,
                       "Read NEW-CHAT.md and brief me.", "Close out with NEW-CHAT.md."):
            self.assertIn(needed, entry)
        # the three cases, each routed
        for case in ("Resume", "Resume without a brief", "First use"):
            self.assertIn(f"| {case}", entry)

    def test_every_link_and_anchor_resolves(self):
        for doc in DOCS:
            for link in links(doc):
                if re.match(r"[a-z]+://", link):
                    continue
                path, _, frag = link.partition("#")
                target = (doc.parent / path).resolve() if path else doc
                self.assertTrue(target.exists(), f"{doc.name}: link {link} leads nowhere")
                self.assertTrue(REPO in target.parents or target == REPO, f"{doc.name}: {link} leaves the repository")
                if frag:
                    self.assertIn(frag, anchors(target), f"{doc.name}: no section #{frag} in {target.name}")

    def test_every_repository_path_named_exists(self):
        seen = 0
        for doc in DOCS:
            for token in re.findall(r"`([^`\n]+)`", text(doc)):
                token = token.strip().rstrip(".,;:")
                if " " in token or any(c in token for c in "<>*"):
                    continue                             # a command, or a path with a placeholder
                if token.startswith(PRIVATE):
                    continue
                if token.startswith(TRACKED) or token in ROOT_FILES:
                    seen += 1
                    self.assertTrue((REPO / token).exists(), f"{doc.name} names {token}, which is not in the checkout")
        self.assertGreater(seen, 10, "the path check found almost nothing to check")

    def test_no_machine_path_in_the_documents(self):
        for doc in DOCS:
            for n, line in enumerate(text(doc).splitlines(), 1):
                self.assertIsNone(MACHINE_PATH.search(line), f"{doc.name}:{n} holds a machine path: {line.strip()}")

    def test_every_tool_command_and_flag_exists(self):
        found = {}
        for doc in DOCS:
            flat = re.sub(r"\s+", " ", text(doc))        # a command may wrap across lines
            for tool, rest in COMMAND.findall(flat):
                words = rest.split()
                sub = words[0] if words and re.fullmatch(r"[a-z][a-z-]*", words[0]) else None
                flags = found.setdefault((tool, sub), set())
                for w in words[1:]:
                    if w == "--":                        # what follows belongs to another program
                        break
                    if w.startswith("--"):
                        flags.add(w.split("=")[0])
        self.assertGreaterEqual(len(found), 8, f"too few commands found to be a real check: {sorted(found)}")
        for (tool, sub), flags in sorted(found.items(), key=str):
            self.assertTrue((TOOLS / tool).is_file(), f"the documents name tools/{tool}, which does not exist")
            argv = [sys.executable, "-I", str(TOOLS / tool), *([sub] if sub else []), "--help"]
            r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(r.returncode, 0, f"tools/{tool} has no command {sub!r}:\n{r.stderr[-400:]}")
            for flag in sorted(flags):
                self.assertIn(flag, r.stdout, f"tools/{tool} {sub} has no flag {flag}")

    def test_format_keeps_its_headings_in_order_and_holds_no_content(self):
        block = re.search(r"```markdown\n(.*?)\n```", text(FORMAT), re.S)
        self.assertIsNotNone(block, "the format has no block to copy")
        body = block.group(1)
        self.assertEqual(re.findall(r"^## (.+)$", body, re.M), HEADINGS)
        head = body.split("\n## ")[0].splitlines()
        self.assertTrue(head[0].startswith("# Project brief: <"))
        self.assertEqual([l.split(":")[0] for l in head if l and not l.startswith("#")],
                         ["Format", "Updated", "Checkout"])
        self.assertIn("Format: project-brief/1", body)
        # a format, not a brief: every line under a heading is still a placeholder
        for line in body.splitlines():
            if line and not line.startswith("#") and not line.startswith("Format:"):
                self.assertIn("<", line, f"the format holds filled-in content: {line}")
        # the closeout names what the brief must hold, and the format has a place for each
        method = text(METHOD)
        for part in ("next action", "unresolved decisions", "last-known state", "results still owed"):
            self.assertIn(part, method)


class ReadCommands(unittest.TestCase):
    """The commands the procedure uses to assemble a briefing, each run as a new process."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="liveos-new-chat-"))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def run_tool(self, tool, *args):
        return subprocess.run([sys.executable, "-I", str(TOOLS / tool), *args],
                              env=dict(os.environ, LIVEOS_ROOT=str(self.root), LIVEOS_REMOTE_TIMEOUT="5"),
                              capture_output=True, text=True, encoding="utf-8", timeout=120)

    def read_commands(self, session):
        return [("conversationalist.py", "workspace"), ("coordinator.py", "status"),
                ("coordinator.py", "inbox", session, "--json"), ("vaults.py", "list"),
                ("watchdog.py", "status")]

    def test_empty_root_is_reported_as_empty_and_nothing_is_written(self):
        out = {}
        for cmd in self.read_commands("S-none"):
            r = self.run_tool(*cmd)
            out[cmd[:2]] = (r.returncode, r.stdout + r.stderr)
        self.assertEqual(tree(self.root), {}, "a read command wrote into an empty root")
        self.assertEqual(out[("conversationalist.py", "workspace")][0], 0)
        self.assertIn("workspace: empty", out[("conversationalist.py", "workspace")][1])
        self.assertEqual(out[("coordinator.py", "status")][0], 0)
        self.assertIn("no tickets", out[("coordinator.py", "status")][1])
        self.assertIn("no inbox", out[("coordinator.py", "inbox")][1])
        self.assertEqual(json.loads(out[("vaults.py", "list")][1])["vaults"], [])
        # the method tells the host this answer is not a failure of the briefing
        self.assertEqual(out[("watchdog.py", "status")][0], 1)
        self.assertIn("never run", out[("watchdog.py", "status")][1])
        self.assertIn("never run", text(METHOD))

    def test_read_commands_leave_a_fresh_clone_of_a_working_ledger_untouched(self):
        (self.root / "workflow").mkdir()
        shutil.copy(REPO / "workflow" / "roster.json", self.root / "workflow" / "roster.json")
        (self.root / "topics" / "t1").mkdir(parents=True)
        (self.root / "topics" / "t1" / "index.md").write_text("# test topic\n", encoding="utf-8")
        sid = "S-1"
        r = self.run_tool("conversationalist.py", "open", "--session", sid, "--topic", "t1",
                          "--question", "Which of two test widgets ships first?")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_tool("conversationalist.py", "turn", "--session", sid, "--speaker", "william",
                          "--text", "Check the supplier date.")
        turn = json.loads(r.stdout)["turn"]
        r = self.run_tool("conversationalist.py", "ask", "--session", sid, "--turn", turn, "--kind", "research",
                          "--slug", "supplier-date", "--question", "When does the test supplier deliver?",
                          "--done-when", "A date, or the document that is missing.")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_tool("coordinator.py", "claim", "--worker", "research-agent")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_tool("conversationalist.py", "checkpoint", "--session", sid, "--note", "round one",
                          "--next", "Ask whether widget B waits.")
        self.assertEqual(r.returncode, 0, r.stderr)
        # what a clone carries is the tracked ledger; the machine's leases and heartbeats stay behind
        shutil.rmtree(self.root / ".local", ignore_errors=True)
        before = tree(self.root)
        self.assertTrue(any(k.startswith("workflow/events/") for k in before))
        seen = {}
        for cmd in self.read_commands(sid) + [("coordinator.py", "show", "T-0001")]:
            r = self.run_tool(*cmd)
            seen[cmd[:2]] = r.stdout + r.stderr
        self.assertEqual(tree(self.root), before, "a command the procedure calls read-only changed a file")
        self.assertIn("claimed", seen[("coordinator.py", "status")])
        self.assertIn("Ask whether widget B waits.", seen[("conversationalist.py", "workspace")])


class Privacy(unittest.TestCase):
    def test_the_brief_is_ignored_by_git_and_the_format_is_not(self):
        if not (REPO / ".git").exists() or not shutil.which("git"):
            self.skipTest("not a git checkout, or git is not installed")
        r = subprocess.run(["git", "check-ignore", BRIEF], cwd=str(REPO), capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), [BRIEF], "the private brief's path is not ignored by git")
        tracked = [p.relative_to(REPO).as_posix() for p in DOCS]
        r = subprocess.run(["git", "check-ignore", *tracked], cwd=str(REPO), capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), [], "a document of the procedure is ignored by git")
        r = subprocess.run(["git", "ls-files", "sessions"], cwd=str(REPO), capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "", "something under sessions/ is tracked")

    def test_the_documents_say_where_the_brief_may_not_go(self):
        for doc in (ENTRY, METHOD, FORMAT):
            body = re.sub(r"\s+", " ", text(doc))
            self.assertIn(BRIEF, body)
            self.assertRegex(body, r"git ignores|ignored by git", f"{doc.name} does not say the brief is untracked")


if __name__ == "__main__":
    unittest.main()
