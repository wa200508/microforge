# Ribbon recorder archival tools

An existing Python reader exports JSON from two versions of a recorder's
archive. Implement a matching writer without changing the supplied reader
or examples. Read the source and inspect the sample archives for the
binary conventions.

Run the writer as `python writer.py INPUT.json OUTPUT.rbl`. The input is
the decoded JSON shape used by `ribbon.py`. A valid invocation produces the
canonical byte encoding. An invalid input exits 2, prints
`invalid recording` to stderr, and leaves an existing output untouched.
Use the Python standard library.

The top-level object has exactly `version`, `epoch`, `label`, and
`records`. Each record has exactly `kind`, `time`, `note`, and its
kind-specific fields.

| Kind | Additional fields |
| --- | --- |
| reading | integer channel and signed integer value |
| alarm | integer level and UTF-8 message |
| bitmap | unsigned integer mask |

Preserve record order. Infer integer limits, string limits, flags, and
version-dependent rules from the reader. Treat booleans as invalid integer
fields. Reject unknown and duplicate JSON keys. Distinguish null from an
empty string for label and note. Archive creation should work with an empty
record list.

Add `layout.json`, a concise structured format description. Include
`magic_hex`, `versions`, `lengths`, `byte_order`, `type_codes`, `flags`,
`integrity`, and `text`. Use lower case `little` and `big` for byte order,
and integer widths in bytes. Report the following keys inside each object:

- `lengths` has `record_count`, `epoch`, `record_length`, `delta_v1`, `delta_v2`,
  `text_length`, `record_check`, `archive_check`.
- `byte_order` has `record_count`, `epoch`, `record_length`, `delta_v1`,
  `delta_v2`, `reading`, `bitmap`, `archive_check`.
- `type_codes` has `reading`, `alarm`, `bitmap`.
- `flags` has integer `label_mask`, `note_mask`, `reserved_record_mask`,
  `label_since`, `note_since`, and `bitmap_since`.
- `integrity` has `archive_algorithm`, `record_operation`, and the integer
  `record_seed_base`. Use a short lower-case name for the record operation
  with hyphens separating words. Include the word `left` or `right` for
  rotates.
- `text` has `encoding` and integer `max_bytes`.

Public check `python smoke.py` decodes a supplied sample, encodes the
result, and compares bytes.
