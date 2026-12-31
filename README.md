# MicroForge

MicroForge researches how a small, tool-equipped language model can approach
the useful performance of a larger coding agent. It includes a local agent,
repeatable benchmarks, and an experiment runtime with independently checked
artifacts and recoverable batch execution.

The current sequence is **finish the architecture campaign → analyze its
results → investigate models trained to use tools**. The
[research map](research/README.md) identifies the controlling plans, current
campaign, completed studies and historical work. Live progress is stored
outside Git; use the [operations guide](docs/operations.md) to inspect it.

## Use the local agent

Requires Python 3.11 or newer, Git, and a separately installed local model
server. The installed runtime has no third-party Python dependencies.

```sh
python -m pip install -e .
microforge --api openai --endpoint http://127.0.0.1:8080/v1 \
  --model local-coder --repo path/to/project "Fix the rounding in invoice.py" \
  --verify python -m unittest discover -s tests
```

The agent proposes a patch on stdout and checks changes in a temporary copy.
Review the patch before applying it. The standalone CLI targets scoped
changes in small UTF-8 repositories. Run generated code only in an
appropriate trusted or isolated environment; see [Security](SECURITY.md).

| I want to… | Start here |
| --- | --- |
| Configure a model server, run a task, or replay a benchmark | [Command reference](docs/reference.md) |
| Understand or choose a workflow | [Strategy guide](docs/strategies.md) · `microforge --list-strategies` |
| Understand the implementation boundaries | [Architecture](docs/architecture.md) |
| Inspect a campaign or understand pause/recovery | [Operations](docs/operations.md) |
| Review results, research decisions, and next experiments | [Research map](research/README.md) |
| Change code and run the checks | [Development guide](docs/development.md) |

## Develop

```sh
python tools/check.py
python tools/check.py --suite all
```

The default runs offline unit and documentation checks. The full suite adds
engineering fixtures and research controls; it requires the external tools
listed in the [development guide](docs/development.md). It starts no live
model inference, simulation pause, or completion email.

MicroForge is experimental. Development fixtures, scripted controls and
public task results have distinct evidence limits; the
[evaluation protocol](research/evaluation-protocol.md) defines the final
small-versus-large comparison.

[Contributing](CONTRIBUTING.md) · [Release status](RELEASE.md) ·
[Apache License 2.0](LICENSE)
