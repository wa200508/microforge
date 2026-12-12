# Optimize repeated network queries

## Connected component labels

A connectivity query on a fixed undirected graph depends on the component
of each endpoint. When a batch contains many queries against that graph,
compute component labels once and reuse them for the whole batch.

Walk the vertices, starting a traversal each time you find an unlabeled
vertex. Assign one label to the start and to every vertex discovered from
it. Mark each vertex when you add it to the queue or stack so duplicate
edges and cycles add no extra visits. A vertex without neighbors receives
its own label. Then answer each query by checking that both endpoints
exist and have equal labels. Preserve result order.

This takes O(V + E + Q) time with O(V) additional working storage, plus the
output. Labels apply to the graph snapshot used to create them. Recompute
them if the graph changes. Directed reachability requires a different
analysis.
