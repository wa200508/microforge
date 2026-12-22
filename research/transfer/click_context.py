"""Dependency-free adaptation of Click #3896's upstream regression tests."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd() / "src"))
import click
from click.testing import CliRunner


@click.command()
@click.pass_context
def colored(ctx):
    click.secho("hello world", fg="blue")
    return ctx.color


@click.command(context_settings={"terminal_width": 60, "max_content_width": 70})
@click.pass_context
def widths(ctx):
    return ctx.terminal_width, ctx.max_content_width


def accept():
    runner = CliRunner()
    for runner_color in (False, True):
        for settings in (None, {}, {"color": None}, {"color": False}, {"color": True}):
            result = runner.invoke(colored, color=runner_color, context_settings=settings, standalone_mode=False)
            context_color = settings.get("color") if settings else None
            styled = runner_color if context_color is None else context_color
            expected = click.style("hello world", fg="blue") if styled else "hello world"
            assert result.exception is None, result.exception
            assert result.return_value is context_color, result.return_value
            assert result.output == expected + "\n", result.output
    for width in (100, None):
        result = runner.invoke(widths, context_settings={"terminal_width": width}, standalone_mode=False)
        assert result.return_value == (width, 70), result.return_value
        regression()
    try:
        runner.invoke(colored, obj="extra", context_settings={"obj": "settings"}, catch_exceptions=False)
    except TypeError as error:
        assert "multiple values" in str(error) and "obj" in str(error), error
    else:
        raise AssertionError("Duplicate context settings must raise TypeError")


def regression():
    runner = CliRunner()
    result = runner.invoke(widths, standalone_mode=False)
    assert result.return_value == (60, 70), result.return_value
    assert widths.context_settings == {"terminal_width": 60, "max_content_width": 70}
    result = runner.invoke(widths, terminal_width=80, standalone_mode=False)
    assert result.return_value == (80, 70), result.return_value


if __name__ == "__main__":
    {"accept": accept, "regression": regression}[sys.argv[1]]()
