"""Rules enforced by tests (retrospective 29.11.2026, lesson 6): what nobody
would notice until much later, checked at every offline run."""

import ast
import datetime as dt
import re
import tomllib
from pathlib import Path

import pytest

import yt2html
import yt2html_index as index

ONLINE = Path(__file__).with_name("test_online.py")
ROOT = Path(__file__).parent.parent


# --------------------------------------------------------------------------
# tests/test_online.py uses only options that exist: it runs only with
# --online on the user's computer, so an option renamed in the program would
# show there as a failure that looks like YouTube's
# --------------------------------------------------------------------------

def literal(node: ast.expr, names: dict[str, str]) -> str:
    """A written string as it is, also through a name given one in the same
    test (a channel id); a date written with strftime() as such a date;
    anything else computed (a folder, a URL with an id) stands for a value
    the option takes as it comes."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "strftime" and isinstance(node.args[0], ast.Constant)):
        return dt.date(2026, 11, 5).strftime(node.args[0].value)
    return "X"


def written_names(function: ast.FunctionDef) -> dict[str, str]:
    return {node.targets[0].id: node.value.value for node in ast.walk(function)
            if isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)}


def online_commands() -> list[tuple[int, list[str]]]:
    """Every command test_online.py gives the program: the calls of
    yt2html.main() and yt2html.parse_args() with a written list, and the calls
    of its helper archive(), whose options go into the helper's own command."""
    tree = ast.parse(ONLINE.read_text(encoding="utf-8"))
    helper = next(node for node in tree.body
                  if isinstance(node, ast.FunctionDef) and node.name == "archive")
    base = next(node.args[0].elts for node in ast.walk(helper) if isinstance(node, ast.Call)
                and ast.unparse(node.func) == "yt2html.main")
    commands = []
    tests = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    for node, names in ((node, written_names(test)) for test in tests if test is not helper
                        for node in ast.walk(test)):
        if not isinstance(node, ast.Call):
            continue
        name = ast.unparse(node.func)
        if name in ("yt2html.main", "yt2html.parse_args"):
            argument, = node.args
            assert isinstance(argument, ast.List), f"line {node.lineno}: write the list out"
            commands.append((node.lineno, [literal(item, names) for item in argument.elts]))
        elif name == "archive":
            options = node.args[2:]
            assert all(isinstance(item, ast.Constant) for item in options), (
                f"line {node.lineno}: write the options out")
            command = []
            for item in base:
                command += ([option.value for option in options]
                            if isinstance(item, ast.Starred) else [literal(item, {})])
            commands.append((node.lineno, command))
    return commands


def test_the_online_tests_use_only_options_that_exist(capsys):
    commands = online_commands()
    # the helper and both direct forms are found: the test cannot pass empty
    assert len(commands) >= 12
    assert any("--channel" in command for _, command in commands)
    assert any("--transcript" in command for _, command in commands)
    for line, command in commands:
        try:
            yt2html.parse_args(command)
        except SystemExit:
            pytest.fail(f"test_online.py line {line}: {' '.join(command)}\n"
                        f"{capsys.readouterr().err}")


def test_a_renamed_option_in_the_online_tests_is_caught(monkeypatch, tmp_path, capsys):
    text = ONLINE.read_text(encoding="utf-8")
    assert '"--json", "add"' in text
    renamed = tmp_path / "test_online.py"
    renamed.write_text(text.replace('"--json", "add"', '"--json", "fill"'), encoding="utf-8")
    monkeypatch.setattr(__import__(__name__), "ONLINE", renamed)
    with pytest.raises(pytest.fail.Exception, match=r"--json fill"):
        test_the_online_tests_use_only_options_that_exist(capsys)


# --------------------------------------------------------------------------
# CSS classes: the index carries the page's CSS (its player is the page's),
# so a rule of the page reaches the index only on purpose, and the index's
# own rules stay inside the index
# --------------------------------------------------------------------------

# The page's rules meant for the index too: its player (and the body class
# the player sets) and the title's look.
SHARED_ON_PURPOSE = (".player", ".player-open", "h1.title")


def selectors(css: str) -> list[str]:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    found = []
    for match in re.finditer(r"([^{};]+)\{", css):
        text = match.group(1).strip()
        if not text.startswith("@"):   # @media and others: their rules come next
            found += [part.strip() for part in text.split(",")]
    return found


def classes(selector: str) -> set[str]:
    return set(re.findall(r"\.([A-Za-z_][\w-]*)", selector))


def test_the_index_rules_stay_inside_the_index():
    outside = [selector for selector in selectors(index.INDEX_CSS)
               if not ({"index"} & classes(selector) or any(
                   name.startswith("ix-") for name in classes(selector)))]
    assert outside == []


def test_a_page_rule_reaches_the_index_only_on_purpose():
    # a class the index styles may be styled by the page only inside a part of
    # the page (".transcript .note"), not alone (".note"), unless shared on purpose
    of_index = set().union(*map(classes, selectors(index.INDEX_CSS)))
    reaching = []
    for selector in selectors(yt2html.CSS):
        first = re.split(r"\s*[ >+~]\s*", selector, maxsplit=1)[0]
        named = classes(first)
        if named and named <= of_index and not selector.startswith(SHARED_ON_PURPOSE):
            reaching.append(selector)
    assert reaching == []
    assert len(of_index) > 20   # the index's classes were found


# --------------------------------------------------------------------------
# The modules: the tests import them from the folder, the installed command
# from the wheel, so a module the wheel lacks would fail only after a release;
# and a module that others import at the top imports none of them back
# --------------------------------------------------------------------------

def imported_modules(path: Path) -> set[str]:
    """The program's modules a file imports, anywhere in it."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                 else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
        found.update(name.split(".")[0] for name in names if name.startswith("yt2html"))
    return found


def test_every_module_is_in_the_wheel():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    packed = project["tool"]["hatch"]["build"]["targets"]["wheel"]["only-include"]
    assert sorted(packed) == sorted(path.name for path in ROOT.glob("yt2html*.py"))


def test_the_player_module_imports_nothing_of_the_program():
    """yt2html.py and yt2html_index.py import it at the top (its CSS is part
    of theirs), so it cannot import them."""
    assert imported_modules(ROOT / "yt2html_player.py") == set()
    assert "yt2html_player" in imported_modules(ROOT / "yt2html.py")
    assert "yt2html_player" in imported_modules(ROOT / "yt2html_index.py")
