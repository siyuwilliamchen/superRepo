"""Tests for tools/discovery.py, the Interpreter's discovery and correction loop (LIFE-004), and
for the Conversationalist's `decide` command that records William's approval or rejection.

What is checked:
  - general mode runs in an unfamiliar field with no profile and traces the seven slots:
    observation, what it is supposed to predict, hidden assumption, strongest rival, the case
    where predictions diverge, the bounded evidence request, what survives or changes;
  - a rival that predicts the same thing as the rule is refused;
  - evidence enters only from a research ticket the ledger shows finished (not an unfiled
    request, not a ticket of another kind or with another question, not a queued one);
  - with evidence that does not tell the readings apart, the only resolution is `unresolved`:
    both readings stay open in the claim map, the request is carried, nothing can be proposed;
  - a framework change is written only after William's decision, recorded against his own turn
    and the exact version of the proposal; a rejection changes nothing; the partner's turn, a
    decision on another version and a missing decision are all refused;
  - an adopted rule can be contradicted by a later observation and revised, again by approval;
  - the AI competition profile asks what competition, for whom and over what horizon before any
    rule, makes the observation name its layer, and will not let an evidence request skip
    retries, access or switching on the way from capability to adoption;
  - the worked deployment case: A first to the benchmark, B cheaper per successful job once both
    clear quality and latency, with the answer turning on retries inside the latency budget,
    access, the contract lock and whether the horizon repays switching;
  - the demonstration script runs clean.

Every step runs the tools as new processes against a scratch root (LIVEOS_ROOT).

    python -m unittest tools/tests/test_discovery.py -v
"""
from pathlib import Path
import json, os, shutil, subprocess, sys, tempfile, unittest

REPO = Path(__file__).resolve().parents[2]
TOOLS = REPO / "tools"
CASE = REPO / "system" / "methods" / "examples" / "deployment-case.json"
sys.path.insert(0, str(TOOLS))
import discovery   # noqa: E402
import claimmap    # noqa: E402

Q1 = "Is there a before-and-after record for a planted street?"
CONDITIONS = "quality_threshold,latency_threshold,retries,access,switching"


