#!/usr/bin/env python
"""discovery: the Interpreter's discovery and correction loop (LIFE-004, minimum prototype).

Source: the 2026-11-28 research record "From Artificial Intelligence to Cognitive Systems",
LIFE-004: "executable loop for unknown detection, structural inference, counterexample
retrieval and framework revision, with human approval"; pages 5-8: propose a reusable rule,
predict, seek new evidence, revise at the appropriate level.

One trace per observation, at topics/<topic>/discovery/D-NN.json. The model that plays the
Interpreter supplies every sentence; this tool is the ordinary code around it. It keeps the
order of the steps, shows what is still unknown, refuses the shortcuts the method forbids, and
writes the result where the other roles already look. No model call is made here, and nothing
is fetched: new evidence arrives only as the result of a research ticket in the Coordinator's
ledger.

  open            the observation, what decision or outcome it is supposed to predict, and
                  whether anything already adopted covers it        (unknown detection)
  frame           answer the profile's framing questions            (profile mode only)
  infer           the reusable rule and its hidden assumption       (structural inference)
  rival           the strongest plausible rival and the case where the two predict differently
  request         one bounded evidence request; prints the Conversationalist command to file it
  filed           record the Coordinator's receipt for that request
  evidence        read the finished research ticket from the ledger (counterexample retrieval)
  resolve         what survives, what changes and at which level; unresolved keeps both readings
  propose         a framework change, waiting for William's decision
  apply-decision  adopt or drop the proposal according to the decision the Conversationalist
                  recorded (framework revision, with human approval)
  emit-map        write the trace into the next claim-map revision (tools/claimmap.py format)
  show, unknowns, pending, framework, validate, profile
  case            the worked deployment case: cost per successful job with retries, access
                  and switching

General mode needs no profile: the seven slots of the trace are the method. A profile
(system/profiles/<id>.json) adds framing questions and layers that must be kept apart.

What the tool enforces:
  - a rival whose prediction is the same as the rule's is refused: there is no case to test;
  - an evidence request without a bound and a done-when test is refused;
  - evidence enters only from a research ticket that the ledger shows finished;
  - without evidence that tells the readings apart, the only resolution is `unresolved`, both
    readings stay open, and no framework change can be proposed;
  - a framework change is written only after a decision by William, recorded in his session by
    tools/conversationalist.py `decide`, that names this exact version of the proposal.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # python -I drops the script dir
import vaults                                                # noqa: E402
import coordinator as co                                     # noqa: E402  read-only use of the ledger
import claimmap                                              # noqa: E402

SCHEMA_VERSION = 1
PROFILES = Path(__file__).resolve().parents[1] / "system" / "profiles"
GENERAL = "general (no domain profile)"
TAGS = tuple(claimmap.LEVELS)
PREDICT_KINDS = ("decision", "outcome")
COVERAGE = ("unexplained", "contradicts", "covered")
READINGS = ("rule", "rival", "both-scoped", "against-both", "neither")
OUTCOMES = ("rule-survives", "rival-survives", "both-survive-scoped", "both-fail", "unresolved")
CHANGE_LEVELS = ("case", "rule", "distinction", "question")
FRAMEWORK_LEVELS = ("rule", "distinction")          # a change here needs William's approval
OPS = ("add-rule", "revise-rule", "retire-rule", "add-distinction")
SLOTS = (
    ("observation", "the observation, with where it was seen"),
    ("predicts", "what decision or outcome the observation is supposed to predict"),
    ("hidden_assumption", "the hidden assumption that carries the observation to the prediction"),
    ("rival", "the strongest plausible rival reading"),
    ("divergence", "a case where the rule and the rival predict different things"),
    ("evidence_request", "a bounded request for the evidence that would tell them apart"),
    ("survives_or_changes", "what survives and what changes"),
)


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def die(msg):
    raise SystemExit("discovery: " + msg)


def _norm(s):
    return " ".join(re.sub(r"[^\w\s]", " ", str(s).lower()).split())


def _pairs(items, what):
    out = {}
    for it in items or []:
        if "=" not in it:
            die(f"{what} is written key=text, got {it!r}")
        k, v = it.split("=", 1)
        if not v.strip():
            die(f"{what} {k!r} has no text")
        out[k.strip()] = v.strip()
    return out


# ----------------------------------------------------------------------------- profiles

def load_profile(pid):
    if not pid:
        return None
    p = PROFILES / f"{pid}.json"
    if not p.is_file():
        die(f"no profile {pid!r} (looked for {p}); general mode needs none: leave --profile out")
    return json.loads(p.read_text(encoding="utf-8"))


def bridge_conditions(profile, layer_from, layer_to):
    """Every condition on the way from one layer to another. Bridges chain along the profile's
    layer order, in either direction."""
    order = [l["id"] for l in profile["layers"]]
    i, j = order.index(layer_from), order.index(layer_to)
    if i == j:
        return []
    lo, hi = min(i, j), max(i, j)
    out = []
    for b in profile.get("bridges", []):
        bi, bj = order.index(b["from"]), order.index(b["to"])
        if lo <= min(bi, bj) and max(bi, bj) <= hi:
            for c in b["conditions"]:
                out.append({**c, "bridge": f"{b['from']} -> {b['to']}"})
    return out


# ----------------------------------------------------------------------------- storage

def topic_dir(topic):
    d = vaults.resolve(f"topics/{topic}")
    if not d or not (d / "index.md").is_file():
        die(f"no topic index topics/{topic}/index.md; the loop starts from a governing question. "
            "Looked in: " + "; ".join(vaults.where_to_look(f"topics/{topic}/index.md")))
    return d


def trace_path(topic, did):
    return topic_dir(topic) / "discovery" / f"{did}.json"


def load_trace(topic, did):
    p = trace_path(topic, did)
    if not p.is_file():
        die(f"no trace {did} for topic {topic}")
    return json.loads(p.read_text(encoding="utf-8"))


def save_trace(t, step):
    t.setdefault("history", []).append({"at": now(), "step": step})
    co.write_atomic(trace_path(t["topic"], t["id"]), t)


def all_traces(topic):
    d = topic_dir(topic) / "discovery"
    out = []
    if d.is_dir():
        for p in sorted(d.glob("D-*.json")):
            out.append(json.loads(p.read_text(encoding="utf-8")))
    return out


def latest_framework(topic, tdir=None):
    """(revision, framework). Revision 0 with no rules when nothing has been adopted."""
    d = (tdir or topic_dir(topic)) / "framework"
    best, n = None, 0
    if d.is_dir():
        for p in d.glob("framework-r*.json"):
            m = re.match(r"framework-r(\d+)\.json$", p.name)
            if m and int(m.group(1)) > n:
                best, n = p, int(m.group(1))
    if not best:
        return 0, {"schema_version": SCHEMA_VERSION, "topic": topic, "revision": 0,
                   "previous_revision": None, "rules": [], "distinctions": [], "approval": None}
    return n, json.loads(best.read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------- unknown detection

def unknowns(t):
    """Everything the trace does not yet know, with where the gap comes from. Derived from the
    trace each time, never stored: a slot is open until its text exists."""
    out = []
    res = t.get("resolution")
    filled = {
        "observation": bool(t.get("observation")),
        "predicts": bool(t.get("predicts")),
        "hidden_assumption": bool((t.get("rule") or {}).get("hidden_assumption")),
        "rival": bool(t.get("rival")),
        "divergence": bool(t.get("divergence")),
        "evidence_request": bool(t.get("requests")),
        "survives_or_changes": bool(res),
    }
    for key, what in SLOTS:
        out.append({"id": f"S:{key}", "source": "trace slot", "what": what,
                    "status": "answered" if filled[key] else "open"})
    profile = load_profile(t.get("profile"))
    if profile:
        answers = (t.get("framing") or {})
        for f in profile["framing"]:
            out.append({"id": f"F:{f['key']}", "source": "profile framing", "what": f["ask"],
                        "status": "answered" if answers.get(f["key"]) else "open",
                        "answer": answers.get(f["key"])})
        lf, lt = (t.get("observation") or {}).get("layer"), (t.get("predicts") or {}).get("layer")
        if lf and lt:
            for c in bridge_conditions(profile, lf, lt):
                out.append(_condition_row(t, f"B:{c['key']}", f"profile bridge {c['bridge']}", c["ask"]))
    for u in t.get("declared_unknowns", []):
        out.append(_condition_row(t, u["id"], "interpreter", u["what"]))
    return out


def _condition_row(t, uid, source, what):
    key = uid.split(":", 1)[1] if uid[:2] in ("B:",) else uid
    state = (t.get("conditions") or {}).get(key)
    if state and state.get("status") == "answered":
        return {"id": uid, "source": source, "what": what, "status": "answered",
                "answer": state["text"], "by": state.get("by")}
    if state and state.get("status") == "assumed":
        return {"id": uid, "source": source, "what": what, "status": "assumed", "answer": state["text"]}
    covered = [r["id"] for r in t.get("requests", []) if key in r.get("covers", [])]
    if covered:
        return {"id": uid, "source": source, "what": what, "status": "requested", "request": covered[-1]}
    return {"id": uid, "source": source, "what": what, "status": "open"}


def open_unknowns(t, sources=None):
    return [u for u in unknowns(t) if u["status"] == "open" and (sources is None or u["source"].split()[0] in sources)]


def condition_keys(t):
    return [u["id"].split(":", 1)[1] if u["id"].startswith("B:") else u["id"]
            for u in unknowns(t) if u["source"].startswith("profile bridge") or u["source"] == "interpreter"]


def stage(t):
    if t.get("closed"):
        return t["closed"]
    props = t.get("proposals", [])
    if props:
        return {"awaiting-approval": "awaiting William's decision", "approved": "adopted",
                "rejected": "rejected by William; framework unchanged",
                "stale": "proposal stale; propose again"}[props[-1]["status"]]
    if t.get("resolution"):
        return "resolved: " + t["resolution"]["outcome"]
    if t.get("evidence"):
        return "evidence in; resolve next"
    if any(r.get("ticket") for r in t.get("requests", [])):
        return "waiting for research"
    if t.get("requests"):
        return "request written; file it through the Conversationalist"
    if t.get("rival"):
        return "rival stated; write the evidence request"
    if t.get("rule"):
        return "rule proposed; state the rival"
    return "opened; infer the rule"


def summary(t):
    return {"trace": t["id"], "topic": t["topic"], "mode": t["mode"], "profile": t.get("profile"),
            "stage": stage(t), "unknown": [{k: u[k] for k in ("id", "what", "status")}
                                           for u in unknowns(t) if u["status"] in ("open", "requested")]}


def out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1))
    return 0


# ----------------------------------------------------------------------------- steps

def cmd_open(a):
    tdir = topic_dir(a.topic)
    profile = load_profile(a.profile)
    if a.tag not in TAGS:
        die(f"--tag is one of {' '.join(TAGS)}")
    if profile:
        layers = [l["id"] for l in profile["layers"]]
        for flag, v in (("--layer", a.layer), ("--predicts-layer", a.predicts_layer)):
            if v not in layers:
                die(f"profile {profile['id']} needs {flag}, one of: {', '.join(layers)}. "
                    "Saying which layer an observation sits on is the first distinction it asks for")
    rev, fw = latest_framework(a.topic, tdir)
    adopted = {r["id"]: r for r in fw["rules"] if r.get("status") == "adopted"}
    cited = [c for c in (a.covered_by or "").split(",") if c]
    for c in cited:
        if c not in adopted:
            die(f"--covered-by {c}: no adopted rule with that id in framework r{rev}")
    coverage = a.coverage or "unexplained"
    if coverage in ("covered", "contradicts") and not cited:
        die(f"--coverage {coverage} names the adopted rule with --covered-by FR-NN")
    if coverage == "unexplained" and cited:
        die("--covered-by is given, so say whether the observation is covered by the rule or contradicts it")
    n = 1 + max([int(p.stem.split("-")[1]) for p in (tdir / "discovery").glob("D-*.json")] or [0]) \
        if (tdir / "discovery").is_dir() else 1
    t = {"schema_version": SCHEMA_VERSION, "id": f"D-{n:02d}", "topic": a.topic,
         "mode": "profile" if profile else "general", "profile": profile["id"] if profile else None,
         "opened": now(), "by": {"worker": a.worker, "tool": a.tool, "model": a.model},
         "observation": {"text": a.observation, "ref": a.ref, "locator": a.locator, "tag": a.tag,
                         "layer": a.layer},
         "predicts": {"text": a.predicts, "kind": a.predicts_kind, "layer": a.predicts_layer},
         "coverage": {"verdict": coverage, "rules": cited, "framework_revision": rev,
                      "note": a.coverage_note},
         "declared_unknowns": [{"id": f"X-{i + 1}", "what": u} for i, u in enumerate(a.unknown or [])],
         "framing": {}, "conditions": {}, "requests": [], "evidence": [], "proposals": [],
         "history": []}
    if coverage == "covered":
        t["closed"] = f"covered by {', '.join(cited)}; no loop needed"
    save_trace(t, "open")
    s = summary(t)
    s["coverage"] = t["coverage"]
    if profile and a.layer != a.predicts_layer:
        s["level_jump"] = (f"The observation sits on '{a.layer}' and the prediction on '{a.predicts_layer}'. "
                           f"Each condition between them is unknown until it is assumed in so many words, "
                           f"answered by evidence, or put in the evidence request.")
    return out(s)


def cmd_frame(a):
    t = load_trace(a.topic, a.trace)
    profile = load_profile(t.get("profile"))
    if not profile:
        die("general mode has no framing questions; go on to infer")
    keys = [f["key"] for f in profile["framing"]]
    for k, v in _pairs(a.answer, "--answer").items():
        if k not in keys:
            die(f"profile {profile['id']} has no framing question {k!r}; it asks: {', '.join(keys)}")
        t["framing"][k] = v
    save_trace(t, "frame")
    return out(summary(t))


def cmd_infer(a):
    t = load_trace(a.topic, a.trace)
    if t.get("closed"):
        die(f"{t['id']} is closed: {t['closed']}")
    missing = open_unknowns(t, {"profile"})
    missing = [u for u in missing if u["id"].startswith("F:")]
    if missing:
        die("the profile's framing questions come before any rule: " +
            "; ".join(f"{u['id'][2:]} ({u['what']})" for u in missing))
    keys = condition_keys(t)
    for k, v in _pairs(a.assume, "--assume").items():
        if k not in keys:
            die(f"--assume {k}: not a condition of this trace ({', '.join(keys) or 'none'})")
        t["conditions"][k] = {"status": "assumed", "text": v}
    t["rule"] = {"statement": a.rule, "hidden_assumption": a.hidden_assumption,
                 "target": (t["coverage"]["rules"] or [None])[0] if t["coverage"]["verdict"] == "contradicts" else None}
    save_trace(t, "infer")
    return out(summary(t))


def cmd_rival(a):
    t = load_trace(a.topic, a.trace)
    if not t.get("rule"):
        die("state the rule first (infer); a rival is a rival of something")
    if _norm(a.rule_predicts) == _norm(a.rival_predicts):
        die("the rule and the rival predict the same thing in this case, so the case cannot tell them "
            "apart. Find a case where they diverge, or admit they are one reading")
    if _norm(a.rival) == _norm(t["rule"]["statement"]):
        die("the rival restates the rule")
    t["rival"] = {"statement": a.rival, "assumption": a.assumption}
    t["divergence"] = {"case": a.case, "rule_predicts": a.rule_predicts, "rival_predicts": a.rival_predicts}
    save_trace(t, "rival")
    return out(summary(t))


def cmd_request(a):
    t = load_trace(a.topic, a.trace)
    if not t.get("divergence"):
        die("the evidence request asks for the case where the readings diverge; state the rival first")
    covers = [c for c in (a.covers or "").split(",") if c]
    keys = condition_keys(t)
    for c in covers:
        if c not in keys:
            die(f"--covers {c}: not a condition of this trace ({', '.join(keys) or 'none'})")
    rid = f"R-{len(t['requests']) + 1}"
    req = {"id": rid, "question": a.question, "done_when": a.done_when, "bound": a.bound,
           "counts_for_rule": a.counts_for_rule, "counts_for_rival": a.counts_for_rival,
           "covers": covers, "ticket": None, "request_key": None, "written": now()}
    t["requests"].append(req)
    still = [u for u in unknowns(t) if u["status"] == "open" and u["id"][:2] in ("B:", "X-")]
    if still:
        t["requests"].pop()
        die("these conditions are neither assumed, answered nor in the request: " +
            ", ".join(u["id"].split(":", 1)[-1] for u in still) +
            ". Name them with --covers, or go back and assume them in so many words")
    save_trace(t, "request")
    slug = f"{t['id'].lower()}-{rid.lower()}"
    return out({**summary(t), "request": req,
                "file_with": ["python", "tools/conversationalist.py", "ask", "--session", "<session>",
                              "--turn", "<turn>", "--kind", "research", "--slug", slug,
                              "--question", a.question,
                              "--done-when", f"{a.done_when} Bound: {a.bound}"],
                "note": "the Conversationalist files it; this tool never writes the ledger and never fetches"})


def _request(t, rid):
    for r in t["requests"]:
        if r["id"] == rid:
            return r
    die(f"{t['id']} has no request {rid}")


def cmd_filed(a):
    t = load_trace(a.topic, a.trace)
    req = _request(t, a.request)
    if not co.ticket_path(a.ticket):
        die(f"receipt {a.ticket} names no ticket in the ledger")
    ticket = co.load_ticket(a.ticket)
    if ticket["kind"] != "research":
        die(f"{a.ticket} is a {ticket['kind']} ticket; retrieval is the Researcher's work")
    if _norm(ticket["question"]) != _norm(req["question"]):
        die(f"{a.ticket} asks a different question from {req['id']}; file the request as written")
    req.update(ticket=a.ticket, request_key=ticket.get("request_key"), filed=now())
    save_trace(t, "filed")
    return out(summary(t))


def cmd_evidence(a):
    t = load_trace(a.topic, a.trace)
    req = _request(t, a.request)
    if not req.get("ticket"):
        die(f"{req['id']} has no receipt; file it through the Conversationalist, then record it with `filed`")
    st = co.state_of(req["ticket"])
    if st["state"] not in ("completed", "failed"):
        die(f"{req['ticket']} is {st['state']}; the result is not in the ledger yet. "
            "Evidence is what Research returned, not what is expected")
    result = st["result"] or {}
    failed = st["state"] == "failed" or result.get("outcome") == "failed"
    if failed and a.reading != "neither":
        die(f"{req['ticket']} failed; a failed search favours neither reading")
    if any(e["request"] == req["id"] for e in t["evidence"]):
        die(f"the result of {req['id']} is already read into this trace")
    answers = _pairs(a.answers, "--answers")
    for k in answers:
        if k not in req["covers"]:
            die(f"--answers {k}: {req['id']} did not ask about it")
    if answers and failed:
        die("a failed search answers no condition")
    eid = f"E-{len(t['evidence']) + 1}"
    ev = {"id": eid, "request": req["id"], "ticket": req["ticket"],
          "outcome": "failed" if failed else "ok", "summary": result.get("summary"),
          "source_refs": result.get("source_refs") or [], "uncertainty": result.get("uncertainty"),
          "output_revision": result.get("output_revision"), "tag": a.tag,
          "reading": a.reading, "discriminating": (not failed) and a.reading != "neither",
          "note": a.note, "read": now()}
    t["evidence"].append(ev)
    for k, v in answers.items():
        t["conditions"][k] = {"status": "answered", "text": v, "by": eid}
    save_trace(t, "evidence")
    return out({**summary(t), "evidence": ev})


def cmd_resolve(a):
    t = load_trace(a.topic, a.trace)
    if not t.get("divergence"):
        die("nothing to resolve yet: no rival and no case where the readings diverge")
    changes = []
    for c in a.change or []:
        level, _, text = c.partition(":")
        if level not in CHANGE_LEVELS or not text.strip():
            die(f"--change is written level:text with level one of {', '.join(CHANGE_LEVELS)}")
        changes.append({"level": level, "what": text.strip()})
    readings = {e["reading"] for e in t["evidence"] if e["discriminating"]}
    if a.outcome == "unresolved":
        if any(c["level"] in FRAMEWORK_LEVELS for c in changes):
            die("evidence that cannot tell the readings apart changes nothing in the framework; "
                "keep both readings and ask again")
    else:
        if not readings:
            die("no evidence in this trace tells the rule and the rival apart, so the only honest "
                "resolution is `unresolved`: both readings stay open")
        need = {"rule-survives": ("rule", "rival"), "rival-survives": ("rival", "rule")}.get(a.outcome)
        if need and (need[0] not in readings or (readings - {need[0]})):
            die(f"`{a.outcome}` needs evidence read for the {need[0]} and none read otherwise; "
                f"this trace has: {', '.join(sorted(readings))}")
        if a.outcome == "both-survive-scoped":
            if not ("both-scoped" in readings or {"rule", "rival"} <= readings):
                die("`both-survive-scoped` needs evidence that each reading holds somewhere")
            if not (a.rule_scope and a.rival_scope):
                die("`both-survive-scoped` says where each holds: --rule-scope and --rival-scope")
        if a.outcome == "both-fail" and "against-both" not in readings:
            die("`both-fail` needs evidence read against both")
    t["resolution"] = {"outcome": a.outcome, "reason": a.reason, "survives": a.survives or [],
                       "changes": changes, "rule_scope": a.rule_scope, "rival_scope": a.rival_scope,
                       "rivals_kept_open": a.outcome == "unresolved",
                       "still_unknown": [u["id"] for u in unknowns(t)
                                         if u["status"] in ("open", "requested") and not u["id"].startswith("S:")],
                       "at": now()}
    save_trace(t, "resolve")
    s = summary(t)
    s["resolution"] = t["resolution"]
    fw = [c for c in changes if c["level"] in FRAMEWORK_LEVELS]
    if a.outcome == "unresolved":
        s["next"] = "both readings stay open in the claim map (emit-map); write a sharper bounded request"
    elif fw:
        s["next"] = "a change at the rule or distinction level is a framework change: `propose`, then William decides"
    else:
        s["next"] = "no framework change; emit-map carries the case-level result"
    return out(s)


def proposal_digest(t, p):
    body = {"trace": t["id"], "topic": t["topic"], "op": p["op"], "change": p["change"],
            "base_framework_revision": p["base_framework_revision"]}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def cmd_propose(a):
    t = load_trace(a.topic, a.trace)
    res = t.get("resolution")
    if not res:
        die("resolve first; a framework change answers to what the evidence showed")
    if res["outcome"] == "unresolved":
        die("the trace is unresolved: both readings stay open and the framework stays as it is")
    if t["proposals"] and t["proposals"][-1]["status"] == "awaiting-approval":
        die(f"{t['proposals'][-1]['id']} is still waiting for William's decision")
    level = "distinction" if a.op == "add-distinction" else "rule"
    if not any(c["level"] == level for c in res["changes"]):
        die(f"the resolution names no change at the {level} level; revise at the level the evidence reached")
    rev, fw = latest_framework(a.topic)
    ids = {r["id"] for r in fw["rules"] if r.get("status") == "adopted"}
    if a.op in ("revise-rule", "retire-rule"):
        if a.target not in ids:
            die(f"--target {a.target}: no adopted rule with that id in framework r{rev}")
    if a.op in ("add-rule", "revise-rule"):
        for flag, v in (("--statement", a.statement), ("--scope", a.scope), ("--changes-if", a.changes_if)):
            if not v:
                die(f"{a.op} needs {flag}")
        change = {"statement": a.statement, "scope": a.scope, "changes_if": a.changes_if,
                  "hidden_assumption": a.hidden_assumption, "target": a.target}
    elif a.op == "retire-rule":
        change = {"target": a.target, "reason": a.statement or res["reason"]}
    else:
        if not (a.name and a.keeps_apart):
            die("add-distinction needs --name and --keeps-apart")
        change = {"name": a.name, "keeps_apart": a.keeps_apart}
    p = {"id": f"P-{len(t['proposals']) + 1}", "op": a.op, "level": level, "change": change,
         "base_framework_revision": rev, "status": "awaiting-approval", "proposed": now(),
         "evidence": [e["id"] for e in t["evidence"] if e["discriminating"]],
         "surviving_objection": a.objection}
    p["digest"] = proposal_digest(t, p)
    p["ref"] = f"{t['topic']}/{t['id']}/{p['id']}"
    p["ask_william"] = _ask_text(t, p)
    t["proposals"].append(p)
    save_trace(t, "propose")
    return out({**summary(t), "proposal": p,
                "decide_with": ["python", "tools/conversationalist.py", "decide", "--session", "<session>",
                                "--turn", "<William's turn>", "--proposal", p["ref"],
                                "--verdict", "approve|reject", "--reason", "<his reason>"]})


def _ask_text(t, p):
    c = p["change"]
    if p["op"] == "add-rule":
        what = f"adopt this as a rule for this topic: \"{c['statement']}\" It would apply to: {c['scope']}"
    elif p["op"] == "revise-rule":
        what = f"replace rule {c['target']} with: \"{c['statement']}\" It would apply to: {c['scope']}"
    elif p["op"] == "retire-rule":
        what = f"retire rule {c['target']}: {c['reason']}"
    else:
        what = f"keep these apart from now on ({c['name']}): {c['keeps_apart']}"
    text = (f"From \"{t['observation']['text']}\" the evidence came out as {t['resolution']['outcome']}. "
            f"I propose to {what}")
    if c.get("changes_if"):
        text += f" It would change if: {c['changes_if']}"
    if p.get("surviving_objection"):
        text += f" Still against it: {p['surviving_objection']}"
    return text + " Do you approve or reject?"


def read_decision(session, did):
    p = co.SESSIONS / session / "decisions.jsonl"
    if not p.is_file():
        die(f"session {session} has recorded no decision; William decides through the Conversationalist")
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            if d["id"] == did:
                return d
    die(f"session {session} has no decision {did}")


def william_turn(session, turn):
    d = co.SESSIONS / session / "turns"
    for p in sorted(d.glob("*.jsonl")) if d.is_dir() else []:
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                if rec["id"] == turn:
                    return rec if rec.get("speaker") == "william" else None
    return None


def cmd_apply_decision(a):
    t = load_trace(a.topic, a.trace)
    if not t["proposals"] or t["proposals"][-1]["status"] != "awaiting-approval":
        die(f"{t['id']} has no proposal waiting for a decision")
    p = t["proposals"][-1]
    d = read_decision(a.session, a.decision)
    if d["proposal"] != p["ref"]:
        die(f"decision {d['id']} is about {d['proposal']}, not {p['ref']}")
    if d["digest"] != proposal_digest(t, p):
        die(f"decision {d['id']} approved another version of this proposal; William has not seen this one")
    turn = william_turn(a.session, d["turn"])
    if not turn:
        die(f"decision {d['id']} points at {d['turn']}, which is not a turn William spoke")
    record = {"session": a.session, "decision": d["id"], "turn": d["turn"], "verdict": d["verdict"],
              "reason": d.get("reason"), "words": turn["text"], "decided": d["at"]}
    if d["verdict"] == "reject":
        p.update(status="rejected", decision=record)
        save_trace(t, "apply-decision")
        rev, _ = latest_framework(a.topic)
        return out({**summary(t), "applied": "rejected", "framework_revision": rev,
                    "framework_changed": False, "decision": record,
                    "note": "the proposal and its evidence stay in the trace; nothing was adopted"})
    rev, fw = latest_framework(a.topic)
    if rev != p["base_framework_revision"]:
        p.update(status="stale", decision=record)
        save_trace(t, "apply-decision")
        die(f"the framework moved from r{p['base_framework_revision']} to r{rev} since this was proposed; "
            "propose again against the current revision and ask William again")
    new = json.loads(json.dumps(fw))
    c = p["change"]
    stamp = {"discovery": t["id"], "proposal": p["id"], "digest": p["digest"], **record}
    if p["op"] in ("add-rule", "revise-rule"):
        n = 1 + max([int(r["id"].split("-")[1]) for r in new["rules"]] or [0])
        rule = {"id": f"FR-{n:02d}", "statement": c["statement"], "scope": c["scope"],
                "changes_if": c["changes_if"], "hidden_assumption": c.get("hidden_assumption"),
                "status": "adopted", "evidence": [f"{t['id']}:{e}" for e in p["evidence"]],
                "surviving_objection": p.get("surviving_objection"), "adopted_by": stamp}
        if p["op"] == "revise-rule":
            for r in new["rules"]:
                if r["id"] == c["target"]:
                    r.update(status="superseded", superseded_by=rule["id"])
            rule["supersedes"] = c["target"]
        new["rules"].append(rule)
        changed = rule["id"]
    elif p["op"] == "retire-rule":
        for r in new["rules"]:
            if r["id"] == c["target"]:
                r.update(status="retired", retired_by=stamp, retired_because=c["reason"])
        changed = c["target"]
    else:
        new["distinctions"].append({"name": c["name"], "keeps_apart": c["keeps_apart"], "adopted_by": stamp})
        changed = c["name"]
    new.update(schema_version=SCHEMA_VERSION, topic=a.topic, revision=rev + 1,
               previous_revision=rev or None, profile=t.get("profile"), written=now(), approval=stamp)
    errs = validate_framework(new)
    if errs:
        die("the new framework revision is malformed: " + "; ".join(errs))
    path = topic_dir(a.topic) / "framework" / f"framework-r{rev + 1}.json"
    co.write_atomic(path, new)
    p.update(status="approved", decision=record, framework_revision=rev + 1)
    save_trace(t, "apply-decision")
    return out({**summary(t), "applied": "approved", "framework_revision": rev + 1,
                "framework_changed": True, "changed": changed, "decision": record,
                "path": f"topics/{a.topic}/framework/framework-r{rev + 1}.json"})


def validate_framework(fw):
    """A framework revision above 0 exists only by William's recorded decision."""
    errs = []
    if fw.get("revision", 0) >= 1:
        ap = fw.get("approval") or {}
        for k in ("session", "decision", "turn", "verdict", "digest"):
            if not ap.get(k):
                errs.append(f"approval: missing '{k}'")
        if ap.get("verdict") != "approve":
            errs.append("approval: verdict is not approve")
    for r in fw.get("rules", []):
        if not re.match(r"^FR-\d{2,}$", r.get("id", "")):
            errs.append(f"rule id {r.get('id')!r} must look like FR-01")
        if r.get("status") not in ("adopted", "superseded", "retired"):
            errs.append(f"{r.get('id')}: status must be adopted, superseded or retired")
        if not (r.get("adopted_by") or {}).get("decision"):
            errs.append(f"{r.get('id')}: no recorded decision adopted it")
        for k in ("statement", "scope", "changes_if"):
            if not r.get(k):
                errs.append(f"{r.get('id')}: missing '{k}'")
    return errs


