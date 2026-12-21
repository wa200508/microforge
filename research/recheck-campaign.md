# Research recheck campaign

The batch audits archived evidence, reruns authored controls, and runs a
fresh CPU panel through one command. The archived audit covers every
versioned result file under the three research result directories at the
start of this campaign. The live panel is a bounded set of questions
from earlier studies. It uses one pinned Qwen3.5 4B checkpoint with
native reasoning off and one inference slot. The archived allocation
comparison used native reasoning. The reports retain those settings.

## Measurement errors found

| Earlier shortcut | What the evidence says | Correction |
| --- | --- | --- |
| Treat an invalid edit as a bad idea. | The archived queue reply hit its token ceiling inside a JSON string. The longer reply starts with the exact same final text, finishes the edit, and passes both independent checks. | Record stop reason, final reply size, parse stage, and request fingerprint. Require a verified same-request continuation to confirm that truncation blocked a passing proposal. |
| Infer how replies stopped from incomplete logs. | Of 165 archived files, 85 contain recognized attempts with an unknown completion boundary. Eleven contain backend-reported length stops. A file can include multiple attempts or overlap another report. | Keep reported length stops, possible cap hits, and unknown termination distinct. Missing usage stays missing. |
| Use a green public check as a correctness verdict. | Nineteen archive files contain at least one MicroBench case that passed its public check and failed independent acceptance. A workflow that stops at the first public pass can select one of those candidates. | Record both checks and their denominators. Keep the independent judge outside live feedback and candidate selection. |
| Count a retry as another candidate. | In the fresh reasoning-off queue run, the second attempt returned exactly the same failing edit after public feedback and a new seed. | Count requests and distinct final replies separately. Charge the time and tokens of duplicated work. |
| Count a worker who repeated a correct source as a new contribution. | The 32-worker immediate-sharing run credited 31 workers with correct retained notes. Its one new correct role came from the first worker before peer exchange. | Report the first proposer of each independently accepted addition over the deterministic floor, alongside citation and reuse counts. |
| Compare the same number of turns across very different populations as a capability test. | One worker on the prior Lendline note interface can propose at most two roles in two turns out of 13 required. This constrains coverage before reasoning quality matters. | Report the opportunity to cover roles, realized coverage, and protocol admission separately. Use a full-report single-agent control and enough turns on any population arm scored for coverage. |
| Pool cohorts under a single success rate. | An earlier overnight summary on the larger branch pooled smoke and engineering. The corrected archive identifies these and the finite binding cases with separate evidence. | Keep results grouped by model, task family, workflow, cap, deadline, and evidence type. Verify that a control's assertions passed as well as its exit status. |

The queue and API replay holds the source snapshot, request text, seed,
sampling, runtime, and aggregate allocation fixed. The queue meets the
verified-prefix criterion. The API produced byte-identical final replies
under both allocations and failed independent acceptance. The offline
check retains both original verdicts with zero new inference. A cap stop
alone does not establish that the unfinished proposal would have passed.
[Archived audit](expanded/results/recheck-historical-audit.json)

## Verifier gap found during the rerun

On Lease API, feedback from the existing public checks led to an edit
that passed those checks and still retried an error from acknowledgement.
The task says retry is specific to delivery. The independent check
rejected the candidate. The new `--lease-operation-checks` profile covers
an acknowledgement I/O error and a delivery callback's `StaleLease`.
It preserves the earlier profile and independent acceptance tests. The
same archived candidate fails the new public checks, and the nine
authored references still pass their staged suite. [Verifier control](expanded/results/recheck-lease-verifier.json)

Spread exposed the other direction. `statistics.fmean` passed the original
independent check and overflowed on a public case whose correct mean and
variance are finite. The original independent cases lacked that edge.
The new `spread-finite-domain.json` manifest retains the original judge
and adds different finite-result batches with an overflowing intermediate
sum. It rejects the archived `fmean` candidate and accepts the archived
`statistics.mean` candidate and the authored reference. The two judge
versions have separate verdicts. [Judge coverage control](expanded/results/recheck-spread-verifier.json)

## Run unattended

Use a checkout of the chosen revision and a private workspace directory.
The initial schedule includes 40 apparatus jobs and 41 live jobs covering the
original smoke and engineering suites, cap and allocation comparisons,
context, public feedback, library bindings, Spread repair, causal probes,
Lendline citation selection, and peer memory. The controls also cover
the expanded fixture judges, scoped editing, organization, retrieval,
and mock population capacity. The eight-worker private/immediate pair
requires all four live calibration notes to pass the protocol first.
The calibration measures the note interface, with acceptance scored
separately.

```sh
PYTHONPATH=src python research/recheck_campaign.py --state /workspace/private-recheck \
  --server /path/to/llama-server --weights /path/to/qwen35-4b.gguf \
  --julia-bin /path/to/julia/bin --seconds 4500
```

Add `--allocation-archive` with the directory containing the two original
private allocation reports to reproduce their verdicts. Add
`--reference-audit` with the larger-branch audit revision available in
Git to regenerate deployment strata. Use `--offline` for archived and
authored evidence only. An unavailable dependency is reported separately.

The runner starts one local server, launches jobs serially, keeps logs
and replies private, and updates `summary.json` after each job. Restart
the same command in the same checkout and state directory to continue
pending jobs. The time window applies to each invocation. Completed
results remain recorded, and individual inference journals retain
returned usage and reservations for interrupted attempts. Use
`--summarize --state /workspace/private-recheck` to read progress without
starting inference. Report files, replay, mock, and fresh CPU data have
separate evidence labels. This campaign does not rerun the GPU campaign or
claim held-out generalization.

Use `--replay-completed` with the state directory to verify the completed
MicroBench patches and verdicts from their saved replies. Calls without a
returned reply remain marked as unavailable for replay.

Use `--only JOB_ID` with a fresh state directory to repeat one named job.
Peer-population jobs also include their declared calibration prerequisite.
The updated schedule adds `lease-operation-feedback` as a separate treatment.