class Loop(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="liveos-disc-"))
        (self.root / "workflow").mkdir()
        shutil.copy(REPO / "workflow" / "roster.json", self.root / "workflow" / "roster.json")
        for t in ("trees", "models"):
            d = self.root / "topics" / t
            d.mkdir(parents=True)
            (d / "index.md").write_text(f"# {t}\n", encoding="utf-8")
        self.env = dict(os.environ, LIVEOS_ROOT=str(self.root), LIVEOS_VAULTS=str(self.root / "none.json"),
                        LIVEOS_REMOTE_TIMEOUT="2")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # ---- helpers: every call is a fresh process
    def run_tool(self, tool, *args, ok=True):
        r = subprocess.run([sys.executable, "-I", str(TOOLS / tool), *args], env=self.env,
                           capture_output=True, text=True, encoding="utf-8", timeout=120)
        if ok:
            self.assertEqual(r.returncode, 0, f"{tool} {args}\n{r.stdout}\n{r.stderr}")
        try:
            return r.returncode, json.loads(r.stdout)
        except Exception:
            return r.returncode, r.stdout + r.stderr

    def d(self, *a, **k):
        return self.run_tool("discovery.py", *a, **k)[1]

    def refused(self, tool, *a):
        code, text = self.run_tool(tool, *a, ok=False)
        self.assertNotEqual(code, 0, f"{tool} {a} should have been refused\n{text}")
        return text if isinstance(text, str) else json.dumps(text)

    def cv(self, *a, **k):
        return self.run_tool("conversationalist.py", *a, **k)[1]

    def co(self, *a, **k):
        return self.run_tool("coordinator.py", *a, **k)[1]

    def session(self, topic, sid="S-1"):
        self.cv("open", "--session", sid, "--topic", topic, "--question", "What follows?")
        return self.cv("turn", "--session", sid, "--speaker", "william", "--text", "Does that follow?")["turn"]

    def open_general(self, topic="trees", *extra):
        return self.d("open", "--topic", topic, "--observation", "Tree-lined streets are cooler in the survey.",
                      "--ref", "research/SURVEY/findings.md", "--locator", "table 3", "--tag", "V",
                      "--predicts", "Planting trees will cool a hot street", "--predicts-kind", "decision", *extra)

    def to_rival(self, topic="trees", did="D-01"):
        self.d("infer", "--topic", topic, did, "--rule", "Adding trees cools a street.",
               "--hidden-assumption", "The trees cause the difference.")
        self.d("rival", "--topic", topic, did, "--rival", "Cooler streets are the ones that kept trees.",
               "--assumption", "Street shape drives both.", "--case", "A planted street measured before and after",
               "--rule-predicts", "temperature falls", "--rival-predicts", "temperature stays the same")

    def request(self, topic="trees", did="D-01", question=Q1, covers=None):
        args = ["request", "--topic", topic, did, "--question", question,
                "--done-when", "Return the readings or say none was found.", "--bound", "The city archive only.",
                "--counts-for-rule", "a fall", "--counts-for-rival", "no fall"]
        if covers:
            args += ["--covers", covers]
        return self.d(*args)

    def file_and_return(self, turn, topic="trees", did="D-01", rid="R-1", question=Q1, sid="S-1",
                        summary="Elm Road fell 1.5 C; controls did not move.", fail=False):
        a = self.cv("ask", "--session", sid, "--turn", turn, "--kind", "research",
                    "--slug", f"{did.lower()}-{rid.lower()}", "--question", question, "--done-when", "as written")
        self.d("filed", "--topic", topic, did, "--request", rid, "--ticket", a["receipt"])
        c = self.co("claim", "--worker", "research-agent", "--kind", "research")
        self.assertEqual(c["claimed"], a["receipt"])
        if fail:
            self.co("fail", a["receipt"], "--attempt-id", c["attempt_id"], "--reason", "archive unreadable")
        else:
            self.co("complete", a["receipt"], "--attempt-id", c["attempt_id"], "--summary", summary,
                    "--sources", "research/ARCHIVE/findings.md t2")
        return a["receipt"]

    def resolved_with_proposal(self, topic="trees", sid="S-1"):
        """A general-mode trace taken to a proposal that waits for William."""
        turn = self.session(topic, sid)
        self.open_general(topic)
        self.to_rival(topic)
        self.request(topic)
        self.file_and_return(turn, topic, sid=sid)
        self.d("evidence", "--topic", topic, "D-01", "--request", "R-1", "--reading", "rule", "--note", "falls; controls flat")
        self.d("resolve", "--topic", topic, "D-01", "--outcome", "rule-survives", "--reason", "the fall is there",
               "--change", "rule:treat planting as a cause")
        return self.d("propose", "--topic", topic, "D-01", "--op", "add-rule", "--statement", "Adding trees cools a street.",
                      "--scope", "this city", "--changes-if", "a second street shows no fall")["proposal"]

    def decide(self, proposal, verdict, sid="S-1", text=None):
        t = self.cv("turn", "--session", sid, "--speaker", "william",
                    "--text", text or ("Approved." if verdict == "approve" else "No, not on one street."))["turn"]
        return self.cv("decide", "--session", sid, "--turn", t, "--proposal", proposal["ref"], "--verdict", verdict)

    def fw_files(self, topic="trees"):
        d = self.root / "topics" / topic / "framework"
        return sorted(p.name for p in d.glob("*.json")) if d.is_dir() else []

    def trace(self, topic="trees", did="D-01"):
        return json.loads((self.root / "topics" / topic / "discovery" / f"{did}.json").read_text(encoding="utf-8"))


