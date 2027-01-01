"""--json add (add:kept, its default; the user, 01.01.2027): the page keeps
what it has and gets what the command gives; add:given makes it by the
command alone. The page is made again whenever it is not what was asked for
or not from the data as they are, without YouTube when nothing is missing."""

import json

import pytest

from yt2html import cli, common, fetching, render
from conftest import run

ID = "TESTVIDEO01"


def options(folder):
    found = render.read_page_options(common.existing_page(folder, ID))
    return found["page"], found["transcript"], found["sections"]


def asked(youtube):
    """The translations asked of YouTube in the last run that asked."""
    return [url.split("tlang=")[1].split("&")[0] for url in youtube["ydl"].urls if "tlang=" in url]


@pytest.fixture
def add(capsys, saved, youtube):
    """A page of its own options beside its data, then --json add with `argv`."""
    folder = str(saved.parent)

    def use(*argv, mode="add"):
        code, out = run(capsys, ID, "-o", folder, "--json", mode, *argv)
        assert code == 0, out
        return out
    use("--page", "theme:dark,comments:3", "--transcript", "plain,dual:fr,toc", mode="use:given")
    use.folder = saved.parent
    use.stamps = lambda: (saved.stat().st_mtime_ns,
                          common.existing_page(saved.parent, ID).stat().st_mtime_ns)
    return use


@pytest.mark.parametrize("mode", ["add", "add:kept"])
def test_what_the_page_asks_for_is_added(add, saved, youtube, mode):
    # the page as it was made: Polish was refused then, so it is not on it
    add("--page", "cards:no,theme:dark", "--transcript", "plain,dual:pl,toc", mode="use:given")
    assert options(add.folder) == ("cards:no,theme:dark", "plain,dual:pl,toc", "plain,timed")
    add(mode=mode)
    assert asked(youtube) == ["pl"]
    data = json.loads(saved.read_text("utf-8"))
    assert "transcript pl" not in data[common.NOT_SAVED_KEY]
    assert options(add.folder) == ("cards:no,theme:dark", "plain,dual:pl,toc",
                                   "plain,dual:pl.translated")
    # all there now: YouTube is not asked and the page stays
    stamps = add.stamps()
    out = add(mode=mode)
    assert youtube["extracted"] == 1 and add.stamps() == stamps
    page = common.existing_page(add.folder, ID)
    assert f"Nothing to add to the saved data; the page stays as it is: {page}\n" in out


def test_the_command_adds_to_the_page(add, youtube):
    add("--transcript", "dual:pl")
    assert asked(youtube) == ["pl"]
    assert options(add.folder) == ("comments:3,theme:dark", "plain,dual:fr,toc,dual:pl",
                                   "plain,dual:fr.translated,dual:pl.translated")
    # given again: a version the page has is not there twice
    add("--transcript", "dual:pl,plain")
    assert options(add.folder)[1] == "plain,dual:fr,toc,dual:pl"


def test_the_page_from_the_data_when_only_the_page_lacks_it(add, youtube, monkeypatch):
    """Nothing to fetch, another page: made again from the data, which stay as
    they are; YouTube is not asked, nor its connection."""
    monkeypatch.setattr(fetching, "connected", lambda: False)
    data, _ = add.stamps()
    out = add("--transcript", "timed", "--page", "theme:light")
    assert options(add.folder) == ("comments:3,theme:light", "plain,dual:fr,toc,timed",
                                   "plain,dual:fr.translated,timed")
    assert "Nothing to add to the saved data; the page is made again from them.\n" in out
    assert "Replaced page: " in out and "metadata" not in out
    add("--page", "cards:no")                  # --page alone is enough
    assert options(add.folder)[0] == "comments:3,cards:no,theme:light"
    assert youtube["extracted"] == 0 and add.stamps()[0] == data


@pytest.mark.parametrize("given, expected", [
    ("srt", "plain,dual:fr,toc,srt"), ("toc", "plain,dual:fr,toc"),
    ("plain,srt", "plain,dual:fr,toc,srt")])
def test_switches_go_with_the_versions_of_the_page(add, given, expected):
    add("--transcript", given)
    assert options(add.folder)[1] == expected


def test_switches_alone_do_not_bring_the_plain_transcript(add):
    add("--transcript", "timed", mode="use:given")
    add("--transcript", "toc")
    assert options(add.folder)[1] == "timed,toc"
    add(mode="use:given")                      # a page without a transcript: as in a download
    add("--transcript", "toc")
    assert options(add.folder)[1] == "plain,toc"


