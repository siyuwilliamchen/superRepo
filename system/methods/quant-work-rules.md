# Quant work rules: what a test or an algorithm must satisfy

**Status: DRAFT, 2026-12-25. Not approved, not enforced.** Written at William's request for his
review. Nothing here binds a ticket until he approves it.

These are rules for the quant field. They hold for every target project that does quant work, so
that several projects share one set of rules instead of each carrying its own. They say what a
test or an algorithm must satisfy. They contain no engine, no test and no number that belongs to
one project: the code, the data and the project's own figures stay in the target project
([Quant workflow](quant-workflow.md), "The boundary").

Sources: William's directions of 2026-12-24 and 2026-12-25; the ZSZQ rule core (its runtime budget
and data-scale rules) and the conventions of the ZSZQ research engine, restated here for any
project. Where a target project's own rules are stricter, they win.

Rule ids are `Q1`…`Q13`. They are stable: a rule that is withdrawn keeps its number.

---

## Part 1. Cost before code

### Q1. Complexity proof, trial and estimate before implementation

Before any test, algorithm, pipeline or stored format is implemented, its cost is worked out,
tried at small scale and reported. Implementation starts after the estimate is accepted.

This replaces the ZSZQ one-hour rule. That rule set a ceiling. This one asks for the cost to be
known and argued before the work is built, at any size, and judges it against what the work
should cost. There is no fixed time limit in this rule.

The record has six parts, in this order.

1. **Scale.** The data it will run on at full scale: grain, rows, columns, bytes. Taken from the
   target project's scale reference or measured, never guessed.
2. **Proof.** The time and memory complexity, written in the scale variables (rows, features,
   days, window, number of trials), with the argument for it: which operation dominates and why.
   Then the best achievable complexity for that kind of algorithm, and whether this design is at
   it. A design above the best achievable is redesigned before going further, or the record says
   why it cannot be.
3. **Trial.** The dominant operation is run at three or more input sizes spanning at least a
   factor of ten, small enough that the trial itself takes minutes. Wall time and peak memory are
   recorded at each size. The growth must match the proof: if the proof says linear, ten times
   the input takes about ten times as long. A trial that disagrees with the proof voids the
   proof; the design goes back to step 2.
4. **Estimate.** The trial extrapolated to full scale: wall time, peak memory, bytes written,
   with the arithmetic shown. Everything that multiplies the run is counted: parameter sweeps,
   placebo repetitions, folds, reruns per indicator.
5. **Report.** The estimate is reported to the lead and reaches William before implementation is
   dispatched. It states the estimate beside the cost the scale and the best achievable
   complexity say the work should have. An engine or a pipeline passes Q13 first, and its report
   carries what Q13 lists.
6. **Estimated against measured.** After the first real run, the measured cost is recorded
   beside the estimate, and the difference is explained. A difference nobody can explain is a
   finding. It is never quietly accepted as the new normal.

**Judging the estimate.**

- There is no fixed margin and no fixed time limit. The report gives the estimate beside the
  cost the scale and the best achievable complexity say the work should have, and William judges
  it.
- Before the report is submitted, an engine or a pipeline is verified as optimized under Q13.
- A design known to cost more than it could is submitted only with, in writing, why the work is
  needed and why no cheaper way does it, naming the alternatives considered and each one's
  shortfall.

**Proportion.** The record is as long as the cost deserves. Where full-scale cost is seconds by
plain arithmetic, that arithmetic in one line is the whole record and no trial is needed. A
change that provably leaves an algorithm's cost unchanged needs no new record.

**Where it lives.** In the target project, in the design of the component it concerns. A Lead
Report links to it.

### Q13. Verified as optimized before it is reported

*(Numbered in the order it was written. It belongs with Q1.)*

The agent that wrote a design cannot certify that design as optimal. So before a cost report
reaches William, the design is checked by measurement and by a second agent that tries to beat
it.

**Applies to** engines and pipelines: anything that runs over the full history, or runs
repeatedly. A single indicator written against an engine that has already passed this rule
states its own complexity under Q1 and inherits the engine's record.

1. **Measure the floor.** The irreducible work is timed on the same data: one read, plus the
   bare arithmetic at the best achievable complexity. The design's cost is stated as a multiple
   of that floor. The multiple is reported, not judged against a number.
2. **Profile, do not argue.** The Q1 trial includes a profile that shows where the time goes.
   Everything that is not the essential arithmetic or the one necessary read is listed as
   overhead: repeated reads, re-parsing, row-by-row loops, copies, an object built per value.
   Each item is removed, or kept with its reason stated.
3. **Answer every lever.** Each of these is answered *applied*, *not applicable* with the
   reason, or *tried and measured*:
   - a better complexity class;
   - vectorizing;
   - updating incrementally in place of recomputing;
   - reading and parsing once;
   - a cheaper storage format;
   - processing in independent chunks;
   - running those chunks in parallel;
   - computing shared intermediates once across sweeps and placebos;
   - smaller data types.
4. **Measure one alternative.** At least one rejected alternative has a measurement behind it,
   so the comparison is not only on paper.
5. **Independent challenge.** A different instance from the author receives the proof, the
   trial and the profile, and tries to beat the design. In the
   [Quant workflow](quant-workflow.md) this is the optimizer. It returns a cheaper design with
   its measurement, or a written account of what it tried and why nothing was cheaper. A cheaper
   design goes back to the author, and the challenge is repeated on the result. The rule is
   passed when a challenge round finds nothing cheaper.
6. **Results do not change.** An optimization gives identical output, or carries a written
   equivalence argument with a justified tolerance.
7. **Declare the known slack.** The report lists every inefficiency that remains, what it costs,
   and what removing it would take. Slack that was known and left out of the report is the
   failure this rule exists to catch.

