"""--json merge: a translation of one's own (an SRT file) merged into the saved data."""

import argparse
import datetime as dt
import json
import re

import pytest

import yt2html

TODAY = dt.date.today()
STARTS = (0, 6000, 120000)   # the transcript's lines in the test data (conftest.info)


def run(capsys, *argv):
    code = yt2html.main(list(argv))
    return code, capsys.readouterr().out


def stamp(ms):
    return yt2html.srt_time(ms)


def own_srt(folder, language, texts=("Hallo", "Zeilen", "[Musik]"), starts=STARTS,
            name="Title [TESTVIDEO01]", kind="own"):
    path = folder / f"{name}.{language}.{kind}.srt"
    blocks = [f"{i}\n{stamp(s)} --> {stamp(s + 2000)}\n{t}\n"
              for i, (s, t) in enumerate(zip(starts, texts), 1)]
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


@pytest.fixture
def saved(tmp_path, info):
    """Saved data next to the files: the transcript in English with YouTube's
    translation into Polish."""
    info[yt2html.TRANSLATIONS_KEY] = {"de": "German", "pl": "Polish", "fr": "French"}
    path = tmp_path / "Title [TESTVIDEO01].info.json"
    path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return path


def data(path):
    return json.loads(path.read_text(encoding="utf-8"))


def row(html, name):
    return re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", html, re.S).group(1)


def page(folder):
    return next(folder.glob("*[[]TESTVIDEO01[]].html")).read_text(encoding="utf-8")


def test_merge_adds_the_translation_and_leaves_the_page(capsys, tmp_path, saved):
    before = data(saved)
    before[yt2html.NOT_SAVED_KEY] = {"transcript de": {"reason": "refused", "date": "2026-11-14",
                                                       "again": True}}
    saved.write_text(json.dumps(before), encoding="utf-8")
    srt = own_srt(tmp_path, "de")
    code, out = run(capsys, "--json", "merge", str(srt), "-o", str(tmp_path))
    assert code == 0
    after = data(saved)
    transcript = after[yt2html.TRANSCRIPT_KEY]
    # in a place of its own, beside YouTube's translations (25.11.2026)
    assert transcript["own"]["de"] == {
        "language": "de", "name": "German",
        "cues": [{"start": 0.0, "text": "Hallo"}, {"start": 6.0, "text": "Zeilen"},
                 {"start": 120.0, "text": "[Musik]"}],
        "own": {"file": srt.name, "date": TODAY.isoformat()}}
    assert "de" not in transcript["translations"]
    # YouTube's refusal stays noted: .translated still asks for it
    assert after[yt2html.NOT_SAVED_KEY]["transcript de"]["again"]
    assert transcript["translations"]["pl"] == before[yt2html.TRANSCRIPT_KEY]["translations"]["pl"]
    assert after[yt2html.UPDATES_KEY][-1]["added"] == ["own translation de"]
    assert not list(tmp_path.glob("*.html"))
    assert f"Merging {srt.name} into {saved}" in out
    assert f"Updated metadata: {saved} (own translation into 'de', 3 lines)" in out
    assert (f'The page is unchanged; to show the translation: yt2html "{saved.name}" '
            f'-o "{tmp_path}" --json use --transcript plain,dual:de') in out
    # --json add then asks YouTube for nothing in that language, unless asked
    # for its translation by name
    args = argparse.Namespace(transcript=[("plain", None), ("dual", "de"), ("plain", "de")])
    assert yt2html.missing_for_update(after, args) == (False, [])
    args = argparse.Namespace(transcript=[("dual", "de.translated")])
    assert yt2html.missing_for_update(after, args) == (False, ["de"])


