The CommonJS module buckets observations in integer ticks. An observation is
an object with integer `ts` and `delta` and a string `series`. Input values
and intermediate results fit in the JavaScript safe-integer range. Results
cross a JSON boundary, so both outer rows and key/total pairs are arrays.
The caller may supply events in any order.