class GeneralMode(Loop):
    def test_runs_without_a_profile_and_traces_the_seven_slots(self):
        o = self.open_general()
        self.assertEqual((o["mode"], o["profile"]), ("general", None))
        self.assertEqual([u["id"] for u in o["unknown"]],
                         ["S:hidden_assumption", "S:rival", "S:divergence", "S:evidence_request", "S:survives_or_changes"])
        turn = self.session("trees")
        self.to_rival()
        self.request()
        self.file_and_return(turn)
        self.d("evidence", "--topic", "trees", "D-01", "--request", "R-1", "--reading", "rule", "--note", "falls")
        r = self.d("resolve", "--topic", "trees", "D-01", "--outcome", "rule-survives", "--reason", "it fell",
                   "--survives", "the rule on Elm Road", "--change", "case:Elm Road is settled")
        self.assertEqual([u for u in r["unknown"] if u["id"].startswith("S:")], [])
        self.assertIn("no framework change", r["next"])
        t = self.trace()
        for key in ("observation", "predicts", "rule", "rival", "divergence", "requests", "resolution"):
            self.assertTrue(t[key], key)
        self.assertEqual(self.run_tool("discovery.py", "validate", "--topic", "trees", "D-01")[0], 0)

    def test_needs_a_topic_index_but_nothing_else(self):
        self.assertIn("no topic index", self.refused("discovery.py", "open", "--topic", "nowhere", "--observation", "x",
                                                     "--ref", "r", "--locator", "l", "--tag", "V", "--predicts", "y",
                                                     "--predicts-kind", "outcome"))
        self.assertFalse((self.root / "topics" / "trees" / "profile.md").exists())

    def test_rival_that_predicts_the_same_is_refused(self):
        self.open_general()
        self.d("infer", "--topic", "trees", "D-01", "--rule", "Adding trees cools a street.", "--hidden-assumption", "cause")
        msg = self.refused("discovery.py", "rival", "--topic", "trees", "D-01", "--rival", "Something else.",
                           "--assumption", "a", "--case", "c", "--rule-predicts", "Temperature falls.",
                           "--rival-predicts", "temperature falls")
        self.assertIn("predict the same thing", msg)
        self.assertIsNone(self.trace().get("rival"))

    def test_evidence_only_from_a_finished_research_ticket(self):
        turn = self.session("trees")
        self.open_general()
        self.to_rival()
        self.request()
        ev = ("evidence", "--topic", "trees", "D-01", "--request", "R-1", "--reading", "rule", "--note", "n")
        self.assertIn("no receipt", self.refused("discovery.py", *ev))
        self.assertIn("names no ticket", self.refused("discovery.py", "filed", "--topic", "trees", "D-01",
                                                      "--request", "R-1", "--ticket", "T-0099"))
        b = self.cv("ask", "--session", "S-1", "--turn", turn, "--kind", "build", "--slug", "b", "--question", Q1,
                    "--done-when", "x")["receipt"]
        self.assertIn("Researcher", self.refused("discovery.py", "filed", "--topic", "trees", "D-01",
                                                 "--request", "R-1", "--ticket", b))
        other = self.cv("ask", "--session", "S-1", "--turn", turn, "--kind", "research", "--slug", "o",
                        "--question", "Something else entirely?", "--done-when", "x")["receipt"]
        self.assertIn("different question", self.refused("discovery.py", "filed", "--topic", "trees", "D-01",
                                                         "--request", "R-1", "--ticket", other))
        a = self.cv("ask", "--session", "S-1", "--turn", turn, "--kind", "research", "--slug", "d-01-r-1",
                    "--question", Q1, "--done-when", "x")["receipt"]
        self.d("filed", "--topic", "trees", "D-01", "--request", "R-1", "--ticket", a)
        self.assertIn("not in the ledger yet", self.refused("discovery.py", *ev))
        self.assertEqual(self.trace()["evidence"], [])

    def test_insufficient_evidence_keeps_both_readings_open(self):
        turn = self.session("trees")
        self.open_general()
        self.to_rival()
        self.request()
        tid = self.file_and_return(turn, summary="Not found within the bound.")
        e = self.d("evidence", "--topic", "trees", "D-01", "--request", "R-1", "--reading", "neither", "--note", "nothing")
        self.assertFalse(e["evidence"]["discriminating"])
        self.assertEqual(e["evidence"]["ticket"], tid)
        for outcome in ("rule-survives", "rival-survives", "both-survive-scoped", "both-fail"):
            self.assertIn("unresolved", self.refused("discovery.py", "resolve", "--topic", "trees", "D-01",
                                                     "--outcome", outcome, "--reason", "r", "--rule-scope", "a",
                                                     "--rival-scope", "b"))
        self.assertIn("changes nothing in the framework",
                      self.refused("discovery.py", "resolve", "--topic", "trees", "D-01", "--outcome", "unresolved",
                                   "--reason", "r", "--change", "rule:adopt it anyway"))
        r = self.d("resolve", "--topic", "trees", "D-01", "--outcome", "unresolved", "--reason", "nothing tells them apart")
        self.assertTrue(r["resolution"]["rivals_kept_open"])
        self.assertIn("framework stays", self.refused("discovery.py", "propose", "--topic", "trees", "D-01", "--op", "add-rule",
                                                      "--statement", "s", "--scope", "s", "--changes-if", "c"))
        m = self.d("emit-map", "--topic", "trees", "D-01", "--question", "Where to plant?")
        self.assertEqual((m["rival_status"], m["requests"]), ("open", 1))
        mp = claimmap.load(self.root / m["map"])
        self.assertEqual(claimmap.validate(mp), [])
        self.assertEqual([c["status"] for c in mp["claims"]], ["open", "open"])
        self.assertEqual(mp["profile"], discovery.GENERAL)
        self.assertEqual(len(mp["rivals"][0]["readings"]), 2)
        self.assertEqual(self.cv("open", "--session", "S-1")["interpreter_map"]["open_rivals"], ["RV-01"])
        self.assertEqual(self.fw_files(), [])

    def test_a_failed_search_favours_neither_reading(self):
        turn = self.session("trees")
        self.open_general()
        self.to_rival()
        self.request()
        self.file_and_return(turn, fail=True)
        self.assertIn("favours neither", self.refused("discovery.py", "evidence", "--topic", "trees", "D-01",
                                                      "--request", "R-1", "--reading", "rule", "--note", "n"))
        e = self.d("evidence", "--topic", "trees", "D-01", "--request", "R-1", "--reading", "neither", "--note", "failed")
        self.assertEqual((e["evidence"]["outcome"], e["evidence"]["discriminating"]), ("failed", False))

    def test_one_sided_resolution_needs_one_sided_evidence(self):
        turn = self.session("trees")
        self.open_general()
        self.to_rival()
        self.request()
        self.file_and_return(turn)
        self.d("evidence", "--topic", "trees", "D-01", "--request", "R-1", "--reading", "rival", "--note", "no fall")
        self.assertIn("needs evidence read for the rule",
                      self.refused("discovery.py", "resolve", "--topic", "trees", "D-01", "--outcome", "rule-survives", "--reason", "r"))
        self.d("resolve", "--topic", "trees", "D-01", "--outcome", "rival-survives", "--reason", "no fall")
        m = self.d("emit-map", "--topic", "trees", "D-01", "--question", "Where to plant?")
        mp = claimmap.load(self.root / m["map"])
        self.assertEqual([c["status"] for c in mp["claims"]], ["refuted", "supported"])
        self.assertEqual((mp["rivals"][0]["status"], mp["rivals"][0]["settled_for"]), ("settled", "rival"))

    def test_emit_map_revises_the_same_ids_on_the_next_round(self):
        turn = self.session("trees")
        self.open_general()
        self.to_rival()
        m1 = self.d("emit-map", "--topic", "trees", "D-01", "--question", "Where to plant?")
        self.request()
        self.file_and_return(turn)
        self.d("evidence", "--topic", "trees", "D-01", "--request", "R-1", "--reading", "rule", "--note", "falls")
        self.d("resolve", "--topic", "trees", "D-01", "--outcome", "rule-survives", "--reason", "it fell")
        m2 = self.d("emit-map", "--topic", "trees", "D-01")
        self.assertEqual((m1["revision"], m2["revision"]), (1, 2))
        self.assertEqual(m1["claims"], m2["claims"])
        self.assertIn("rival RV-01 settled for: rule", m2["difference"])
        self.assertEqual(len(claimmap.load(self.root / m2["map"])["claims"]), 2)