def test_the_hints_keep_the_page_as_it_is(capsys, tmp_path, saved):
    """After a merge without --transcript, the command that shows it keeps the
    page's --page and versions, as the hints of --json show (the user,
    27.12.2026); the new translation added once."""
    assert run(capsys, saved.name, "-o", str(tmp_path), "--json", "use", "--page",
               "theme:dark,cards:no", "--transcript", "plain,timed,toc")[0] == 0
    code, out = run(capsys, "--json", "merge", str(own_srt(tmp_path, "de")), "-o", str(tmp_path))
    assert code == 0
    assert (f'to show the translation: yt2html "{saved.name}" -o "{tmp_path}" --json use '
            f'--page cards:no,theme:dark --transcript plain,timed,toc,dual:de') in out
    # a version the page has already: not twice
    assert run(capsys, saved.name, "-o", str(tmp_path), "--json", "use",
               "--transcript", "plain,dual:de")[0] == 0
    code, out = run(capsys, "--json", "merge", str(own_srt(tmp_path, "de", texts=("A", "B", "C"))),
                    "-o", str(tmp_path))
    assert out.rstrip().endswith("--json use --transcript plain,dual:de")
    # corrections: the page again with its own options (use:kept, 28.12.2026)
    fixed_srt(tmp_path)
    code, out = run(capsys, "--json", "merge", str(next(tmp_path.glob("*.fixed.srt"))),
                    "-o", str(tmp_path))
    assert code == 0
    assert out.rstrip().endswith(f'to show it: yt2html "{saved.name}" -o "{tmp_path}" '
                                 f'--json use:kept')


def test_the_page_then_from_the_data(capsys, tmp_path, saved):
    # --json merge makes no page; --json use shows the translation
    srt = own_srt(tmp_path, "de")
    assert run(capsys, "--json", "merge", str(srt), "-o", str(tmp_path))[0] == 0
    code, out = run(capsys, saved.name, "-o", str(tmp_path), "--json", "use",
                    "--transcript", "plain,dual:de")
    assert code == 0 and "Saved page:" in out
    html = page(tmp_path)
    assert "German, own translation" in html and "auto-translated" not in html
    assert "<span class=\"text\">Zeilen</span>" in html
    assert row(html, "Transcript") == ("Original: English, auto-generated (×2); "
                                       "German, own translation (srt, ×1)")   # (its .own.srt)
    assert row(html, "Page built").startswith(TODAY.strftime(yt2html.DATE_FORMAT))
    # the command makes the rest of the copy: the translation is not YouTube's
    command = re.search(r'<code class="command">(.*?)</code>', html).group(1)
    assert command.endswith("--transcript")
    assert "bilingual" not in command
    # a page without dual:de does not show it
    run(capsys, saved.name, "-o", str(tmp_path), "--json", "use",
        "--transcript", "plain,dual:pl")
    html = page(tmp_path)
    assert "own translation" not in html and "Polish, auto-translated" in html


def test_merge_with_transcript_makes_the_page_too(capsys, tmp_path, saved):
    """--json merge with --transcript: one command for merge, then --json use
    (the user, 27.12.2026); --page then shapes that page."""
    srt = own_srt(tmp_path, "de")
    code, out = run(capsys, "--json", "merge", str(srt), "-o", str(tmp_path),
                    "--transcript", "plain,dual:de", "--page", "cards:no,theme:dark")
    assert code == 0
    assert f"Updated metadata: {saved} (own translation into 'de', 3 lines)" in out
    assert "The page is unchanged" not in out and "Saved page:" in out
    html = page(tmp_path)
    assert "German, own translation" in html and "<span class=\"text\">Zeilen</span>" in html
    options = yt2html.read_page_options(next(tmp_path.glob("*.html")))
    assert options["transcript"] == "plain,dual:de" and options["page"] == "cards:no,theme:dark"
    # the same page as merge, then use
    first = html
    (next(tmp_path.glob("*.html"))).unlink()
    assert run(capsys, saved.name, "-o", str(tmp_path), "--json", "use", "--transcript",
               "plain,dual:de", "--page", "cards:no,theme:dark")[0] == 0
    assert re.sub(r"\d\d:\d\d", "", page(tmp_path)) == re.sub(r"\d\d:\d\d", "", first)


