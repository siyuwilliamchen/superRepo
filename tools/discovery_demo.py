#!/usr/bin/env python
"""Runnable evidence for the discovery loop (LIFE-004): general mode and the AI competition
profile, each through the real Coordinator and Conversationalist, with an approval and a
rejection.

    python tools/discovery_demo.py            # runs in a scratch directory and prints a transcript
    python tools/discovery_demo.py --keep     # keep the scratch directory and print its path

Every step is a separate process against a scratch root (LIVEOS_ROOT), so nothing here touches
this repository's ledger, sessions or topics. Two things in the run are stand-ins and are
labelled where they appear: the research results (fixtures completed by a stand-in research
worker; nothing was fetched) and William's turns (typed by this script). Both fields and every
figure are hypothetical. The script exits 1 if any step behaves differently from what the
method requires.
"""
from pathlib import Path
import argparse, json, os, shlex, shutil, subprocess, sys, tempfile

REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "tools"
CASE = REPO / "system" / "methods" / "examples" / "deployment-case.json"
FAILED = []


class Run:
    def __init__(self, root):
        self.root = root
        self.env = dict(os.environ, LIVEOS_ROOT=str(root), LIVEOS_VAULTS=str(root / "no-vaults.json"),
                        LIVEOS_REMOTE_TIMEOUT="2")

    def __call__(self, tool, *args, refuse=False, show=None, raw=False):
        """Run one tool as a new process. `refuse` means the method requires this step to be
        refused. `show` picks the keys of the JSON answer worth printing."""
        r = subprocess.run([sys.executable, "-I", str(TOOLS / tool), *args], env=self.env,
                           capture_output=True, text=True, encoding="utf-8", timeout=120)
        text = (r.stdout + r.stderr).strip().replace(str(self.root), "<scratch>")
        print("$ python tools/" + tool + " " + " ".join(shlex.quote(a.replace(str(self.root), "<scratch>")) for a in args))
        ok = (r.returncode != 0) if refuse else (r.returncode == 0)
        try:
            data = json.loads(r.stdout)
            shown = json.loads(r.stdout.replace(str(self.root), "<scratch>"))
        except Exception:
            data = shown = None
        if refuse:
            print(f"  REFUSED (exit {r.returncode}): {text}")
        elif raw or data is None:
            print("\n".join("  " + l for l in text.splitlines()))
        else:
            picked = {k: shown[k] for k in (show or shown) if k in shown} if isinstance(shown, dict) else shown
            print("\n".join("  " + l for l in json.dumps(picked, ensure_ascii=False, indent=1).splitlines()))
        if not ok:
            FAILED.append(f"{tool} {args[0]}: expected {'a refusal' if refuse else 'success'}, exit {r.returncode}")
            print("  ^^^ NOT WHAT THE METHOD REQUIRES")
        print()
        return data if data is not None else text


def check(label, cond):
    print(f"  CHECK {'ok  ' if cond else 'FAIL'} {label}")
    if not cond:
        FAILED.append(label)


def head(title):
    print("\n" + "=" * 100 + f"\n{title}\n" + "=" * 100 + "\n")


def topic(root, tid, question):
    d = root / "topics" / tid
    d.mkdir(parents=True)
    (d / "index.md").write_text(f"# Topic: {tid} (hypothetical, for the LIFE-004 demonstration)\n\n"
                                f"## Governing question\n\n{question}\n", encoding="utf-8")


def research_returns(run, ticket, summary, sources, uncertainty):
    print("  [stand-in research worker: the result below is a fixture; nothing was fetched]")
    c = run("coordinator.py", "claim", "--worker", "research-agent", "--kind", "research", show=["claimed", "attempt_id"])
    run("coordinator.py", "complete", ticket, "--attempt-id", c["attempt_id"], "--summary", summary,
        "--sources", sources, "--uncertainty", uncertainty, show=["ticket", "state"])


