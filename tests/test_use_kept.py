"""--json use: the page made again from its data with the --page and
--transcript it was made with, from its yt2html:options (the user, 28.12.2026);
--json use alone is use:kept (the default since 0.18.1; the user, 31.12.2026)."""

import json
import re

import pytest

from yt2html import cli, common, render
from conftest import run

ID = "TESTVIDEO01"
OTHER = "OTHERVIDEO1"


@pytest.fixture
def data(tmp_path, info):
    """Saved data in tmp_path: the English transcript with YouTube's Polish translation."""
    path = tmp_path / f"Title [{ID}].info.json"
    path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return path


def options(tmp_path, video_id=ID):
    return render.read_page_options(common.existing_page(tmp_path, video_id))


def test_the_page_again_as_it_was(capsys, tmp_path, data):
    code, _ = run(capsys, ID, "-o", str(tmp_path), "--json", "use:given", "--page",
                  "cards:no,comments:1", "--transcript", "plain,dual:pl,toc,srt")
    assert code == 0
    before = options(tmp_path)
    assert before["transcript"] == "plain,dual:pl,toc,srt" and before["page"]
    assert list(tmp_path.glob("*.srt"))
    for srt in tmp_path.glob("*.srt"):
        srt.unlink()
    code, out = run(capsys, ID, "-o", str(tmp_path), "--json", "use")
    assert code == 0, out
    after = options(tmp_path)
    # srt is a file next to the page, not part of it: not written; but the page
    # keeps it among its options and in Command, as it was made (the user, 30.12.2026:
    # a command made from them later, --json show's to try again, asks for the files)
    assert not list(tmp_path.glob("*.srt"))
    assert after == before
    # what --page says shapes the page itself, not only its options
    html = common.existing_page(tmp_path, ID).read_text(encoding="utf-8")
    assert "--page comments:1,cards:no,avatars:yes --transcript plain,dual:pl,toc,srt</code>" in html
    # the Transcript row says srt only for a file that is there: none was written
    row = re.search(r"<dt>Transcript</dt><dd>(.*?)</dd>", html, re.S).group(1)
    assert "srt" not in row and "×1" in row
    # and again: the same page
    assert run(capsys, f"Title [{ID}].html", "-o", str(tmp_path), "--json", "use")[0] == 0
    assert options(tmp_path) == after


def test_a_page_with_the_defaults(capsys, tmp_path, data):
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use:given")[0] == 0
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use")[0] == 0
    kept = options(tmp_path)
    assert (kept["transcript"], kept["page"], kept["sections"]) == ("", "", "")


def test_each_page_keeps_its_own(capsys, tmp_path, data):
    other = json.loads(data.read_text(encoding="utf-8"))
    other.update(id=OTHER, title="Other")
    (tmp_path / f"Other [{OTHER}].info.json").write_text(json.dumps(other), encoding="utf-8")
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use:given",
               "--transcript", "plain,dual:pl")[0] == 0
    assert run(capsys, OTHER, "-o", str(tmp_path), "--json", "use:given", "--page", "snap:no")[0] == 0
    code, out = run(capsys, "*.info.json", "-o", str(tmp_path), "--json", "use")
    assert code == 0, out
    assert (options(tmp_path)["transcript"], options(tmp_path)["page"]) == ("plain,dual:pl", "")
    assert (options(tmp_path, OTHER)["transcript"],
            options(tmp_path, OTHER)["page"]) == ("", "snap:no")


def test_no_page_to_keep(capsys, tmp_path, data):
    code, out = run(capsys, ID, "-o", str(tmp_path), "--json", "use")
    assert code == 1
    assert (f"FAILED: {ID}: no existing page to take --page and --transcript from; give them "
            "with --json use:given") in out
    assert not list(tmp_path.glob("*.html"))


@pytest.mark.parametrize("mode, skipped, done", [
    ("use", {"PAGEONLY001": "saved data", "DATAONLY001": "a page"}, "1 saved"),
    ("use:given", {"PAGEONLY001": "saved data"}, "2 saved"),
    ("add", {"PAGEONLY001": "saved data"}, "1 saved, 1 skipped")])