# ----------------------------------------------------------------------------- claim map

def _next_id(existing, prefix):
    n = 1 + max([int(x.split("-")[1]) for x in existing if x.startswith(prefix + "-")] or [0])
    return f"{prefix}-{n:02d}"


def map_fragment(t, taken):
    """The trace as claim-map entries: the rule and the rival as two claims that compete, one
    rival entry that stays open until evidence settles it, a gap per unknown, and the unanswered
    evidence request."""
    ids = t.setdefault("map_ids", {})
    for key, prefix, pool in (("rule", "C", "claims"), ("rival", "C", "claims"), ("rv", "RV", "rivals")):
        if key not in ids:
            ids[key] = _next_id(taken[pool], prefix)
            taken[pool].add(ids[key])
    obs, res = t["observation"], t.get("resolution") or {}
    outcome = res.get("outcome")
    base_ev = [{"ref": obs["ref"], "locator": obs["locator"], "tag": obs["tag"], "note": "the observation"}]
    ev = base_ev + [{"ref": f"workflow/outbox/research/{e['ticket']}.json",
                     "locator": "; ".join(e["source_refs"]) or "result summary", "tag": e["tag"],
                     "note": f"{t['id']}:{e['id']} read for {e['reading']}"}
                    for e in t["evidence"] if e["discriminating"]]
    div = t["divergence"]
    status = {"rule-survives": ("supported", "refuted"), "rival-survives": ("refuted", "supported"),
              "both-survive-scoped": ("qualified", "qualified"), "both-fail": ("refuted", "refuted")
              }.get(outcome, ("open", "open"))
    untested = f"Not tested beyond the observation ({t['id']})."
    def changes_if(mine, other):
        return (f"It fails if, in this case, the other reading's prediction is what is seen. Case: {div['case']}. "
                f"This reading predicts: {div[mine + '_predicts']}. The other predicts: {div[other + '_predicts']}.")
    claims = [
        {"id": ids["rule"], "title": "Proposed rule", "conclusion": t["rule"]["statement"],
         "level": "I", "important": True, "status": status[0], "evidence": ev,
         "inference": f"From the observation to \"{t['predicts']['text']}\" only if: {t['rule']['hidden_assumption']}",
         "scope": res.get("rule_scope") or untested,
         "changes_if": changes_if("rule", "rival"),
         "missed_if_skipped": f"The {t['predicts']['kind']} \"{t['predicts']['text']}\" would rest on an "
                              f"assumption nobody stated: {t['rule']['hidden_assumption']}",
         "discovery": t["id"]},
        {"id": ids["rival"], "title": "Rival reading", "conclusion": t["rival"]["statement"],
         "level": "I", "important": True, "status": status[1], "evidence": ev,
         "inference": f"The same observation, read under a different assumption: {t['rival']['assumption']}",
         "scope": res.get("rival_scope") or untested,
         "changes_if": changes_if("rival", "rule"),
         "missed_if_skipped": "The proposed rule would look like the only reading of the observation.",
         "discovery": t["id"]},
    ]
    settled = {"rule-survives": "rule", "rival-survives": "rival",
               "both-survive-scoped": "both, each in its own scope", "both-fail": "neither"}.get(outcome)
    rival = {"id": ids["rv"], "about": [ids["rule"], ids["rival"]],
             "readings": [{"name": "rule", "conclusion": t["rule"]["statement"],
                           "assumption": t["rule"]["hidden_assumption"], "evidence": base_ev},
                          {"name": "rival", "conclusion": t["rival"]["statement"],
                           "assumption": t["rival"]["assumption"], "evidence": base_ev}],
             "differing_assumption": f"{t['rule']['hidden_assumption']} / against: {t['rival']['assumption']}",
             "distinguishing_observation": f"{div['case']}: the rule predicts {div['rule_predicts']}; "
                                           f"the rival predicts {div['rival_predicts']}.",
             "status": "settled" if settled else "open", "discovery": t["id"]}
    if settled:
        rival["settled_for"] = settled
    gaps, gap_ids = [], ids.setdefault("gaps", {})
    checked = "; ".join(f"{r['id']} ({r['ticket'] or 'not filed'}): {r['bound']}" for r in t["requests"]) \
        or "nothing checked yet: no evidence request has been filed"
    for u in unknowns(t):
        if u["id"].startswith("S:") or u["status"] in ("answered",):
            continue
        if u["id"] not in gap_ids:
            gap_ids[u["id"]] = _next_id(taken["gaps"], "U")
            taken["gaps"].add(gap_ids[u["id"]])
        gaps.append({"id": gap_ids[u["id"]], "what": u["what"] + (f" (assumed, not checked: {u['answer']})"
                                                                  if u["status"] == "assumed" else ""),
                     "scope_checked": checked, "load_bearing": True, "claims": [ids["rule"], ids["rival"]],
                     "discovery": t["id"]})
    answered = {e["request"] for e in t["evidence"] if e["discriminating"]}
    requests = [{"kind": "research", "question": r["question"],
                 "done_when": f"{r['done_when']} Bound: {r['bound']}", "claims": [ids["rule"], ids["rival"]],
                 "discovery": f"{t['id']}:{r['id']}"}
                for r in t["requests"] if r["id"] not in answered and not settled]
    return {"claims": claims, "edges": [{"from": ids["rule"], "relation": "competes with", "to": ids["rival"],
                                         "note": f"{t['id']}: one observation, two readings"}],
            "rivals": [rival], "gaps": gaps, "requests": requests}


