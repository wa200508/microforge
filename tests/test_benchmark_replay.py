import json
import tempfile
import unittest
from pathlib import Path
from microforge.agent import Budget
from microforge.bench import evaluate
from microforge.bundle import create_bundle, unpack_bundle
from microforge.journal import read_journal
from tests._helpers import reply


class BenchmarkReplayTests(unittest.TestCase):
    def test_benchmark_resumes_only_matching_completed_cases(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        header = []
        budget = Budget(attempts=1)
        cases = ("clamp", "cart")
        first = evaluate(manifest, "adaptive", budget, 3, None, "mock", None,
                         case_ids=cases, on_start=header.append)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cases.jsonl"
            kept = first["cases"][0]
            with path.open("w", encoding="utf-8") as stream:
                stream.write(json.dumps({"type": "microbench-run", "configuration": header[0]}) + "\n")
                stream.write(json.dumps(kept) + "\n")
                stream.write('{"id":')
            saved = read_journal(path)
            resumed = evaluate(manifest, "adaptive", budget, 3, None, "mock", None,
                               case_ids=cases, resume=saved)
            self.assertEqual(resumed["cases"][0], kept)
            self.assertEqual(resumed["resumed_cases"], ["clamp"])
            self.assertEqual(resumed["summary"]["successes"], 2)
            with self.assertRaisesRegex(ValueError, "configuration does not match"):
                evaluate(manifest, "adaptive", budget, 4, None, "mock", None,
                         case_ids=cases, resume=saved)

    def test_bundle_is_replayable_and_stdout_omits_private_trace(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        with tempfile.TemporaryDirectory() as root:
            bundle = Path(root) / "test.zip"
            unpacked = Path(root) / "unpacked"
            with create_bundle(bundle) as archive:
                report = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None,
                                  archive=archive, workers=3)
            self.assertEqual(report["workers"], 3)
            self.assertGreater(report["summary"]["wall_seconds"], 0)
            self.assertNotIn("replay", report["cases"][0])
            unpack_bundle(bundle, unpacked)
            saved = json.loads((unpacked / "report.private.json").read_text())
            replay = evaluate(unpacked / "manifest.json", "baseline", Budget(), 0, None,
                              "replay", None, replay_report=saved)
            self.assertEqual(replay["summary"]["successes"], 6)

    def test_external_judge_is_bundled_and_pinned_on_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "case").mkdir()
            (root / "support").mkdir()
            judge = root / "support" / "judge.py"
            judge.write_text("from pathlib import Path\n"
                             "assert Path('output.txt').read_text() == 'correct'\n"
                             "assert not Path('support/judge.py').exists()\n")
            manifest = root / "suite.json"
            manifest.write_text(json.dumps({
                "version": 1,
                "support_files": ["support/judge.py"],
                "cases": [{
                    "id": "external-judge", "repo": "case", "task": "write the answer",
                    "accept": ["{python}", "{support}/judge.py"],
                    "replay": [reply("output.txt", None, "correct")],
                }],
            }))
            bundle = root / "suite.zip"
            with create_bundle(bundle) as archive:
                report = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None,
                                  archive=archive)
            self.assertEqual(report["summary"]["successes"], 1)

            unpacked = root / "unpacked"
            unpack_bundle(bundle, unpacked)
            saved = json.loads((unpacked / "report.private.json").read_text())
            replay = evaluate(unpacked / "manifest.json", "baseline", Budget(), 0, None,
                              "replay", None, replay_report=saved)
            self.assertEqual(replay["summary"]["successes"], 1)
            (unpacked / "support" / "judge.py").write_text("raise SystemExit(0)\n")
            with self.assertRaisesRegex(ValueError, "Verifier support files changed"):
                evaluate(unpacked / "manifest.json", "baseline", Budget(), 0, None,
                         "replay", None, replay_report=saved)

    def test_benchmark_mock_roundtrips_trace(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        mocked = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None, trace=True)
        replay = evaluate(manifest, "baseline", Budget(), 0, None, "replay", None, replay_report=mocked)
        self.assertEqual(mocked["summary"]["successes"], 6)
        self.assertEqual(replay["summary"]["successes"], 6)
        self.assertIsNone(replay["summary"]["output_tokens"])
        self.assertEqual(replay["evidence"], "replay")
        subset = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None, case_ids=("clamp",))
        self.assertEqual([row["id"] for row in subset["cases"]], ["clamp"])
        with self.assertRaisesRegex(ValueError, "Unknown cases"):
            evaluate(manifest, "baseline", Budget(), 0, None, "mock", None, case_ids=("missing",))

    def test_benchmark_tracks_inference_before_checkpointing_a_case(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        events = []
        evaluate(manifest, "baseline", Budget(), 0, None, "mock", None, case_ids=("clamp",),
                 on_inference=events.append, progress=lambda case: events.append({"completed": case["id"]}))
        self.assertEqual([record.get("state") for record in events], ["started", "returned", None])
        self.assertEqual(events[0]["case"], "clamp")
        self.assertEqual(events[0]["attempt"], events[1]["attempt"])
        self.assertEqual(events[-1], {"completed": "clamp"})
        self.assertNotIn("text", events[1])
