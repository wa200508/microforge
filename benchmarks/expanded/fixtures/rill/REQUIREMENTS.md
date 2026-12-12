# Rill network query performance

Rill reports whether pairs of stations lie in the same connected part of a
bidirectional irrigation network. Route batches now contain thousands of pairs
and should finish with near-linear work in the graph and batch sizes.
The acceptance command also requires at least a twofold median CPU speedup
relative to the starter on the largest equivalent query batch.

Optimize connections(graph, queries) in rill.py. Preserve the input mapping,
query order, repeated pairs, booleans, CLI output, and input error behavior.
The graph maps every station to a list of neighboring station identifiers.
Connections are bidirectional. Isolated stations, duplicate edges and
self-loops are valid. A station connects to itself if it exists. A pair with
any unknown station yields false. The supplied graph may change between
batches. Keep memory use proportional to the graph and queries.

Run python smoke.py for public verification. Run python rill.py INPUT to
check the CLI on an input with a stations list, an edges list of pairs, and
a queries list of pairs. Station identifiers are strings. Edges must only
refer to known stations. Queries can refer to any identifiers.
