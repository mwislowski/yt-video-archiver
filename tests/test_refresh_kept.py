"""--json refresh:kept (the user, 29.12.2026): the top of the page refreshed
(counts, title, description, state, the video page's parts, thumbnail and
cover), nothing asked of the comments or the transcript, the page made with
the --page and --transcript it was made with; --json refresh is
refresh:given."""

import datetime as dt
import json

import pytest

from yt2html import cli, common, render
from conftest import caption_formats, run

ID = "TESTVIDEO01"


def options(folder):
    return render.read_page_options(common.existing_page(folder, ID))


@pytest.fixture
def fresh(monkeypatch, info):
    """yt-dlp's data now, as fetch_info() gives them: comments only when asked for."""
    asked = []

    def fetch_info(source, args):
        asked.append(args)
        data = json.loads(json.dumps(info))
        data.update({"title": "A new title", "view_count": 30_000_000,
                     common.ARCHIVED_KEY: dt.date.today().isoformat(),
                     "comments": [{**data["comments"][1], "id": "NEW", "text": "Fresh one"}],
                     "automatic_captions": {"en-orig": caption_formats("English (Original)")}})
        if args.no_comments:
            del data["comments"]
        return data
    monkeypatch.setattr(cli, "fetch_info", fetch_info)
    return asked


def test_the_top_of_the_page_only(capsys, saved, youtube, fresh):
    folder = saved.parent
    assert run(capsys, ID, "-o", str(folder), "--json", "use:given", "--page", "cards:no,comments:3",
               "--transcript", "plain,dual:pl,toc")[0] == 0     # pl refused before: not shown
    before, data_before = options(folder), json.loads(saved.read_text("utf-8"))
    code, out = run(capsys, ID, "-o", str(folder), "--json", "refresh")
    assert code == 0, out
    # one request for the video's data, without comments; nothing for the transcript
    (args,), = [fresh]
    assert args.no_comments and args.transcript == [] and youtube["extracted"] == 0
    assert "Waiting" not in out
    data = json.loads(saved.read_text("utf-8"))
    assert (data["title"], data["view_count"]) == ("A new title", 30_000_000)
    assert data["comments"] == data_before["comments"]          # as saved, none marked
    assert data[common.TRANSCRIPT_KEY] == data_before[common.TRANSCRIPT_KEY]
    assert data[common.UPDATES_KEY][-1]["refreshed"] is True
    # the page as it was made, with the new top
    assert options(folder) == before
    html = common.existing_page(folder, ID).read_text("utf-8")
    assert "A new title" in html and "--page comments:3," in html
    assert '"label">Refreshed<' in html


def test_refresh_is_refresh_given(capsys, saved, youtube, fresh):
    assert run(capsys, ID, "-o", str(saved.parent), "--json", "refresh:given",
               "--transcript")[0] == 0
    (args,), = [fresh]
    assert not args.no_comments
    data = json.loads(saved.read_text("utf-8"))
    assert "NEW" in {c["id"] for c in data["comments"]}


MISSING = ("no existing page to take --page and --transcript from; give them with "
           "--json refresh:given")


def test_nothing_to_keep(capsys, saved, youtube, fresh, tmp_path):
    # data without a page
    code, out = run(capsys, ID, "-o", str(saved.parent), "--json", "refresh")
    assert code == 1 and f"FAILED: {ID}: {MISSING}" in out and fresh == []
    # neither data nor page: nothing is downloaded
    empty = tmp_path / "empty"
    empty.mkdir()
    code, out = run(capsys, ID, "-o", str(empty), "--json", "refresh")
    assert code == 1 and f"FAILED: {ID}: {MISSING}" in out and fresh == []
    assert not list(empty.iterdir())


@pytest.mark.parametrize("given", [["--page", "cards:no"], ["--transcript"]])
def test_refresh_kept_with_page_or_transcript_is_an_error(capsys, given):
    with pytest.raises(SystemExit):
        cli.main([ID, "--json", "refresh", *given])
    assert ("--json refresh takes --page and --transcript from the existing page; leave them "
            "out, or write --json refresh:given to give them here") in capsys.readouterr().err


@pytest.mark.parametrize("given", [["--video"], ["--olang", "pl"]])
def test_refresh_kept_with_video_or_olang_is_an_error(capsys, given):
    with pytest.raises(SystemExit):
        cli.main([ID, "--json", "refresh", *given])
    assert ("--json refresh refreshes only the top of the page, so it cannot be used with "
            "--video or --olang (they go with --json refresh:given)") in capsys.readouterr().err
    cli.parse_args([ID, "--json", "refresh:given", *given])   # with refresh: fine
    with pytest.raises(SystemExit):                          # with use: its own reason
        cli.main([ID, "--json", "use", *given])
    assert "refreshes only the top" not in capsys.readouterr().err


def test_the_parameter():
    assert cli.json_parameter("Refresh:Kept") == "refresh:kept"
    for text in ("refresh", "refresh:kept"):
        args = cli.parse_args([ID, "--json", text])
        assert (args.json, args.refresh_json, args.page_kept) == ("refresh", True, True)
    args = cli.parse_args([ID, "--json", "refresh:given"])
    assert (args.json, args.refresh_json, args.page_kept) == ("refresh", True, False)
    for text in ("add:kept", "merge:kept"):
        with pytest.raises(Exception):
            cli.json_parameter(text)
    with pytest.raises(Exception, match="refresh takes kept .the default. or given after the colon"):
        cli.json_parameter("refresh:all")
