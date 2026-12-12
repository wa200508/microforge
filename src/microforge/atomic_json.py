"""Generate the mechanical portion of an atomic JSON save."""
import json
import keyword

GUIDANCE = """
To implement a plain atomic JSON save, write <<<ATOMIC_JSON file.py:Function>>>,
then a JSON array with the path and value argument names, then <<<END>>>.
This declaration serializes the supplied value as UTF-8 JSON into a temporary
file next to the destination, replaces the destination, and cleans up the
temporary file on failure. Prepare the correct value in your other edits.
"""


def declaration(name, body):
    arguments = json.loads(body)
    if (not isinstance(arguments, list) or len(arguments) != 2
            or any(not isinstance(arg, str) or not arg.isidentifier()
                   or keyword.iskeyword(arg) or arg.startswith("_") for arg in arguments)
            or arguments[0] == arguments[1]):
        raise ValueError("Atomic JSON save expects two distinct public argument names")
    path, value = arguments
    return f"""def {name}({path}, {value}):
    import json as _json
    import os as _os
    from pathlib import Path as _Path
    from tempfile import NamedTemporaryFile as _NamedTemporaryFile

    _destination = _Path({path})
    _temporary = None
    try:
        with _NamedTemporaryFile(mode="w", encoding="utf-8", dir=_destination.parent, delete=False) as _handle:
            _temporary = _Path(_handle.name)
            _json.dump({value}, _handle, ensure_ascii=False)
        _os.replace(_temporary, _destination)
    finally:
        if _temporary is not None:
            _temporary.unlink(missing_ok=True)
"""
