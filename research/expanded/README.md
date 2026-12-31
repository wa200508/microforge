# Retained experiment runners and assets

The development studies previously collected on this page are now organized
in the [research map](../README.md). Their full generalization narrative is
preserved in [generalization fixtures](../studies/generalization-fixtures.md).

This directory keeps experiment scripts, profiles, references, and results
at their established command paths. Shared execution primitives now live in
[`research/runtime`](../runtime/README.md); new campaign code uses that
package instead of importing helpers from a particular study.

Run the registered authored controls with
`python tools/check.py --suite research` from the checkout root. Scripts
and task fixtures remain development evidence unless a study establishes
otherwise.
