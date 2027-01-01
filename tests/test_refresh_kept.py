"""--json refresh (refresh:kept, its default; the user, 29.12.2026 and
01.01.2027): the top of the page refreshed (counts, title, description,
state, the video page's parts, thumbnail and cover), and what the command
names: the comments (comments:), versions of the transcript, files. The page
keeps what it has and gets what the command gives; refresh:given makes it by
the command alone."""

import datetime as dt
import json

import pytest

from yt2html import cli, common, render
from conftest import caption_formats, run

ID = "TESTVIDEO01"


def options(folder):
    found = render.read_page_options(common.existing_page(folder, ID))
    return found["page"], found["transcript"], found["sections"]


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


@pytest.fixture
def refresh(capsys, saved, youtube, fresh):
    """A page beside its data (Polish was refused then: not on it), then
    --json refresh with `argv`; returns the console and the data."""
    folder = str(saved.parent)
    data = json.loads(saved.read_text("utf-8"))
    del data[common.TRANSCRIPT_KEY]["translations"]["fr"]      # YouTube offers it
    saved.write_text(json.dumps(data), encoding="utf-8")

    def use(*argv, mode="refresh"):
        code, out = run(capsys, ID, "-o", folder, "--json", mode, *argv)
        assert code == 0, out
        return out, json.loads(saved.read_text("utf-8"))
    use("--page", "cards:no,comments:3", "--transcript", "plain,dual:pl,toc", mode="use:given")
    use.folder = saved.parent
    return use


def translations_asked(youtube):
    return [url.split("tlang=")[1].split("&")[0] for url in
            (youtube["ydl"].urls if "ydl" in youtube else []) if "tlang=" in url]


@pytest.mark.parametrize("mode", ["refresh", "refresh:kept"])
def test_the_top_of_the_page_only(refresh, saved, youtube, fresh, mode):
    before, data_before = options(refresh.folder), json.loads(saved.read_text("utf-8"))
    out, data = refresh(mode=mode)
    # one request for the video's data, without comments; nothing for the transcript,
    # not even the Polish the page was asked for
    (args,), = [fresh]
    assert args.no_comments and args.transcript == [] and "Waiting" not in out
    assert youtube["extracted"] == 0 and translations_asked(youtube) == []
    assert (data["title"], data["view_count"]) == ("A new title", 30_000_000)
    assert data["comments"] == data_before["comments"]          # as saved, none marked
    assert data[common.TRANSCRIPT_KEY] == data_before[common.TRANSCRIPT_KEY]
    assert data[common.UPDATES_KEY][-1]["refreshed"] is True
    # the page as it was made, with the new top
    assert options(refresh.folder) == before
    html = common.existing_page(refresh.folder, ID).read_text("utf-8")
    assert "A new title" in html and "--page comments:3," in html
    assert '"label">Refreshed<' in html


@pytest.mark.parametrize("mode, page, versions", [
    ("refresh", "comments:all,cards:no", "plain,dual:pl,toc"),
    ("refresh:given", "comments:all", "")])
def test_the_comments_when_the_command_names_them(refresh, fresh, youtube, mode, page, versions):
    _, data = refresh("--page", "comments:all", mode=mode)
    assert not fresh[0].no_comments and fresh[0].comment_limit is None
    assert "NEW" in {c["id"] for c in data["comments"]} and len(data["comments"]) == 8
    assert options(refresh.folder)[:2] == (page, versions)
    assert translations_asked(youtube) == []


@pytest.mark.parametrize("mode, own, given, asked, page, shown", [
    ("refresh", "comments:6", "comments:2", 2, "comments:6", 6),      # its own limit stays
    ("refresh", "comments:3", "comments:5", 5, "comments:5", 5),      # a wider one: taken
    ("refresh", "", "comments:2", 2, "", 8),                          # the default: all of them
    ("refresh", "comments:all", "comments:2", 2, "comments:all", 8),
    ("refresh", "comments:no", "comments:2", 2, "comments:2", 2),
    ("refresh", "comments:6", "comments:0", 0, "comments:0", 0),      # asks for none: the page's
    ("refresh:given", "comments:6", "comments:2", 2, "comments:2", 2)])
