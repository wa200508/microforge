import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from microforge.workspace import Check
from research.__main__ import campaign_status
from research.runtime import jsonio, native_tools, processes, simulation


class ToolBackend:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, limit, timeout, seed):
        self.calls += 1
        calls = ({'id': 'one', 'type': 'function', 'function': {'name': 'bash', 'arguments': json.dumps({'command': 'inspect'})}},) if self.calls == 1 else ()
        return native_tools.ToolReply('done', 10, 2, calls=calls)


class ResearchRuntimeTests(unittest.TestCase):
    def test_separate_episodes_use_their_injected_runner_and_resume_without_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            actions = []
            for label in ('first', 'second'):
                def execute(work, code, seconds, label=label):
                    actions.append((label, code))
                    (work / 'result.txt').write_text(label)
                    return Check('passed', label, 0)
                backend = ToolBackend()
                with patch.object(native_tools, 'command', side_effect=AssertionError('Uninjected runner')):
                    result, files = native_tools.phase(root / label, {}, backend,
                        [{'role': 'user', 'content': 'task'}], 11, native_tools.Limits(32, 10, 2), command_runner=execute)
                self.assertEqual(files['result.txt'][0], label.encode())
                resumed = native_tools.phase(root / label, {}, None, [], 11, native_tools.Limits(32, 10, 2),
                                             command_runner=lambda *args: self.fail('Resumed episode executed again'))
                self.assertEqual(resumed, (result, files))
                self.assertEqual(backend.calls, 2)
            self.assertEqual(actions, [('first', 'inspect'), ('second', 'inspect')])

    def test_failed_atomic_write_preserves_the_previous_state_and_removes_temporary_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'state.json'
            jsonio.save(path, {'version': 1})
            with patch.object(jsonio.os, 'replace', side_effect=OSError('disk control')):
                with self.assertRaises(OSError):
                    jsonio.save(path, {'version': 2})
            self.assertEqual(jsonio.read(path), {'version': 1})
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_foreign_pause_is_preserved_by_claim_and_resume(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / 'state'
            state.mkdir()
            jsonio.save(state / 'plan.json', {'campaign_id': 'authored'})
            pause = root / 'PAUSE'
            pause.write_text('foreign owner')
            with patch.object(simulation, 'SIM', root), patch.object(simulation, 'PAUSE', pause):
                with self.assertRaises(FileExistsError):
                    simulation.pause_marker(state)
                with patch.object(simulation, 'ensure_supervisor', side_effect=AssertionError('Foreign simulation touched')):
                    with self.assertRaises(RuntimeError):
                        simulation.resume(state)
            self.assertEqual(pause.read_text(), 'foreign owner')
            self.assertFalse(list(root.glob('.microforge-pause-*')))

    def test_process_cleanup_checks_start_identity_before_signaling(self):
        with patch.object(processes, 'process_start', return_value='different'), patch.object(processes.os, 'kill') as kill:
            processes.terminate_tree(123, 'expected')
        kill.assert_not_called()

    def test_status_reads_whitelisted_fields_without_modifying_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            jsonio.save(root / 'plan.json', {'campaign_id': 'authored', 'source_base': 'revision', 'MAIL_TO': 'private-canary'})
            jsonio.save(root / 'host-status.json', {'phase': 'benchmarking', 'simulation_resumed': False, 'SMTP_PASS': 'private-canary'})
            jsonio.save(root / 'summary.json', {'completed': 3, 'queued': 5, 'pending': 2, 'errors': 0})
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            result = campaign_status(root)
            self.assertEqual(result['progress']['pending'], 2)
            self.assertNotIn('private-canary', json.dumps(result))
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
