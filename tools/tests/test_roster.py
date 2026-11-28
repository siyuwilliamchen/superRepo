"""Roster integrity: four categories, every role once, kinds that match what the Coordinator routes.

Run from the repository root:  python -m unittest tools/tests/test_roster.py -v

The roster is read by the Coordinator (capability routing) and the ledger (write scopes). These
tests read the tracked files only: workflow/roster.json, the canonical role texts, the host
adapters, the landing README and system/agents/roles.md. They change nothing.
"""
import json, os, re, subprocess, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ROSTER = REPO / "workflow" / "roster.json"

CATEGORIES = ["research", "interpreter", "conversationalist", "miscellaneous"]
TITLES = ["Research", "Interpreter", "Conversationalist", "Miscellaneous"]
KINDS = {"agent", "human-facing", "service", "adjunct"}

# What `coordinator.eligible(kind)` returned before the categories were added (2026-11-28),
# in order. A category is for reading; it must never move a ticket.
ROUTING = {
    "research": ["research-agent", "law-boundary-research", "legal-document-breakdown"],
    "interpret": ["interpreter"],
    "write": ["report-writer"],
    "diagnose": ["vault-cleanup", "structure-evaluator"],
    "build": ["developer"],
}

# Where each role must sit, and as what. Changing a row here is a decision, not a refactoring.
PLACEMENT = {
    "research-agent": ("research", "workers", "agent"),
    "law-boundary-research": ("research", "workers", "agent"),
    "legal-document-breakdown": ("research", "workers", "agent"),
    "interpreter": ("interpreter", "interpreter", "agent"),
    "conversationalist": ("conversationalist", "human-facing", "human-facing"),
    "coordinator": ("conversationalist", "coordinator-service", "service"),
    "report-writer": ("miscellaneous", "writing", "agent"),
    "rev-technical": ("miscellaneous", "reviewing", "adjunct"),
    "rev-reader": ("miscellaneous", "reviewing", "adjunct"),
    "rev-plain-format": ("miscellaneous", "reviewing", "adjunct"),
    "rev-editor": ("miscellaneous", "reviewing", "adjunct"),
    "structure-evaluator": ("miscellaneous", "reviewing", "agent"),
    "vault-cleanup": ("miscellaneous", "housekeeping", "agent"),
    "watchdog": ("miscellaneous", "watchdog", "service"),
    "developer": ("miscellaneous", "development", "agent"),
}


def load():
    return json.loads(ROSTER.read_text(encoding="utf-8"))


def sections(text, level):
    """{heading: body} for the headings of one level, in order."""
    mark = "#" * level + " "
    out, name = {}, None
    for line in text.splitlines():
        if line.startswith(mark):
            name = line[len(mark):].strip()
            out[name] = []
        elif name is not None and re.match(r"#{1,%d} " % (level - 1), line) and level > 1:
            name = None
        elif name is not None:
            out[name].append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def first_cells(body):
    """First cell of every table row that is not a header or a separator."""
    cells = []
    for line in body.splitlines():
        if line.startswith("|") and not set(line) <= set("|-: "):
            cells.append(line.split("|")[1].strip())
    return cells[1:] if cells else []