class HumanApproval(Loop):
    def test_rejection_changes_nothing_and_stays_on_record(self):
        p = self.resolved_with_proposal()
        self.assertEqual(self.cv("open", "--session", "S-1")["framework_proposals"][0]["proposal"], p["ref"])
        dc = self.decide(p, "reject")
        r = self.d(*dc["apply_with"][2:])
        self.assertEqual((r["applied"], r["framework_changed"], r["framework_revision"]), ("rejected", False, 0))
        self.assertEqual(self.fw_files(), [])
        prop = self.trace()["proposals"][0]
        self.assertEqual((prop["status"], prop["decision"]["words"]), ("rejected", "No, not on one street."))
        self.assertEqual(self.trace()["resolution"]["outcome"], "rule-survives", "the case-level reading stands")
        self.assertEqual(self.cv("open", "--session", "S-1")["framework_proposals"], [])
        self.assertEqual(self.cv("status", "--session", "S-1", "--json")["decisions"][0]["verdict"], "reject")

    def test_approval_writes_the_revision_with_williams_turn(self):
        p = self.resolved_with_proposal()
        self.assertEqual(self.fw_files(), [], "nothing is adopted before the decision")
        dc = self.decide(p, "approve")
        self.assertEqual(self.fw_files(), [], "recording the decision does not itself change the framework")
        r = self.d(*dc["apply_with"][2:])
        self.assertEqual((r["applied"], r["framework_revision"], r["changed"]), ("approved", 1, "FR-01"))
        fw = json.loads((self.root / "topics/trees/framework/framework-r1.json").read_text(encoding="utf-8"))
        self.assertEqual(discovery.validate_framework(fw), [])
        by = fw["rules"][0]["adopted_by"]
        self.assertEqual((by["session"], by["decision"], by["verdict"], by["words"]), ("S-1", "DC-1", "approve", "Approved."))
        self.assertEqual(by["digest"], p["digest"])
        self.assertEqual(fw["rules"][0]["evidence"], ["D-01:E-1"])
        self.assertIn("no proposal waiting", self.refused("discovery.py", *dc["apply_with"][2:]))

    def test_only_williams_own_turn_decides(self):
        p = self.resolved_with_proposal()
        partner = self.cv("turn", "--session", "S-1", "--speaker", "partner", "--text", "I think he would approve.")["turn"]
        self.assertIn("only William's own turn", self.refused("conversationalist.py", "decide", "--session", "S-1",
                                                              "--turn", partner, "--proposal", p["ref"], "--verdict", "approve"))
        self.assertIn("no turn", self.refused("conversationalist.py", "decide", "--session", "S-1", "--turn", "u-99",
                                              "--proposal", p["ref"], "--verdict", "approve"))
        self.assertIn("recorded no decision", self.refused("discovery.py", "apply-decision", "--topic", "trees", "D-01",
                                                           "--session", "S-1", "--decision", "DC-1"))
        self.assertEqual(self.fw_files(), [])

    def test_a_decision_covers_only_the_version_william_saw(self):
        p = self.resolved_with_proposal()
        dc = self.decide(p, "approve")
        path = self.root / "topics/trees/discovery/D-01.json"
        t = json.loads(path.read_text(encoding="utf-8"))
        t["proposals"][0]["change"]["scope"] = "every city on earth"
        path.write_text(json.dumps(t), encoding="utf-8")
        self.assertIn("another version", self.refused("discovery.py", *dc["apply_with"][2:]))
        self.assertEqual(self.fw_files(), [])
        self.assertEqual(self.run_tool("discovery.py", "validate", "--topic", "trees", "D-01", ok=False)[0], 1)

    def test_a_decision_from_another_session_topic_is_refused(self):
        p = self.resolved_with_proposal()
        self.session("models", "S-2")
        t = self.cv("turn", "--session", "S-2", "--speaker", "william", "--text", "Approved.")["turn"]
        self.assertIn("this session is on topic models",
                      self.refused("conversationalist.py", "decide", "--session", "S-2", "--turn", t,
                                   "--proposal", p["ref"], "--verdict", "approve"))

    def test_an_approval_against_a_framework_that_has_moved_is_stale(self):
        p1 = self.resolved_with_proposal()
        turn = self.cv("turn", "--session", "S-1", "--speaker", "william", "--text", "And the second survey?")["turn"]
        self.open_general()
        self.to_rival(did="D-02")
        q = "What does the second archive show?"
        self.request(did="D-02", question=q)
        self.file_and_return(turn, did="D-02", question=q)
        self.d("evidence", "--topic", "trees", "D-02", "--request", "R-1", "--reading", "rule", "--note", "falls")
        self.d("resolve", "--topic", "trees", "D-02", "--outcome", "rule-survives", "--reason", "fell", "--change", "rule:adopt")
        p2 = self.d("propose", "--topic", "trees", "D-02", "--op", "add-rule", "--statement", "A second rule.",
                    "--scope", "s", "--changes-if", "c")["proposal"]
        self.assertEqual(p2["base_framework_revision"], 0)
        self.d(*self.decide(p1, "approve")["apply_with"][2:])
        dc2 = self.decide(p2, "approve")
        self.assertIn("propose again", self.refused("discovery.py", *dc2["apply_with"][2:]))
        self.assertEqual(self.fw_files(), ["framework-r1.json"])
        self.assertEqual(self.trace(did="D-02")["proposals"][0]["status"], "stale")
        p3 = self.d("propose", "--topic", "trees", "D-02", "--op", "add-rule", "--statement", "A second rule.",
                    "--scope", "s", "--changes-if", "c")["proposal"]
        self.assertEqual((p3["id"], p3["base_framework_revision"]), ("P-2", 1))
        self.assertEqual(self.d(*self.decide(p3, "approve")["apply_with"][2:])["framework_revision"], 2)

    def test_proposal_must_match_the_level_the_evidence_reached(self):
        turn = self.session("trees")
        self.open_general()
        self.to_rival()
        self.request()
        self.file_and_return(turn)
        self.d("evidence", "--topic", "trees", "D-01", "--request", "R-1", "--reading", "rule", "--note", "falls")
        self.d("resolve", "--topic", "trees", "D-01", "--outcome", "rule-survives", "--reason", "it fell",
               "--change", "case:Elm Road only")
        self.assertIn("names no change at the rule level",
                      self.refused("discovery.py", "propose", "--topic", "trees", "D-01", "--op", "add-rule",
                                   "--statement", "s", "--scope", "s", "--changes-if", "c"))

    def test_an_adopted_rule_is_contradicted_and_revised_by_a_second_approval(self):
        p = self.resolved_with_proposal()
        self.d(*self.decide(p, "approve")["apply_with"][2:])
        turn = self.cv("turn", "--session", "S-1", "--speaker", "william", "--text", "And Oak Lane?")["turn"]
        self.assertIn("names the adopted rule", self.refused("discovery.py", "open", "--topic", "trees", "--observation", "o",
                                                             "--ref", "r", "--locator", "l", "--tag", "V", "--predicts", "p",
                                                             "--predicts-kind", "outcome", "--coverage", "contradicts"))
        o = self.open_general("trees", "--coverage", "contradicts", "--covered-by", "FR-01")
        self.assertEqual((o["trace"], o["coverage"]["framework_revision"]), ("D-02", 1))
        self.to_rival(did="D-02")
        q = "What happened on Oak Lane after planting?"
        self.request(did="D-02", question=q)
        self.file_and_return(turn, did="D-02", question=q, summary="Oak Lane, asphalt-heavy, did not cool.")
        self.d("evidence", "--topic", "trees", "D-02", "--request", "R-1", "--reading", "both-scoped", "--note", "depends on paving")
        self.d("resolve", "--topic", "trees", "D-02", "--outcome", "both-survive-scoped", "--reason", "paving matters",
               "--rule-scope", "lightly paved streets", "--rival-scope", "asphalt-heavy streets",
               "--change", "rule:limit the rule to lightly paved streets")
        self.assertIn("no adopted rule", self.refused("discovery.py", "propose", "--topic", "trees", "D-02", "--op", "revise-rule",
                                                      "--target", "FR-07", "--statement", "s", "--scope", "s", "--changes-if", "c"))
        p2 = self.d("propose", "--topic", "trees", "D-02", "--op", "revise-rule", "--target", "FR-01",
                    "--statement", "Adding trees cools a lightly paved street.", "--scope", "lightly paved streets",
                    "--changes-if", "a lightly paved street does not cool")["proposal"]
        r = self.d(*self.decide(p2, "approve")["apply_with"][2:])
        self.assertEqual(r["framework_revision"], 2)
        fw = self.d("framework", "--topic", "trees")
        self.assertEqual([(x["id"], x["status"]) for x in fw["rules"]], [("FR-01", "superseded"), ("FR-02", "adopted")])
        self.assertEqual(fw["rules"][1]["supersedes"], "FR-01")
        self.assertEqual(self.fw_files(), ["framework-r1.json", "framework-r2.json"], "the earlier revision is kept")