def test_files_of_one_video_then_one_page(capsys, tmp_path, saved, info):
    """Several SRT files of a video: all merged, then its page once, with all
    of them; another video's page after its own file."""
    own_srt(tmp_path, "de")
    own_srt(tmp_path, "fr")
    other = dict(json.loads(saved.read_text(encoding="utf-8")), id="TESTVIDEO02")
    (tmp_path / "Other [TESTVIDEO02].info.json").write_text(json.dumps(other), encoding="utf-8")
    second = own_srt(tmp_path, "de", name="Other [TESTVIDEO02]")
    code, out = run(capsys, "--json", "merge", str(tmp_path / "Title*.own.srt"), str(second),
                    "-o", str(tmp_path), "--transcript", "plain,dual:de,dual:fr")
    # (the other video has no French: its page says so, the first one not)
    assert code == 0 and out.index("no dual:fr") > out.index("Merging Other")
    assert out.count("no dual:fr") == 1
    assert out.count("Saved page:") == 2 and "Replaced page" not in out
    assert out.index("(own translation into 'fr', 3 lines)") < out.index("Saved page:")
    assert out.index("Saved page:") < out.index("Merging Other")


def test_merge_of_corrections_with_transcript_makes_the_page(capsys, tmp_path, saved):
    srt = own_srt(tmp_path, "en", texts=("Hello", "lines", "[music]"))
    srt = srt.rename(srt.with_name(srt.name.replace(".en.own.srt", ".en.fixed.srt")))
    code, out = run(capsys, "--json", "merge", str(srt), "-o", str(tmp_path), "--transcript")
    assert code == 0 and "The page is unchanged" not in out and "Saved page:" in out
    assert "fixed" in row(page(tmp_path), "Transcript")


def test_an_own_translation_replaces_an_earlier_own_one(capsys, tmp_path, saved):
    run(capsys, "--json", "merge", str(own_srt(tmp_path, "de")), "-o", str(tmp_path))
    earlier = data(saved)
    earlier[yt2html.TRANSCRIPT_KEY]["own"]["de"]["own"]["date"] = "2026-11-01"
    saved.write_text(json.dumps(earlier), encoding="utf-8")
    code, out = run(capsys, "--json", "merge", str(own_srt(tmp_path, "de", ("A", "B", "C"))),
                    "-o", str(tmp_path))
    assert code == 0
    assert "Replaces the own translation into 'de' added on 01.11.2026." in out
    translation = data(saved)[yt2html.TRANSCRIPT_KEY]["own"]["de"]
    assert [c["text"] for c in translation["cues"]] == ["A", "B", "C"]
    assert translation["own"]["date"] == TODAY.isoformat()


@pytest.mark.parametrize("make, message", [
    (lambda folder: own_srt(folder, "en"),
     "'en' is the language of the transcript itself (English, auto-generated); corrections to "
     "it go in 'Title [TESTVIDEO01].en.fixed.srt'"),
    (lambda folder: own_srt(folder, "en-GB"), "'en-GB' is the language of the transcript itself"),
    (lambda folder: own_srt(folder, "de", ("a", "b")),
     "2 lines in the file, 3 in the transcript (English, auto-generated): not made from the "
     "transcript's captions"),
    (lambda folder: own_srt(folder, "de", starts=(0, 6001, 120000)),
     "line 2 starts at 00:00:06,001, the transcript's at 00:00:06,000 (English, "
     "auto-generated): not made from the transcript's captions"),
    (lambda folder: own_srt(folder, "de", ("a", "", "c")), "line 2 of Title [TESTVIDEO01].de.own.srt has no text"),
    (lambda folder: own_srt(folder, "qq"), "Title [TESTVIDEO01].qq.own.srt: 'qq' is not a "
     "language code (e.g. pl, en, pt-BR)"),
    (lambda folder: own_srt(folder, "de", name="Title"), "Title.de.own.srt: no [VIDEO_ID] in the name"),
    (lambda folder: own_srt(folder, "de", name="Other [TESTVIDEO02]"),
     "no saved data for TESTVIDEO02 next to the file (looked for *[TESTVIDEO02]*.info.json in"),
    (lambda folder: folder / "missing.de.own.srt", "no such file: "),
    (lambda folder: folder / "*.xx.own.srt", "no file matches "),
])
def test_nothing_is_merged_when_the_file_does_not_fit(capsys, tmp_path, saved, make, message):
    before = saved.read_bytes()
    code, out = run(capsys, "--json", "merge", str(make(tmp_path)), "-o", str(tmp_path))
    assert code == 1 and message in out and "FAILED" in out
    assert saved.read_bytes() == before


