"""Stage an intermittent-memory run from the private arm's identical first round."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
from contextlib import closing
import json
from shutil import copyfile
import sqlite3
from tempfile import TemporaryDirectory

from microforge.kernel import Kernel, TERMINAL

from research.expanded.swarm_lendline import read, sha, write_new


def branch(private, destination):
    marker = private / "inputs.private.json"
    metadata = read(marker)
    if metadata["mode"] != "private" or metadata["rounds"] < 2:
        raise ValueError("Branch from a multi-round private-memory run")
    if destination.exists():
        raise FileExistsError(destination)
    population = metadata["population"]
    identities = {f"note-{index + 1:03d}" for index in range(population)}
    uri = (private / "turns.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        agents = db.execute("SELECT id,spec,priority,state,output FROM agents WHERE id<=? ORDER BY id",
                            (max(identities),)).fetchall()
        events = db.execute("SELECT sequence,started,finished FROM dispatch_log WHERE sequence<=? ORDER BY sequence",
                            (population,)).fetchall()
        facts = db.execute("SELECT key,digest,agent,status,evidence FROM facts WHERE agent<=? ORDER BY agent",
                           (max(identities),)).fetchall()
    if ({identity for identity, _, _, _, _ in agents} != identities
            or any(state not in TERMINAL or json.loads(spec)["inputs"]["peer_notes"]
                   for _, spec, _, state, _ in agents)
            or {json.loads(start)["id"] for _, start, _ in events} != identities
            or any(finish is None or json.loads(finish)["id"] != json.loads(start)["id"]
                   for _, start, finish in events)):
        raise ValueError("The private first round must have a finalized, peer-free attempt per worker")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix="peer-branch-") as staging:
        staged = Path(staging) / "run"
        staged.mkdir(mode=0o700)
        kernel = Kernel(staged / "turns.sqlite", None, journal_dispatch=True)
        with closing(kernel.connect()) as db, db:
            db.executemany("INSERT INTO agents VALUES (?, ?, ?, ?, ?)", agents)
            db.executemany("INSERT INTO dispatch_log VALUES (?, ?, ?)", events)
            db.executemany("INSERT INTO facts VALUES (?, ?, ?, ?, ?)", facts)
        copyfile(private / "public.private.json", staged / "public.private.json")
        write_new(staged / "inputs.private.json", metadata | {"mode": "intermittent"})
        prefix = {"shared_attempts": len(events), "source_mode": "private", "branched_mode": "intermittent",
                  "private_inputs_sha256": sha(marker.read_bytes()),
                  "dispatch_prefix_sha256": sha(json.dumps(events).encode())}
        write_new(staged / "paired-prefix.json", prefix)
        staged.rename(destination)
    return prefix


def check_controls():
    from research.expanded.swarm_peers import Scripted, run

    with TemporaryDirectory(prefix="microforge-peer-branch-") as directory:
        root = Path(directory)
        population = 16
        private = run(root / "private", "private", population, 2, Scripted())
        prefix = branch(root / "private", root / "intermittent")
        delayed = run(root / "intermittent", "intermittent", population, 2, Scripted())
        if (prefix["shared_attempts"] != population or
                private["resources"]["dispatches"][:population] != delayed["resources"]["dispatches"][:population] or
                private["valid_notes"][:population] != delayed["valid_notes"][:population] or
                any(note["shown"] for note in delayed["valid_notes"][:population]) or
                not any(note["shown"] for note in delayed["valid_notes"][population:])):
            raise ValueError("The paired branch did not preserve the private prefix and delay sharing")
        return {"evidence": "scripted_control", **prefix}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path, nargs="?")
    parser.add_argument("destination", type=Path, nargs="?")
    parser.add_argument("--check-controls", action="store_true")
    args = parser.parse_args()
    if args.check_controls:
        result = check_controls()
    elif args.private and args.destination:
        result = branch(args.private, args.destination)
    else:
        parser.error("Provide the private and destination directories")
    print(json.dumps(result, indent=2))
