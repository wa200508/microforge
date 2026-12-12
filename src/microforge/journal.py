"""Read completed benchmark cases from an interrupted JSON Lines journal."""
import json


def read_journal(path):
    with path.open("rb") as stream:
        header = stream.readline()
        if not header.endswith(b"\n"):
            raise ValueError("Benchmark journal is missing its configuration header")
        record = json.loads(header)
        if not isinstance(record, dict) or record.get("type") != "microbench-run":
            raise ValueError("Benchmark journal is missing its configuration header")
        configuration = record.get("configuration")
        if not isinstance(configuration, dict):
            raise ValueError("Benchmark journal has an invalid configuration")
        cases = {}
        for line in stream:
            if not line.endswith(b"\n"):
                # An interruption can leave the final row only partly written.
                break
            row = json.loads(line)
            if (not isinstance(row, dict) or not isinstance(row.get("id"), str)
                    or row["id"] in cases):
                raise ValueError("Benchmark journal has an invalid or duplicate case row")
            cases[row["id"]] = row
    return configuration, cases
