# Contributing

Use Python 3.11 or newer. Install with `python -m pip install -e .` and run `python -m unittest discover -s tests -v`. The suite runs offline after installation and uses neither GPU nor model weights.

Keep new backend adapters behind the completion interface. Add verification for changed behaviors. For experimental claims, include the case manifest, input revision, model hash, backend version, strategy and budgets. Record unsuccessful runs. Review traces for sensitive content and check third-party license terms before submitting artifacts.
