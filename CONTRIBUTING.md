# Contributing

Use Python 3.11 or newer. Install with `python -m pip install -e .` and run
`python tools/check.py`. The [development guide](docs/development.md) explains
unit, documentation, engineering and research check groups. CI uses the same
runner. These checks use no GPU inference or model weights.

Keep new backend adapters behind the completion interface. Add verification for changed behaviors. For experimental claims, include the case manifest, input revision, model hash, backend version, strategy and budgets. Record unsuccessful runs. Review traces for sensitive content and check third-party license terms before submitting artifacts.

Research follows the [project measurement standard](research/measurement-policy.md).
Separate observations, supported interpretations, open questions and the
next discriminating measurement. Quantitative resource claims need range
and shape measurements before extrapolation; categorical comparisons need
matched controls. Report configured limits and actual use, task-level
denominators, uncertainty, failure stages and full costs. Keep screening,
post-result diagnostics and held-out confirmation distinct.

Register research notes in `research/measurement-register.json`, link their
evidence and next design, and run `python research/check_measurement_register.py`.
This checks coverage and references, not a claim's truth. Ordinary
implementation fixes still use focused functional checks.