def test_a_number_of_comments_does_not_narrow_the_page(refresh, fresh, mode, own, given, asked,
                                                       page, shown):
    """comments:N is how many refresh asks for; the limit of the page only
    widens, since a page keeps what it shows (the user, 01.01.2027)."""
    refresh(*(["--page", own] if own else []), mode="use:given")
    _, data = refresh("--page", given, mode=mode)
    assert fresh[0].comment_limit == asked and len(data["comments"]) == 8
    assert options(refresh.folder)[0] == page
    html = common.existing_page(refresh.folder, ID).read_text("utf-8")
    assert html.count('<article class="comment') == shown


@pytest.mark.parametrize("mode", ["refresh", "refresh:given"])
@pytest.mark.parametrize("given", [[], ["--page", "theme:dark"], ["--page", "comments:no"]])
def test_no_comments_otherwise(refresh, fresh, mode, given):
    _, data = refresh(*given, mode=mode)
    assert fresh[0].no_comments and len(data["comments"]) == 7


def test_what_the_command_gives_is_added_to_the_page(refresh, youtube):
    """A version the command names is fetched, the page's own Polish is not
    asked for again: that is --json add."""
    data = refresh("--transcript", "dual:fr", "--page", "theme:dark")[1]
    assert translations_asked(youtube) == ["fr"]
    assert "fr" in data[common.TRANSCRIPT_KEY]["translations"]
    assert options(refresh.folder) == ("comments:3,cards:no,theme:dark",
                                       "plain,dual:pl,toc,dual:fr",
                                       "plain,timed,dual:fr.translated")
    refresh("--transcript", "dual:pl")         # named: asked for again
    assert translations_asked(youtube) == ["pl"]
    assert options(refresh.folder)[1:] == (
        "plain,dual:pl,toc,dual:fr", "plain,dual:pl.translated,dual:fr.translated")


def test_ovr_downloads_all_the_page_was_asked_for(refresh, youtube):
    refresh("--transcript", "ovr")
    assert translations_asked(youtube) == ["pl"]
    assert options(refresh.folder)[1:] == ("plain,dual:pl,toc", "plain,dual:pl.translated")


def test_srt_files_only_when_the_versions_change(refresh):
    refresh("--transcript", "plain,srt", mode="use:given")
    for file in refresh.folder.glob("*.srt"):
        file.unlink()
    refresh()
    assert not list(refresh.folder.glob("*.srt"))
    refresh("--transcript", "dual:fr")
    assert sorted(file.name.split("].")[1] for file in refresh.folder.glob("*.srt")) == [
        "en.auto-generated.srt", "fr.translated.srt"]


def test_given_is_the_command_alone(refresh, youtube):
    refresh("--transcript", "timed", mode="refresh:given")
    assert options(refresh.folder) == ("", "timed", "timed")
    assert translations_asked(youtube) == []


def test_a_transcript_the_data_lack_only_when_named(refresh, saved, youtube):
    data = json.loads(saved.read_text("utf-8"))
    del data[common.TRANSCRIPT_KEY], data[common.NOT_SAVED_KEY]
    saved.write_text(json.dumps(data), encoding="utf-8")
    assert common.TRANSCRIPT_KEY not in refresh("--transcript", "toc")[1]
    # a page without a transcript: srt alone stands for plain,srt, as in a download
    refresh(mode="use:given")
    assert common.TRANSCRIPT_KEY in refresh("--transcript", "srt")[1]
    assert options(refresh.folder)[1:] == ("plain,srt", "plain")


@pytest.mark.parametrize("gap, version, comes", [
    ("transcript pl.author", "plain:pl.author", "pl.author"), ("transcript fr", "dual:fr", "fr")])