def test_names_that_are_no_translation_of_ones_own(capsys, tmp_path, saved):
    for name in ("Title [TESTVIDEO01].de.srt", "Title [TESTVIDEO01].de.translated.srt",
                 "Title [TESTVIDEO01].own.srt"):
        (tmp_path / name).write_text("1\n00:00:00,000 --> 00:00:01,000\nx\n", encoding="utf-8")
        code, out = run(capsys, "--json", "merge", str(tmp_path / name), "-o", str(tmp_path))
        assert code == 1 and (f"{name}: the name ends with '.CODE.own.srt' (a translation of "
                              "your own, e.g. 'Title [ID].pl.own.srt') or '.CODE.fixed.srt' (the "
                              "transcript with your corrections, e.g. 'Title [ID].en.fixed.srt')") in out


def test_data_without_a_transcript(capsys, tmp_path, saved):
    for value in (None, "absent"):
        info = data(saved)
        if value is None:
            info[yt2html.TRANSCRIPT_KEY] = None
        else:
            del info[yt2html.TRANSCRIPT_KEY]
        saved.write_text(json.dumps(info), encoding="utf-8")
        code, out = run(capsys, "--json", "merge", str(own_srt(tmp_path, "de")),
                        "-o", str(tmp_path))
        assert code == 1 and ("the saved data have no transcript to translate (download it "
                              "with --json add --transcript first)") in out


def test_srt_files_as_editors_write_them(tmp_path):
    path = tmp_path / "x.srt"
    # a byte order mark, Windows line ends, two lines of text, a block without its number,
    # a full stop before the milliseconds, extra blank lines
    path.write_bytes("﻿1\r\n00:00:00,000 --> 00:00:02,000\r\nfirst\r\n  second \r\n\r\n\r\n"
                     "00:00:06.000 --> 00:00:08,000\r\nthird\r\n\r\n3\r\n"
                     "01:02:03,450 --> 01:02:05,000\r\nfourth\r\n".encode("utf-8"))
    assert yt2html.srt_cues(path) == [{"start": 0.0, "text": "first second"},
                                      {"start": 6.0, "text": "third"},
                                      {"start": 3723.45, "text": "fourth"}]
    path.write_text("1\n00:00:00,000 --> 00:00:01,000\nx\n\nnot a block\nat all\n",
                    encoding="utf-8")
    with pytest.raises(ValueError, match=r"x.srt is not an SRT file \(block 2: 'not a block'\)"):
        yt2html.srt_cues(path)
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="x.srt is not an SRT file"):
        yt2html.srt_cues(path)
    path.write_text("1\n2\n00:00:00,000 --> 00:00:01,000\nx\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not an SRT file"):   # the timing line comes second at most
        yt2html.srt_cues(path)


def test_a_pattern_merges_every_file(capsys, tmp_path, saved):
    own_srt(tmp_path, "de")
    own_srt(tmp_path, "FR")   # any case of letters; the code as YouTube writes it
    (tmp_path / "Title [TESTVIDEO01].FR.own.srt").rename(tmp_path / "Title [TESTVIDEO01].FR.OWN.SRT")
    code, out = run(capsys, "--json", "merge", str(tmp_path / "*.own.srt"),
                    str(tmp_path / "*.OWN.SRT"), "-o", str(tmp_path))
    assert code == 0 and "Done: 2 merged, 0 failed." in out   # files, not pages
    transcript = data(saved)[yt2html.TRANSCRIPT_KEY]
    assert set(transcript["translations"]) == {"pl"} and set(transcript["own"]) == {"de", "fr"}
    assert transcript["own"]["fr"]["name"] == "French"
    # one run for the video in one command, both files in it (the user, 05.12.2026; the
    # order differs between systems: Windows matches names in any case, so there both
    # patterns find both files, taken once)
    updates = data(saved)[yt2html.UPDATES_KEY]
    assert len(updates) == 1 and sorted(updates[0]["added"]) == ["own translation de",
                                                                 "own translation fr"]
    # the next command is a run of its own, also in the same minute
    fixed_srt(tmp_path)
    assert run(capsys, "--json", "merge", str(tmp_path / "*.fixed.srt"), "-o", str(tmp_path))[0] == 0
    assert [u["added"] for u in data(saved)[yt2html.UPDATES_KEY]][1:] == [
        ["own corrections of the transcript"]]