def general_mode(run, root):
    head("PART 1. GENERAL MODE: an unfamiliar field, no profile (hypothetical: street trees and heat)")
    T, S = "street-trees", "S-demo-general"
    Q = "Where should the city plant street trees to lower summer heat?"
    topic(root, T, Q)
    run("conversationalist.py", "open", "--session", S, "--topic", T, "--question", Q,
        show=["session", "topic", "interpreter_map", "framework_proposals"])
    u1 = run("conversationalist.py", "turn", "--session", S, "--speaker", "william",
             "--text", "The survey says streets with more trees are cooler. Does that tell us where to plant?")["turn"]

    print("--- 1-2. Unknown detection: the observation, what it is supposed to predict, what is not known\n")
    run("discovery.py", "open", "--topic", T,
        "--observation", "In the 2025 street survey, streets with more than 20 trees per 100 m were on average 2.1 C cooler at 3 pm in July than streets with fewer than 5.",
        "--ref", "Urban/research/SURVEY-2025/findings.md", "--locator", "table 3", "--tag", "V",
        "--predicts", "Planting trees on the hottest streets will cool them", "--predicts-kind", "decision",
        "--unknown", "Whether the tree-lined streets were already cooler before the trees were planted")
    D = "D-01"

    print("--- 3. Structural inference: the reusable rule and the assumption it hides\n")
    run("discovery.py", "infer", "--topic", T, D,
        "--rule", "Adding street trees lowers a street's summer afternoon temperature.",
        "--hidden-assumption", "The trees cause the difference; tree-lined streets do not differ from bare ones in some other way that also cools them (width, paving, building height, traffic).",
        show=["stage", "unknown"])

    print("--- 4-5. The strongest rival, and a case where the two predict differently\n")
    run("discovery.py", "rival", "--topic", T, D,
        "--rival", "Streets that already run cooler are the ones that got and kept trees.",
        "--assumption", "Narrow, lightly paved, low-traffic streets are both cooler and easier places for trees to survive.",
        "--case", "A street planted under a programme, with paving and traffic unchanged",
        "--rule-predicts", "Cooler streets have more trees", "--rival-predicts", "cooler streets have more trees.",
        refuse=True)
    run("discovery.py", "rival", "--topic", T, D,
        "--rival", "Streets that already run cooler are the ones that got and kept trees; planting on a hot street changes little.",
        "--assumption", "Narrow, lightly paved, low-traffic streets are both cooler and easier places for trees to survive.",
        "--case", "A hot street planted under a programme, measured before and after, with paving and traffic unchanged",
        "--rule-predicts", "the street's July afternoon temperature falls after planting",
        "--rival-predicts", "the temperature stays within normal year-to-year variation",
        show=["stage"])

    print("--- A resolution before any evidence is refused\n")
    run("discovery.py", "resolve", "--topic", T, D, "--outcome", "rule-survives",
        "--reason", "the survey is large", refuse=True)

    print("--- 6. The bounded evidence request, filed by the Conversationalist, answered by Research\n")
    q1 = "Is there a before-and-after temperature record for streets planted under a municipal programme, with paving and traffic unchanged?"
    r = run("discovery.py", "request", "--topic", T, D, "--question", q1,
            "--done-when", "Return the before and after July afternoon temperatures with locators, or say that no such record was found.",
            "--bound", "The city's own programme reports 2015-2025 and at most three published studies; stop there.",
            "--counts-for-rule", "A fall after planting larger than the year-to-year variation on unplanted control streets",
            "--counts-for-rival", "No fall beyond that variation",
            "--covers", "X-1", show=["stage", "file_with"])
    print("--- Reading evidence before the request has a receipt is refused\n")
    run("discovery.py", "evidence", "--topic", T, D, "--request", "R-1", "--reading", "rule", "--note", "expected", refuse=True)
    a = run("conversationalist.py", "ask", "--session", S, "--turn", u1, "--kind", "research",
            "--slug", "d-01-r-1", "--question", q1, "--done-when", r["file_with"][-1], show=["receipt", "say"])
    run("discovery.py", "filed", "--topic", T, D, "--request", "R-1", "--ticket", a["receipt"], show=["stage"])
    print("--- Reading the result before Research has returned is refused\n")
    run("discovery.py", "evidence", "--topic", T, D, "--request", "R-1", "--reading", "rule", "--note", "expected", refuse=True)
    research_returns(run, a["receipt"],
                     "HYPOTHETICAL FIXTURE. Not found within the bound: the programme reports give planting counts and survival rates but no temperature readings; the three studies compare different streets at one date, as the survey does.",
                     "Urban/research/PROGRAMME-REPORTS/findings.md",
                     "No before-and-after record exists in the scope searched.")
    run("discovery.py", "evidence", "--topic", T, D, "--request", "R-1", "--reading", "neither",
        "--note", "The search returned comparisons between streets, which both readings predict equally.",
        show=["stage", "evidence"])

    print("--- 7. Insufficient evidence: the rule cannot be declared the survivor; both readings stay open\n")
    run("discovery.py", "resolve", "--topic", T, D, "--outcome", "rule-survives", "--reason", "nothing contradicted it", refuse=True)
    res = run("discovery.py", "resolve", "--topic", T, D, "--outcome", "unresolved",
              "--reason", "Nothing returned distinguishes cause from selection; both readings fit every comparison found.",
              "--survives", "The observation itself: tree-lined streets are cooler in the survey.",
              "--change", "case:The planting decision cannot yet rest on the survey alone.",
              show=["stage", "resolution", "next"])
    check("unresolved keeps both readings open", res["resolution"]["rivals_kept_open"] is True)
    run("discovery.py", "propose", "--topic", T, D, "--op", "add-rule", "--statement", "Trees cool streets.",
        "--scope", "all streets", "--changes-if", "never", refuse=True)
    m = run("discovery.py", "emit-map", "--topic", T, D, "--question", Q)
    check("the claim map carries the rival as open", m["rival_status"] == "open")
    run("claimmap.py", "validate", str(root / m["map"]), raw=True)
    ctx = run("conversationalist.py", "open", "--session", S, show=["interpreter_map"])
    check("the Conversationalist sees the open rival", ctx["interpreter_map"]["open_rivals"] == ["RV-01"])

    print("--- Second round: a sharper request returns one discriminating record; the case resolves\n")
    q2 = "For the 2019 Elm Road planting, what were the July afternoon temperatures in the three years before and the three years after, against two unplanted control streets?"
    r = run("discovery.py", "request", "--topic", T, D, "--question", q2,
            "--done-when", "Return the six yearly readings for Elm Road and both control streets with locators, or say which are missing.",
            "--bound", "The city sensor archive for those three streets, 2016-2022 only.",
            "--counts-for-rule", "A fall on Elm Road after 2019 that the control streets do not show",
            "--counts-for-rival", "Elm Road moves with the control streets",
            "--covers", "X-1", show=["stage"])
    u2 = run("conversationalist.py", "turn", "--session", S, "--speaker", "william",
             "--text", "Then check the one street where we do have sensors.")["turn"]
    a = run("conversationalist.py", "ask", "--session", S, "--turn", u2, "--kind", "research",
            "--slug", "d-01-r-2", "--question", q2, "--done-when", r["file_with"][-1], show=["receipt"])
    run("discovery.py", "filed", "--topic", T, D, "--request", "R-2", "--ticket", a["receipt"], show=["stage"])
    research_returns(run, a["receipt"],
                     "HYPOTHETICAL FIXTURE. Elm Road fell from a 33.4 C mean (2016-2018) to 31.9 C (2020-2022); the two control streets moved by +0.1 C and -0.2 C. Paving and traffic counts on Elm Road were unchanged.",
                     "Urban/research/SENSOR-ARCHIVE/findings.md table 2",
                     "One street, one climate, three years each side.")
    run("discovery.py", "evidence", "--topic", T, D, "--request", "R-2", "--reading", "rule",
        "--note", "A fall of 1.5 C that neither control shows is what the rule predicts and the rival does not.",
        "--answers", "X-1=Elm Road was among the hotter streets before planting (33.4 C against a 32.6 C district mean).",
        show=["stage"])
    run("discovery.py", "resolve", "--topic", T, D, "--outcome", "rule-survives",
        "--reason", "On the one street with a before-and-after record, the temperature fell and the controls did not.",
        "--survives", "The rule, on Elm Road.", "--survives", "The rival as a warning about every between-street comparison.",
        "--change", "rule:Treat tree planting as a cause of cooling when choosing streets.",
        show=["stage", "next"])
    p = run("discovery.py", "propose", "--topic", T, D, "--op", "add-rule",
            "--statement", "Adding street trees lowers a street's summer afternoon temperature.",
            "--scope", "Streets in this city where paving and traffic stay as they are",
            "--changes-if", "A second planted street with controls shows no fall",
            "--objection", "One street in one climate; the between-street survey still cannot separate cause from selection.",
            show=["stage", "proposal"])["proposal"]

    print("--- Human approval: the Conversationalist puts the proposal to William; he rejects it\n")
    ctx = run("conversationalist.py", "open", "--session", S, show=["framework_proposals"])
    check("the proposal waits in the Conversationalist's context", len(ctx["framework_proposals"]) == 1)
    up = run("conversationalist.py", "turn", "--session", S, "--speaker", "partner", "--text", p["ask_william"])["turn"]
    print("--- The partner's own turn cannot stand in for William's decision\n")
    run("conversationalist.py", "decide", "--session", S, "--turn", up, "--proposal", p["ref"], "--verdict", "approve", refuse=True)
    print("--- Nothing can be adopted while no decision is recorded\n")
    run("discovery.py", "apply-decision", "--topic", T, D, "--session", S, "--decision", "DC-1", refuse=True)
    uw = run("conversationalist.py", "turn", "--session", S, "--speaker", "william",
             "--text", "No. One street is a result about Elm Road, not a rule for the city. Keep it as a case and find a second street.")["turn"]
    d = run("conversationalist.py", "decide", "--session", S, "--turn", uw, "--proposal", p["ref"],
            "--verdict", "reject", "--reason", "One street is not enough to adopt a city-wide rule.")
    ap = run("discovery.py", "apply-decision", "--topic", T, D, "--session", S, "--decision", d["decision"])
    check("rejection leaves the framework unchanged at revision 0", ap["framework_changed"] is False and ap["framework_revision"] == 0)
    check("no framework file was written", not (root / "topics" / T / "framework").exists())
    run("discovery.py", "emit-map", "--topic", T, D, show=["map", "rival_status", "difference"])
    run("discovery.py", "show", "--topic", T, D, raw=True)
    run("discovery.py", "validate", "--topic", T, D, raw=True)