def cmd_emit_map(a):
    t = load_trace(a.topic, a.trace)
    if not t.get("divergence"):
        die("the map takes a trace once it has a rule, a rival and the case that separates them")
    tdir = topic_dir(a.topic)
    prev_path = claimmap.latest_map(tdir)
    prev = claimmap.load(prev_path) if prev_path else None
    if prev:
        m = json.loads(json.dumps(prev))
        m.update(revision=prev["revision"] + 1, previous_revision=prev["revision"])
    else:
        if not a.question:
            die("a first map states the governing question: --question")
        m = {"schema_version": claimmap.SCHEMA_VERSION, "topic": a.topic, "revision": 1,
             "previous_revision": None, "domain": a.domain or t.get("profile") or "unfamiliar field (general mode)",
             "profile": f"system/profiles/{t['profile']}.json" if t.get("profile") else GENERAL,
             "governing_question": a.question, "claims": [], "edges": [], "rivals": [], "gaps": [], "requests": []}
    m.update(method="discovery loop (tools/discovery.py): observation, prediction, hidden assumption, "
                    "rival, diverging case, bounded evidence request, what survives or changes",
             source_revisions={"git": co.git_revision(), "discovery": t["id"]},
             written=now(), by=t["by"])
    taken = {"claims": {c["id"] for c in m["claims"]}, "rivals": {r["id"] for r in m["rivals"]},
             "gaps": {g["id"] for g in m["gaps"]}}
    frag = map_fragment(t, taken)
    mine = lambda x: x.get("discovery", "").split(":")[0] == t["id"]          # noqa: E731
    for key in ("claims", "rivals", "gaps", "requests"):
        m[key] = [x for x in m[key] if not mine(x)] + frag[key]
    have = {claimmap._edge_key(e) for e in m["edges"]}
    m["edges"] += [e for e in frag["edges"] if claimmap._edge_key(e) not in have]
    errs = claimmap.validate(m)
    if errs:
        die("the map would not validate: " + "; ".join(errs))
    path = tdir / "claims" / f"map-r{m['revision']}.json"
    co.write_atomic(path, m)
    save_trace(t, "emit-map")
    res = {"map": f"topics/{a.topic}/claims/map-r{m['revision']}.json", "revision": m["revision"],
           "claims": [t["map_ids"]["rule"], t["map_ids"]["rival"]], "rival": t["map_ids"]["rv"],
           "rival_status": frag["rivals"][0]["status"], "gaps": [g["id"] for g in frag["gaps"]],
           "requests": len(frag["requests"])}
    if prev:
        res["difference"] = claimmap.render_diff(claimmap.diff(prev, m))
    return out(res)


