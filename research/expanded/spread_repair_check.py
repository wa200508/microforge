"""Keep the independent Spread judge outside the candidate's Linux sandbox."""

import json
import runpy
import subprocess
import sys
from pathlib import Path
from types import ModuleType


WORKER = r'''
import contextlib
import json
import resource
import sys

resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
resource.setrlimit(resource.RLIMIT_CPU, (12, 12))
with contextlib.redirect_stdout(sys.stderr):
    from spread import summarize

for line in sys.stdin:
    request = json.loads(line)
    values = request["values"]
    if request["kind"] == "iterator":
        values = iter(values)
    elif request["kind"] == "tuple":
        values = tuple(values)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = summarize(values)
        reply = json.dumps({"result": result})
    except Exception as error:
        reply = json.dumps({"error": type(error).__name__})
    print(reply, flush=True)
'''


def isolated_test(command, worker_command):
    with subprocess.Popen(worker_command,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, encoding="utf-8") as worker:
        def summarize(values):
            kind = "list" if type(values) is list else "tuple" if type(values) is tuple else "iterator"
            worker.stdin.write(json.dumps({"values": list(values), "kind": kind}) + "\n")
            worker.stdin.flush()
            response = worker.stdout.readline(8193)
            if not response.endswith("\n") or len(response) > 8192:
                raise RuntimeError("Candidate worker failed to return a bounded response")
            data = json.loads(response)
            errors = {"ValueError": ValueError, "OverflowError": OverflowError,
                      "ZeroDivisionError": ZeroDivisionError, "TypeError": TypeError}
            if data.get("error") in errors:
                raise errors[data["error"]]("Candidate rejected the input")
            if "error" in data:
                raise RuntimeError(f"Candidate raised {data['error']}")
            return data["result"]

        proxy = ModuleType("spread")
        proxy.summarize = summarize
        sys.modules["spread"] = proxy
        script, *arguments = command
        try:
            if script == "-c":
                code, *args = arguments
                sys.argv = [script, *args]
                exec(compile(code, "<trusted-manifest>", "exec"), {"__name__": "__main__"})
            else:
                sys.argv = [script, *arguments]
                runpy.run_path(script, run_name="__main__")
        finally:
            worker.terminate()


def candidate_command(files, command, *, isolate):
    from microforge.workspace import check_command, staged

    from permissive_reference import PYTHON, sandbox

    with staged(files) as work:
        argv = command
        if isolate:
            worker = sandbox(work) + ["--", PYTHON, "-c", WORKER]
            argv = (sys.executable, str(Path(__file__).resolve()), json.dumps(worker), *command[1:])
        return check_command(work, argv, 30, output_bytes=8192)


def check(files, commands, *, isolate):
    return {phase: candidate_command(files, command, isolate=isolate).status for phase, command in commands.items()}


if __name__ == "__main__":
    isolated_test(sys.argv[2:], json.loads(sys.argv[1]))
