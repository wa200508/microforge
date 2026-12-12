# Relay report formats

Relay reads grouped container inventory and writes a report. Its existing
table and JSON formats are coupled to the command-line program. Refactor the
output stage to support formats supplied by other Python packages. Preserve
the read_inventory, render and main entry points in relay.py, existing
validation, built-in format output, and CLI options.

Publish the following interface from relay.py. The inventory handed to a
format is a tuple of (group, units) pairs in group-name order. Group sums
and validation are handled by the application. A plugin is a factory that
takes one dict of options and returns a fresh object with three methods.

- open() prepares a render operation.
- format(rows) returns a string, with its own final newline if needed.
- close() releases resources after any attempted open, even if open or
  format raises. A factory that raises has created no usable instance.

Registry() starts with both built-in format factories. register(name,
factory) adds a factory. validate names with [a-z][a-z0-9-]{0,31}.
Refuse duplicate names, and ValueError for invalid names or non-callable
factories. Registries are independent.

Extend render(rows, output="table") with optional keyword-only registry
and options arguments. Pass a deep copy of a caller's options to the
factory, with an empty dict as the default. Reject unknown formats and
non-dict options. If factory, open, format or close raises an Exception,
raise RenderError with the format ID and the first exception's message.
A close error must preserve an earlier open or format error. A non-string
format result counts as an error during format. A fresh instance is
required for each call. Rendering must not mutate the caller's inventory
or options.

The CLI gains repeatable --plugin NAME=MODULE:FACTORY flags and one
--options PATH flag with JSON object options for the selected output format.
Import only explicitly requested module factories, using the regular
Python module search path. Module and factory names use Python identifiers.
Unknown output, invalid plugin flags or options, import errors, and
plugin errors return status 2 without any standard output. Keep built-ins
available with plugins installed. A missing --output uses table.

Run python smoke.py for public verification.