# ----------------------------------------------------------------------------- views

def pending(topic):
    """Proposals waiting for William, for the Conversationalist's starting context."""
    rows = []
    for t in all_traces(topic):
        for p in t.get("proposals", []):
            if p["status"] == "awaiting-approval":
                rows.append({"proposal": p["ref"], "op": p["op"], "level": p["level"],
                             "digest": p["digest"], "ask_william": p["ask_william"]})
    return rows


def open_traces(topic):
    return [{"trace": t["id"], "stage": stage(t)} for t in all_traces(topic)
            if not t.get("closed") and not (t.get("proposals") and t["proposals"][-1]["status"] in ("approved", "rejected"))]


def render(t):
    L = [f"Discovery {t['id']}  topic {t['topic']}  mode {t['mode']}"
         + (f" (profile {t['profile']})" if t.get("profile") else " (no profile)"),
         f"Stage: {stage(t)}", ""]
    for f, ans in (t.get("framing") or {}).items():
        L.append(f"  framing  {f}: {ans}")
    o, pr = t["observation"], t["predicts"]
    L.append(f"1 observation        [{o['tag']}] {o['text']}  ({o['ref']} — {o['locator']})"
             + (f"  layer: {o['layer']}" if o.get("layer") else ""))
    L.append(f"2 supposed to predict ({pr['kind']}) {pr['text']}" + (f"  layer: {pr['layer']}" if pr.get("layer") else ""))
    L.append(f"  already covered?   {t['coverage']['verdict']}"
             + (f" ({', '.join(t['coverage']['rules'])})" if t["coverage"]["rules"] else ""))
    r, rv, d = t.get("rule"), t.get("rival"), t.get("divergence")
    L.append(f"  proposed rule      {r['statement']}" if r else "  proposed rule      —")
    L.append(f"3 hidden assumption  {r['hidden_assumption']}" if r else "3 hidden assumption  —")
    L.append(f"4 strongest rival    {rv['statement']}  (assumes: {rv['assumption']})" if rv else "4 strongest rival    —")
    L.append(f"5 where they diverge {d['case']}\n     rule predicts:  {d['rule_predicts']}\n     rival predicts: {d['rival_predicts']}"
             if d else "5 where they diverge —")
    if t["requests"]:
        for q in t["requests"]:
            L.append(f"6 evidence request   {q['id']} [{q['ticket'] or 'not filed'}] {q['question']}")
            L.append(f"     done when: {q['done_when']}   bound: {q['bound']}")
    else:
        L.append("6 evidence request   —")
    for e in t["evidence"]:
        L.append(f"  evidence {e['id']} from {e['ticket']} ({e['outcome']}), read for: {e['reading']}"
                 f"{'' if e['discriminating'] else '  [does not tell them apart]'}")
        L.append(f"     {e['summary']}")
    res = t.get("resolution")
    if res:
        L.append(f"7 survives / changes {res['outcome']}: {res['reason']}")
        for s in res["survives"]:
            L.append(f"     survives: {s}")
        for c in res["changes"]:
            L.append(f"     changes ({c['level']}): {c['what']}")
        if res["rivals_kept_open"]:
            L.append("     both readings stay open")
    else:
        L.append("7 survives / changes —")
    for p in t.get("proposals", []):
        dec = p.get("decision")
        L.append(f"  proposal {p['id']} {p['op']} [{p['status']}]"
                 + (f" by {dec['session']}/{dec['decision']} at turn {dec['turn']}: \"{dec['words']}\"" if dec else ""))
    unk = [u for u in unknowns(t) if u["status"] != "answered"]
    if unk:
        L.append("")
        L.append("Unknown")
        for u in unk:
            L.append(f"  {u['id']:<22} {u['status']:<9} {u['what']}" + (f"  = {u['answer']}" if u.get("answer") else ""))
    return "\n".join(L)


