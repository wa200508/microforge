import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import check


class DevelopmentCheckTests(unittest.TestCase):
    def test_failure_does_not_hide_later_checks_and_log_arguments_are_not_shell_code(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            marker = root / 'marker with spaces.txt'
            spec = {'suites': {'unit': [
                {'name': 'failing', 'argv': ['{python}', '-c', 'raise SystemExit(3)']},
                {'name': 'following', 'argv': ['{python}', '-c', 'import sys;from pathlib import Path;Path(sys.argv[1]).write_text("done")', str(marker)]},
            ]}, 'requirements': {'unit': []}}
            with patch.object(check, 'catalogue', return_value=spec), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = check.run(['unit'], log_directory=root / 'logs')
            self.assertEqual(code, 1)
            self.assertEqual(marker.read_text(), 'done')
            self.assertEqual(len(list((root / 'logs').glob('*.log'))), 2)

    def test_missing_prerequisite_fails_before_any_command(self):
        spec = {'suites': {'research': []}, 'requirements': {'research': ['missing-authored-executable']}}
        with patch.object(check, 'catalogue', return_value=spec), patch.object(check.shutil, 'which', return_value=None), patch.object(check.subprocess, 'run') as run, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(check.run(['research']), 2)
        run.assert_not_called()

    def test_pinned_fixture_python_is_checked_before_running_the_suite(self):
        spec = {'suites': {'research': []}, 'requirements': {'research': []}, 'python_versions': {'research': '0.0.0'}}
        with patch.object(check, 'catalogue', return_value=spec), patch.object(check.subprocess, 'run') as run, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(check.run(['research']), 2)
        run.assert_not_called()
