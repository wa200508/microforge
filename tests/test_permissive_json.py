import json
import unittest

from microforge.workspace import parse_edits, parse_json


class PermissiveJsonTests(unittest.TestCase):
    def test_strict_mode_unchanged_for_full_fence(self):
        self.assertEqual(parse_json("```json\n[1]\n```"), [1])

    def test_strict_mode_still_rejects_prose(self):
        reply = 'Here are the edits:\n```json\n[1]\n```\nDone.'
        with self.assertRaises(ValueError):
            parse_json(reply)

    def test_recovers_json_wrapped_in_prose(self):
        reply = 'Here are the edits:\n```json\n[1, 2]\n```\nDone.'
        self.assertEqual(parse_json(reply, permissive=True), [1, 2])

    def test_skips_non_json_fences(self):
        reply = '```python\nprint(1)\n```\nand\n```json\n[1, 2]\n```'
        self.assertEqual(parse_json(reply, permissive=True), [1, 2])

    def test_recovers_unfenced_embedded_array(self):
        self.assertEqual(parse_json('Use [1, 2] thanks', permissive=True), [1, 2])

    def test_skips_invalid_candidates(self):
        self.assertEqual(parse_json('bad [oops] then [1]', permissive=True), [1])

    def test_garbage_still_raises(self):
        with self.assertRaises(ValueError):
            parse_json('no json here', permissive=True)

    def test_parse_edits_recovers_embedded_reply(self):
        original = {"a.py": (b"one\n", 0o644)}
        edits = [{"path": "a.py", "old": "one", "new": "two"}]
        reply = 'Here is the edit:\n```json\n' + json.dumps(edits) + '\n```\nDone.'
        with self.assertRaises(ValueError):
            parse_edits(reply, original)
        changed = parse_edits(reply, original, permissive=True)
        self.assertEqual(changed["a.py"][0], b"two\n")


if __name__ == "__main__":
    unittest.main()