def test_cookies_note(capsys, tmp_path):
    yt2html.parse_args(["--json", "merge", "x.de.own.srt", "--cookies", "firefox"])
    assert ("Note: --cookies has no effect with --json merge (nothing is "
            "downloaded).") in capsys.readouterr().out


# On the page ------------------------------------------------------------------

def own_info(info, **own):
    transcript = info[yt2html.TRANSCRIPT_KEY]
    for language, day in own.items():
        transcript.setdefault("own", {})[language] = {
            "language": language, "name": language.upper(), "cues": transcript["cues"],
            "own": {"file": f"x.{language}.own.srt", "date": day}}
    return info


def test_the_line_of_own_translations():
    # by the day added, then by the code
    assert yt2html.own_translations_line([("fr", "2026-11-22"), ("de", "2026-11-25"),
                                          ("en", "2026-11-22")]) == (
        'own translations: <span class="chosen">en</span>, <span class="chosen">fr</span> '
        '(added 22.11.2026), <span class="chosen">de</span> (added 25.11.2026)')


def test_own_translations_under_the_languages_table(info):
    from test_about import video_formats_example
    info["formats"] = video_formats_example()
    own_info(info, de="2026-11-22", fr="2026-11-25")
    spec = [("plain", None), ("dual", "fr"), ("dual", "pl"), ("dual", "de")]
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 5), transcript_spec=spec)
    formats = re.search(r'<details class="formats-info">(.*?)</details>', html, re.S).group(1)
    lines = re.findall(r'<div class="translation">(.*?)</div>', formats)
    assert lines[-1] == ('own translations: <span class="chosen">de</span> (added 22.11.2026), '
                         '<span class="chosen">fr</span> (added 25.11.2026)')
    assert row(html, "Transcript") == (
        "Original: English, auto-generated (×4); FR, own translation (×1); Polish, auto-translated "
        "(×1); DE, own translation (×1)")
    assert html.count(", own translation</span>") == 2 and "Polish, auto-translated" in html
    # only YouTube's translation in the command
    assert '<code class="command">yt2html TESTVIDEO01 --page comments:all,cards:no,avatars:yes --transcript plain,dual:pl</code>' in html
    # what the page does not show is not named: neither in the line nor in the command
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 5),
                               transcript_spec=[("dual", "pl")])
    assert "own translation" not in html and len(re.findall(
        r'<div class="translation">', html)) == 1
    assert "--transcript dual:pl</code>" in html


def test_only_an_own_translation_shown(info):
    own_info(info, de="2026-11-22")
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 5),
                               transcript_spec=[("dual", "de")])
    assert row(html, "Transcript") == "Original: English, auto-generated (×1); DE, own translation (×1)"
    # the command does not claim a version the page does not have
    assert '<code class="command">yt2html TESTVIDEO01 --page comments:all,cards:no,avatars:yes</code>' in html


def test_no_own_line_without_formats(info):
    own_info(info, de="2026-11-22")
    html = yt2html.render_page(info, None, {}, dt.date(2026, 11, 5),
                               transcript_spec=[("dual", "de")])
    assert "none in the data" in html and "own translations:" not in html


def test_own_beside_youtube_s_translation(capsys, tmp_path, saved):
    # the saved data have YouTube's Polish: one's own goes beside it (25.11.2026)
    code, out = run(capsys, "--json", "merge", str(own_srt(tmp_path, "pl", ("Raz", "Dwa", "Trzy"))),
                    "-o", str(tmp_path))
    assert code == 0
    transcript = data(saved)[yt2html.TRANSCRIPT_KEY]
    assert "pl" in transcript["translations"] and "pl" in transcript["own"]
    run(capsys, saved.name, "-o", str(tmp_path), "--json", "use", "--transcript",
        "dual:pl,dual:pl.translated,plain:pl")
    html = page(tmp_path)
    # without a kind: one's own first; by name: YouTube's
    assert row(html, "Transcript") == (
        "Original: English, auto-generated (×2); Polish, own translation (srt, ×2); "
        "Polish, auto-translated (×1)")
    assert len(re.findall(r'data-columns="[^"]*\bpl\b', html)) == 3 and "Raz" in html