def test_a_video_that_cannot_be_done(capsys, tmp_path, data, mode, skipped, done):
    """Named in the command it fails, from a pattern or a list it is passed
    over with the reason (the user, 01.01.2027)."""
    folder = ["-o", str(tmp_path)]
    other = json.loads(data.read_text(encoding="utf-8"))
    other["id"] = "PAGEONLY001"
    only = tmp_path / "Page [PAGEONLY001].info.json"
    only.write_text(json.dumps(other), encoding="utf-8")
    assert run(capsys, ID, "PAGEONLY001", *folder, "--json", "use:given")[0] == 0
    only.unlink()
    (tmp_path / "Data [DATAONLY001].info.json").write_text(
        json.dumps({**other, "id": "DATAONLY001"}), encoding="utf-8")
    listing = tmp_path / "list.txt"
    listing.write_text(f"{ID}\nPAGEONLY001\nDATAONLY001\n", encoding="utf-8")
    data_page = tmp_path / "Data.html"
    for sources in (["*"], ["--index", str(listing)]):
        code, out = run(capsys, *sources, *folder, "--json", mode)
        assert code == 0 and "FAILED" not in out, out
        lines = [line for line in out.splitlines() if "Skipped (without " in line]
        assert len(lines) == len(skipped)
        for video, lacks in skipped.items():
            assert any(f"Skipped (without {lacks}): " in line and video in line for line in lines)
        summary = out[out.index("Done: "):]
        assert done in summary and "0 failed" in summary
        for lacks in skipped.values():
            assert f", 1 without {lacks}" in summary
        for page in tmp_path.glob("*[[]DATAONLY001[]].html"):   # (made by use:given and add)
            page.unlink()
    for video in skipped:                                       # named: each fails
        code, out = run(capsys, video, *folder, "--json", mode)
        assert code == 1 and f"FAILED: {video}: " in out
    assert not data_page.exists()


def test_a_video_named_beside_a_pattern_fails(capsys, tmp_path, data):
    name = "Title [TESTVIDEO01].info.json"
    code, out = run(capsys, name, "-o", str(tmp_path), "--json", "use")
    assert code == 1 and "FAILED: " in out
    code, out = run(capsys, str(tmp_path / name), "*.info.json", "-o", str(tmp_path), "--json", "use")
    assert code == 1 and "FAILED: " in out


def test_the_command_adds_to_the_page(capsys, tmp_path, data, youtube):
    """As with add and refresh: a --page parameter in place of the page's own,
    the versions after its own; from the data alone (the user, 01.01.2027;
    until 0.18.2 an error)."""
    def use(*argv, mode="use"):
        code, out = run(capsys, ID, "-o", str(tmp_path), "--json", mode, *argv)
        assert code == 0, out
        found = options(tmp_path)
        return out, (found["page"], found["transcript"], found["sections"])
    use("--page", "cards:no", "--transcript", "plain,dual:fr,toc,srt", mode="use:given")
    for srt in tmp_path.glob("*.srt"):
        srt.unlink()
    before = data.read_bytes()
    # another look alone: the French refused before is not asked for, no files are written
    assert use("--page", "theme:dark")[1] == (
        "cards:no,theme:dark", "plain,dual:fr,toc,srt", "plain,timed")
    assert not list(tmp_path.glob("*.srt"))
    # versions: those the data have; the files of a page made with srt come with them
    assert use("--transcript", "dual:pl")[1][1:] == (
        "plain,dual:fr,toc,srt,dual:pl", "plain,timed,dual:pl.translated")
    assert sorted(file.name.split("].")[1] for file in tmp_path.glob("*.srt")) == [
        "en.auto-generated.srt", "pl.translated.srt"]
    # one they do not have: said, and remembered for --json add
    out, found = use("--transcript", "dual:de")
    assert "  Note: no dual:de in the saved data; the page is made without it." in out
    assert found[1:] == ("plain,dual:fr,toc,srt,dual:pl,dual:de", "plain,timed,dual:pl.translated")
    assert youtube["extracted"] == 0 and data.read_bytes() == before