def profile_mode(run, root):
    head("PART 2. AI COMPETITION PROFILE: the worked deployment case (hypothetical models A and B)")
    T, S = "model-choice", "S-demo-profile"
    Q = "Which model should the finance team run its invoice workload on over the next year?"
    topic(root, T, Q)
    run("conversationalist.py", "open", "--session", S, "--topic", T, "--question", Q, show=["session", "topic"])
    u1 = run("conversationalist.py", "turn", "--session", S, "--speaker", "william",
             "--text", "A hit the benchmark months before B. So A wins and we stay on A?")["turn"]
    obs = ["--observation", "Model A reached the 90 percent mark on the invoice-extraction benchmark 75 days before model B. (Hypothetical.)",
           "--ref", "system/methods/examples/deployment-case.json", "--locator", "models.A.benchmark_day, models.B.benchmark_day", "--tag", "G",
           "--predicts", "The finance team should run its invoice workload on A for the next year", "--predicts-kind", "decision"]

    print("--- The profile refuses an observation that does not say which layer it sits on\n")
    run("discovery.py", "open", "--topic", T, "--profile", "ai-competition", *obs, refuse=True)
    o = run("discovery.py", "open", "--topic", T, "--profile", "ai-competition", *obs,
            "--layer", "capability", "--predicts-layer", "adoption")
    check("the jump from capability to adoption raises five unknown conditions",
          sorted(u["id"] for u in o["unknown"] if u["id"].startswith("B:")) ==
          ["B:access", "B:latency_threshold", "B:quality_threshold", "B:retries", "B:switching"])
    D = "D-01"

    print("--- The profile's framing questions come before any rule\n")
    rule = ["--rule", "The model that reaches a capability benchmark first is the one a buyer should deploy.",
            "--hidden-assumption", "A benchmark lead carries through to the cost of a finished job for this buyer, and the buyer has no cheaper option it is free to move to."]
    run("discovery.py", "infer", "--topic", T, D, *rule, refuse=True)
    run("discovery.py", "frame", "--topic", T, D,
        "--answer", "what_competition=Which model does one finance team's invoice workload run on; not who reached a benchmark first.",
        "--answer", "for_whom=A buyer already running A under contract, 2,000 invoices a day.",
        "--answer", "time_horizon=The next 365 days, with checks at 90 and 180.", show=["stage", "unknown"])
    run("discovery.py", "infer", "--topic", T, D, *rule, show=["stage"])
    run("discovery.py", "rival", "--topic", T, D,
        "--rival", "Once both models clear the buyer's quality and latency requirements, the one with the lower cost per successful job wins the workload, as soon as access and switching allow.",
        "--assumption", "Above the requirement extra capability buys nothing for this job; retries can lift a weaker model over the requirement inside the latency budget.",
        "--case", "B has cleared the requirements and is available, the buyer's contract lock on A has ended, and the horizon is long enough to repay the cost of switching",
        "--rule-predicts", "the buyer stays on A", "--rival-predicts", "the buyer moves to B", show=["stage"])

    print("--- An evidence request that skips retries, access and switching is refused\n")
    q = "For the invoice job, what are each model's price per attempt, chance an attempt succeeds, latency, retry limit, capacity and availability date, and what does switching cost this buyer and when is it free to switch?"
    req = ["--question", q,
           "--done-when", "Return every figure with a locator, or name the ones that could not be found.",
           "--bound", "The two providers' published price and limits pages, the buyer's contract, and the buyer's own pilot logs; no forecasts.",
           "--counts-for-rule", "B fails the quality or latency requirement even with retries, or is not cheaper per successful job",
           "--counts-for-rival", "B clears both requirements and costs less per successful job, and the saving repays switching inside the horizon"]
    run("discovery.py", "request", "--topic", T, D, *req, "--covers", "quality_threshold,latency_threshold", refuse=True)
    r = run("discovery.py", "request", "--topic", T, D, *req,
            "--covers", "quality_threshold,latency_threshold,retries,access,switching", show=["stage", "unknown"])
    a = run("conversationalist.py", "ask", "--session", S, "--turn", u1, "--kind", "research",
            "--slug", "d-01-r-1", "--question", q, "--done-when", r["file_with"][-1], show=["receipt", "say"])
    run("discovery.py", "filed", "--topic", T, D, "--request", "R-1", "--ticket", a["receipt"], show=["stage"])
    research_returns(run, a["receipt"],
                     "HYPOTHETICAL FIXTURE, figures as in system/methods/examples/deployment-case.json. A: 0.50 per attempt, 92% per attempt, 10 s, 3 attempts, capacity 5,000 a day, available now. B: 0.15 per attempt, 80% per attempt, 14 s, 4 attempts, capacity 3,000 a day, available from day 90. Buyer: 97% of jobs inside 45 s, 2,000 a day, a failed job costs 2.00 in manual handling; contract lock on A to day 120; moving to B costs 60,000 once.",
                     "system/methods/examples/deployment-case.json",
                     "All figures are invented for the demonstration.")

    print("--- The arithmetic of the worked case: retries, latency, access, switching, by horizon\n")
    case = run("discovery.py", "case", "--file", str(CASE), "--topic", T, "--attach", D, raw=True)
    cj = json.loads(subprocess.run([sys.executable, "-I", str(TOOLS / "discovery.py"), "case", "--file", str(CASE), "--json"],
                                   capture_output=True, text=True, encoding="utf-8", env=run.env).stdout)
    by_h = {h["horizon_days"]: h["choice"] for h in cj["horizons"]}
    check("A is first to the benchmark", cj["first_to_benchmark"] == "A")
    check("B costs less per successful job once both clear the requirements",
          cj["models"]["B"]["eligible"] and cj["models"]["A"]["eligible"]
          and cj["models"]["B"]["cost_per_successful_job"] < cj["models"]["A"]["cost_per_successful_job"])
    check("the answer depends on the horizon: A at 90 and 180 days, B at 365", by_h == {90: "A", 180: "A", 365: "B"})
    tight = json.loads(CASE.read_text(encoding="utf-8"))
    tight["requirements"]["latency_budget_s"] = 25
    tp = root / "case-tight-latency.json"
    tp.write_text(json.dumps(tight), encoding="utf-8")
    print("--- The same case with a 25 s latency budget: B gets one attempt, misses the quality requirement, and A wins at every horizon\n")
    run("discovery.py", "case", "--file", str(tp), raw=True)

    run("discovery.py", "evidence", "--topic", T, D, "--request", "R-1", "--reading", "both-scoped",
        "--note", "The figures put A ahead until B is usable and the lock ends, and B ahead after that when the horizon repays switching.",
        "--answers", "quality_threshold=Both clear 97%: A 99.9% and B 99.2% with three attempts.",
        "--answers", "latency_threshold=Both fit: three attempts each inside 45 s (B is capped at three by the budget, not by its retry limit).",
        "--answers", "retries=Cost per successful job 0.5445 on A and 0.2036 on B, counting retries and failed jobs.",
        "--answers", "access=A available now at 5,000 a day; B from day 90 at 3,000 a day; the buyer needs 2,000.",
        "--answers", "switching=Locked to A until day 120; moving costs 60,000, repaid after 88 days of saving.",
        show=["stage", "unknown"])
    run("discovery.py", "resolve", "--topic", T, D, "--outcome", "both-survive-scoped",
        "--reason", "Each reading is right over a different stretch of time and for a different buyer.",
        "--rule-scope", "Before the later model clears the requirements and is available, and for a buyer whose lock or switching cost outlasts the horizon (here: 90 and 180 days).",
        "--rival-scope", "After both clear quality and latency, for a buyer free to switch with a horizon that repays it (here: 365 days).",
        "--survives", "Benchmark order still says who is usable first.",
        "--change", "rule:Benchmark order alone no longer predicts the deployment choice; compare cost per successful job after the requirements are cleared, then access and switching.",
        show=["stage", "next"])
    p = run("discovery.py", "propose", "--topic", T, D, "--op", "add-rule",
            "--statement", "Being first to a benchmark predicts deployment only until a second model clears the buyer's quality and latency requirements. After that, compare cost per successful job (with retries and failed jobs), then check access, then check whether the horizon repays switching.",
            "--scope", "A buyer choosing a model for one defined job with stated quality, latency and volume requirements",
            "--changes-if", "A buyer free to switch, with a horizon that repays it, stays on the dearer first mover for a reason not in this list",
            "--objection", "Built on one invented case; the list of constraints may be incomplete (compliance, integration risk).",
            show=["proposal"])["proposal"]

    print("--- Human approval: William approves; only then is the framework revised\n")
    ctx = run("conversationalist.py", "open", "--session", S, show=["framework_proposals"])
    check("the proposal waits in the Conversationalist's context", len(ctx["framework_proposals"]) == 1)
    run("conversationalist.py", "turn", "--session", S, "--speaker", "partner", "--text", p["ask_william"], show=["turn"])
    check("framework is still at revision 0 before the decision", not (root / "topics" / T / "framework").exists())
    uw = run("conversationalist.py", "turn", "--session", S, "--speaker", "william",
             "--text", "Approved. Use that rule for this topic, and keep the objection attached to it.")["turn"]
    d = run("conversationalist.py", "decide", "--session", S, "--turn", uw, "--proposal", p["ref"], "--verdict", "approve")
    ap = run("discovery.py", "apply-decision", "--topic", T, D, "--session", S, "--decision", d["decision"])
    check("approval writes framework revision 1", ap["framework_changed"] is True and ap["framework_revision"] == 1)
    fw = run("discovery.py", "framework", "--topic", T)
    check("the adopted rule names William's turn and words", fw["rules"][0]["adopted_by"]["turn"] == uw
          and fw["rules"][0]["adopted_by"]["words"].startswith("Approved."))
    run("discovery.py", "emit-map", "--topic", T, D, "--question", Q)
    run("discovery.py", "show", "--topic", T, D, raw=True)
    run("discovery.py", "validate", "--topic", T, D, raw=True)
    ctx = run("conversationalist.py", "open", "--session", S, show=["framework_proposals", "interpreter_map"])
    check("nothing is left waiting for William", ctx["framework_proposals"] == [])

    print("--- Unknown detection, the other way: a later observation the adopted rule already covers needs no loop\n")
    c = run("discovery.py", "open", "--topic", T, "--profile", "ai-competition",
            "--observation", "Model C reached the same benchmark 30 days before model D. (Hypothetical.)",
            "--ref", "system/methods/examples/deployment-case.json", "--locator", "n/a (invented)", "--tag", "G",
            "--layer", "capability", "--predicts", "A buyer should deploy C", "--predicts-kind", "decision",
            "--predicts-layer", "adoption", "--coverage", "covered", "--covered-by", "FR-01",
            "--coverage-note", "FR-01 says what to compare; this is a new case of it, not a new rule.",
            show=["trace", "stage", "coverage"])
    check("a covered observation closes at once", c["stage"].startswith("covered by FR-01"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(tempfile.mkdtemp(prefix="liveos-discovery-demo-"))
    try:
        (root / "workflow").mkdir()
        shutil.copy(REPO / "workflow" / "roster.json", root / "workflow" / "roster.json")
        print("Discovery loop demonstration (LIFE-004). Scratch root: <scratch>; nothing in this repository is written.")
        print("Stand-ins: research results are fixtures; William's turns are typed by the script. All content is hypothetical.")
        run = Run(root)
        general_mode(run, root)
        profile_mode(run, root)
        head("RESULT")
        if FAILED:
            print(f"{len(FAILED)} step(s) did not behave as the method requires:")
            for f in FAILED:
                print("  - " + f)
        else:
            print("Every step behaved as the method requires: refusals were refused, the unresolved case kept both\n"
                  "readings, the rejection changed nothing, and the approval produced framework revision 1.")
    finally:
        if a.keep:
            print(f"\nScratch root kept at {root}")
        else:
            shutil.rmtree(root, ignore_errors=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