# The transcript with one's own corrections: "Title [ID].en.fixed.srt" (25.11.2026) ---------

def fixed_srt(folder, texts=("Hello and welcome!", "Lines", "[music]"), **kw):
    return own_srt(folder, "en", texts, kind="fixed", **kw)


def test_corrections_of_the_transcript(capsys, tmp_path, saved):
    before = data(saved)[yt2html.TRANSCRIPT_KEY]
    srt = fixed_srt(tmp_path)
    code, out = run(capsys, "--json", "merge", str(srt), "-o", str(tmp_path))
    assert code == 0
    transcript = data(saved)[yt2html.TRANSCRIPT_KEY]
    # YouTube's text stays; the corrections beside it
    assert transcript["cues"] == before["cues"]
    assert transcript["fixed"] == {"cues": [{"start": 0.0, "text": "Hello and welcome!"},
                                            {"start": 6.0, "text": "Lines"},
                                            {"start": 120.0, "text": "[music]"}],
                                   "file": srt.name, "date": TODAY.isoformat()}
    assert data(saved)[yt2html.UPDATES_KEY][-1]["added"] == ["own corrections of the transcript"]
    assert f"Updated metadata: {saved} (own corrections of the transcript, 3 lines)" in out
    assert (f'to show it: yt2html "{saved.name}" -o "{tmp_path}" --json use --transcript'
            in out) and not list(tmp_path.glob("*.html"))
    run(capsys, saved.name, "-o", str(tmp_path), "--json", "use", "--transcript",
        "plain,dual:pl,srt")
    html = page(tmp_path)
    # on the page: the corrected text everywhere the original is, with a note
    assert "Hello and welcome!" in html
    assert re.findall(r'<h2>Transcript <span class="source">([^<]*)</span>', html) == [
        "English, auto-generated, fixed, plain",
        "English, auto-generated, fixed + Polish, auto-translated"]
    assert '<span class="text">Lines</span><span class="text">pl: lines</span>' in html
    assert row(html, "Transcript") == (   # (srt: its .fixed.srt; Polish written now)
        f"Original: English, auto-generated, fixed ({TODAY.strftime(yt2html.DATE_FORMAT)}, srt, ×2); "
        f"Polish, auto-translated (srt, ×1)")
    # the SRT file of the original: YouTube's text
    original = next(tmp_path.glob("*.en.auto-generated.srt")).read_text("utf-8")
    assert "Hello and welcome!" not in original
    # the word in either case
    upper = srt.rename(tmp_path / "Title [TESTVIDEO01].en.FIXED.srt")
    code, out = run(capsys, "--json", "merge", str(upper), "-o", str(tmp_path))
    assert code == 0 and data(saved)[yt2html.TRANSCRIPT_KEY]["fixed"]["file"] == upper.name
    assert yt2html.fixed_view({"cues": [{"start": 0, "text": "a"}],
                               "fixed": {"cues": [{"start": 0, "text": "b"}, {"start": 1}]}}
                              )["cues"][0]["text"] == "a"    # (does not fit: YouTube's)


def test_corrections_replaced_and_checked(capsys, tmp_path, saved):
    run(capsys, "--json", "merge", str(fixed_srt(tmp_path)), "-o", str(tmp_path))
    earlier = data(saved)
    earlier[yt2html.TRANSCRIPT_KEY]["fixed"]["date"] = "2026-11-01"
    saved.write_text(json.dumps(earlier), encoding="utf-8")
    code, out = run(capsys, "--json", "merge", str(fixed_srt(tmp_path, ("A", "B", "C"))),
                    "-o", str(tmp_path))
    assert code == 0 and "Replaces the corrections added on 01.11.2026." in out
    assert [c["text"] for c in data(saved)[yt2html.TRANSCRIPT_KEY]["fixed"]["cues"]] == ["A", "B", "C"]
    # another language, other lines: errors, nothing saved
    code, out = run(capsys, "--json", "merge", str(own_srt(tmp_path, "de", kind="fixed")),
                    "-o", str(tmp_path))
    assert code == 1 and ("'de' is not the language of the transcript (English, auto-generated, "
                          "fixed): corrections are in its language, '.en.fixed.srt'; "
                          "a translation of your own is '.de.own.srt'") in out
    code, out = run(capsys, "--json", "merge", str(fixed_srt(tmp_path, ("a", "b"), starts=STARTS[:2])),
                    "-o", str(tmp_path))
    assert code == 1 and "2 lines in the file, 3 in the transcript" in out
    assert [c["text"] for c in data(saved)[yt2html.TRANSCRIPT_KEY]["fixed"]["cues"]] == ["A", "B", "C"]