def test_a_narrower_page_and_back(capsys, tmp_path, data):
    """The saved comments stay, so use narrows the page and widens it again."""
    def shown(*argv, mode="use"):
        assert run(capsys, ID, "-o", str(tmp_path), "--json", mode, *argv)[0] == 0
        return common.existing_page(tmp_path, ID).read_text("utf-8").count('<article class="comment')
    everything = shown(mode="use:given")
    assert shown("--page", "comments:2") == 2 and shown() == 2
    assert shown("--page", "comments:all") == everything > 2


@pytest.mark.parametrize("given", [["--page", "ovr"], ["--transcript", "ovr"], ["--video"],
                                   ["--olang", "pl"]])
def test_what_needs_youtube_is_an_error(capsys, given):
    for mode in ("use", "use:given"):
        with pytest.raises(SystemExit):
            cli.parse_args([ID, "--json", mode, *given])


def test_use_is_use_kept():
    assert cli.json_parameter("Use:Kept") == "use:kept"
    for text in ("use", "use:kept"):
        args = cli.parse_args([ID, "--json", text])
        assert (args.json, args.load_page, args.page_kept) == ("use", True, True)
    args = cli.parse_args([ID, "--json", "use:given"])
    assert (args.json, args.load_page, args.page_kept) == ("use", True, False)
    assert cli.parse_args([ID, "--json", "show:full"]).page_kept is False
    with pytest.raises(Exception, match="use takes kept .the default. or given after the colon"):
        cli.json_parameter("use:all")


def test_a_command_made_from_a_kept_page_still_asks_for_srt(capsys, tmp_path, data):
    """After use:kept the page's options still hold srt, so the files come
    with the next command that gives them (the user, 30.12.2026)."""
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use:given", "--transcript",
               "plain,dual:pl,srt")[0] == 0
    for srt in tmp_path.glob("*.srt"):
        srt.unlink()
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use")[0] == 0
    kept = options(tmp_path)["transcript"]
    assert kept == "plain,dual:pl,srt" and not list(tmp_path.glob("*.srt"))
    # given in a command, they are written; the row names them
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use:given", "--transcript", kept)[0] == 0
    assert len(list(tmp_path.glob("*.srt"))) == 2
    html = common.existing_page(tmp_path, ID).read_text(encoding="utf-8")
    assert "(srt, ×2)" in re.search(r"<dt>Transcript</dt><dd>(.*?)</dd>", html, re.S).group(1)
    # and use:kept with the files there: the row as it was
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use")[0] == 0
    again = common.existing_page(tmp_path, ID).read_text(encoding="utf-8")
    assert "(srt, ×2)" in re.search(r"<dt>Transcript</dt><dd>(.*?)</dd>", again, re.S).group(1)


def index_in(folder, name="index.html"):
    """An index made by the program next to the pages."""
    (folder / "list.txt").write_text(f"{ID}\n", encoding="utf-8")
    assert cli.main(["--index-only", str(folder / "list.txt"), "-o", str(folder)]) == 0
    made = folder / "list.html"
    return made.rename(folder / name)


@pytest.mark.parametrize("mode", ["use", "use:given", "show"])
def test_a_pattern_passes_over_what_is_not_a_video_s_page(capsys, tmp_path, data, mode):
    """"*.html" in a folder with an index (the user, 30.12.2026): the index is
    told by its mark, whatever its name; another .html file by its name
    without a video's id. Said once each, not failures."""
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use:given", "--transcript")[0] == 0
    index_in(tmp_path, f"Series [{OTHER}].html")   # (a name like a page's: the mark decides)
    (tmp_path / "notes.html").write_text("<html><title>Mine</title></html>", encoding="utf-8")
    given = [] if mode != "use:given" else ["--transcript"]
    code, out = run(capsys, "*.html", "-o", str(tmp_path), "--json", mode, *given)
    assert code == 0, out
    assert f"Skipped (an index, not a video's page): {tmp_path / f'Series [{OTHER}].html'}" in out
    assert (f"Skipped (not a video's page: no [VIDEO_ID] in its name): "
            f"{tmp_path / 'notes.html'}") in out
    assert "FAILED" not in out and "Done:" not in out   # one video: no summary
    assert ("Replaced page:" in out) == (mode != "show")


