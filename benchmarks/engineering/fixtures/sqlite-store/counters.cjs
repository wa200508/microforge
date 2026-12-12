'use strict';

function open(path) {
  const counts = new Map();
  return {
    apply(changes) {
      for (const {key, delta} of changes) {
        counts.set(key, (counts.get(key) ?? 0) + delta);
      }
    },
    get(key) {
      return counts.get(key) ?? 0;
    },
    close() {}
  };
}

module.exports = { open };