class Categories(unittest.TestCase):
    def setUp(self):
        self.r = load()
        self.roles = self.r["roles"]
        self.cats = self.r["categories"]

    def test_exactly_four_categories_in_order(self):
        self.assertEqual(list(self.cats), CATEGORIES)
        self.assertEqual([c["title"] for c in self.cats.values()], TITLES)
        for key, c in self.cats.items():
            for field in ("purpose", "example", "groups"):
                self.assertTrue(c.get(field), f"category {key} has no {field}")

    def test_every_role_sits_in_one_category_and_one_declared_group(self):
        for name, spec in self.roles.items():
            self.assertIsInstance(spec.get("category"), str, f"{name}: category must be one string")
            self.assertIn(spec["category"], self.cats, f"{name}: unknown category")
            self.assertIn(spec.get("group"), self.cats[spec["category"]]["groups"],
                          f"{name}: group not declared in category {spec['category']}")

    def test_placement_is_the_approved_one_and_nothing_is_left_out(self):
        got = {n: (s["category"], s["group"], s["kind"]) for n, s in self.roles.items()}
        self.assertEqual(got, PLACEMENT)

    def test_no_role_name_is_written_twice_in_the_file(self):
        # json.loads keeps the last of two equal keys without complaint; count them in the text.
        seen = []
        json.loads(ROSTER.read_text(encoding="utf-8"),
                   object_pairs_hook=lambda pairs: seen.append([k for k, _ in pairs]) or dict(pairs))
        for keys in seen:
            self.assertEqual(len(keys), len(set(keys)), f"duplicate key among {keys}")

    def test_a_group_holds_roles_or_says_why_it_holds_none(self):
        used = {(s["category"], s["group"]) for s in self.roles.values()}
        for ckey, c in self.cats.items():
            for gkey, g in c["groups"].items():
                self.assertTrue(g.get("title") and g.get("what"), f"{ckey}/{gkey}: title and what")
                if (ckey, gkey) in used:
                    self.assertNotIn("no_role", g, f"{ckey}/{gkey} has roles and also says it has none")
                else:
                    self.assertTrue(g.get("no_role"), f"{ckey}/{gkey} has no role and does not say why")

    def test_research_keeps_supervision_apart_from_the_workers(self):
        groups = self.cats["research"]["groups"]
        self.assertEqual(list(groups), ["supervision", "workers"])
        self.assertIn("not a dispatchable agent", groups["supervision"]["no_role"])
        workers = [n for n, s in self.roles.items() if s["category"] == "research"]
        self.assertEqual(workers, ROUTING["research"])   # the legal workers stay research workers
        self.assertTrue(all(self.roles[n]["group"] == "workers" for n in workers))

    def test_interpreter_domains_available_and_planned_are_apart(self):
        d = self.cats["interpreter"]["domains"]
        self.assertTrue(d["selection"])
        available = [x["domain"] for x in d["available"]]
        planned = [x["domain"] for x in d["planned"]]
        self.assertTrue(available and planned)
        self.assertFalse(set(available) & set(planned))
        for x in d["available"] + d["planned"]:
            self.assertTrue(x.get("what") and x.get("status"), x)
        for x in d["planned"]:
            self.assertTrue(x["status"].startswith("Planned"), x)
        # a planned specialist is not a role and cannot be dispatched; one agent interprets
        self.assertFalse((set(planned) | set(available)) & set(self.roles))
        self.assertEqual([n for n, s in self.roles.items() if s["category"] == "interpreter"], ["interpreter"])

    def test_conversationalist_is_one_human_facing_role_and_one_service(self):
        members = {n: s["kind"] for n, s in self.roles.items() if s["category"] == "conversationalist"}
        self.assertEqual(members, {"conversationalist": "human-facing", "coordinator": "service"})
        self.assertEqual([n for n, s in self.roles.items() if s["kind"] == "human-facing"], ["conversationalist"])


class Kinds(unittest.TestCase):
    def setUp(self):
        self.r = load()
        self.roles = self.r["roles"]

    def test_kinds_are_the_declared_four(self):
        self.assertEqual(set(self.r["kinds"]), KINDS)
        for name, spec in self.roles.items():
            self.assertIn(spec.get("kind"), KINDS, name)

    def test_only_an_agent_advertises_a_capability(self):
        for name, spec in self.roles.items():
            caps = spec.get("capabilities")
            self.assertIsInstance(caps, list, name)
            if spec["kind"] == "agent":
                self.assertTrue(caps, f"{name} is called dispatchable and advertises nothing")
            else:
                self.assertEqual(caps, [], f"{name} is a {spec['kind']} and must not be routed to")

    def test_a_service_is_code_with_no_host_adapter(self):
        services = {n: s for n, s in self.roles.items() if s["kind"] == "service"}
        self.assertEqual(set(services), {"coordinator", "watchdog"})
        for name, spec in services.items():
            self.assertNotIn("adapters", spec, f"{name}: a service has no agent adapter")
            self.assertTrue((REPO / spec["tool"]).is_file(), f"{name}: tool {spec.get('tool')}")

    def test_an_adjunct_names_the_method_that_starts_it(self):
        for name, spec in self.roles.items():
            if spec["kind"] == "adjunct":
                method = spec.get("started_by", "").split(",")[0]
                self.assertTrue(method and (REPO / method).is_file(), f"{name}: started_by {method!r}")

    def test_fallbacks_name_roles_with_a_shared_capability(self):
        for name, spec in self.roles.items():
            for other in spec.get("fallback", []):
                self.assertIn(other, self.roles, f"{name}: fallback {other}")
                self.assertTrue(set(spec["capabilities"]) & set(self.roles[other]["capabilities"]),
                                f"{name} -> {other}: no capability in common")


