"""--json add:kept (the user, 31.12.2026): what the page's own --page and
--transcript ask for and the saved data lack is added, and the page is made
as it was; --json add alone is add:given."""

import json

import pytest

from yt2html import cli, common, render
from conftest import run

ID = "TESTVIDEO01"
MISSING = "no existing page to take --page and --transcript from; give them with --json add"


def options(folder):
    return render.read_page_options(common.existing_page(folder, ID))


def test_what_the_page_asks_for_is_added(capsys, saved, youtube):
    folder = saved.parent
    # the page as it was made: Polish was refused then, so it is not on it
    assert run(capsys, ID, "-o", str(folder), "--json", "use:given", "--page",
               "cards:no,theme:dark", "--transcript", "plain,dual:pl,toc")[0] == 0
    before = options(folder)
    code, out = run(capsys, ID, "-o", str(folder), "--json", "add:kept")
    assert code == 0, out
    asked = [url for url in youtube["ydl"].urls if "tlang" in url]
    assert len(asked) == 1 and "tlang=pl" in asked[0]
    data = json.loads(saved.read_text("utf-8"))
    assert "pl" in data[common.TRANSCRIPT_KEY]["translations"]
    assert "transcript pl" not in data[common.NOT_SAVED_KEY]
    # the page with its own options, now with the translation
    now = options(folder)
    assert (now["page"], now["transcript"]) == (before["page"], before["transcript"])
    assert (before["sections"], now["sections"]) == ("plain,timed", "plain,dual:pl.translated")
    page = common.existing_page(folder, ID)
    assert 'class="transcript bilingual"' in page.read_text("utf-8")
    # all there now: YouTube is not asked and the page stays
    stamp = page.stat().st_mtime_ns
    code, out = run(capsys, ID, "-o", str(folder), "--json", "add:kept")
    assert code == 0 and youtube["extracted"] == 1
    assert f"Nothing missing in the saved data; the page stays as it is: {page}\n" in out
    assert page.stat().st_mtime_ns == stamp


def test_refused_again_the_page_stays(capsys, saved, youtube):
    """The console does not say the page is made without the translation, nor
    names plain --json add, which would not ask for it (the user, 31.12.2026)."""
    folder = saved.parent
    assert run(capsys, ID, "-o", str(folder), "--json", "use:given", "--transcript",
               "plain,dual:pl")[0] == 0
    for _ in range(2):   # (the first run writes the data in today's form)
        youtube["fail_translations"] = 1
        code, out = run(capsys, ID, "-o", str(folder), "--json", "add:kept")
    assert code == 0 and "Nothing new for the saved data; the page stays as it is: " in out
    assert ("(HTTP 429 Too Many Requests).\n[yt2html]   YouTube refuses auto-translated captions "
            "to downloads at times (HTTP 429); try again later.\n") in out
    assert "The page is made without it" not in out and "--json add" not in out
    # data without the transcript: it comes, its translation is refused, the same words
    data = json.loads(saved.read_text("utf-8"))
    del data[common.TRANSCRIPT_KEY], data[common.NOT_SAVED_KEY]
    saved.write_text(json.dumps(data), encoding="utf-8")
    youtube["fail_translations"] = 1
    code, out = run(capsys, ID, "-o", str(folder), "--json", "add:kept")
    assert code == 0 and "Replaced page: " in out and "No translation into 'pl'" in out
    assert "The page is made without it" not in out and "--json add" not in out


def test_nothing_to_keep(capsys, saved, youtube, tmp_path):
    # data without a page
    code, out = run(capsys, ID, "-o", str(saved.parent), "--json", "add:kept")
    assert code == 1 and f"FAILED: {ID}: {MISSING}\n" in out and youtube["extracted"] == 0
    # neither data nor page: nothing is downloaded
    empty = tmp_path / "empty"
    empty.mkdir()
    code, out = run(capsys, ID, "-o", str(empty), "--json", "add:kept")
    assert code == 1 and f"FAILED: {ID}: {MISSING}\n" in out and not list(empty.iterdir())


@pytest.mark.parametrize("given", [["--page", "cards:no"], ["--transcript", "dual:pl"]])
def test_add_kept_with_page_or_transcript_is_an_error(capsys, given):
    with pytest.raises(SystemExit):
        cli.main([ID, "--json", "add:kept", *given])
    assert ("--json add:kept takes --page and --transcript from the existing page; leave them "
            "out, or write --json add to give them here") in capsys.readouterr().err


def test_the_parameter():
    assert cli.json_parameter("Add:Kept") == "add:kept"
    for text in ("add", "add:given"):
        args = cli.parse_args([ID, "--json", text, "--transcript", "dual:pl"])
        assert (args.json, args.add_json, args.page_kept) == ("add", True, False)
    args = cli.parse_args([ID, "--json", "add:kept", "--video"])   # the video too: fine
    assert (args.json, args.add_json, args.page_kept) == ("add", True, True)