@pytest.mark.parametrize("mode, versions, languages", [
    ("add", "plain,dual:fr,dual:pl,toc", ["fr", "pl"]), ("add:given", "plain", [])])
def test_ovr_downloads_what_the_page_was_asked_for(add, saved, youtube, mode, versions,
                                                   languages):
    """Also what did not come then (Polish); add:given: the command's alone."""
    add("--transcript", "plain,dual:fr,dual:pl,toc", mode="use:given")
    add("--transcript", "ovr", mode=mode)
    assert asked(youtube) == languages
    assert options(add.folder)[1] == versions
    transcript = json.loads(saved.read_text("utf-8"))[common.TRANSCRIPT_KEY]
    assert sorted(transcript.get("translations") or {}) == languages


def test_a_missing_srt_file_of_the_page_is_written(add, youtube):
    add("--transcript", "timed,srt", mode="use:given")
    srt = next(add.folder.glob("*.srt"))
    srt.unlink()
    data, _ = add.stamps()
    add()
    assert srt.exists() and youtube["extracted"] == 0 and add.stamps()[0] == data
    assert options(add.folder)[1] == "timed,srt"
    stamps = add.stamps()
    add()                                      # all there: the page stays
    assert add.stamps() == stamps
    srt.unlink()
    add(mode="use")                            # the page alone, as it was
    assert not srt.exists()


def test_given_is_the_command_alone(add, youtube):
    add("--transcript", "timed", mode="add:given")
    assert options(add.folder) == ("", "timed", "timed") and youtube["extracted"] == 0
    stamps = add.stamps()
    add("--transcript", "timed", mode="add:given")
    assert add.stamps() == stamps
    add(mode="add:given")                      # no options: the defaults
    assert options(add.folder) == ("", "", "")


def test_data_changed_since_the_page_was_made(add, saved):
    data = json.loads(saved.read_text("utf-8"))
    data["title"] = "Edited by hand"
    saved.write_text(json.dumps(data), encoding="utf-8")
    add()
    page = common.existing_page(add.folder, ID)
    assert "Edited by hand" in page.read_text("utf-8")
    assert render.made_from(page, render.data_mark(saved.read_bytes()))
    assert options(add.folder)[1] == "plain,dual:fr,toc"


def test_merge_with_transcript_adds_to_the_page_too(add, capsys):
    """--json merge FILE --transcript: as add, without asking YouTube."""
    add("--transcript", "plain,srt", mode="use:given")
    srt = next(add.folder.glob("*.srt"))
    own = srt.with_name(srt.name.replace(".en.auto-generated.srt", ".pl.own.srt"))
    srt.rename(own)
    add("--page", "theme:dark", "--transcript", "plain,dual:fr,srt", mode="use:given")
    for file in add.folder.glob("*.en.*.srt"):
        file.unlink()
    code, out = run(capsys, own.name, "-o", str(add.folder), "--json", "merge", "--transcript",
                    "dual:pl", "--page", "cards:no")
    assert code == 0, out
    assert options(add.folder) == ("cards:no,theme:dark", "plain,dual:fr,srt,dual:pl",
                                   "plain,dual:fr.translated,dual:pl.own")
    # the files of a page made with srt come with new versions, as with use and refresh
    assert sorted(file.name.split("].")[1] for file in add.folder.glob("*.srt")) == [
        "en.auto-generated.srt", "fr.translated.srt", "pl.own.srt"]


def test_a_page_not_made_from_data_is_not_replaced_unasked(add):
    """--page ovr without --json: the page may be newer than the data."""
    page = common.existing_page(add.folder, ID)
    page.write_text(page.read_text("utf-8").replace("yt2html:data", "yt2html:x"), encoding="utf-8")
    stamps = add.stamps()
    out = add()
    assert add.stamps() == stamps and "the page stays as it is: " in out
    assert ("The page was not made from these saved data (--page ovr without --json); --json use "
            "makes it again from them.") in out
    add("--transcript", "timed")               # asked for: made from them
    assert options(add.folder)[1] == "plain,dual:fr,toc,timed"


def test_refused_again_the_page_stays(add, saved, youtube):
    """The console says only to try again later (the user, 31.12.2026)."""
    for _ in range(2):   # (the first run makes the page with what it was asked for)
        youtube["fail_translations"] = 1
        out = add("--transcript", "dual:pl")
    assert "Nothing new for the saved data; the page stays as it is: " in out
    assert ("(HTTP 429 Too Many Requests).\n[yt2html]   YouTube refuses auto-translated captions "
            "to downloads at times (HTTP 429); try again later.\n") in out
    assert "The page is made without it" not in out
    assert options(add.folder)[1:] == ("plain,dual:fr,toc,dual:pl",
                                       "plain,dual:fr.translated,timed")