class Routing(unittest.TestCase):
    """The callers: tools/coordinator.py (eligible, submit, claim) and tools/ledger.py (write scopes)."""

    def test_capability_routing_is_what_it_was(self):
        sys.path.insert(0, str(REPO / "tools"))
        import coordinator
        self.assertEqual(set(coordinator.KINDS), set(ROUTING))
        roles = load()["roles"]
        for kind, expected in ROUTING.items():
            self.assertEqual([n for n, s in roles.items() if kind in s.get("capabilities", [])], expected, kind)

    def test_the_coordinator_itself_routes_and_refuses_as_before(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            (root / "workflow").mkdir()
            (root / "workflow" / "roster.json").write_text(ROSTER.read_text(encoding="utf-8"), encoding="utf-8")
            (root / "topics" / "t1").mkdir(parents=True)
            (root / "topics" / "t1" / "index.md").write_text("# t1\n", encoding="utf-8")
            env = dict(os.environ, LIVEOS_ROOT=str(root))   # a scratch ledger; no vault is registered there

            def co(*args):
                return subprocess.run([sys.executable, "-I", str(REPO / "tools" / "coordinator.py"), *args],
                                      capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)

            for i, (kind, expected) in enumerate(ROUTING.items()):
                r = co("submit", "--kind", kind, "--topic", "t1", "--session", "S1", "--turn", f"u{i}",
                       "--request-key", f"S1/u{i}/{kind}", "--question", "q", "--done-when", "d")
                self.assertEqual(r.returncode, 0, r.stderr)
                tid = json.loads(r.stdout)["receipt"]
                created = json.loads((root / "workflow" / "events" / tid / "0000-created.json").read_text(encoding="utf-8"))
                self.assertEqual(created["eligible"], expected, kind)

            # nothing that is not a dispatchable agent may claim: a service, an adjunct, the human-facing role
            for worker in ("coordinator", "watchdog", "rev-editor", "conversationalist"):
                r = co("claim", "--worker", worker)
                self.assertNotEqual(r.returncode, 0, worker)
                self.assertIn("does not advertise", r.stderr + r.stdout, worker)
            r = co("claim", "--worker", "law-boundary-research", "--kind", "research")
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_every_role_still_has_what_the_callers_read(self):
        for name, spec in load()["roles"].items():
            for field in ("definition", "capabilities", "reads", "writes", "input", "output", "fallback"):
                self.assertIn(field, spec, f"{name}: {field}")
            self.assertIsInstance(spec["writes"], list, name)   # tools/ledger.py check_scope


class Definitions(unittest.TestCase):
    def setUp(self):
        self.roles = load()["roles"]

    def test_every_canonical_role_text_belongs_to_exactly_one_role(self):
        texts = sorted(p.relative_to(REPO).as_posix() for p in (REPO / "system" / "agents").glob("*.md")
                       if p.name != "roles.md")
        named = [s["definition"] for s in self.roles.values()]
        for t in texts:
            self.assertEqual(named.count(t), 1, f"{t} is the definition of {named.count(t)} roles")
        for name, spec in self.roles.items():
            self.assertTrue((REPO / spec["definition"]).is_file(), f"{name}: {spec['definition']}")

    def test_every_host_adapter_belongs_to_one_role_and_exists(self):
        on_disk = sorted(p.relative_to(REPO).as_posix()
                         for d, ext in ((".claude/agents", "*.md"), (".codex/agents", "*.toml"))
                         for p in (REPO / d).glob(ext))
        listed = sorted(a for s in self.roles.values() for a in s.get("adapters", {}).values() if a.startswith("."))
        self.assertEqual(listed, on_disk)
        for name, spec in self.roles.items():
            for a in spec.get("adapters", {}).values():
                if a.startswith("."):
                    self.assertEqual(Path(a).stem, name, f"{name}: adapter {a}")


class Documents(unittest.TestCase):
    """The landing page and the canonical roles page say what the roster says."""

    def setUp(self):
        self.r = load()

    def test_landing_page_roster_has_the_four_categories_and_no_other(self):
        body = sections((REPO / "README.md").read_text(encoding="utf-8"), 2)["The roster"]
        self.assertEqual([c.strip("*") for c in first_cells(body)], TITLES)
        for word in ("purpose", "example"):
            self.assertIn(word, body.lower())
        self.assertNotIn("William", body)    # the landing explanation does not depend on who the user is

    def test_roles_page_lists_every_role_once_under_its_category(self):
        text = (REPO / "system" / "agents" / "roles.md").read_text(encoding="utf-8")
        by_title = sections(text, 3)
        self.assertEqual(list(by_title), TITLES)
        placed = {}
        for title, body in by_title.items():
            for cell in first_cells(body):
                m = re.fullmatch(r"`([a-z-]+)`", cell)
                if m:
                    self.assertNotIn(m.group(1), placed, f"{m.group(1)} is listed twice")
                    placed[m.group(1)] = title
        titles = {k: c["title"] for k, c in self.r["categories"].items()}
        self.assertEqual(placed, {n: titles[s["category"]] for n, s in self.r["roles"].items()})

    def test_roles_page_names_the_planned_domains_as_planned(self):
        body = sections((REPO / "system" / "agents" / "roles.md").read_text(encoding="utf-8"), 3)["Interpreter"]
        d = self.r["categories"]["interpreter"]["domains"]
        for x in d["available"] + d["planned"]:
            self.assertIn(x["domain"], body)
        self.assertIn("Planned", body)
        self.assertIn("Available", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
