# Quarry batch import recovery

Quarry collects material counts from isolated work sites. A batch is a UTF-8
JSON array of objects with exactly the keys "material" and "units". Material
names are nonempty strings. Units are integers from 1 through 2^63−1, matching
the SQLite integer range. A batch identifier
contains only ASCII letters, digits, underscores, or hyphens and has
1–48 characters. A zero-row batch is valid.

Preserve these commands and the existing loads table, including records
imported by the older application.

- python quarry.py ROOT import BATCH INPUT writes all rows to ROOT/quarry.db
  and publishes ROOT/receipts/BATCH.json. Print the receipt as JSON.
- python quarry.py ROOT recover finishes all committed batches whose receipts
  may be missing. It requires neither the original input nor a new copy.

The receipt is an object containing batch, rows and sha256. The digest is
the SHA-256 of the exact input bytes. Keep the table loads with columns batch,
material and units. Preserve order within each batch and allow repeated
materials in a single batch. A committed batch identifier is permanently bound
to its digest. Submitting its original input again returns the same receipt
and leaves existing rows unchanged. A different input for that identifier
returns exit status 2. Older rows lack that identity metadata and must be
preserved. Treat their identifiers as reserved, returning 2 on resubmission.

An invalid input returns 2 without adding rows or publishing receipts.
At any point a receipt exposed at its final path must describe the entire
committed batch. Interruptions before database commit leave no rows for that
batch. Interruptions after database commit leave all rows. Recover and repeated
imports finish publication without reapplying rows. Keep successive batches
independent. Successful publication or recovery must remove temporary receipt
files. Publication and recovery calls are sequential.

Keep the supplied fault hook calls in the following logical locations. Use
QUARRY_STOP to select a crash location. The supplied hook exits immediately
with status 75 and does not run Python cleanup.

- after-read after validation
- before-commit after the database writes, before commit
- after-commit immediately after commit
- after-stage after writing a temporary receipt but before making it visible
- after-publish after making the receipt visible, before marking publication complete

The recovery command must use the publication hooks as well. A hook is enabled
only for that invocation. This benchmark models process termination.