**The report to William** then contains: the scale, the proof, the trial table, the floor and
the multiple, where the time goes, the answer to each lever, what the challenger tried, the
known slack, and the estimate for time, memory and storage.

---

## Part 2. Testing an indicator

An indicator test asks whether a quantity computed from market data says anything about what
the price does next. The information coefficient (IC) is the usual measure. These rules hold
for any such test, whatever the measure.

### Q2. Declared before it is tested

Before its first evaluation an indicator has a written declaration: its definition, the inputs
it reads, the family of ideas it belongs to, the reason it should work, the sign and the horizon
it predicts, and which existing indicators it is expected to overlap with. On a research ticket
this is part of the frozen criteria. An indicator with no declaration has no result.

### Q3. No look-ahead, by construction

The value at time t uses data up to t and nothing later. The test pairs the value at t with a
return that begins after an execution lag: the decision is at t, the fill is at the next moment
a trade could happen, and the return starts after the fill. The lag is fixed by the test, not
chosen by whoever wrote the indicator, and every report states it.

### Q4. Returns stop where a position would stop

A forward return does not run across a boundary the position could not be held across: a
session close, a midday break, a contract roll. A claim that is about holding across such a
boundary says so in its declaration. Every report states the horizon and what was done at each
boundary.

### Q5. Count independent evidence, not rows

When the horizon is longer than the sampling step, neighbouring observations share most of their
return and are not independent. The significance of a result accounts for that, and the report
gives the number of independent units behind it (days, events, non-overlapping windows) beside
the number of rows. A result that is significant by rows and not by independent units is not a
finding.

### Q6. Development and holdout periods

Each target project fixes its development and holdout periods before testing begins. The
holdout is read only with a stated reason, and every read is logged with that reason. Nothing
is tuned on a result seen in the holdout. A project that already has locked periods uses them.

### Q7. Every try is logged, and the bar rises

Every indicator evaluated is appended to a log that is never edited: what was tried, when, on
which data, with what result, including the ones that failed. The threshold for calling a
result a finding rises with the number of tries in the same family. The target project sets
the formula; it must never fall as tries accumulate.

### Q8. A placebo is required

The same test is run on data in which no effect can exist, such as returns replaced by noise of
the same volatility. The spread of those results is the placebo band. A real result inside the
band is not a finding.

### Q9. A conditioned result needs a conditioned placebo

Any result split by a state, a regime or a label, made by a model or by hand, carries its own
placebo: the state series shifted in time by random offsets, which keeps the lengths of its runs
and breaks its link to the market. The real spread between states is reported beside the spread
under the shifted states. This rule exists because splitting by state manufactures results: in
ZSZQ a regime split of random walks reached a t-statistic of 5 (2026-09-10).

### Q10. Incremental value

Where the project keeps a reference set of accepted indicators, a new one is reported against
it: what it adds beyond what the reference set already explains.

### Q11. Two lanes

- **Scratch** is for trying ideas quickly. Its output is marked unverified wherever it appears.
  Nothing from it is cited as a finding or feeds a trading decision.
- **Frozen** is for results that will be relied on. It records the data identity, the code
  revision and the parameters, so the result can be produced again, and it is reviewed (Q12).

Moving a result from scratch to frozen is an explicit step. Q3, Q4, Q5, Q6 and Q7 hold in both
lanes, because they are about being right and about honest counting. Q8, Q9 and Q10 are required
before a result leaves scratch.

### Q12. Review before a result is relied on

Before a result feeds a labeling, modeling or trading decision, someone who did not produce it
checks that the numbers make economic sense: magnitudes, signs, look-ahead, calendar effects.
Each indicator has one review page in one format: the declaration, the raw inputs, the series
and its distribution, the result table by horizon, the placebo band, the independent-unit count
and the number of tries in its family. Each claim ends supported, refuted, inconclusive or
untested, as in the [Quant workflow](quant-workflow.md); untested is NA.

---

## What the target project supplies

These rules need the following from each project. None of it is written here.

| For | The project supplies |
|---|---|
| Q1 | Its scale reference (data size by grain, expected cost by operation) and where cost records are kept |
| Q13 | Which of its components count as engines and pipelines, and each one's cost record |
| Q3 | The execution lag in its own time grain |
| Q4 | Its list of boundaries: sessions, breaks, rolls |
| Q6 | Its development and holdout periods, and its log of holdout reads |
| Q7 | Its log of tries and its formula for the rising bar |
| Q8, Q9 | Its placebo constructions and the number of repetitions |
| Q10 | Its reference set, if it has one |
| Q11, Q12 | Its engine, its review page, and the place each lane writes to |

## Open, for William

- **When the challenge in Q13 ends.** As written, it ends when a round finds nothing cheaper. A
  weak challenger ends it early. A stricter form would require the challenger to show a
  measurement for each lever it tried. Not adopted.
- **The Quant workflow still carries a fixed mark.** Its tool refuses a run projected over 15
  minutes with no optimizer prompt. Q1 has no fixed time limit (William, 2026-12-25), and Q13
  calls the optimizer on every engine or pipeline design, whatever its projected time. So the two
  now differ. Rewriting that check to follow Q13 would remove the mark. His call. Not changed.
- **Enforcement.** `tools/quant.py` checks none of this. A refusal to dispatch an implementation
  prompt with no cost record (Q1), or with no completed challenge (Q13), is not built.
- **The rest of the ZSZQ rule core** (risk tiers, the small-fix lane, the dated truth table
  before a historical run, the executor brief) is not in this file. Whether it joins this file or
  sits beside it is his call.
- **Index.** `system/methods/README.md` has no row for this file yet; one is added on approval.
