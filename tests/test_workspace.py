import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from microforge import retrieval
from microforge.workspace import parse_edits, patch_for, snapshot, source_context, verify
from tests._helpers import reply


class WorkspaceTests(unittest.TestCase):
    @unittest.skipIf(sys.platform == "win32", "Directory symlinks may need elevated permissions on Windows")
    def test_normalizes_tracebacks_when_temp_parent_is_a_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            actual = root / "actual"
            actual.mkdir()
            alias = root / "alias"
            alias.symlink_to(actual, target_is_directory=True)
            with mock.patch.object(tempfile, "tempdir", str(alias)):
                check = verify({"module.py": (b"raise ValueError('example')\n", 0o644)},
                               [sys.executable, "-c", "import module"], 10)
        self.assertEqual(check.status, "failed")
        self.assertIn('File "<repo>/module.py"', check.output)

    def test_edit_and_patch_reproduce_bytes(self):
        contents = b"one\r\ntwo"
        name = "café notes.txt"
        original = {name: (contents, 0o644)}
        changed = parse_edits(reply(name, "two", "three")["text"], original)
        changed |= parse_edits(reply("empty.txt", None, "")["text"], original)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / name).write_bytes(contents)
            subprocess.run(["git", "apply", "-"], cwd=root, check=True,
                           input=patch_for(original, changed).encode())
            self.assertEqual((root / name).read_bytes(), b"one\r\nthree")
            self.assertEqual((root / "empty.txt").read_bytes(), b"")

    def test_edit_rejects_ambiguous_and_unsafe_paths(self):
        original = {"a": (b"xxx", 0o644)}
        for path, old in [("a", "xx"), ("../a", None), ("a/child", None),
                          ("A", None), ("C:/file", None), (".env.local", None)]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                parse_edits(reply(path, old, "new")["text"], original)

    def test_ranked_context_keeps_relevant_file_in_budget(self):
        files = {"a.md": (b"x" * 2000, 0o644), "target.py": (b"def repair(): pass", 0o644)}
        self.assertNotIn("target.py", source_context(files, "repair target.py", 100, False))
        self.assertIn("target.py", source_context(files, "repair target.py", 100, True))

    def test_section_index_preserves_score_ties_and_budget_order(self):
        files = {
            "z.md": (b"# Common\nwords\n", 0o644),
            "a.md": (b"# Unrelated\nother\n", 0o644),
            "y.md": (b"# Common\nwords\n", 0o644),
        }
        index = retrieval.SectionIndex(files)
        sections = index.rank("common words", 200)
        self.assertEqual([section.path for section in sections], ["y.md", "z.md", "a.md"])
        size = len(sections[0].render())
        self.assertEqual(index.rank("common words", size), sections[:1])
        self.assertEqual(index.rank("common words", 0), [])
        self.assertEqual([section.path for section in index.rank("absent", 200)], ["a.md", "y.md", "z.md"])

    def test_focused_context_covers_multiple_questions_under_one_budget(self):
        files = {
            "account.md": (b"# Credential renewal\nRenew expired service grants.\n", 0o644),
            "items.md": (b"# Page cursor\nReuse the continuation for pagination.\n", 0o644),
            "background.md": (b"# Overview\n" + b"Implement the service, with examples.\n" * 25, 0o644),
        }
        index = retrieval.SectionIndex(files)
        questions = ("expired credential", "continuation cursor")
        limit = sum(len(section.render()) for section in index.sections if section.path != "background.md")
        complete = set()
        text = retrieval.section_context(files, "Implement the service", limit, complete=complete, focus=questions)
        self.assertLessEqual(len(text), limit)
        self.assertEqual(complete, {"account.md", "items.md"})
        self.assertEqual(text.count("Renew expired"), 1)
        self.assertEqual(text.count("continuation for"), 1)
        self.assertEqual(
            retrieval.section_context(files, "Implement the service", limit, focus=("xyzzy",)),
            retrieval.section_context(files, "Implement the service", limit),
        )

    def test_snapshot_excludes_secrets_and_stops_at_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".env.local").write_text("secret")
            (root / "a").write_text("hello")
            self.assertEqual(set(snapshot(root)), {"a"})
            with self.assertRaises(ValueError):
                snapshot(root, limit=4)