def test_corrections_with_transcript_ovr_and_page_ovr(capsys, tmp_path, saved, youtube):
    run(capsys, "--json", "merge", str(fixed_srt(tmp_path)), "-o", str(tmp_path))
    code, out = run(capsys, "TESTVIDEO01", "-o", str(tmp_path), "--json", "add",
                    "--transcript", "plain,ovr")
    # ovr replaces them too, even when they fit (the user, 07.12.2026): said, with --json merge
    assert code == 0 and "fixed" not in data(saved)[yt2html.TRANSCRIPT_KEY]
    assert ("  Note: --transcript ovr: your own versions are dropped: en corrections (fit); "
            "--json merge brings back the ones that fit.") in out
    # no longer fitting: said so
    run(capsys, "--json", "merge", str(fixed_srt(tmp_path)), "-o", str(tmp_path))
    old = data(saved)
    old[yt2html.TRANSCRIPT_KEY]["fixed"]["cues"][1]["start"] = 7.0
    saved.write_text(json.dumps(old), encoding="utf-8")
    code, out = run(capsys, "TESTVIDEO01", "-o", str(tmp_path), "--json", "add",
                    "--transcript", "plain,ovr")
    assert ("your own versions are dropped: en corrections (do not fit: its lines start at "
            "other times)") in out
    assert "fixed" not in data(saved)[yt2html.TRANSCRIPT_KEY]
    # --page ovr --json add names what is lost
    run(capsys, "--json", "merge", str(fixed_srt(tmp_path)), "-o", str(tmp_path))
    assert "(lost: own corrections of the transcript)" in yt2html.replaced_data_note(saved, data(saved))


def test_a_file_merged_before_changes_nothing(capsys, tmp_path, saved):
    """The same lines from a file of the same name: the data stay as they
    are, their date and their history too (the user, 30.12.2026: a pattern
    gives all the files of a video each time)."""
    own_srt(tmp_path, "de")
    fixed_srt(tmp_path)
    pattern = str(tmp_path / "*.srt")
    assert run(capsys, "--json", "merge", pattern, "-o", str(tmp_path))[0] == 0
    earlier = data(saved)   # merged on other days
    earlier[yt2html.TRANSCRIPT_KEY]["own"]["de"]["own"]["date"] = "2026-11-29"
    earlier[yt2html.TRANSCRIPT_KEY]["fixed"]["date"] = "2026-11-30"
    saved.write_text(json.dumps(earlier), encoding="utf-8")
    own_srt(tmp_path, "fr")
    code, out = run(capsys, "--json", "merge", pattern, "-o", str(tmp_path))
    assert code == 0 and "Done: 1 merged, 2 unchanged, 0 failed." in out
    assert ("  The same as the own translation into 'de' added on 29.11.2026; the saved data "
            "stay as they are.") in out
    assert "  The same as the corrections added on 30.11.2026; the saved data stay as they are." in out
    assert "Replaces" not in out
    transcript = data(saved)[yt2html.TRANSCRIPT_KEY]
    assert transcript["own"]["de"]["own"]["date"] == "2026-11-29"
    assert transcript["fixed"]["date"] == "2026-11-30"
    assert [u["added"] for u in data(saved)[yt2html.UPDATES_KEY]][len(earlier[yt2html.UPDATES_KEY]):] \
        == [["own translation fr"]]
    # nothing new at all: the data file is not written, and the page is still made
    before = saved.read_bytes()
    code, out = run(capsys, "--json", "merge", pattern, "-o", str(tmp_path),
                    "--transcript", "plain,dual:de")
    assert code == 0 and "Done: 0 merged, 3 unchanged, 0 failed." in out
    assert saved.read_bytes() == before and out.count("Saved page:") == 1
    assert "German, own translation" in page(tmp_path)
    # one file: no summary; the page shows it already, so no way to show it is said
    code, out = run(capsys, "--json", "merge", str(tmp_path / "Title [TESTVIDEO01].de.own.srt"),
                    "-o", str(tmp_path))
    assert code == 0 and "Done:" not in out and "The same as the own translation into 'de'" in out
    assert "The page is unchanged" not in out