class AICompetitionProfile(Loop):
    OBS = ("--observation", "Model A reached the benchmark 75 days before model B. (Hypothetical.)",
           "--ref", "system/methods/examples/deployment-case.json", "--locator", "benchmark_day", "--tag", "G",
           "--predicts", "The buyer should run the workload on A for a year", "--predicts-kind", "decision")
    RULE = ("--rule", "First to the benchmark is the one to deploy.", "--hidden-assumption", "The lead carries to cost per job.")

    def open_profile(self, *extra):
        return self.d("open", "--topic", "models", "--profile", "ai-competition", *self.OBS,
                      "--layer", "capability", "--predicts-layer", "adoption", *extra)

    def frame(self):
        self.d("frame", "--topic", "models", "D-01", "--answer", "what_competition=one buyer's workload",
               "--answer", "for_whom=a buyer under contract with A", "--answer", "time_horizon=365 days")

    def test_profile_is_optional_and_holds_no_facts(self):
        p = self.run_tool("discovery.py", "profile", "ai-competition")[1]
        self.assertEqual([f["key"] for f in p["framing"]], ["what_competition", "for_whom", "time_horizon"])
        self.assertEqual([l["id"] for l in p["layers"]],
                         ["frontier-training", "capability", "deployment-economics", "adoption"])
        self.assertIn("no profile", self.refused("discovery.py", "open", "--topic", "models", "--profile", "nope", *self.OBS))

    def test_observation_must_name_its_layer(self):
        self.assertIn("needs --layer", self.refused("discovery.py", "open", "--topic", "models", "--profile",
                                                    "ai-competition", *self.OBS))
        self.assertIn("needs --predicts-layer", self.refused("discovery.py", "open", "--topic", "models", "--profile",
                                                             "ai-competition", *self.OBS, "--layer", "capability"))

    def test_framing_questions_come_before_any_rule(self):
        o = self.open_profile()
        self.assertEqual([u["id"] for u in o["unknown"] if u["id"].startswith("F:")],
                         ["F:what_competition", "F:for_whom", "F:time_horizon"])
        msg = self.refused("discovery.py", "infer", "--topic", "models", "D-01", *self.RULE)
        for k in ("what_competition", "for_whom", "time_horizon"):
            self.assertIn(k, msg)
        self.assertIn("no framing question", self.refused("discovery.py", "frame", "--topic", "models", "D-01", "--answer", "who_wins=A"))
        self.d("frame", "--topic", "models", "D-01", "--answer", "what_competition=one buyer's workload")
        self.assertIn("time_horizon", self.refused("discovery.py", "infer", "--topic", "models", "D-01", *self.RULE))
        self.frame()
        self.d("infer", "--topic", "models", "D-01", *self.RULE)

    def test_bridges_chain_across_layers(self):
        p = discovery.load_profile("ai-competition")
        keys = lambda a, b: [c["key"] for c in discovery.bridge_conditions(p, a, b)]   # noqa: E731
        self.assertEqual(keys("capability", "capability"), [])
        self.assertEqual(keys("capability", "deployment-economics"),
                         ["quality_threshold", "latency_threshold", "retries", "access"])
        self.assertEqual(keys("capability", "adoption"),
                         ["quality_threshold", "latency_threshold", "retries", "access", "switching"])
        self.assertEqual(keys("frontier-training", "adoption")[0], "training_to_capability")
        self.assertEqual(len(keys("adoption", "frontier-training")), 6)

    def test_request_cannot_skip_retries_access_or_switching(self):
        self.open_profile()
        self.frame()
        self.d("infer", "--topic", "models", "D-01", *self.RULE)
        self.d("rival", "--topic", "models", "D-01", "--rival", "Lower cost per successful job wins once both clear the bar.",
               "--assumption", "Above the bar capability buys nothing.", "--case", "B usable, lock ended, long horizon",
               "--rule-predicts", "stays on A", "--rival-predicts", "moves to B")
        msg = self.refused("discovery.py", "request", "--topic", "models", "D-01", "--question", "q", "--done-when", "d",
                           "--bound", "b", "--counts-for-rule", "x", "--counts-for-rival", "y",
                           "--covers", "quality_threshold,latency_threshold")
        self.assertIn("retries, access, switching", msg)
        self.assertEqual(self.trace("models")["requests"], [])
        r = self.request("models", covers=CONDITIONS)
        self.assertEqual({u["status"] for u in r["unknown"] if u["id"].startswith("B:")}, {"requested"})

    def test_a_condition_may_be_assumed_but_then_shows_as_a_gap(self):
        self.open_profile()
        self.frame()
        self.d("infer", "--topic", "models", "D-01", *self.RULE, "--assume", "switching=The buyer is free to move at no cost.")
        self.assertIn("not a condition", self.refused("discovery.py", "infer", "--topic", "models", "D-01", *self.RULE,
                                                      "--assume", "weather=fine"))
        self.d("rival", "--topic", "models", "D-01", "--rival", "Cost decides.", "--assumption", "a", "--case", "c",
               "--rule-predicts", "A", "--rival-predicts", "B")
        self.request("models", covers="quality_threshold,latency_threshold,retries,access")
        m = self.d("emit-map", "--topic", "models", "D-01", "--question", "Which model?")
        mp = claimmap.load(self.root / m["map"])
        self.assertEqual(mp["profile"], "system/profiles/ai-competition.json")
        self.assertTrue(any("assumed, not checked" in g["what"] for g in mp["gaps"]))
        self.assertEqual(len(mp["gaps"]), 5)

    def test_profile_loop_to_approval_and_then_a_covered_observation(self):
        turn = self.session("models")
        self.open_profile()
        self.frame()
        self.to_rival("models")
        self.request("models", covers=CONDITIONS)
        self.file_and_return(turn, "models", summary="HYPOTHETICAL figures as in the worked case.")
        answers = [x for k in CONDITIONS.split(",") for x in ("--answers", f"{k}=answered")]
        self.assertIn("did not ask", self.refused("discovery.py", "evidence", "--topic", "models", "D-01", "--request", "R-1",
                                                  "--reading", "both-scoped", "--note", "n", "--answers", "weather=fine"))
        e = self.d("evidence", "--topic", "models", "D-01", "--request", "R-1", "--reading", "both-scoped",
                   "--note", "A first, B after the lock", *answers)
        self.assertEqual([u["id"] for u in e["unknown"]], ["S:survives_or_changes"])
        self.d("case", "--file", str(CASE), "--topic", "models", "--attach", "D-01", "--json")
        self.assertIn("--rule-scope", self.refused("discovery.py", "resolve", "--topic", "models", "D-01",
                                                   "--outcome", "both-survive-scoped", "--reason", "r"))
        self.d("resolve", "--topic", "models", "D-01", "--outcome", "both-survive-scoped", "--reason", "by horizon",
               "--rule-scope", "until B is usable and the lock ends", "--rival-scope", "after, when the horizon repays switching",
               "--change", "rule:compare cost per successful job after the bar is cleared")
        p = self.d("propose", "--topic", "models", "D-01", "--op", "add-rule", "--statement", "After the bar, cost per successful job.",
                   "--scope", "one buyer, one job", "--changes-if", "a free buyer stays on the dearer model")["proposal"]
        r = self.d(*self.decide(p, "approve")["apply_with"][2:])
        self.assertEqual(r["framework_revision"], 1)
        t = self.trace("models")
        self.assertTrue(t["worked_case"]["result"]["hypothetical"])
        m = claimmap.load(self.root / self.d("emit-map", "--topic", "models", "D-01", "--question", "Which model?")["map"])
        self.assertEqual([c["status"] for c in m["claims"]], ["qualified", "qualified"])
        self.assertEqual(m["gaps"], [])
        c = self.open_profile("--coverage", "covered", "--covered-by", "FR-01")
        self.assertEqual(c["trace"], "D-02")
        self.assertTrue(c["stage"].startswith("covered by FR-01"))
        self.assertIn("closed", self.refused("discovery.py", "infer", "--topic", "models", "D-02", *self.RULE))


