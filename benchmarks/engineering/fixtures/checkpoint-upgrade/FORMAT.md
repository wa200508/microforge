Old files have a single key: `{"completed":["fetch","render"]}`.
New files use: `{"version":2,"jobs":{"fetch":"done","render":"done","send":"pending"}}`.
Jobs are nonempty strings. The v2 statuses are "done" and "pending".
Files are UTF-8 JSON. The public CLI prints a JSON list to stdout.