def test_changed_lines_or_another_file_name_are_merged_again(capsys, tmp_path, saved):
    first = own_srt(tmp_path, "de")
    assert run(capsys, "--json", "merge", str(first), "-o", str(tmp_path))[0] == 0
    own_srt(tmp_path, "de", texts=("Hallo", "Zeilen", "[Lied]"))
    code, out = run(capsys, "--json", "merge", str(first), "-o", str(tmp_path))
    assert code == 0 and "Replaces the own translation into 'de' added on" in out
    assert "The same as" not in out
    assert data(saved)[yt2html.TRANSCRIPT_KEY]["own"]["de"]["cues"][2]["text"] == "[Lied]"
    # the same lines under another name: the data name the file they came from
    renamed = first.rename(tmp_path / "Mine [TESTVIDEO01].de.own.srt")
    code, out = run(capsys, "--json", "merge", str(renamed), "-o", str(tmp_path))
    assert code == 0 and "Replaces the own translation" in out
    assert data(saved)[yt2html.TRANSCRIPT_KEY]["own"]["de"]["own"]["file"] == renamed.name
    # corrections: changed lines are merged again too
    fixed = fixed_srt(tmp_path)
    assert run(capsys, "--json", "merge", str(fixed), "-o", str(tmp_path))[0] == 0
    fixed_srt(tmp_path, texts=("Hello and welcome!", "Lines.", "[music]"))
    code, out = run(capsys, "--json", "merge", str(fixed), "-o", str(tmp_path))
    assert code == 0 and "Replaces the corrections added on" in out and "The same as" not in out


def test_no_way_to_show_what_the_page_shows(capsys, tmp_path, saved):
    """Without --transcript the console says how to show a merged file; not
    for one the page already shows, made from the data as they are (the user,
    30.12.2026: the command would make the same page)."""
    german, french = own_srt(tmp_path, "de"), own_srt(tmp_path, "fr")
    assert run(capsys, "--json", "merge", str(german), str(french), "-o", str(tmp_path),
               "--transcript", "plain,dual:de+fr")[0] == 0
    code, out = run(capsys, "--json", "merge", str(german), str(french), "-o", str(tmp_path))
    assert code == 0 and "The page is unchanged" not in out   # both sides of the pair
    # a page that shows only one of them: said for the other, with the page's versions
    assert run(capsys, "TESTVIDEO01", "-o", str(tmp_path), "--json", "use",
               "--transcript", "plain,dual:de")[0] == 0
    code, out = run(capsys, "--json", "merge", str(german), str(french), "-o", str(tmp_path))
    assert out.count("The page is unchanged; to show the translation: ") == 1
    assert out.rstrip().splitlines()[-2].endswith("--json use --transcript plain,dual:de,dual:fr")
    # new lines: the page is behind its data, so it is said again
    own_srt(tmp_path, "de", texts=("Hallo", "Zeilen", "[Lied]"))
    code, out = run(capsys, "--json", "merge", str(german), "-o", str(tmp_path))
    assert "Replaces the own translation" in out
    assert "The page is unchanged; to show the translation: " in out
    # corrections: the same rule (a page made from these data has them)
    fixed = fixed_srt(tmp_path)
    code, out = run(capsys, "--json", "merge", str(fixed), "-o", str(tmp_path))
    assert "The page is unchanged; to show it: " in out
    assert run(capsys, "TESTVIDEO01", "-o", str(tmp_path), "--json", "use:kept")[0] == 0
    code, out = run(capsys, "--json", "merge", str(fixed), "-o", str(tmp_path))
    assert "The same as the corrections" in out and "The page is unchanged" not in out