def validate_trace(t):
    errs = []
    for k in ("schema_version", "id", "topic", "mode", "observation", "predicts", "coverage"):
        if k not in t:
            errs.append(f"trace: missing '{k}'")
    if errs:
        return errs
    if t["mode"] == "profile" and not t.get("profile"):
        errs.append("profile mode names its profile")
    for e in t.get("evidence", []):
        if not e.get("ticket"):
            errs.append(f"{e.get('id')}: evidence without a research ticket")
    res = t.get("resolution")
    if res and res["outcome"] != "unresolved" and not any(e["discriminating"] for e in t.get("evidence", [])):
        errs.append("resolved without evidence that tells the readings apart")
    for p in t.get("proposals", []):
        if p["status"] in ("approved", "rejected") and not (p.get("decision") or {}).get("turn"):
            errs.append(f"{p['id']}: {p['status']} without William's recorded turn")
        if p["status"] != "stale" and p["digest"] != proposal_digest(t, p):
            errs.append(f"{p['id']}: the proposal changed after it was put to William")
    return errs


# ----------------------------------------------------------------------------- worked case

def deployment_case(spec):
    """Cost per successful job for each model and, for one buyer, which model the buyer should
    be on over each horizon. Every figure comes from the spec; the tool adds only arithmetic.

    Attempts are made one after another inside the latency budget. With chance p per attempt and
    n attempts allowed, a job succeeds with 1-(1-p)^n and takes (1-(1-p)^n)/p attempts on
    average. Cost per successful job = (price x average attempts + chance of failure x cost of a
    failed job) / chance of success.
    """
    req = spec["requirements"]
    jobs = req["jobs_per_day"]
    models = {}
    for name, m in spec["models"].items():
        by_latency = int(math.floor(req["latency_budget_s"] / m["latency_s"]))
        n = min(m["max_attempts"], by_latency)
        p = m["p_success"]
        success = 1 - (1 - p) ** n if n >= 1 else 0.0
        attempts = success / p if n >= 1 else 0.0
        fail_cost = req.get("failure_cost", 0.0)
        cps = ((m["price_per_attempt"] * attempts + (1 - success) * fail_cost) / success) if success else None
        reasons = []
        if n < 1:
            reasons.append("one attempt does not fit the latency budget")
        elif success < req["min_job_success"]:
            reasons.append(f"job success {success:.3f} is below the required {req['min_job_success']:.3f} "
                           f"with the {n} attempt(s) the latency budget allows")
        if m["capacity_jobs_per_day"] < jobs:
            reasons.append(f"capacity {m['capacity_jobs_per_day']} jobs a day is below the buyer's {jobs}")
        models[name] = {"benchmark_day": m.get("benchmark_day"), "available_from_day": m["available_from_day"],
                        "attempts_allowed": n, "attempts_limited_by": "latency budget" if by_latency < m["max_attempts"] else "retry limit",
                        "job_success": round(success, 6), "average_attempts": round(attempts, 6),
                        "cost_per_successful_job": round(cps, 6) if cps is not None else None,
                        "clears_latency": n >= 1, "clears_quality": n >= 1 and success >= req["min_job_success"],
                        "clears_access": m["capacity_jobs_per_day"] >= jobs,
                        "eligible": not reasons, "not_eligible_because": reasons,
                        "switching_cost_to": m.get("switching_cost_to", 0.0)}
    first = min((n for n in models if models[n]["benchmark_day"] is not None),
                key=lambda n: models[n]["benchmark_day"], default=None)
    buyer = spec.get("buyer", {})
    inc = buyer.get("incumbent")
    horizons = []
    for H in spec["horizons_days"]:
        usable = {n: m for n, m in models.items() if m["eligible"] and m["available_from_day"] < H}
        if not usable:
            horizons.append({"horizon_days": H, "choice": None, "why": "no model clears the requirements inside this horizon"})
            continue
        start = inc if inc in usable else min(
            (n for n in usable if usable[n]["available_from_day"] == 0), default=None,
            key=lambda n: usable[n]["cost_per_successful_job"])
        if start is None:
            horizons.append({"horizon_days": H, "choice": None, "why": "nothing eligible is available on day 0"})
            continue
        stay = jobs * H * usable[start]["cost_per_successful_job"]
        best = {"plan": f"stay on {start}", "total_cost": stay, "ends_on": start, "switch_day": None}
        notes = [f"{n}: not usable before day {m['available_from_day']}, which is past this horizon"
                 for n, m in models.items() if m["eligible"] and n not in usable]
        notes += [f"{n}: not eligible ({'; '.join(m['not_eligible_because'])})"
                  for n, m in models.items() if not m["eligible"]]
        for n, m in usable.items():
            if n == start:
                continue
            day = max(m["available_from_day"], buyer.get("locked_until_day", 0) if inc else 0)
            if day >= H:
                notes.append(f"{n}: the buyer cannot be on it before day {day}, which is past this horizon")
                continue
            sw = m["switching_cost_to"]
            total = jobs * (day * usable[start]["cost_per_successful_job"] +
                            (H - day) * m["cost_per_successful_job"]) + sw
            saving_per_day = jobs * (usable[start]["cost_per_successful_job"] - m["cost_per_successful_job"])
            payback = (sw / saving_per_day) if saving_per_day > 0 else None
            notes.append(f"{n}: switch on day {day}, saves {saving_per_day:.2f} a day, switching cost {sw:.2f} "
                         + (f"repaid after {payback:.1f} days; {H - day} days remain" if payback is not None
                            else "is never repaid: it is not cheaper per successful job"))
            if total < best["total_cost"]:
                best = {"plan": f"switch from {start} to {n} on day {day}", "total_cost": total,
                        "ends_on": n, "switch_day": day}
        horizons.append({"horizon_days": H, "choice": best["ends_on"], "plan": best["plan"],
                         "total_cost": round(best["total_cost"], 2),
                         "cost_if_staying_on_start": round(stay, 2), "notes": notes,
                         "first_to_benchmark_rule_predicts": first,
                         "rule_and_cost_reading_agree": best["ends_on"] == first})
    return {"hypothetical": bool(spec.get("hypothetical")), "job": spec.get("job"), "requirements": req,
            "buyer": buyer, "first_to_benchmark": first, "models": models, "horizons": horizons}