class WorkedDeploymentCase(unittest.TestCase):
    def spec(self):
        return json.loads(CASE.read_text(encoding="utf-8"))

    def test_the_file_says_it_is_hypothetical(self):
        self.assertIs(self.spec()["hypothetical"], True)
        self.assertTrue(discovery.render_case(discovery.deployment_case(self.spec())).startswith("HYPOTHETICAL"))

    def test_a_first_to_benchmark_b_cheaper_per_successful_job(self):
        r = discovery.deployment_case(self.spec())
        a, b = r["models"]["A"], r["models"]["B"]
        self.assertEqual(r["first_to_benchmark"], "A")
        self.assertTrue(a["eligible"] and b["eligible"])
        # A: 0.50 a try at 92%, three tries: (0.5 * 0.999488/0.92 + 0.000512 * 2) / 0.999488
        self.assertAlmostEqual(a["cost_per_successful_job"], 0.5 / 0.92 + 0.000512 * 2 / 0.999488, places=5)
        self.assertAlmostEqual(b["cost_per_successful_job"], 0.15 / 0.80 + 0.008 * 2 / 0.992, places=5)
        self.assertLess(b["cost_per_successful_job"], a["cost_per_successful_job"])

    def test_retries_lift_b_over_the_bar_and_the_latency_budget_caps_them(self):
        b = discovery.deployment_case(self.spec())["models"]["B"]
        self.assertEqual((b["attempts_allowed"], b["attempts_limited_by"]), (3, "latency budget"))
        self.assertAlmostEqual(b["job_success"], 0.992)
        s = self.spec()
        s["requirements"]["latency_budget_s"] = 25      # B gets one attempt: 80% < 97%
        r = discovery.deployment_case(s)
        self.assertFalse(r["models"]["B"]["clears_quality"])
        self.assertEqual({h["choice"] for h in r["horizons"]}, {"A"})

    def test_the_horizon_and_the_lock_decide(self):
        r = discovery.deployment_case(self.spec())
        h = {x["horizon_days"]: x for x in r["horizons"]}
        self.assertEqual({k: v["choice"] for k, v in h.items()}, {90: "A", 180: "A", 365: "B"})
        self.assertEqual(h[365]["plan"], "switch from A to B on day 120")
        self.assertFalse(h[365]["rule_and_cost_reading_agree"])
        self.assertIn("past this horizon", h[90]["notes"][0])
        self.assertIn("60 days remain", h[180]["notes"][0])       # 88 days needed to repay switching
        self.assertLess(h[365]["total_cost"], h[365]["cost_if_staying_on_start"])

    def test_no_switching_cost_or_lock_moves_the_buyer_sooner(self):
        s = self.spec()
        s["buyer"] = {"incumbent": "A", "locked_until_day": 0}
        s["models"]["B"]["switching_cost_to"] = 0
        h = {x["horizon_days"]: x for x in discovery.deployment_case(s)["horizons"]}
        self.assertEqual({k: v["choice"] for k, v in h.items()}, {90: "A", 180: "B", 365: "B"})
        self.assertEqual(h[180]["plan"], "switch from A to B on day 90")

    def test_access_capacity_below_the_buyers_volume_rules_b_out(self):
        s = self.spec()
        s["models"]["B"]["capacity_jobs_per_day"] = 1500
        r = discovery.deployment_case(s)
        self.assertFalse(r["models"]["B"]["clears_access"])
        self.assertEqual({h["choice"] for h in r["horizons"]}, {"A"})


class ClaimMapStatus(unittest.TestCase):
    def test_refuted_is_a_status_and_nonsense_is_not(self):
        self.assertIn("refuted", claimmap.CLAIM_STATUS)
        self.assertNotIn("disproved", claimmap.CLAIM_STATUS)


class Demonstration(unittest.TestCase):
    def test_the_demonstration_runs_clean(self):
        r = subprocess.run([sys.executable, "-I", str(TOOLS / "discovery_demo.py")], capture_output=True,
                           text=True, encoding="utf-8", timeout=600)
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr)
        self.assertIn("Every step behaved as the method requires", r.stdout)
        self.assertNotIn("CHECK FAIL", r.stdout)


if __name__ == "__main__":
    unittest.main()
