# Package plugins and resource lifecycle

## Registration flags

A flag like weather=local_reports.wind:make_wind has three names.
Split at the equals sign first, then split the right-hand side at its colon.
Validate weather against the registry's name rules. Check Python identifiers
in each dotted module segment and in the factory name. Resolve the module
with importlib.import_module and the attribute with getattr. Validate that
the attribute is callable. Treat CLI flag text as data throughout.

A per-format options path contains JSON, so open the file and validate the
decoded value as an object. A shallow dict copy leaves nested lists and
objects shared with the caller. copy.deepcopy makes per-invocation options
independent.

## Opening, using, and closing a format

An instance can hold resources acquired during a partially successful
open. Put open and format in the same protected block. Use a separate close
step after any attempted open. Handle both paths through it. On the normal
path, a close error is the operation's error. On the exceptional path,
save the open or format error, attempt close, and propagate the original
error even if close also raises. Keep a return statement after cleanup.
Factory errors occur before the object exists.

A Registry can store factory callables. Build the dictionary per Registry
instance. Instantiate a plugin inside each render call and route the
built-in formats through the same registry and lifecycle as new formats.
