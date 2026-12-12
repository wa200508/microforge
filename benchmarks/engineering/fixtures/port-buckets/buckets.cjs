'use strict';

function bucketize(events, span) {
  if (!Number.isSafeInteger(span) || span <= 0) throw new RangeError('span');
  const bins = new Map();
  for (const {ts, series, delta} of events) {
    const start = Math.floor(ts / span) * span;
    if (!bins.has(start)) bins.set(start, new Map());
    const group = bins.get(start);
    if (!group.has(series)) group.set(series, 0);
    group.set(series, group.get(series) + delta);
  }
  return Array.from(bins, ([start, totals]) => [start, Array.from(totals)])
    .sort((a, b) => a[0] - b[0]);
}

module.exports = { bucketize };
