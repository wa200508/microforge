# Failed checkout at closing time

Customers can reserve the last copy of a tool. At the recorded expiration
second, another eligible customer sometimes receives the error
`copy reserved for another member`. A later transaction clears the
reservation. Policy considers a reservation expired once its expiration
time is reached. An attempted checkout immediately before that second
must still respect the reservation.

Reproduce using the existing JSON-lines example. The first request is
offered when the first copy arrives. The guest's offer expires exactly six
hours later. Attempt a checkout for another enabled member at that time.
Trace and fix the cause, preserve existing behavior, and add a runnable
`test_expiry.py` regression test. The public verifier runs that test.

Do not rely on real time. Build the database in a temporary directory.