def render_case(r):
    L = []
    if r["hypothetical"]:
        L.append("HYPOTHETICAL CASE: every figure is invented to show the method; none describes a real model.")
    q = r["requirements"]
    L.append(f"Job: {r['job']}")
    L.append(f"Buyer needs: {q['min_job_success']:.0%} of jobs done inside {q['latency_budget_s']} s, "
             f"{q['jobs_per_day']} jobs a day; a failed job costs {q.get('failure_cost', 0):.2f}. "
             f"Incumbent: {r['buyer'].get('incumbent') or 'none'}; locked until day {r['buyer'].get('locked_until_day', 0)}.")
    L.append("")
    L.append(f"{'model':<6}{'benchmark day':>14}{'usable from':>12}{'attempts':>9}{'job success':>12}"
             f"{'cost / successful job':>23}  eligible")
    for n, m in r["models"].items():
        cps = f"{m['cost_per_successful_job']:.4f}" if m["cost_per_successful_job"] is not None else "—"
        L.append(f"{n:<6}{str(m['benchmark_day']):>14}{m['available_from_day']:>12}{m['attempts_allowed']:>9}"
                 f"{m['job_success']:>12.4f}{cps:>23}  "
                 + ("yes" if m["eligible"] else "no: " + "; ".join(m["not_eligible_because"])))
    L.append("")
    L.append(f"First to the benchmark: {r['first_to_benchmark']}. By horizon, for this buyer:")
    for h in r["horizons"]:
        if not h["choice"]:
            L.append(f"  {h['horizon_days']:>4} days: {h['why']}")
            continue
        L.append(f"  {h['horizon_days']:>4} days: {h['plan']} (total {h['total_cost']:.2f}; staying would cost "
                 f"{h['cost_if_staying_on_start']:.2f}). 'First to the benchmark wins' "
                 + ("agrees." if h["rule_and_cost_reading_agree"] else "predicts the other model."))
        for note in h["notes"]:
            L.append(f"         {note}")
    return "\n".join(L)


