# Token-budget response curves

Status: proposed development study, recorded after the two-cap overnight
screen and before further inference. The overnight screen does not identify
a scaling law or plateau. Its narrow observation is that Gemma baseline
passed 8/35 engineering trials at each of the 4096- and 8192-token ceilings.

At 4096, two baseline replies reached the length cap. At 8192, none did.
Median reported generation was 2523 and 2447 tokens respectively; the
largest 8192-cap reply used 6019 tokens. The passing task/seed pairs were
unchanged. Scaffold improved from 4/35 to 5/35. These measurements describe
the tested conditions, not the budget required for future improvement.
The two original ceilings also had different wall-time limits, so they
remain screening observations rather than a fully controlled cap-only sweep.

## Curve A: per-completion ceiling

Use 512, 1024, 2048, 4096, 8192 and 16384 output-token limits. Start with
Gemma baseline and scaffold on the same seven dependency-compatible
engineering tasks and paired seeds 0–4: 420 scheduled trials. The existing
4096/8192 observations remain historical reference points. Rerun those two
settings with the sweep's fixed controls rather than silently pooling
different time allowances.

Freeze checkpoint, backend/template, temperature, task revisions, source
context, parsers, tool permissions and independent judges. Give each trial
one completion, the same 900-second task ceiling and 30-second check limits.
Verify that prompt plus maximum completion fits the actual model context.
Use a balanced, frozen order and report the cache policy. If generation
reaches 16384 and the context permits it, a separately declared extension
can test 24576; do not extrapolate to that point from lower caps.

Plot observed task success at each configured cap, actual generated tokens,
latency, length termination, empty final replies, edit validity, acceptance
and regression. Show task-level curves and paired seed outcomes as well as
the aggregate. Keep failures and their costs. Seeds repeat observations on
the same tasks; they do not create new independent tasks. Report uncertainty
with task/repository grouping and describe the limits of seven task groups.
Do not force a straight line, monotonic fit or saturation model onto sparse
points. Use held-out tasks before generalizing beyond these fixtures.

## Curve B: total inference allocation

A ceiling is permission to generate; it does not make a normally finishing
reply spend more tokens. To test whether additional compute improves a
completed but incorrect proposal, hold a sufficient per-call cap fixed and
vary the number of proposals or repair rounds over 1, 2, 4 and 8.

Select that per-call cap through a preregistered completion criterion on
development data, not by taking the cap with the best private-judge score.
Compare independent proposals and sequential public-feedback repair as
separate workflows at matched aggregate reservations. Charge all prompt
processing, generated tokens, checks, failed attempts and latency; plot
quality against actual consumption alongside reserved-budget points.

Freeze a deployable candidate-selection rule using public information only.
The independent acceptance/regression judge scores the final selected
candidate afterward. An oracle best-of-N result may be shown as a separately
labeled diagnostic upper bound; it must not replace the deployable score.
Where there is no public verifier, predeclare the selection policy and keep
the private judge outside selection and repair feedback.

## Interpretation and refinement

Distinguish a cap-bound response from an early completed response, and a
format failure from a judged implementation failure. A measured rise calls
for more resolution around that interval. A lack of gain with normally
finished replies calls for investigation of allocation, evidence use or
implementation behavior rather than an unsupported conclusion that more
tokens can never help. Retain falling or nonmonotonic points too.

The first sweep maps these particular tasks. Before a larger confirmatory
run, freeze any refined grid, sample-size rationale, uncertainty procedure,
primary contrasts and stopping rule. Use the project's
[held-out evaluation protocol](../evaluation-protocol.md) for broader claims.
The question "how many tokens improve the score?" remains open until these
measurements show an improvement—or quantify the tested range and
uncertainty without one.
