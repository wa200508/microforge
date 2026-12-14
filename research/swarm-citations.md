# Deterministic competence and swarm judgment

A deterministic solution establishes a competence floor on that task.
It shows what the apparatus can do by itself. Scripted inputs test a
different property, whether tools, contracts, and coordination execute a
valid decision. Fresh inference can earn credit for additional correct
work above that floor. A regression against the floor is a loss attributable
to the tested system. This separates measurements of the apparatus from
measurements of the model operating through it.

## Lendline citation comparison

The experiment focuses on 13 source citations on an existing development
fixture. All arms share the same authored purpose fields from the public
brief, the same execution-derived boundaries and trace, and the same
deterministic entry citation. The source candidate catalogue is generated
from public source. Live reviewers see shuffled candidate IDs and source
excerpts. Independent role answers are available only to post-run scoring.

| Arm | Responsibility for source judgment |
| --- | --- |
| Deterministic floor | Use the highest-ranked source for every role. |
| Single reviewer | One virtual agent chooses for all 13 roles. |
| Swarm | Three specialists choose for separate groups. Two specialists cover dispatch. A fourth agent adjudicates only if their choices differ. The runtime assembles the agreed choices. |

Both live arms have a 512-output-token allowance and a 420-second inference
window. All prompts use the same repository, catalogue, excerpts, and
output contract. The swarm changes which evidence each inference sees
and adds an overlap and review rule. The result measures these changes as
a bundle. Missing or unresolved choices use the deterministic floor and
are counted. The code records improved and lost roles separately from
full-report acceptance. A correct role that the floor already found
does not increase the model's measured contribution.

The scripted control deliberately supplies a disagreement. It checks that
the kernel can dispatch the reviewer, resolve the conflict, and submit a
report that passes all independent checks. The deterministic floor and
scripted control both require zero live calls. Qwen3 4B and 8B are compared
within a family and use the same runtime settings and fixture. This is an
exploratory comparison of a supplied-decomposition swarm on one task and
seed. The full held-out and larger-model comparisons remain separate.

## Reproduce

```sh
python research/expanded/swarm_citations.py --mode floor --state /private/lendline-floor
python research/expanded/swarm_citations.py --mode scripted --state /private/lendline-scripted

llama-server -m /path/to/model.gguf --alias qwen3-4b --port 18082 \
  -ngl 0 -t 2 -c 8192 -np 1 --reasoning off --cache-ram 0 --no-cache-prompt --no-repack

python research/expanded/swarm_citations.py --mode live --state /private/lendline-qwen3-4b \
  --profile benchmarks/expanded/profiles/swarm-citations-qwen3-4b.json --weights /path/to/model.gguf
```

Repeat with the `qwen3-8b` alias and profile in a new state directory. Each
live profile pins the GGUF digest and backend settings. The kernel journals
requests and keeps returned usage separate from unreturned measurements.
