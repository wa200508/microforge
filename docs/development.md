# Development and verification

Use Python 3.11 or newer and Git. Install the checkout with
`python -m pip install -e .`. Activate its environment, or invoke that
environment's Python explicitly.

## One check entry point

```sh
python tools/check.py
python tools/check.py --list
python tools/check.py --suite unit
python tools/check.py --suite docs
python tools/check.py --suite engineering
python tools/check.py --suite research
python tools/check.py --suite all
```

The default is `unit` plus `docs`. Unit tests and scripted controls are
offline: no model weights, live inference, simulation pause or email.
Engineering fixtures need Node.js with the supported SQLite API; the full
research fixture suite additionally needs Julia and Python 3.12.14, as pinned
by the scientific translation conformance fixture. The normal runtime and
fast checks support Python 3.11 or newer. CI sets up these tools
before invoking the same check groups. A missing required executable fails
the selected group rather than silently dropping its checks. The multi-case Julia conformance
check has a 300-second outer harness allowance for cold compilation; its
individual execution limits and acceptance criteria are unchanged.

The runner creates temporary output directories, uses the invoking Python,
and passes argument arrays without a shell. Its catalogue is
[`tools/checks.json`](../tools/checks.json). Inspect the groups with `--list`;
existing individual entry points continue to work. All selected checks run,
and failures produce a nonzero exit status.

## Make a change

Keep model transports behind the completion interface. For a workflow
change, inspect the [strategy definitions](../src/microforge/strategies.py)
and [recipe policy](../src/microforge/recipes.py) before modifying the loop.
Use targeted tests for changed behavior and the broader groups appropriate
to the affected boundaries. Replay, request identities, budget accounting,
failure stages and patches matter alongside the final verdict.

New reusable research execution code belongs in
[`research.runtime`](../research/runtime/README.md). A study-specific runner
owns its hypothesis and treatment logic. Historical commands can delegate
to shared code through small compatibility adapters.

## Research evidence

Follow the [measurement standard](../research/measurement-policy.md) and
[evaluation protocol](../research/evaluation-protocol.md). Register study
narratives in [`measurement-register.json`](../research/measurement-register.json).
Navigation pages and archived operating notes are not new empirical studies.
The docs checks validate links and register coverage; they cannot establish
the truth of a scientific claim.

Keep original result artifacts and fixed-revision reproduction links intact.
Place narratives in `research/studies`, controlling proposals in `plans`,
campaign specifications in `campaigns`, and dated work in `archive`.
Update the [research map](../research/README.md). Private traces, weights,
credentials and notification configuration stay outside Git.