def test_a_pattern_with_no_page_at_all(capsys, tmp_path, data):
    index_in(tmp_path)
    with pytest.raises(SystemExit):
        cli.main(["*.html", "-o", str(tmp_path), "--json", "use"])
    captured = capsys.readouterr()
    assert "Skipped (an index, not a video's page)" in captured.out
    assert "nothing to do: none of the files given is a video's" in captured.err


@pytest.mark.parametrize("mode", ["use", "use:given", "show"])
def test_an_index_named_as_it_is_fails_with_the_reason(capsys, tmp_path, data, mode):
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use:given")[0] == 0
    index_in(tmp_path)
    (tmp_path / "notes.html").write_text("<html><title>Mine</title></html>", encoding="utf-8")
    code, out = run(capsys, "index.html", "notes.html", "-o", str(tmp_path), "--json", mode)
    assert code == 1
    assert "FAILED: " in out and "index.html: an index, not a video's page" in out
    assert "notes.html: not a video's page: no [VIDEO_ID] in its name" in out
    assert "no such file" not in out and "Expecting value" not in out


@pytest.mark.parametrize("mode", ["use", "show", "add", "refresh"])
def test_a_bare_pattern_takes_only_a_video_s_files(capsys, tmp_path, data, info, mode,
                                                   monkeypatch):
    """"*" in a folder with other things (the user, 31.12.2026): a list file
    and a folder are passed over, said once each, and are no failures."""
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use:given")[0] == 0
    monkeypatch.setattr(cli, "fetch_info", lambda source, args: json.loads(json.dumps(info)))
    (tmp_path / "list.txt").write_text("# Series\n", encoding="utf-8")
    (tmp_path / "more").mkdir()
    monkeypatch.chdir(tmp_path)
    code, out = run(capsys, "*", "--json", mode)
    assert code == 0, out
    assert "Skipped (not a video's file: no [VIDEO_ID] in its name): list.txt" in out
    assert "Skipped (a folder, not a video's file): more" in out
    assert "FAILED" not in out and "Ignored 1 duplicate " in out   # its page and its data
    assert ("Replaced page:" in out) == (mode in ("use", "refresh"))


@pytest.mark.parametrize("mode", ["use", "show", "add", "refresh"])
def test_a_file_of_no_video_named_as_it_is_fails_with_the_reason(capsys, tmp_path, monkeypatch,
                                                                 mode):
    (tmp_path / "list.txt").write_text("# Series\n", encoding="utf-8")
    (tmp_path / "more").mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "fetch_info", lambda source, args: pytest.fail("YouTube asked"))
    code, out = run(capsys, "list.txt", "more", "--json", mode)
    assert code == 1
    assert "FAILED: list.txt: not a video's file: no [VIDEO_ID] in its name" in out
    assert "FAILED: more: a folder, not a video's file" in out


def test_not_a_page(tmp_path):
    assert render.not_a_page("https://www.youtube.com/watch?v=" + ID) is None
    assert render.not_a_page(str(tmp_path / "missing.html")) is None   # (reported as before)
    for name, why in ((f"Title [{ID}].html", None), ("notes.txt", None), ("list.json", None),
                      ("NOTES.HTML", "not a video's page: no [VIDEO_ID] in its name")):
        (tmp_path / name).write_text("<html><title>Mine</title></html>", encoding="utf-8")
        assert render.not_a_page(str(tmp_path / name)) == why, name
    marked = tmp_path / f"Title [{OTHER}].html"   # the mark counts, not the name
    marked.write_text(f'<html><meta name="{render.INDEX_TAG}" content="list">'
                      "<title>Series</title></html>", encoding="utf-8")
    assert render.not_a_page(str(marked)) == "an index, not a video's page"