COMMENTS = "  The saved data have {} of 9 comments; --json refresh --page comments:all gets the rest.\n"
CARDS = "  The saved data have no info cards; --json refresh gets them.\n"


@pytest.mark.parametrize("change, given, note", [
    ({"comments": [{"id": "a", "text": "x"}], common.LIMIT_KEY: 1}, "comments:all", COMMENTS.format(1)),
    ({"comments": [{"id": "a", "text": "x"}], common.LIMIT_KEY: 1}, "comments:5", COMMENTS.format(1)),
    ({"comments": [{"id": "a", "text": "x"}], common.LIMIT_KEY: 1}, "comments:1", None),
    ({"comments": [{"id": "a", "text": "x"}], common.LIMIT_KEY: 1}, "comments:no", None),
    ({"comments": [{"id": "a", "text": "x"}], common.LIMIT_KEY: 1}, "theme:dark", None),
    ({"comments": None}, "comments:all", None),                 # turned off: no more to get
    ({"comment_count": None}, "comments:all", COMMENTS.format(7)),            # Ctrl+C
    ({}, "comments:all", None),                                  # all there
    ("no comments", "comments:200", COMMENTS.format(0)),
    ({}, "cards:yes", CARDS), ({common.CARDS_KEY: []}, "cards:yes", None),
    ({}, "cards:no", None)])
def test_what_only_a_refresh_brings_is_said(add, saved, change, given, note):
    """comments: and cards: that the data do not hold (the user, 01.01.2027):
    also when the page stays as it is."""
    data = json.loads(saved.read_text("utf-8"))
    if change == "no comments":
        del data["comments"]
    else:
        data.update(change)
    saved.write_text(json.dumps(data), encoding="utf-8")
    for _ in range(2):
        out = add("--page", given)
        assert out.count("  The saved data have ") == (1 if note else 0)
        assert note is None or note in out
    assert "the page stays as it is" in out


@pytest.mark.parametrize("mode", ["add", "add:given"])
def test_data_without_a_page(capsys, saved, youtube, mode):
    """No page to keep: the command alone."""
    code, out = run(capsys, ID, "-o", str(saved.parent), "--json", mode, "--transcript", "timed")
    assert code == 0 and "Saved page: " in out
    assert options(saved.parent) == ("", "timed", "timed")


@pytest.mark.parametrize("mode", ["add", "add:kept", "add:given"])
def test_the_first_download_is_the_same_in_every_form(capsys, tmp_path, info, monkeypatch, mode):
    monkeypatch.setattr(cli, "fetch_info", lambda source, args: json.loads(json.dumps(info)))
    code, out = run(capsys, ID, "-o", str(tmp_path), "--json", mode, "--page", "theme:dark",
                    "--transcript", "srt")
    assert code == 0 and "Saved metadata: " in out
    assert options(tmp_path) == ("theme:dark", "plain,srt", "plain")


def test_page_ovr_takes_the_command_alone(add, info, monkeypatch, capsys):
    """As if there were no copy (the user, 01.01.2027)."""
    monkeypatch.setattr(cli, "fetch_info", lambda source, args: json.loads(json.dumps(info)))
    note = ("  Note: the saved data stay as they were, so --json use would bring the old page "
            "back; --page ovr --json add replaces them too.\n")
    assert note not in add("--page", "ovr", "--transcript", "timed")
    assert options(add.folder) == ("", "timed", "timed")
    # without --json the data are not touched, which is said
    assert cli.main([ID, "-o", str(add.folder), "--page", "ovr"]) == 0
    assert note in capsys.readouterr().out
    next(add.folder.glob("*.info.json")).unlink()              # no data: nothing to say
    assert cli.main([ID, "-o", str(add.folder), "--page", "ovr"]) == 0
    assert note not in capsys.readouterr().out


def test_the_parameter():
    assert cli.json_parameter("Add:Given") == "add:given"
    for text, kept in (("add", True), ("add:kept", True), ("add:given", False)):
        args = cli.parse_args([ID, "--json", text, "--transcript", "dual:pl"])
        assert (args.json, args.add_json, args.page_kept) == ("add", True, kept)