def cmd_case(a):
    spec = json.loads(Path(a.file).read_text(encoding="utf-8"))
    r = deployment_case(spec)
    if a.attach:
        t = load_trace(a.topic, a.attach)
        t["worked_case"] = {"spec": spec, "result": r}
        save_trace(t, "case")
    print(json.dumps(r, ensure_ascii=False, indent=1) if a.json else render_case(r))
    return 0


# ----------------------------------------------------------------------------- cli

def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="discovery", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def T(name, trace=True, **kw):
        p = sub.add_parser(name, **kw)
        p.add_argument("--topic", required=True)
        if trace:
            p.add_argument("trace")
        return p

    o = T("open", trace=False)
    o.add_argument("--profile", default=None)
    o.add_argument("--observation", required=True)
    o.add_argument("--ref", required=True, help="where it was seen: a file, a card, a result")
    o.add_argument("--locator", required=True)
    o.add_argument("--tag", required=True, help="evidence level: " + " ".join(TAGS))
    o.add_argument("--layer", default=None)
    o.add_argument("--predicts", required=True, help="the decision or outcome it is supposed to predict")
    o.add_argument("--predicts-kind", dest="predicts_kind", required=True, choices=PREDICT_KINDS)
    o.add_argument("--predicts-layer", dest="predicts_layer", default=None)
    o.add_argument("--coverage", choices=COVERAGE, default=None)
    o.add_argument("--covered-by", dest="covered_by", default=None)
    o.add_argument("--coverage-note", dest="coverage_note", default=None)
    o.add_argument("--unknown", action="append", help="something the Interpreter cannot yet say; repeatable")
    o.add_argument("--worker", default="interpreter"); o.add_argument("--tool", default=None)
    o.add_argument("--model", default=None)
    o.set_defaults(func=cmd_open)

    f = T("frame"); f.add_argument("--answer", action="append", required=True); f.set_defaults(func=cmd_frame)

    i = T("infer")
    i.add_argument("--rule", required=True); i.add_argument("--hidden-assumption", dest="hidden_assumption", required=True)
    i.add_argument("--assume", action="append", help="condition=text: a condition taken as given, in so many words")
    i.set_defaults(func=cmd_infer)

    r = T("rival")
    r.add_argument("--rival", required=True); r.add_argument("--assumption", required=True)
    r.add_argument("--case", required=True); r.add_argument("--rule-predicts", dest="rule_predicts", required=True)
    r.add_argument("--rival-predicts", dest="rival_predicts", required=True)
    r.set_defaults(func=cmd_rival)

    q = T("request")
    q.add_argument("--question", required=True); q.add_argument("--done-when", dest="done_when", required=True)
    q.add_argument("--bound", required=True, help="where to look and where to stop")
    q.add_argument("--counts-for-rule", dest="counts_for_rule", required=True)
    q.add_argument("--counts-for-rival", dest="counts_for_rival", required=True)
    q.add_argument("--covers", default=None, help="comma-separated conditions this request asks about")
    q.set_defaults(func=cmd_request)

    fd = T("filed"); fd.add_argument("--request", required=True); fd.add_argument("--ticket", required=True)
    fd.set_defaults(func=cmd_filed)

    e = T("evidence")
    e.add_argument("--request", required=True); e.add_argument("--reading", required=True, choices=READINGS)
    e.add_argument("--note", required=True, help="why the result reads that way")
    e.add_argument("--tag", default="V", choices=TAGS)
    e.add_argument("--answers", action="append", help="condition=text answered by this result")
    e.set_defaults(func=cmd_evidence)

    s = T("resolve")
    s.add_argument("--outcome", required=True, choices=OUTCOMES); s.add_argument("--reason", required=True)
    s.add_argument("--survives", action="append"); s.add_argument("--change", action="append")
    s.add_argument("--rule-scope", dest="rule_scope"); s.add_argument("--rival-scope", dest="rival_scope")
    s.set_defaults(func=cmd_resolve)

    p = T("propose")
    p.add_argument("--op", required=True, choices=OPS)
    p.add_argument("--statement"); p.add_argument("--scope"); p.add_argument("--changes-if", dest="changes_if")
    p.add_argument("--hidden-assumption", dest="hidden_assumption"); p.add_argument("--target")
    p.add_argument("--name"); p.add_argument("--keeps-apart", dest="keeps_apart")
    p.add_argument("--objection", help="the strongest objection that survives")
    p.set_defaults(func=cmd_propose)

    d = T("apply-decision")
    d.add_argument("--session", required=True); d.add_argument("--decision", required=True)
    d.set_defaults(func=cmd_apply_decision)

    m = T("emit-map"); m.add_argument("--question"); m.add_argument("--domain"); m.set_defaults(func=cmd_emit_map)

    sh = T("show"); sh.add_argument("--json", action="store_true")
    sh.set_defaults(func=lambda a: (print(json.dumps(load_trace(a.topic, a.trace), ensure_ascii=False, indent=1)
                                          if a.json else render(load_trace(a.topic, a.trace))), 0)[1])
    un = T("unknowns"); un.set_defaults(func=lambda a: out(unknowns(load_trace(a.topic, a.trace))))
    pe = T("pending", trace=False)
    pe.set_defaults(func=lambda a: out({"awaiting_william": pending(a.topic), "open_traces": open_traces(a.topic)}))
    fw = T("framework", trace=False); fw.set_defaults(func=lambda a: out(latest_framework(a.topic)[1]))

    def _validate(a):
        t = load_trace(a.topic, a.trace)
        errs = validate_trace(t) + validate_framework(latest_framework(a.topic)[1])
        print(f"discovery: {t['id']}: " + (f"{len(errs)} problem(s)" if errs else "ok"))
        for x in errs:
            print("  - " + x)
        return 1 if errs else 0
    va = T("validate"); va.set_defaults(func=_validate)

    pf = sub.add_parser("profile"); pf.add_argument("id"); pf.set_defaults(func=lambda a: out(load_profile(a.id)))

    c = sub.add_parser("case")
    c.add_argument("--file", required=True); c.add_argument("--json", action="store_true")
    c.add_argument("--topic"); c.add_argument("--attach", help="store the result in this trace (needs --topic)")
    c.set_defaults(func=cmd_case)

    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
