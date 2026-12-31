"""Rules enforced by tests (retrospective 29.11.2026, lesson 6): what nobody
would notice until much later, checked at every offline run."""

import ast
import builtins
import datetime as dt
import re
import symtable
import tomllib
from pathlib import Path

import pytest

from yt2html import cli, index, render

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
    cli.main() and cli.parse_args() with a written list, and the calls
    of its helper archive(), whose options go into the helper's own command."""
    tree = ast.parse(ONLINE.read_text(encoding="utf-8"))
    helper = next(node for node in tree.body
                  if isinstance(node, ast.FunctionDef) and node.name == "archive")
    base = next(node.args[0].elts for node in ast.walk(helper) if isinstance(node, ast.Call)
                and ast.unparse(node.func) == "cli.main")
    commands = []
    tests = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    for node, names in ((node, written_names(test)) for test in tests if test is not helper
                        for node in ast.walk(test)):
        if not isinstance(node, ast.Call):
            continue
        name = ast.unparse(node.func)
        if name in ("cli.main", "cli.parse_args"):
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
            cli.parse_args(command)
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
    for selector in selectors(render.CSS):
        first = re.split(r"\s*[ >+~]\s*", selector, maxsplit=1)[0]
        named = classes(first)
        if named and named <= of_index and not selector.startswith(SHARED_ON_PURPOSE):
            reaching.append(selector)
    assert reaching == []
    assert len(of_index) > 20   # the index's classes were found


# --------------------------------------------------------------------------
# The modules of the package are layers: a module imports only modules below
# it. A module is imported as a module, never a name out of it
# (common.esc(), not esc()): a test that replaces a function replaces it for
# every caller, and a name moved to another module fails at once wherever it
# is still used the old way. And every global name a module reads is defined
# or imported in it: one left behind by a move would fail only when its line
# runs.
# --------------------------------------------------------------------------

PACKAGE = ROOT / "yt2html"
LAYERS = ["common", "fetching", "transcripts", "datafile", "videofile", "player", "render",
          "cli", "index"]
# Imports inside functions, against the layers: (the module, what it imports).
# cli starts the index, which is built on cli: the one circle left.
INSIDE_FUNCTIONS = {("cli", "index")}


def module_tree(name: str) -> ast.Module:
    return ast.parse((PACKAGE / f"{name}.py").read_text(encoding="utf-8"))


def own_imports(tree: ast.Module, at_the_top: bool) -> set[str]:
    """The modules of the package a module imports: at its top level, or
    inside its functions."""
    top = [node for node in tree.body if isinstance(node, ast.ImportFrom)]
    nodes = top if at_the_top else [node for node in ast.walk(tree)
                                    if isinstance(node, ast.ImportFrom) and node not in top]
    return {alias.name for node in nodes if node.module == "yt2html" for alias in node.names}


def test_the_package_is_the_whole_program():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == ["yt2html"]
    assert project["tool"]["hatch"]["version"]["path"] == "yt2html/__init__.py"
    assert project["project"]["scripts"] == {"yt2html": "yt2html.cli:main"}
    assert list(ROOT.glob("yt2html*.py")) == []        # no module beside the package
    assert sorted(path.stem for path in PACKAGE.glob("*.py")) == sorted(
        LAYERS + ["__init__", "__main__"])


def test_modules_are_imported_as_modules():
    for name in LAYERS + ["__main__"]:
        for node in ast.walk(module_tree(name)):
            where = f"{name}.py line {getattr(node, 'lineno', 0)}"
            if isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").startswith(
                    "yt2html")):
                # "from yt2html import cli, common": modules, under their own names
                assert node.module == "yt2html" and not node.level, where
                assert all(alias.name in LAYERS and not alias.asname for alias in node.names), where
            elif isinstance(node, ast.Import):
                # "import yt2html": the package itself, for its version
                assert all(not alias.name.startswith("yt2html.") for alias in node.names), where


def test_a_module_imports_only_the_modules_below_it():
    inside = set()
    for place, name in enumerate(LAYERS):
        tree = module_tree(name)
        assert own_imports(tree, at_the_top=True) <= set(LAYERS[:place]), name
        inside |= {(name, other) for other in own_imports(tree, at_the_top=False)}
    assert inside == INSIDE_FUNCTIONS


def global_reads(table: symtable.SymbolTable) -> set[str]:
    """The names a module's code reads as globals, in any of its scopes."""
    module = table.get_type() == "module"
    names = {symbol.get_name() for symbol in table.get_symbols()
             if symbol.is_referenced() and (module or symbol.is_global())}
    for child in table.get_children():
        names |= global_reads(child)
    return names


def undefined_names(text: str, name: str = "module") -> set[str]:
    table = symtable.symtable(text, f"{name}.py", "exec")
    defined = {symbol.get_name() for symbol in table.get_symbols()
               if symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace()}
    return {name for name in global_reads(table) - defined - set(dir(builtins))
            if not (name.startswith("__") and name.endswith("__"))}   # (the interpreter's own)


def test_every_global_name_is_defined_or_imported():
    for name in LAYERS + ["__init__", "__main__"]:
        text = (PACKAGE / f"{name}.py").read_text(encoding="utf-8")
        assert undefined_names(text, name) == set(), name
    # the check itself: a name left without its module, a use inside a function,
    # a comprehension and a default value; locals and parameters are no globals
    assert undefined_names("import re\n\ndef f(a, b=esc):\n    c = [log(x) for x in a]\n"
                           "    return re.sub(a, c, DATE_FORMAT)\n") == {"esc", "log", "DATE_FORMAT"}
