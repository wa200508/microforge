import unittest

from microforge.source_facts import observable_patterns
from microforge.symbol_edits import entry_call, replace_function_body


class SourceFactsTests(unittest.TestCase):
    def test_entry_supports_simple_launchers_and_rejects_indirect_calls(self):
        source = b'def launch():\n    return 0\nif "__main__" == __name__:\n    raise SystemExit(launch())\n'
        self.assertEqual(entry_call(source), ("launch", 3))
        self.assertIsNone(entry_call(source.replace(b"SystemExit(launch())", b"SystemExit(outer(launch()))")))
        self.assertIsNone(entry_call(source + b"def launch():\n    pass\n"))
        self.assertIsNone(entry_call(source + b"if __name__ == '__main__':\n    launch()\n"))

    def test_source_patterns_report_local_syntax_and_invalidate_rebinding(self):
        source = b"""class Result:
    pass

def convert(value):
    return Result(value)

def invoke(registry, key):
    action = registry.get(key)
    return action()

def unrelated(registry, key):
    action = registry[key]
    action = print
    action()
"""
        self.assertEqual(observable_patterns(source), {
            "convert": ["returns constructed Result at line 5"],
            "invoke": ["dispatches by calling action from a lookup on line 8"],
        })
        self.assertEqual(observable_patterns(b"def incomplete("), {})

    def test_body_edit_preserves_crlf_signature_decorator_and_trailing_function(self):
        original = (b"@decorate\r\ndef target(\r\n    value: int = 3,\r\n):\r\n"
                    b"    return value\r\n\r\ndef other():\r\n    return 1")
        result = replace_function_body(original, "target", "value += 1\nreturn value")
        self.assertEqual(result, original.replace(b"    return value", b"    value += 1\r\n    return value"))

    def test_body_edit_refuses_inline_or_ambiguous_functions(self):
        for source in (b"def f(): return 1\n", b"def f():\n    pass\n\ndef f():\n    pass\n"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                replace_function_body(source, "f", "return 2")
        with self.assertRaises(SyntaxError):
            replace_function_body(b"def f():\n    return 1\n", "f", "return (")
