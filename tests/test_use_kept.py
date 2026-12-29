"""--json use:kept: the page made again from its data with the --page and
--transcript it was made with, from its yt2html:options (the user, 28.12.2026);
--json use is use:given."""

import json

import pytest

import yt2html

ID = "TESTVIDEO01"
OTHER = "OTHERVIDEO1"


def run(capsys, *argv):
    code = yt2html.main(list(argv))
    return code, capsys.readouterr().out


@pytest.fixture
def data(tmp_path, info):
    """Saved data in tmp_path: the English transcript with YouTube's Polish translation."""
    path = tmp_path / f"Title [{ID}].info.json"
    path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return path


def options(tmp_path, video_id=ID):
    return yt2html.read_page_options(yt2html.existing_page(tmp_path, video_id))


def test_the_page_again_as_it_was(capsys, tmp_path, data):
    code, _ = run(capsys, ID, "-o", str(tmp_path), "--json", "use", "--page",
                  "cards:no,comments:1", "--transcript", "plain,dual:pl,toc,srt")
    assert code == 0
    before = options(tmp_path)
    assert before["transcript"] == "plain,dual:pl,toc,srt" and before["page"]
    assert list(tmp_path.glob("*.srt"))
    for srt in tmp_path.glob("*.srt"):
        srt.unlink()
    code, out = run(capsys, ID, "-o", str(tmp_path), "--json", "use:kept")
    assert code == 0, out
    after = options(tmp_path)
    # srt is a file next to the page, not part of it: neither written nor kept
    assert not list(tmp_path.glob("*.srt"))
    assert after["transcript"] == "plain,dual:pl,toc"
    assert (after["page"], after["sections"]) == (before["page"], before["sections"])
    # what --page says shapes the page itself, not only its options
    html = yt2html.existing_page(tmp_path, ID).read_text(encoding="utf-8")
    assert "--page comments:1,cards:no,avatars:yes --transcript plain,dual:pl,toc" in html
    # and again: the same page
    assert run(capsys, f"Title [{ID}].html", "-o", str(tmp_path), "--json", "use:kept")[0] == 0
    assert options(tmp_path) == after


def test_a_page_with_the_defaults(capsys, tmp_path, data):
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use")[0] == 0
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use:kept")[0] == 0
    kept = options(tmp_path)
    assert (kept["transcript"], kept["page"], kept["sections"]) == ("", "", "")


def test_each_page_keeps_its_own(capsys, tmp_path, data):
    other = json.loads(data.read_text(encoding="utf-8"))
    other.update(id=OTHER, title="Other")
    (tmp_path / f"Other [{OTHER}].info.json").write_text(json.dumps(other), encoding="utf-8")
    assert run(capsys, ID, "-o", str(tmp_path), "--json", "use",
               "--transcript", "plain,dual:pl")[0] == 0
    assert run(capsys, OTHER, "-o", str(tmp_path), "--json", "use", "--page", "snap:no")[0] == 0
    code, out = run(capsys, "*.info.json", "-o", str(tmp_path), "--json", "use:kept")
    assert code == 0, out
    assert (options(tmp_path)["transcript"], options(tmp_path)["page"]) == ("plain,dual:pl", "")
    assert (options(tmp_path, OTHER)["transcript"],
            options(tmp_path, OTHER)["page"]) == ("", "snap:no")


def test_no_page_to_keep(capsys, tmp_path, data):
    code, out = run(capsys, ID, "-o", str(tmp_path), "--json", "use:kept")
    assert code == 1
    assert f"FAILED: {ID}: {yt2html.KEPT_MISSING}" in out
    assert not list(tmp_path.glob("*.html"))


@pytest.mark.parametrize("given", [["--page", "cards:no"], ["--transcript"],
                                   ["--transcript", "plain,dual:pl"]])
def test_kept_with_page_or_transcript_is_an_error(capsys, given):
    with pytest.raises(SystemExit):
        yt2html.main([ID, "--json", "use:kept", *given])
    assert ("--json use:kept takes --page and --transcript from the existing page; leave "
            "them out") in capsys.readouterr().err


def test_use_is_use_given():
    assert yt2html.json_parameter("Use:Kept") == "use:kept"
    for text in ("use", "use:given"):
        args = yt2html.parse_args([ID, "--json", text])
        assert (args.json, args.load_page, args.page_kept) == ("use", True, False)
    args = yt2html.parse_args([ID, "--json", "use:kept"])
    assert (args.json, args.load_page, args.page_kept) == ("use", True, True)
    assert yt2html.parse_args([ID, "--json", "show:full"]).page_kept is False
    with pytest.raises(Exception, match="use takes given .the default. or kept after the colon"):
        yt2html.json_parameter("use:all")