def test_what_youtube_did_not_have_is_asked_for_when_named(refresh, saved, youtube, fresh,
                                                           monkeypatch, gap, version, comes):
    """Only by refresh, which reads what YouTube has now anyway (the user,
    01.01.2027); --json add names the command."""
    data = json.loads(saved.read_text("utf-8"))
    data[common.NOT_SAVED_KEY] = {gap: {"reason": "not there", "date": "2026-11-05",
                                        "again": False}}
    data[common.TRANSLATIONS_KEY] = {"pl": "Polish"}           # French: not offered then
    saved.write_text(json.dumps(data), encoding="utf-8")
    now = cli.fetch_info
    monkeypatch.setattr(cli, "fetch_info", lambda source, args: {
        **now(source, args), common.TRANSLATIONS_KEY: {"pl": "Polish", "fr": "French"},
        "subtitles": {"pl": caption_formats("Polish")}})

    def there(data):
        transcript = data[common.TRANSCRIPT_KEY]
        return comes in {**transcript.get("translations", {}), **transcript.get("tracks", {})}
    out, data = refresh("--transcript", version, mode="add")
    assert (f"(not there); not asked for again (--json refresh --transcript {version} asks).\n"
            in out) and not there(data)
    assert not there(refresh()[1])                             # the page's own: left
    _, data = refresh("--transcript", version)
    assert there(data) and gap not in data.get(common.NOT_SAVED_KEY, {})


def test_captions_that_came_later(refresh, saved, youtube, monkeypatch):
    """A video without captions then: refresh names the transcript, and takes
    the track YouTube names now (the saved data know none)."""
    data = json.loads(saved.read_text("utf-8"))
    del data[common.TRANSCRIPT_KEY], data[common.CAPTION_KEY]
    data[common.NOT_SAVED_KEY] = {"transcript": {"reason": "the video has no captions",
                                                 "date": "2026-11-05", "again": False}}
    saved.write_text(json.dumps(data), encoding="utf-8")
    now = cli.fetch_info
    monkeypatch.setattr(cli, "fetch_info", lambda source, args: {
        **now(source, args), common.CAPTION_KEY: {"language": "en", "kind": "asr"},
        "subtitles": {"en": caption_formats("English")}})
    assert common.TRANSCRIPT_KEY not in refresh()[1]
    data = refresh("--transcript", "plain")[1]
    assert data[common.TRANSCRIPT_KEY]["kind"] == "auto"       # as YouTube's page opens with
    assert data[common.CAPTION_KEY] == {"language": "en", "kind": "asr"}


def test_comments_interrupted_before_do_not_stop_a_refresh(refresh, saved):
    """Ctrl+C in an earlier run, no comments asked for in this one: the run
    goes on to the next video."""
    data = json.loads(saved.read_text("utf-8"))
    data["comment_count"] = None
    saved.write_text(json.dumps(data), encoding="utf-8")
    out, data = refresh()
    assert "Comments were interrupted" not in out and data["comment_count"] is None


@pytest.mark.parametrize("mode", ["refresh", "refresh:given"])
def test_no_copy_to_refresh(capsys, tmp_path, fresh, youtube, mode):
    """refresh starts no copy (the user, 01.01.2027): nothing is downloaded."""
    code, out = run(capsys, ID, "-o", str(tmp_path), "--json", mode)
    assert code == 1 and fresh == [] and not list(tmp_path.iterdir())
    assert f"FAILED: {ID}: no saved data to refresh; --json add downloads the video\n" in out


def test_data_without_a_page(capsys, saved, youtube, fresh):
    """Nothing to keep; refresh:given makes the page."""
    code, out = run(capsys, ID, "-o", str(saved.parent), "--json", "refresh")
    assert code == 1 and fresh == []
    assert (f"FAILED: {ID}: no existing page to take --page and --transcript from; give them with "
            "--json refresh:given") in out
    code, out = run(capsys, ID, "-o", str(saved.parent), "--json", "refresh:given",
                    "--transcript", "timed")
    assert code == 0 and options(saved.parent) == ("", "timed", "timed")


def test_the_parameter():
    assert cli.json_parameter("Refresh:Kept") == "refresh:kept"
    for text in ("refresh", "refresh:kept"):
        args = cli.parse_args([ID, "--json", text, "--video", "--olang", "pl"])
        assert (args.json, args.refresh_json, args.page_kept) == ("refresh", True, True)
    args = cli.parse_args([ID, "--json", "refresh:given"])
    assert (args.json, args.refresh_json, args.page_kept) == ("refresh", True, False)
    with pytest.raises(Exception):
        cli.json_parameter("merge:kept")
    with pytest.raises(Exception, match="refresh takes kept .the default. or given after the colon"):
        cli.json_parameter("refresh:all")
