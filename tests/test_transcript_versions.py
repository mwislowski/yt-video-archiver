"""--transcript versions in any language (plain:CODE, timed:CODE, dual:CODE),
the original without a code, --transcript ovr and --olang."""
import datetime as dt
import json
import re
import shutil
from pathlib import Path

import pytest

import yt2html
from conftest import caption_formats

DAY = dt.date(2026, 11, 24)
SHORT = Path(__file__).parent / "data" / "short.webm"


def render(info, spec):
    return yt2html.render_page(info, None, {}, DAY, transcript_spec=spec)


def sections(html):
    return re.findall(r'<section class="(transcript[^"]*)"([^>]*)>', html)


def row(html, name):
    return re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", html, re.S).group(1)


def titles(html):
    """The titles of the sections shown (the grey note beside Transcript),
    not of the hidden original."""
    return re.findall(r'<section class="transcript[^"]*"(?![^>]*\bhidden\b)[^>]*><h2>Transcript '
                      r'<span class="source">([^<]*)</span>', html)


# Resolving the versions for one video ------------------------------------------------------

@pytest.mark.parametrize("spec, versions, notes", [
    ([("plain", None), ("timed", "pl")], [("plain", None), ("timed", "pl")], []),
    # a code in the original's language is the original, any region
    ([("plain", "en"), ("timed", "en-GB")], [("plain", None), ("timed", None)], []),
    # dual into the original has nothing beside it: timed
    ([("dual", "en")], [("timed", None)], ["dual:en: the original is English; shown as timed"]),
    # the same version twice, as it turns out now: once
    ([("plain", None), ("plain", "en")], [("plain", None)],
     ["plain:en: the same as plain; shown once"]),
    ([("timed", None), ("dual", "en-US"), ("dual", "pl")], [("timed", None), ("dual", (None, "pl"))],
     ["dual:en-US: the original is English; shown as timed",
      "dual:en-US: the same as timed; shown once"]),
])
def test_resolve_versions(info, spec, versions, notes):
    assert yt2html.resolve_versions(spec, info[yt2html.TRANSCRIPT_KEY]) == (versions, notes, [])


def test_the_languages_to_ask_for():
    spec = [("plain", None), ("timed", "pl"), ("dual", "pl"), ("plain", "en"), ("dual", "de")]
    assert yt2html.source_keys(spec, "en") == ["pl", "de"]
    assert yt2html.source_keys(spec, None) == ["pl", "en", "de"]


# The page -----------------------------------------------------------------------------------

def test_a_translation_on_its_own(info):
    html = render(info, [("plain", None), ("timed", "pl")])
    assert sections(html) == [("transcript original", ' data-columns="original"'),
                              ("transcript with-timestamps", ' data-columns="pl"')]
    # the version at the end of every title, whatever else the page has (19.12.2026)
    assert titles(html) == ["English, auto-generated, plain", "Polish, auto-translated, timestamps"]
    assert '<span class="text">pl: hello</span>' in html
    assert row(html, "Transcript") == ("Original: English, auto-generated (×1); "
                                       "Polish, auto-translated (×1)")


def test_only_translations_bring_the_original_hidden(info):
    # the lines under the video always come from the original
    html = render(info, [("plain", "pl")])
    found = sections(html)
    assert found == [("transcript", ' data-columns="pl"'),
                     ("transcript with-timestamps original", ' hidden data-columns="original"')]
    # the original, the reference, named also when no section shows it
    assert row(html, "Transcript") == ("Original: English, auto-generated (not shown); "
                                       "Polish, auto-translated (×1)")
    # with the original among them: not again
    assert len(sections(render(info, [("timed", "pl"), ("plain", None)]))) == 2


def test_the_change_of_speaker_goes_into_every_translation(info):
    transcript = info[yt2html.TRANSCRIPT_KEY]
    transcript["cues"][1]["text"] = ">> first line second line"
    for spec in ([("timed", "pl")], [("dual", "pl")], [("plain", "pl")]):
        html = render(info, spec)
        part = html[re.search(r'data-columns="(original )?pl"', html).start():]
        assert "pl: lines" in part
        before = part[:part.index("pl: lines")]
        assert before.rstrip().endswith(
            yt2html.PLAIN_SPEAKER_MARK if spec[0][0] == "plain" else yt2html.SPEAKER_MARK), spec
    # a translation that kept the mark: one, not two
    translation = transcript["translations"]["pl"]["cues"]
    translation[1]["text"] = ">> pl: lines"
    html = render(info, [("timed", "pl")])
    assert html.count(yt2html.SPEAKER_MARK + " pl: lines") == 1


def test_dual_into_the_original_and_the_row(info):
    html = render(info, [("dual", "en"), ("dual", "pl"), ("timed", "fi")])
    assert [c for c, _ in sections(html)] == ["transcript with-timestamps original",
                                              "transcript bilingual"]
    # each transcript once; how a section changed is the console's (16.12.2026)
    assert row(html, "Transcript") == (
        "Original: English, auto-generated (×2); Polish, auto-translated (×1); "
        "fi, auto-translated: not available (not in the saved data)")


def test_the_console_names_what_changed(capsys, tmp_path, info):
    data = tmp_path / "Title [TESTVIDEO01].info.json"
    data.write_text(json.dumps(info), encoding="utf-8")
    assert yt2html.main([data.name, "-o", str(tmp_path), "--json", "use",
                         "--transcript", "timed,dual:en"]) == 0
    out = capsys.readouterr().out
    assert "  Transcript: dual:en: the original is English; shown as timed." in out
    assert "  Transcript: dual:en: the same as timed; shown once." in out


def test_the_player_takes_the_original_and_one_button_per_translation():
    js = yt2html.PLAYER_JS
    assert "var lists = everyList.filter(function (list) { return !list.section.hidden; });" in js
    assert "var source = originals.filter(timed)[0] || originals[0];" in js
    assert "if (!group.variants.some(function (v) { return v.kind === kind; })) {" in js
    assert "textOf(translation.els[j], translation.col)" in js


@pytest.mark.browser
def test_in_the_browser(info, chromium, tmp_path):
    """Only a Polish translation on the page: the lines under the video are
    the original's, the pl button shows the translation from column 0."""
    page_path = tmp_path / "Title [TESTVIDEO01].html"
    page_path.write_text(render(info, [("timed", "pl"), ("dual", "pl")]), encoding="utf-8")
    shutil.copy(SHORT, tmp_path / "Title [TESTVIDEO01].webm")
    page = chromium.new_page()
    page.goto(page_path.as_uri())
    page.click(".fact.play")
    page.wait_for_function("document.querySelector('video').readyState >= 1")
    page.click("[data-do=subtitles]")
    assert page.inner_text(".now-playing .current") == "Hello and welcome"
    buttons = page.locator(".langs .lang")
    assert buttons.count() == 1 and buttons.inner_text() == "pl"   # pl once
    buttons.click()
    assert page.inner_text(".now-playing .translation") == "pl: hello"
    # Follow goes through the two sections on the page, not the hidden one
    page.click("[data-do=follow]")
    assert page.inner_text("[data-do=follow]") == "Follow 1/2"
    page.close()


# --transcript ovr ---------------------------------------------------------------------------

@pytest.mark.parametrize("argv", [[], ["--json", "use"], ["--page", "ovr"]])
def test_ovr_needs_json_write_or_refresh(capsys, argv):
    with pytest.raises(SystemExit):
        yt2html.parse_args(["URL", "--transcript", "plain,ovr", *argv])
    assert ("--transcript ovr downloads the saved transcript again, so it needs --json add "
            "or --json refresh") in capsys.readouterr().err


@pytest.mark.parametrize("spec, message", [
    ("plain,dual:pl.own", "dual:pl.own is a translation of your own"),
    ("plain:PL.own,dual:de.own", "plain:pl.own, dual:de.own are translations of your own"),
    ("dual:pl.own+de", "dual:pl.own+de is a translation of your own"),
    ("timed:en.fixed", "timed:en.fixed shows corrections of your own"),
    ("dual:en.fixed+pl,plain:en.auto-generated", "dual:en.fixed+pl shows corrections of your own"),
    ("dual:en.auto-generated+en.fixed,timed:en.fixed",
     "dual:en.auto-generated+en.fixed, timed:en.fixed show corrections of your own"),
    ("plain:en.fixed,dual:pl.own",
     "dual:pl.own is a translation of your own and plain:en.fixed shows corrections of your own")])
def test_own_versions_need_saved_data(capsys, spec, message):
    """One's own translations and corrections are only in the saved data
    (--json merge): such a version without --json is an error before anything
    is downloaded (.fixed as .own since 29.12.2026), also on either side of a
    pair."""
    with pytest.raises(SystemExit):
        yt2html.parse_args(["URL", "--transcript", spec])
    assert (f"{message}, kept only in saved data: use --json add (or --json use)"
            in capsys.readouterr().err)
    for json_parameter in ("add", "refresh"):
        yt2html.parse_args(["URL", "--transcript", spec, "--json", json_parameter])


def test_an_own_version_the_data_lack_is_not_available(info):
    """Not an error of the video (before: KeyError, the video FAILED): the
    page is made, its Transcript row says what is not there; dual:pl.own is
    the original beside it, so the original stays as timed (the user, 09.12.2026)."""
    html = render(info, [("plain", None), ("dual", "pl.own")])
    assert "; pl, own translation: not available (not in the saved data)" in row(html, "Transcript")
    assert sections(html) == [("transcript original", ' data-columns="original"'),
                              ("transcript with-timestamps original", ' data-columns="original"')]


def test_page_ovr_with_an_own_version_makes_the_page(capsys, saved, youtube, monkeypatch, info):
    """--page ovr --json add replaces the data with what YouTube has (the
    own translation is lost, as the console says): the page follows the new
    data instead of failing after they were saved."""
    data = json.loads(saved.read_text("utf-8"))
    transcript = data[yt2html.TRANSCRIPT_KEY]
    yt2html.set_own(transcript, "de", {"language": "de", "name": "German",
                                       "cues": transcript["cues"],
                                       "own": {"file": "x.de.own.srt", "date": "2026-11-01"}})
    saved.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(yt2html, "fetch_info", lambda source, args: json.loads(json.dumps(info)))
    code = yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--page", "ovr",
                         "--json", "add", "--transcript", "plain,dual:de.own"])
    out = capsys.readouterr().out
    assert code == 0 and "(lost: own translation de)" in out and "FAILED" not in out
    page = next(saved.parent.glob("*.html")).read_text("utf-8")
    assert "; de, own translation: not available (not in the saved data)" in row(page, "Transcript")
    assert "own" not in json.loads(saved.read_text("utf-8"))[yt2html.TRANSCRIPT_KEY]


def test_json_load_with_an_own_version_where_youtube_refused(capsys, saved):
    """The data note YouTube's refusal of 'pl': --json use lets plain:pl.own
    through (that check is by language) and makes the page."""
    code = yt2html.main([saved.name, "-o", str(saved.parent), "--json", "use",
                         "--transcript", "plain,plain:pl.own"])
    assert code == 0, capsys.readouterr().out
    page = next(saved.parent.glob("*.html")).read_text("utf-8")
    assert "; Polish, own translation: not available (not in the saved data)" in row(page, "Transcript")


def test_ovr_is_not_a_version():
    args = yt2html.parse_args(["URL", "--transcript", "timed,ovr", "--json", "add"])
    assert args.transcript == [("timed", None)] and args.transcript_ovr
    assert not yt2html.parse_args(["URL", "--transcript"]).transcript_ovr


def test_ovr_downloads_the_transcript_again_and_drops_own_translations(capsys, saved, youtube):
    """--transcript ovr replaces what is saved with YouTube's: one's own
    translations go, also those that fit, and YouTube's are fetched for the
    versions (the user, 07.12.2026; review B3: dual:pl,ovr dropped one's own
    Polish without asking for YouTube's). One line says which fit."""
    data = json.loads(saved.read_text("utf-8"))
    transcript = data[yt2html.TRANSCRIPT_KEY]
    cues = [{"start": c["start"], "text": f"de {i}"} for i, c in enumerate(transcript["cues"])]
    own = transcript.setdefault("own", {})
    own["de"] = {"language": "de", "name": "German", "cues": cues,
                 "own": {"file": "x.de.own.srt", "date": "2026-11-01"}}
    transcript["translations"].pop("pl", None)
    own["pl"] = {"language": "pl", "name": "Polish", "cues": cues,
                 "own": {"file": "x.pl.own.srt", "date": "2026-11-01"}}
    own["it"] = {"language": "it", "name": "Italian", "cues": cues[:1],
                 "own": {"file": "x.it.own.srt", "date": "2026-11-01"}}
    transcript["cues"][0]["text"] = "an old line"
    saved.write_text(json.dumps(data), encoding="utf-8")
    code = yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "plain,dual:de,dual:pl,ovr"])
    out = capsys.readouterr().out
    assert code == 0
    after = json.loads(saved.read_text("utf-8"))[yt2html.TRANSCRIPT_KEY]
    assert after["cues"][0]["text"] != "an old line"          # downloaded again
    assert "own" not in after                                   # all dropped
    assert (f"  Note: --transcript ovr: your own versions are dropped: de, pl (fit the new "
            f"transcript), it (does not fit: 1 line in it, {len(cues)} now); --json merge "
            f"brings back the ones that fit.") in out
    asked = [url for url in youtube["ydl"].urls if "tlang" in url]
    assert any("tlang=pl" in url for url in asked) and "pl" in after["translations"]


def with_own_work(saved):
    """Saved data with an own German translation and own corrections."""
    data = json.loads(saved.read_text("utf-8"))
    transcript = data[yt2html.TRANSCRIPT_KEY]
    cues = transcript["cues"]
    yt2html.set_own(transcript, "de", {
        "language": "de", "name": "German",
        "cues": [{"start": c["start"], "text": f"de {i}"} for i, c in enumerate(cues)],
        "own": {"file": "Title [TESTVIDEO01].de.own.srt", "date": "2026-11-01"}})
    transcript["fixed"] = {"cues": [{"start": c["start"], "text": f"fixed {i}"}
                                    for i, c in enumerate(cues)],
                           "file": "Title [TESTVIDEO01].en.fixed.srt", "date": "2026-11-01"}
    saved.write_text(json.dumps(data), encoding="utf-8")
    return data[yt2html.TRANSCRIPT_KEY]


@pytest.mark.parametrize("olang", [[], ["--olang", "en-GB"]])
def test_ovr_without_captions_now_keeps_the_saved_transcript(capsys, saved, youtube,
                                                             monkeypatch, olang):
    """--transcript ovr when YouTube's data have no captions now (the saved
    transcript came from them, the language is the same): nothing new came,
    so the saved one stays whole, with a warning (before: all of it, one's
    own translations and corrections included, was gone without a word)."""
    before = with_own_work(saved)
    monkeypatch.setattr(yt2html, "choose_caption_track", lambda info: None)
    code = yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "plain,dual:de,ovr", *olang])
    out = capsys.readouterr().out
    assert code == 0
    assert ("The saved transcript (English) stays, with all it holds: YouTube's data have no "
            "captions for it now. Try --transcript ovr again later.") in out
    data = json.loads(saved.read_text("utf-8"))
    assert data[yt2html.TRANSCRIPT_KEY] == before
    assert set(data[yt2html.NOT_SAVED_KEY]) == {"transcript pl", "transcript de"}  # as saved
    assert "de 0" in next(saved.parent.glob("*.html")).read_text("utf-8")


def test_ovr_with_another_olang_without_captions_drops_it_and_names_all(capsys, saved, youtube,
                                                                       monkeypatch):
    """--olang de --transcript ovr on a video without German captions: done as
    asked (the transcript would be in the wrong language), but every part
    lost is named, with the files to merge again."""
    transcript = with_own_work(saved)
    transcript_tracks = {"pl.author": {"language": "pl", "name": "Polish", "kind": "author",
                                       "cues": transcript["cues"]}}
    data = json.loads(saved.read_text("utf-8"))
    data[yt2html.TRANSCRIPT_KEY]["tracks"] = transcript_tracks
    saved.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(yt2html, "choose_caption_track", lambda info: None)
    code = yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "plain,ovr", "--olang", "de"])
    out = capsys.readouterr().out
    assert code == 0
    assert "No transcript: no captions in 'de', the original language set with --olang." in out
    assert ("The saved transcript is dropped (lost: the transcript in 'en'; YouTube's "
            "translation into fr; own translation de (Title [TESTVIDEO01].de.own.srt); own "
            "corrections (Title [TESTVIDEO01].en.fixed.srt); subtitles pl.author).") in out
    data = json.loads(saved.read_text("utf-8"))
    assert yt2html.TRANSCRIPT_KEY not in data   # none: only its note says so
    assert data[yt2html.NOT_SAVED_KEY] == {"transcript": {   # the old transcript's notes went too
        "reason": "no captions in 'de', the original language set with --olang",
        "date": dt.date.today().isoformat(), "again": False}}


def test_ovr_keeps_an_asked_youtube_translation_that_did_not_come(capsys, saved, youtube):
    """dual:fr,ovr when YouTube refuses fr now: the saved fr still fits the
    transcript downloaded again, so it stays (before: replaced by a note that
    it was refused); not counted as added."""
    before = json.loads(saved.read_text("utf-8"))[yt2html.TRANSCRIPT_KEY]["translations"]["fr"]
    youtube["fail_translations"] = 1
    code = yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "plain,dual:fr,ovr"])
    out = capsys.readouterr().out
    assert code == 0
    assert ("YouTube's translation into 'fr' did not come now (YouTube refused to send it "
            "(HTTP 429 Too Many Requests)); the saved one stays.") in out
    data = json.loads(saved.read_text("utf-8"))
    transcript = data[yt2html.TRANSCRIPT_KEY]
    assert transcript["translations"]["fr"] == before
    assert "transcript fr" not in data.get(yt2html.NOT_SAVED_KEY, {})
    assert "translation fr" not in data[yt2html.UPDATES_KEY][-1]["added"]
    assert "not available" not in row(next(saved.parent.glob("*.html")).read_text("utf-8"),
                                      "Transcript")


def test_ovr_takes_a_youtube_translation_that_came_now(capsys, saved, youtube):
    data = json.loads(saved.read_text("utf-8"))
    for cue in data[yt2html.TRANSCRIPT_KEY]["translations"]["fr"]["cues"]:
        cue["text"] = "an old line"
    saved.write_text(json.dumps(data), encoding="utf-8")
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "plain,dual:fr,ovr"]) == 0
    assert "did not come now" not in capsys.readouterr().out
    french = json.loads(saved.read_text("utf-8"))[yt2html.TRANSCRIPT_KEY]["translations"]["fr"]
    assert all(cue["text"] != "an old line" for cue in french["cues"])     # the new one


def test_ovr_drops_a_saved_youtube_translation_that_no_longer_fits(capsys, saved, youtube):
    data = json.loads(saved.read_text("utf-8"))
    french = data[yt2html.TRANSCRIPT_KEY]["translations"]["fr"]
    french["cues"] = french["cues"][:1]                      # made from other captions
    saved.write_text(json.dumps(data), encoding="utf-8")
    youtube["fail_translations"] = 1
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "plain,dual:fr,ovr"]) == 0
    out = capsys.readouterr().out
    assert ("YouTube's translation into 'fr' did not come now, and the saved one is dropped: "
            "it no longer fits the transcript (1 line in the file,") in out
    data = json.loads(saved.read_text("utf-8"))
    assert "fr" not in (data[yt2html.TRANSCRIPT_KEY].get("translations") or {})
    assert data[yt2html.NOT_SAVED_KEY]["transcript fr"]["again"]


def test_ovr_drops_youtube_translations_not_asked_for(capsys, saved, youtube):
    """plain,ovr: the saved fr is not asked for, so it goes (the user's
    decision 25.11.2026: ovr overwrites; one's own work is what stays)."""
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "plain,ovr"]) == 0
    transcript = json.loads(saved.read_text("utf-8"))[yt2html.TRANSCRIPT_KEY]
    assert "fr" not in (transcript.get("translations") or {})
    assert "did not come now" not in capsys.readouterr().out


def test_transcript_parts():
    transcript = {"language": "en", "cues": [], "translations": {"pl": {}, "fr": {}},
                  "own": {"de": {"own": {"date": "2026-11-01"}}}, "fixed": {"cues": []}}
    assert yt2html.transcript_parts(transcript) == [
        "the transcript in 'en'", "YouTube's translations into fr, pl", "own translation de"]


# --olang -------------------------------------------------------------------------------------

def test_olang_parsing(capsys):
    assert yt2html.parse_args(["URL", "--olang", "PT-br"]).olang == "pt-BR"
    for argv, message in (
            (["--olang", "jp"], "'jp' is not a language code"),
            (["--olang", "en", "--json", "use"],
             "--olang chooses what is downloaded, so it cannot be used with --json use"),
            (["--olang", "en", "--json", "merge"], "cannot be used with --json merge")):
        with pytest.raises(SystemExit):
            yt2html.parse_args(["URL", *argv])
        assert message in capsys.readouterr().err, argv



def test_olang_contradictions_are_notes_as_without_it(capsys, saved, youtube):
    """A version that --olang makes the original itself is a note from the
    data, as without --olang, not an error (the user, 08.12.2026: the same
    contradiction, treated the same)."""
    for argv in (["--transcript", "dual:en-GB"], ["--transcript", "plain,plain:en"]):
        assert yt2html.parse_args(["URL", "--olang", "en", *argv]).olang == "en"
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--olang", "en", "--transcript", "plain,plain:en,dual:en-GB"]) == 0
    out = capsys.readouterr().out
    assert "  Transcript: plain:en: the same as plain; shown once." in out
    assert "  Transcript: dual:en-GB: the original is English; shown as timed." in out


def test_olang_dual_into_it_is_a_translation_while_the_saved_transcript_is_another(
        capsys, saved, youtube):
    """--olang pl without ovr keeps the English transcript, so dual:pl is
    YouTube's translation into Polish, asked for as one (before: refused as
    the original before anything was read)."""
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--olang", "pl", "--transcript", "plain,dual:pl"]) == 0
    out = capsys.readouterr().out
    assert "the saved transcript is in 'en', not in 'pl' (--olang)" in out
    assert "No translation into pl: " in out       # asked for (the fake has no English now)
    assert "the original is" not in out             # pl is not the original here
    gap = json.loads(saved.read_text("utf-8"))[yt2html.NOT_SAVED_KEY]["transcript pl"]
    assert gap["date"] != "2026-11-05"              # the fixture's refusal, asked again


def dubbed():
    """English original by the data, a Polish dub too; the user knows it is Polish."""
    auto = {f"{lang}-orig": caption_formats(f"{lang} (Original)") for lang in ("en", "pl")}
    return {"automatic_captions": auto, yt2html.CAPTION_KEY: {"language": "en", "kind": "asr"},
            "formats": [{"format_id": "251-0", "language": "en", "acodec": "opus", "vcodec": "none",
                         "language_preference": 10, "format_note": "original"},
                        {"format_id": "251-1", "language": "pl", "acodec": "opus", "vcodec": "none"}]}


def test_olang_wins_over_what_the_program_finds():
    info = dubbed()
    assert yt2html.transcript_language(info) == "en"
    info[yt2html.OLANG_KEY] = "pl"
    assert yt2html.transcript_language(info) == "pl"
    assert yt2html.choose_caption_track(info)[:2] == ("auto", "pl")
    # no captions in that language: none, rather than another language's
    info[yt2html.OLANG_KEY] = "de"
    info["subtitles"] = {"fr": caption_formats("French")}
    assert yt2html.choose_caption_track(info) is None
    del info[yt2html.OLANG_KEY]
    assert yt2html.choose_caption_track(info)[:2] == ("auto", "en")


def test_olang_ends_the_uncertainty():
    from test_transcript import without_audio_tracks
    info = without_audio_tracks()
    assert yt2html.original_uncertain(info)
    info[yt2html.OLANG_KEY] = "pl"
    assert not yt2html.original_uncertain(info)


def test_olang_without_captions_in_it(fake_ydl):
    info = {**dubbed(), yt2html.OLANG_KEY: "de"}
    gaps = {}
    assert yt2html.fetch_transcript(fake_ydl(), info, gaps) is None
    assert gaps["transcript"]["reason"] == "no captions in 'de', the original language set with --olang"


def test_olang_picks_the_main_audio():
    info = dubbed()
    assert yt2html.video_choice(info).original[0] == "en"
    info[yt2html.OLANG_KEY] = "pl"
    assert yt2html.video_choice(info).original[0] == "pl"
    info[yt2html.OLANG_KEY] = "fr"   # no such track: what YouTube marks
    assert yt2html.video_choice(info).original[0] == "en"


def test_olang_in_fresh_data_and_the_page_choices():
    fresh = {"id": "x", yt2html.OLANG_KEY: "pl"}
    assert yt2html.with_page_choices(fresh, {yt2html.OLANG_KEY: "de"})[yt2html.OLANG_KEY] == "pl"
    assert yt2html.with_page_choices({"id": "x"}, {yt2html.OLANG_KEY: "de"})[yt2html.OLANG_KEY] == "de"
    assert yt2html.OLANG_KEY not in yt2html.with_page_choices({"id": "x"}, None)


def test_olang_on_the_page(info):
    info[yt2html.CARDS_KEY] = []
    info[yt2html.OLANG_KEY] = "en"
    html = render(info, [("plain", None)])
    assert row(html, "Transcript").startswith("Original (set in the command): English")
    assert "--olang en" in re.search(r'<code class="command">(.*?)</code>', html).group(1)


def test_olang_with_saved_data(capsys, saved, youtube):
    # recorded, also when the page is there and nothing else is missing; a
    # transcript in another language stays, with a warning
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript"]) == 0
    capsys.readouterr()
    code = yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--olang", "pl", "--transcript"])
    out = capsys.readouterr().out
    data = json.loads(saved.read_text("utf-8"))
    assert code == 0 and data[yt2html.OLANG_KEY] == "pl"
    assert data[yt2html.UPDATES_KEY][-1]["added"] == ["original language pl"]
    assert ("  Warning: the saved transcript is in 'en', not in 'pl' (--olang); --transcript ovr "
            "downloads it again in 'pl'.") in out
    # the same again: nothing new, the page stays
    code = yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--olang", "pl", "--transcript"])
    assert code == 0 and "the page stays as it is" in capsys.readouterr().out


# --transcript srt ------------------------------------------------------------------------------

def test_srt_is_a_parameter_not_a_version():
    assert yt2html.transcript_spec("srt") == [("plain", None), ("srt", None)]
    assert yt2html.transcript_spec("timed:pl,SRT") == [("timed", "pl"), ("srt", None)]
    args = yt2html.parse_args(["URL", "--transcript", "dual:pl,srt"])
    assert args.transcript_srt and ("srt", None) in args.transcript
    assert yt2html.resolve_versions(args.transcript, {"language": "en", "translations": {
        "pl": {"cues": []}}})[0] == [("dual", (None, "pl"))]


def test_cues_srt():
    cues = [{"start": 1.0, "end": 2.5, "text": ">> Hello"}, {"start": 3.0, "text": "next"},
            {"start": 4.25, "text": "last"}]
    assert yt2html.cues_srt(cues).decode() == (
        "1\n00:00:01,000 --> 00:00:02,500\n>> Hello\n\n"
        "2\n00:00:03,000 --> 00:00:04,250\nnext\n\n"      # no end saved: to the next line
        "3\n00:00:04,250 --> 00:00:09,250\nlast\n")       # the last: 5 s


def test_json3_cues_keep_their_end():
    data = {"events": [{"tStartMs": 1000, "dDurationMs": 1500, "segs": [{"utf8": "a"}]},
                       {"tStartMs": 3000, "segs": [{"utf8": "b"}]}]}
    assert yt2html.parse_json3_captions(data) == [{"start": 1.0, "end": 2.5, "text": "a"},
                                                  {"start": 3.0, "text": "b"}]


def test_srt_tracks(info):
    transcript = info[yt2html.TRANSCRIPT_KEY]
    transcript["own"] = {"de": {"language": "de", "cues": transcript["cues"],
                                "own": {"file": "x.de.own.srt", "date": "2026-11-01"}}}
    tracks = yt2html.srt_tracks(info, [("plain", None), ("timed", None), ("dual", "pl"),
                                       ("timed", "pl"), ("plain", "de"), ("timed", "fi")])
    # the original once, YouTube's Polish once; one's own and what is not there: none
    assert [(code, kind) for code, kind, _ in tracks] == [("en", "auto-generated"),
                                                          ("pl", "translated")]
    transcript["kind"] = "manual"
    assert yt2html.srt_tracks(info, [("plain", "pl")])[0][:2] == ("pl", "translated")
    assert yt2html.srt_tracks(info, [("plain", None)])[0][:2] == ("en", "author")
    del info[yt2html.TRANSCRIPT_KEY]
    assert yt2html.srt_tracks(info, [("plain", None)]) == []


def test_srt_files_written_only_when_they_change(tmp_path, info, capsys):
    page_path = tmp_path / "Title [TESTVIDEO01].html"
    spec = [("plain", None), ("dual", "pl")]
    assert yt2html.write_srt_files(info, spec, page_path) == [".en.auto-generated.srt",
                                                              ".pl.translated.srt"]
    en = tmp_path / "Title [TESTVIDEO01].en.auto-generated.srt"
    assert en.read_text("utf-8").startswith("1\n00:00:00,000 --> 00:00:06,000\nHello and welcome\n")
    assert f"Saved subtitles: {en}" in capsys.readouterr().out
    # the same again: left as it is, its date too
    renamed = tmp_path / "01 My name [TESTVIDEO01].en.auto-generated.srt"
    en.rename(renamed)
    before = renamed.stat().st_mtime_ns
    assert yt2html.write_srt_files(info, spec, page_path) == []
    assert renamed.stat().st_mtime_ns == before and not en.exists()
    # the transcript changed: written over, under the name it has
    info[yt2html.TRANSCRIPT_KEY]["cues"][0]["text"] = "Changed"
    assert yt2html.write_srt_files(info, spec, page_path) == [".en.auto-generated.srt"]
    assert "Changed" in renamed.read_text("utf-8")


def test_srt_with_the_page_from_saved_data(capsys, tmp_path, info):
    # without YouTube: the SRT files come from the saved data
    data = tmp_path / "Title [TESTVIDEO01].info.json"
    data.write_text(json.dumps(info), encoding="utf-8")
    assert yt2html.main([data.name, "-o", str(tmp_path), "--json", "use",
                         "--transcript", "timed:pl,srt"]) == 0
    names = sorted(p.name.split("]")[-1] for p in tmp_path.glob("*.srt"))
    assert names == [".pl.translated.srt"]   # the versions asked for (not the hidden original)
    html = next(tmp_path.glob("*.html")).read_text("utf-8")
    assert row(html, "Transcript") == ("Original: English, auto-generated (not shown); "
                                       "Polish, auto-translated (srt, ×1)")
    assert yt2html.main([data.name, "-o", str(tmp_path), "--json", "use",
                         "--transcript", "dual:pl,srt"]) == 0     # dual: the original too
    assert len(list(tmp_path.glob("*.srt"))) == 2
    assert re.search(r'<code class="command">.*--transcript timed:pl,srt</code>', html)


def test_srt_and_a_page_that_is_there(capsys, saved, youtube):
    # without saved data the page is skipped, and its SRT files with it (said so)
    folder = saved.parent
    assert yt2html.main(["TESTVIDEO01", "-o", str(folder), "--json", "add", "--transcript"]) == 0
    capsys.readouterr()
    assert yt2html.main(["TESTVIDEO01", "-o", str(folder), "--transcript", "srt"]) == 0
    assert ("; SRT files are made with the page (--json use with saved data, --json add, or "
            "--page ovr)" in capsys.readouterr().out)
    assert not list(folder.glob("*.srt"))
    # the first way named: from the saved data, no request
    def no_request(*a, **k):
        raise AssertionError("YouTube asked")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(yt2html, "fetch_info", no_request)
        patch.setattr(yt2html, "fetch_formats", no_request)
        assert yt2html.main(["TESTVIDEO01", "-o", str(folder), "--json", "use",
                             "--transcript", "plain,srt"]) == 0
    assert "Saved subtitles:" in capsys.readouterr().out and list(folder.glob("*.srt"))
    for srt in folder.glob("*.srt"):
        srt.unlink()
    # with saved data and nothing else missing: a missing SRT file is something missing
    assert yt2html.main(["TESTVIDEO01", "-o", str(folder), "--json", "add",
                         "--transcript", "srt"]) == 0
    assert "Saved subtitles:" in capsys.readouterr().out and list(folder.glob("*.srt"))
    assert yt2html.main(["TESTVIDEO01", "-o", str(folder), "--json", "add",
                         "--transcript", "srt"]) == 0
    assert "the page stays as it is" in capsys.readouterr().out


# Subtitles of their own in another language (the author's, automatic ones of a dub) ------------

PL_TT = "https://www.youtube.com/api/timedtext?v=X&lang=pl"


def with_polish(author=True, auto=False):
    """English data with the author's Polish subtitles and/or a Polish dub's automatic ones."""
    from test_transcript import english_info
    info = english_info()
    if author:
        info["subtitles"] = {"pl": caption_formats("Polish", PL_TT),
                             "live_chat": [{"ext": "json", "url": "chat"}]}
    if auto:
        info["automatic_captions"]["pl-orig"] = caption_formats("Polish (Original)",
                                                                PL_TT + "&kind=asr")
    return info


@pytest.mark.parametrize("value, expected", [
    ("plain:pl.author", [("plain", "pl.author")]),
    ("timed:PT-br.Auto-Generated", [("timed", "pt-BR.auto-generated")]),
    ("plain:pl.translated,plain:pl.own", [("plain", "pl.translated"), ("plain", "pl.own")]),
    ("dual:pl.own", [("dual", "pl.own")]),
    ("dual:pl.author", [("dual", "pl.author")]),      # whether its lines fit: the data
])
def test_kinds_in_the_spec(value, expected):
    assert yt2html.transcript_spec(value) == expected


@pytest.mark.parametrize("value, message", [
    ("plain:pl.dubbed", "'plain:pl.dubbed': the kind after the code is one of author, "
                        "auto-generated, translated, own, fixed, e.g. plain:pl.author"),
    ("timed:jp.author", "'timed:jp.author': 'jp' is not a language code"),
    ("plain:pl.author,plain:PL.author", "'plain:pl.author' is given more than once"),
])
def test_kind_errors(value, message):
    import argparse
    with pytest.raises(argparse.ArgumentTypeError, match=re.escape(message)):
        yt2html.transcript_spec(value)


def test_subtitles_in():
    info = with_polish(auto=True)
    assert yt2html.subtitles_in(info, "pl", "author")[0] == "pl"
    assert yt2html.subtitles_in(info, "pl-PL", "author")[0] == "pl"      # the same language
    assert yt2html.subtitles_in(info, "pl", "auto-generated")[0] == "pl"
    assert yt2html.subtitles_in(info, "live_chat", "author") is None
    assert yt2html.subtitles_in(info, "de", "author") is None


@pytest.mark.parametrize("spec, keys", [
    # without a kind: the translation only, as dual (the user, 16.12.2026; until
    # 0.15.7 plain and timed also the author's subtitles, else a dub's, as "pl|pl.author")
    ([("plain", "pl")], ["pl"]),
    ([("timed", "pl")], ["pl"]),
    # a kind: that one; dual: the translation
    ([("plain", "pl.translated"), ("dual", "pl")], ["pl"]),
    ([("plain", "pl.author"), ("timed", "pl.auto-generated")], ["pl.author", "pl.auto-generated"]),
    ([("plain", "pl.own"), ("dual", "pl.own")], []),     # one's own: not asked
])
def test_source_keys(spec, keys):
    assert yt2html.source_keys(spec, "en") == keys


def test_one_s_own_translation_is_not_asked_of_youtube():
    spec = [("plain", "pl"), ("dual", "pl")]   # without a kind one's own comes first
    assert yt2html.source_keys(spec, "en", {"pl"}) == []
    # by name: YouTube's translation and the author's subtitles are still asked for
    spec = [("plain", "pl.translated"), ("timed", "pl.author")]
    assert yt2html.source_keys(spec, "en", {"pl"}) == ["pl", "pl.author"]
    assert yt2html.split_keys(["pt-BR", "pl", "fr.author"]) == (["pt-BR", "pl"], ["fr.author"])
    assert yt2html.key_code("pt-BR.author") == "pt-BR"


def test_no_other_subtitles_in_place_of_a_refused_translation(fake_ydl, capsys):
    """Variant B (the user, 16.12.2026): a version without a kind is a
    translation; when YouTube refuses it, nothing takes its place (until
    0.15.7 the author's subtitles, else a dub's: other words than asked for),
    and the log names the subtitles of their own YouTube has, with the kind
    that shows them."""
    ydl = fake_ydl(fail_translations=99)
    gaps = {}
    transcript = yt2html.fetch_transcript(ydl, with_polish(), gaps, ["pl"])
    assert "pl" not in transcript.get("translations", {}) and gaps["transcript pl"]["again"]
    assert "tracks" not in transcript and not any(url.startswith(PL_TT) for url in ydl.urls)
    out = capsys.readouterr().out
    assert ("  YouTube has subtitles of their own in 'pl': pl.author (by the author); other "
            "lines than the translation. To show them, name the kind: plain:pl.author.") in out
    assert "Instead" not in out
    assert yt2html.version_source(transcript, "pl") == "pl"     # not there: as written
    # both kinds, and one asked for by its kind is not named again
    yt2html.caption_cache.clear()
    ydl = fake_ydl(fail_translations=99)
    both = {**with_polish(author=True, auto=True), "language": "en"}   # (two -orig tracks)
    yt2html.fetch_transcript(ydl, both, {}, ["pl"])
    assert ("in 'pl': pl.author (by the author), pl.auto-generated (from speech); other lines "
            "than the translation. To show them, name the kind: plain:pl.author.") \
        in capsys.readouterr().out
    yt2html.caption_cache.clear()
    ydl = fake_ydl(fail_translations=99)
    yt2html.fetch_transcript(ydl, both, {}, ["pl", "pl.author"])
    assert "in 'pl': pl.auto-generated (from speech); other lines" in capsys.readouterr().out
    # the translation comes, or YouTube has no subtitles of their own: nothing said
    yt2html.caption_cache.clear()
    yt2html.fetch_transcript(fake_ydl(), with_polish(), {}, ["pl"])
    yt2html.caption_cache.clear()
    yt2html.fetch_transcript(fake_ydl(fail_translations=99), with_polish(author=False), {}, ["pl"])
    assert "subtitles of their own" not in capsys.readouterr().out


def test_json_add_asks_for_the_translation_only(saved, capsys):
    data = json.loads(saved.read_text("utf-8"))
    transcript = data[yt2html.TRANSCRIPT_KEY]
    transcript.get("translations", {}).pop("pl", None)
    data[yt2html.NOT_SAVED_KEY] = {"transcript pl": {"reason": "refused", "again": True}}
    data["subtitles"] = {"pl": caption_formats("Polish", PL_TT)}
    args = yt2html.parse_args(["TESTVIDEO01", "--json", "add", "--transcript", "timed:pl"])
    assert yt2html.missing_for_update(data, args) == (False, ["pl"])
    # subtitles of their own in the data (taken in its place until 0.15.7): still the
    # translation; the page names them
    transcript["tracks"] = {"pl.author": {"language": "pl", "name": "Polish", "kind": "author",
                                          "cues": [{"start": 0.5, "text": "Cześć"}]}}
    assert yt2html.missing_for_update(data, args) == (False, ["pl"])
    assert yt2html.tracks_hints([("timed", "pl"), ("dual", "pl")], transcript) == [
        "timed:pl: no translation in the saved data; they have subtitles of their own in 'pl': "
        "pl.author (by the author); other lines than the translation. To show them, name the "
        "kind: plain:pl.author.",
        "dual:pl: no translation in the saved data; they have subtitles of their own in 'pl': "
        "pl.author (by the author); other lines than the translation. To show them, name the "
        "kind: plain:pl.author."]
    assert yt2html.tracks_hints([("timed", "pl"), ("plain", "pl.author")], transcript) == []
    assert yt2html.tracks_hints([("timed", "de")], transcript) == []
    assert yt2html.tracks_hints([("plain", "pl.auto-generated")], transcript) == []   # a kind
    # YouTube has no translation into pl at all: nothing asked for
    data[yt2html.NOT_SAVED_KEY] = {"transcript pl": {"reason": "not offered", "again": False}}
    assert yt2html.missing_for_update(data, args) == (False, [])
    saved.write_text(json.dumps(data), encoding="utf-8")
    capsys.readouterr()
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "use",
                         "--transcript", "plain,timed:pl"]) == 0
    assert ("  Note: timed:pl: no translation in the saved data; they have subtitles of their "
            "own in 'pl'") in capsys.readouterr().out


def test_the_author_s_subtitles_are_downloaded(fake_ydl, capsys):
    ydl = fake_ydl()
    gaps = {}
    transcript = yt2html.fetch_transcript(ydl, with_polish(), gaps, ["pl.author", "de.author", "pl"])
    assert list(transcript["tracks"]) == ["pl.author"]
    track = transcript["tracks"]["pl.author"]
    assert (track["language"], track["name"], track["kind"]) == ("pl", "Polish", "author")
    assert any(url.startswith(PL_TT) for url in ydl.urls)
    assert gaps == {"transcript de.author": {
        "reason": "YouTube has no subtitles by the author in 'de'",
        "date": dt.date.today().isoformat(), "again": False}}
    assert "pl" in transcript["translations"]                  # and the translation as well
    out = capsys.readouterr().out
    assert "Downloading subtitles (Polish, by the author)..." in out


def test_subtitles_of_their_own_on_the_page(info):
    transcript = info[yt2html.TRANSCRIPT_KEY]
    transcript["tracks"] = {"pl.author": {"language": "pl", "name": "Polish", "kind": "author",
                                          "cues": [{"start": 0.5, "text": "Cześć"}]}}
    html = render(info, [("plain", None), ("timed", "pl.author"), ("timed", "pl")])
    found = sections(html)
    assert found == [("transcript original", ' data-columns="original"'), ("transcript with-timestamps", ' data-track="pl" data-columns="track"'),
                     ("transcript with-timestamps", ' data-columns="pl"')]
    assert "Polish, by the author" in html and "Cześć" in html
    assert row(html, "Transcript") == (
        "Original: English, auto-generated (×1); Polish, by the author (×1); "
        "Polish, auto-translated (×1)")
    # the same source twice: once (without a kind YouTube's translation comes
    # before the author's subtitles)
    versions, notes, _ = yt2html.resolve_versions([("timed", "pl"), ("timed", "pl.translated")],
                                                  transcript)
    assert versions == [("timed", "pl")]
    assert notes == ["timed:pl.translated: the same as timed:pl; shown once"]
    translation = transcript["translations"].pop("pl")
    assert yt2html.version_source(transcript, "pl") == "pl"      # a kind shows them (16.12.2026)
    transcript["translations"]["pl"] = translation
    # what the data have not: named with its reason
    info[yt2html.NOT_SAVED_KEY] = {"transcript pl.auto-generated": {"reason": "YouTube has none",
                                                                    "again": False}}
    # the only version not there: no transcript on the page (review B5's original
    # instead is gone, the user, 09.12.2026)
    html = render(info, [("plain", "pl.auto-generated")])
    assert row(html, "Transcript") == ("Original: English, auto-generated (not shown); "
                                       "pl, auto-generated: not available (YouTube has none)")
    assert sections(html) == []
    # their SRT file under their kind
    assert yt2html.srt_tracks(info, [("timed", "pl.author")])[0][:2] == ("pl", "author")


def test_json_write_adds_subtitles_of_their_own(capsys, saved, youtube):
    # the saved data list the author's Polish subtitles: timed:pl.author asks for them
    data = json.loads(saved.read_text("utf-8"))
    data["subtitles"] = {"pl": caption_formats("Polish", PL_TT)}
    saved.write_text(json.dumps(data), encoding="utf-8")
    args = yt2html.parse_args(["TESTVIDEO01", "--json", "add", "--transcript",
                               "timed:pl.author"])
    assert yt2html.missing_for_update(data, args) == (False, ["pl.author"])
    # YouTube's data now lack them: noted, not asked for again
    assert yt2html.main(["TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                         "--transcript", "timed:pl.author"]) == 0
    after = json.loads(saved.read_text("utf-8"))[yt2html.NOT_SAVED_KEY]
    assert after["transcript pl.author"]["reason"] == "YouTube has no subtitles by the author in 'pl'"
    capsys.readouterr()
    assert yt2html.missing_for_update(json.loads(saved.read_text("utf-8")), args) == (False, [])
    assert ("No subtitles pl.author in the saved data (YouTube has no subtitles by the author "
            "in 'pl'); not asked for again.") in capsys.readouterr().out


def test_a_kind_names_whose_translation_it_is():
    transcript = {"language": "en", "cues": [], "translations": {
        "pl": {"language": "pl", "name": "Polish", "cues": []}},
        "own": {"de": {"language": "de", "name": "German", "cues": [], "own": {}},
                "fr": {"language": "fr", "name": "French", "cues": [], "own": {}}}}
    source = yt2html.version_source
    assert source(transcript, "pl.translated") == "pl"
    assert source(transcript, "pl.own") == "pl.own"            # YouTube's, not one's own
    assert not yt2html.available(transcript, "pl.own")
    assert source(transcript, "de.own") == "de.own"
    assert yt2html.available(transcript, "de.own") and yt2html.available(transcript, "fr.own")
    assert source(transcript, "de.translated") == "de.translated"
    assert not yt2html.available(transcript, "de.translated")
    assert source(transcript, "de") == "de.own"                 # no kind: one's own
    assert source(transcript, "pl") == "pl"                     # … else YouTube's
    assert source(transcript, "fr") == "fr.own"
    assert source(transcript, "it") == "it"                     # none: as written
    transcript["tracks"] = {"it.author": {"cues": []}}
    assert source(transcript, "it") == "it"           # no subtitles without a kind (16.12.2026)
    assert source(transcript, "it.author") == "it.author"


# One's own translation beside YouTube's (25.11.2026) ----------------------------------------

def with_own(info, language="pl", prefix="own"):
    transcript = info[yt2html.TRANSCRIPT_KEY]
    yt2html.set_own(transcript, language, {
        "language": language, "name": {"pl": "Polish", "de": "German"}[language],
        "cues": [{"start": c["start"], "text": f"{prefix}: {c['text']}"} for c in transcript["cues"]],
        "own": {"file": f"x.{language}.own.srt", "date": "2026-11-25"}})
    return transcript


def test_the_dual_heading_names_both_columns_beside_transcript(info):
    """Like plain and timed: the note beside "Transcript", here both columns
    in their order (the user, 30.11.2026), joined with " + " as dual:de+pl
    names them (16.12.2026: the dot is the table of contents'); no row of
    column headings."""
    with_own(info)
    html = render(info, [("dual", "pl"), ("dual", "pl.translated")])
    assert ('<section class="transcript bilingual" data-columns="original pl+own"><h2>Transcript '
            '<span class="source">English, auto-generated + Polish, own translation</span></h2>'
            ) in html
    assert ('<h2>Transcript <span class="source">English, auto-generated + Polish, '
            'auto-translated</span></h2>') in html
    assert "bi-head" not in html


@pytest.mark.browser
def test_transcript_headings_line_up_in_the_browser(info, chromium, tmp_path):
    """Every transcript card: the note beside "Transcript" at one height, and
    8 px from the heading (with the note on an uncertain original language
    too) to the first chapter heading (the user, 30.11.2026)."""
    from test_transcript import without_audio_tracks
    info.update(without_audio_tracks())
    info[yt2html.TRANSCRIPT_KEY]["original"] = True      # the note on an uncertain language
    with_own(info)
    path = tmp_path / "page.html"
    path.write_text(render(info, [("plain", None), ("timed", None), ("dual", "pl"),
                                  ("timed", "pl.translated")]), encoding="utf-8")
    for width in (1280, 360):
        page = chromium.new_page(viewport={"width": width, "height": 800})
        page.goto(path.as_uri())
        cards = page.evaluate("""() => [...document.querySelectorAll('section.transcript')]
            .filter(s => !s.hidden).map(s => {
              const top = s.getBoundingClientRect().top, h3 = s.querySelector('h3');
              const range = document.createRange();
              range.selectNodeContents(s.querySelector('h2 .source'));
              return {note: range.getClientRects()[0].top - top,
                      heading: s.querySelector('h2').getBoundingClientRect().height,
                      gap: h3.getBoundingClientRect().top
                           - h3.previousElementSibling.getBoundingClientRect().bottom,
                      uncertain: !!s.querySelector('.note.uncertain')}; })""")
        page.close()
        assert len(cards) == 4 and cards[0]["uncertain"]
        assert {c["note"] for c in cards} == {cards[0]["note"]}
        assert [c["gap"] for c in cards] == [8, 8, 8, 8]
        if width == 1280:   # one line each
            assert {c["heading"] for c in cards} == {cards[0]["heading"]}


def test_own_and_youtube_s_sections(info):
    with_own(info)
    html = render(info, [("dual", "pl"), ("timed", "pl.translated"), ("plain", "pl.own")])
    assert sections(html) == [("transcript bilingual", ' data-columns="original pl+own"'),
                              ("transcript with-timestamps", ' data-columns="pl"'),
                              ("transcript", ' data-columns="pl+own"')]   # a dual: no hidden copy (E3)
    assert "Polish, own translation" in html and "Polish, auto-translated" in html
    # the SRT files: YouTube's only; the Command row: without one's own
    assert [t[:2] for t in yt2html.srt_tracks(info, [("dual", "pl"), ("timed", "pl.translated")])] \
        == [("en", "auto-generated"), ("pl", "translated")]
    assert re.search(r'<code class="command">(.*?)</code>', html).group(1).endswith(
        "--transcript timed:pl.translated")


@pytest.mark.browser
def test_two_translations_of_one_language_in_the_browser(info, chromium, tmp_path):
    """pl₁ (one's own, first on the page) and pl₂ (YouTube's): a click shows the
    one shown last, on the active one the next, round, never off; another
    language or a hold of 0.5 s turns it off and keeps it; a hold leaves any
    button off, and its release is no click; Subtitles off goes back to pl₁
    (the user, 30.11.2026)."""
    with_own(info)
    with_own(info, "de", "de")
    page_path = tmp_path / "Title [TESTVIDEO01].html"
    page_path.write_text(render(info, [("dual", "pl"), ("dual", "pl.translated"),
                                       ("timed", "pl"), ("dual", "de")]), encoding="utf-8")
    shutil.copy(SHORT, tmp_path / "Title [TESTVIDEO01].webm")
    page = chromium.new_page()
    page.goto(page_path.as_uri())
    page.click(".fact.play")
    page.wait_for_function("document.querySelector('video').readyState >= 1")
    page.click("[data-do=subtitles]")
    buttons = page.locator(".langs .lang")
    pl, de = buttons.nth(0), buttons.nth(1)
    assert buttons.count() == 2 and pl.inner_text() == "pl1" and de.inner_text() == "de"
    assert pl.locator("sub").count() == 1 and de.locator("sub").count() == 0
    assert pl.get_attribute("title") == "Translation: pl (click: next version; hold: off)"
    assert de.get_attribute("title") == "Translation: de"

    def shown():
        return page.inner_text(".now-playing .translation")

    def on(button):
        return button.get_attribute("aria-pressed") == "true"

    def hold(button, release=True):
        button.hover()
        page.mouse.down()
        page.wait_for_timeout(650)
        if release:
            page.mouse.up()

    pl.click()
    assert shown() == "own: Hello and welcome" and on(pl)
    pl.click()
    assert shown() == "pl: hello" and pl.inner_text() == "pl2"
    pl.click()   # round: the first again, still on
    assert shown() == "own: Hello and welcome" and on(pl) and pl.inner_text() == "pl1"
    pl.click()
    de.click()   # another language: pl off, keeps pl₂
    assert shown() == "de: Hello and welcome" and not on(pl) and pl.inner_text() == "pl2"
    pl.click()
    assert shown() == "pl: hello" and on(pl) and not on(de)
    hold(pl, release=False)   # off at the moment of the hold, before the release
    assert shown() == "" and not on(pl) and pl.inner_text() == "pl2"
    page.mouse.up()           # the release is no click
    assert shown() == "" and not on(pl)
    hold(pl)                  # a hold on one that is off leaves it off
    assert shown() == "" and not on(pl)
    pl.evaluate("b => b.click()")   # a click without a press (a screen reader): a click
    assert shown() == "pl: hello" and on(pl)
    hold(pl)
    pl.click()                # and a click shows the one shown last
    assert shown() == "pl: hello" and pl.inner_text() == "pl2"
    page.mouse.down()         # a short press is a click, and no hold after it
    page.wait_for_timeout(100)
    page.mouse.up()
    page.wait_for_timeout(650)
    assert shown() == "own: Hello and welcome" and on(pl)
    page.mouse.down()         # leaving the button before 0.5 s: no hold, no click
    page.wait_for_timeout(100)
    page.mouse.move(0, 0)
    page.wait_for_timeout(650)
    page.mouse.up()
    assert shown() == "own: Hello and welcome" and on(pl)
    # one variant: a click on or off, a hold off, a hold on one that is off nothing
    de.click()
    assert shown() == "de: Hello and welcome" and on(de)
    de.click()
    assert shown() == "" and not on(de)
    de.click()
    hold(de)
    assert shown() == "" and not on(de)
    hold(de)
    assert shown() == "" and not on(de)
    # a hold whose release is not on the button, then the keyboard: a click
    hold(de, release=False)
    page.mouse.move(0, 0)
    page.mouse.up()
    de.focus()
    page.keyboard.press("Enter")
    assert shown() == "de: Hello and welcome" and on(de)
    hold(de, release=False)   # the same, then the mouse: a click
    page.mouse.move(0, 0)
    page.mouse.up()
    de.click()
    assert shown() == "de: Hello and welcome" and on(de)
    # no menu on a long touch
    assert pl.evaluate("""b => { var e = new MouseEvent('contextmenu', {bubbles: true,
        cancelable: true}); b.dispatchEvent(e); return e.defaultPrevented; }""")
    # Subtitles off: off and back to pl₁ (pl was on pl₂, de was shown)
    pl.click()
    pl.click()
    assert pl.inner_text() == "pl2"
    for _ in range(3):
        page.click("[data-do=subtitles]")
    assert page.get_attribute("[data-do=subtitles]", "aria-pressed") == "false"
    assert pl.inner_text() == "pl1" and not on(pl) and not on(de) and pl.is_disabled()
    page.click("[data-do=subtitles]")
    pl.click()
    assert shown() == "own: Hello and welcome" and pl.inner_text() == "pl1"
    page.close()


@pytest.mark.browser
def test_follow_goes_through_subtitles_of_their_own_in_the_browser(info, chromium, tmp_path):
    transcript = info[yt2html.TRANSCRIPT_KEY]
    transcript["tracks"] = {"pl.author": {"language": "pl", "name": "Polish", "kind": "author",
                                          "cues": [{"start": 0.0, "text": "Witam"},
                                                   {"start": 1.5, "text": "Dalej"}]}}
    page_path = tmp_path / "Title [TESTVIDEO01].html"
    page_path.write_text(render(info, [("timed", None), ("timed", "pl.author")]), encoding="utf-8")
    shutil.copy(SHORT, tmp_path / "Title [TESTVIDEO01].webm")
    page = chromium.new_page()
    page.goto(page_path.as_uri())
    page.click(".fact.play")
    page.wait_for_function("document.querySelector('video').readyState >= 1")
    page.click("[data-do=subtitles]")
    assert page.locator(".langs .lang").count() == 0              # other lines: no button
    page.click("[data-do=follow]")
    page.click("[data-do=follow]")
    assert page.inner_text("[data-do=follow]") == "Follow 2/2"
    # the subtitles' own times: at 1.6 s their second line
    page.evaluate("document.querySelector('video').currentTime = 1.6")
    page.wait_for_function("(document.querySelector('section[data-track] .now') || {})"
                           ".textContent?.includes('Dalej')", timeout=3000)
    page.close()


# The player's panel and Follow (the user, 29.11.2026) -----------------------------------------

def open_player(chromium, tmp_path, html, viewport=None):
    page_path = tmp_path / "Title [TESTVIDEO01].html"
    page_path.write_text(html, encoding="utf-8")
    shutil.copy(SHORT, tmp_path / "Title [TESTVIDEO01].webm")
    page = chromium.new_page(viewport=viewport or {"width": 1280, "height": 800})
    page.goto(page_path.as_uri())
    page.click(".fact.play")
    page.wait_for_function("document.querySelector('video').readyState >= 1")
    return page


SPY = """() => {   // the video at 50 s of 100, every jump noted (the test video is 1.5 s)
  const v = document.querySelector('video');
  v.pause();
  window.jumps = [];
  Object.defineProperty(v, 'currentTime', {get: () => 50, set: t => window.jumps.push(t),
                                           configurable: true});
  Object.defineProperty(v, 'duration', {get: () => 100, configurable: true});
  document.activeElement.blur();
}"""
LABELS = """() => ['back', 'forward'].map(d => {
  const b = document.querySelector('.player [data-do=' + d + ']');
  return [b.textContent, b.title, b.getAttribute('aria-label')];
})"""
LONG = [["−10 s", "10 s back (←)", "10 seconds back"],
        ["+10 s", "10 s forward (→)", "10 seconds forward"]]
SHORT_WORDS = [["−3 s", "3 s back (Shift+←)", "3 seconds back"],
               ["+3 s", "3 s forward (Shift+→)", "3 seconds forward"]]


def steps_and_labels(page, title_selector):
    """The steps of the arrows, Shift+arrows and the ±10 s buttons with and
    without Shift, and the buttons' words while Shift is held (the user,
    29.12.2026): returns the jumps."""
    page.evaluate(SPY)
    for key in ("ArrowLeft", "ArrowRight", "Shift+ArrowLeft", "Shift+ArrowRight"):
        page.keyboard.press(key)
    page.click(".player [data-do=back]")
    page.click(title_selector)                      # a caret in the text, then Shift+click
    page.click(".player [data-do=back]", modifiers=["Shift"])
    assert page.evaluate("window.getSelection().isCollapsed")   # selects no text (Chromium)
    page.click(".player [data-do=forward]", modifiers=["Shift"])
    assert page.evaluate(LABELS) == LONG
    page.keyboard.down("Shift")
    assert page.evaluate(LABELS) == SHORT_WORDS
    page.keyboard.up("Shift")
    assert page.evaluate(LABELS) == LONG
    # Shift pressed in another window: the first move shows it; leaving the window ends it
    page.evaluate("document.dispatchEvent(new MouseEvent('mousemove', {shiftKey: true}))")
    assert page.evaluate(LABELS) == SHORT_WORDS
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    assert page.evaluate(LABELS) == LONG
    return page.evaluate("window.jumps")


# the handlers the page gives the browser's media controls, kept to be called
MEDIA_HANDLERS = """
window.handlers = {};
if (navigator.mediaSession) navigator.mediaSession.setActionHandler = function (name, f) {
  window.handlers[name] = f;
};
"""


@pytest.mark.browser
def test_shift_steps_three_seconds_and_shift_s_repeats(info, chromium, tmp_path):
    page_path = tmp_path / "Title [TESTVIDEO01].html"
    page_path.write_text(render(info, [("timed", None)]), encoding="utf-8")
    shutil.copy(SHORT, tmp_path / "Title [TESTVIDEO01].webm")
    page = chromium.new_page(viewport={"width": 1280, "height": 800})
    page.add_init_script(MEDIA_HANDLERS)
    page.goto(page_path.as_uri())
    page.click(".fact.play")
    page.wait_for_function("document.querySelector('video').readyState >= 1")
    assert steps_and_labels(page, "h1") == [40, 60, 47, 53, 40, 47, 53]
    page.evaluate("window.jumps = []")
    page.click(".player [data-do=repeat]")
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Shift+S")
    page.evaluate("document.dispatchEvent(new KeyboardEvent('keydown', "   # Caps Lock on
                  "{key: 's', shiftKey: true}))")
    repeat, again, caps = page.evaluate("window.jumps")
    assert repeat == again == caps and repeat not in (47, 53)   # the sentence, as ↺
    page.evaluate("window.jumps = []")
    page.click(".player [data-do=next]")
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Shift+D")
    by_click, by_key = page.evaluate("window.jumps")
    assert by_click == by_key and by_click > 50     # the next sentence, forward
    # the browser's own controls: 10 s, whatever they pass
    page.evaluate("window.jumps = []; window.handlers.seekbackward({action: 'seekbackward'}); "
                  "window.handlers.seekforward({action: 'seekforward'})")
    assert page.evaluate("window.jumps") == [40, 60]
    page.close()


FULL = "document.fullscreenElement && document.fullscreenElement.className"


@pytest.mark.browser
def test_full_screen_shows_the_picture_and_the_sentence(info, chromium, tmp_path):
    """F or a double click (the user, 29.12.2026): the frame around the video
    full screen, the keys still working, the sentence of Subtitles on the
    picture; F again leaves it and puts the lines back under the buttons."""
    page = open_player(chromium, tmp_path, render(info, [("timed", None)]))
    page.click("[data-do=subtitles]")
    page.evaluate("document.activeElement.blur()")
    place = "Array.from(document.querySelector('.player').children).map(e => e.className)"
    before = page.evaluate(place)
    page.keyboard.press("f")
    page.wait_for_function(f"({FULL}) === 'screen'")
    page.wait_for_function("document.querySelector('.screen .now-playing') !== null")
    shown = page.evaluate("""() => Array.from(document.querySelectorAll('.screen .now-playing > *'))
        .filter(e => getComputedStyle(e).display !== 'none').map(e => e.className)""")
    assert set(shown) <= {"line current", "line translation"} and "line current" in shown
    page.evaluate(SPY.replace("document.activeElement.blur();", ""))
    page.keyboard.press("ArrowLeft")                    # the keys keep working
    assert page.evaluate("window.jumps") == [40]
    page.wait_for_function("document.querySelector('.screen').classList.contains('still')",
                           timeout=4000)              # the cursor hides after 2 s
    page.mouse.move(200, 200)
    page.mouse.move(210, 210)
    assert not page.evaluate("document.querySelector('.screen').classList.contains('still')")
    page.keyboard.press("F")
    page.wait_for_function(f"!({FULL})")
    page.wait_for_function("document.querySelector('.screen .now-playing') === null")
    assert page.evaluate(place) == before               # the lines back in their place
    page.dblclick(".player video")
    page.wait_for_function(f"({FULL}) === 'screen'")
    page.keyboard.press("Control+f")                    # Ctrl+F stays the browser's find
    assert page.evaluate(f"({FULL})") == "screen"
    page.close()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1920, 1100, 901])
def test_the_rows_of_buttons_stand_in_columns(info, chromium, tmp_path, width):
    """As in the index's player (the user, 29.12.2026): every button 50 px,
    Play two buttons and the gap between them, so the first row and the
    speeds end together and stand in the same columns; the audio tracks too,
    the original first and as wide; Follow's row as it was. The panel on the
    side never narrower than the rows, so in one line down to 901 px."""
    info[yt2html.VIDEO_KEY] = {"extra_audio": [
        {"audio": "pl", "file": "Title [TESTVIDEO01].pl.auto-dubbed.m4a", "role": "auto-dubbed",
         "size": 16_000_000}]}
    page = open_player(chromium, tmp_path, render(info, [("timed", None)]),
                       {"width": width, "height": 1000})
    assert page.evaluate("getComputedStyle(document.querySelector('.player')).position") == "fixed"
    rows = page.evaluate("""() => ['.player .buttons:not(.speed):not(.follow):not(.audio) button',
        '.player .speed button', '.player .buttons.audio button', '.player .buttons.follow button']
        .map(s => [...document.querySelectorAll(s)].map(b => {
            const r = b.getBoundingClientRect(); return [r.left, r.right, r.top]; }))""")
    main, speeds, audio, follow = rows
    assert len(main) == 7 and len(speeds) == 8
    assert len({top for _, _, top in main + speeds}) == 2              # one line each
    assert {round(right - left) for left, right, _ in speeds + audio} == {50}
    play = main[3]
    assert [left for left, _, _ in main] == [speeds[i][0] for i in (0, 1, 2, 3, 5, 6, 7)]
    assert play[1] == speeds[4][1] and main[-1][1] == speeds[-1][1]   # Play over two
    assert [left for left, _, _ in audio] == [speeds[i][0] for i in range(len(audio))]
    assert [round(right - left) for left, right, _ in follow] == [108, 108, 108]
    assert [(left, right) for left, right, _ in follow] == [               # two columns each
        (speeds[i][0], speeds[i + 1][1]) for i in (0, 2, 4)]
    page.close()


@pytest.mark.browser
def test_two_languages_end_the_follow_row_with_the_others(info, chromium, tmp_path):
    """Follow, Chapters, Subtitles two columns each, every language one (the
    user, 29.12.2026): with two languages the row ends with the speeds, the
    next ones follow with the same gap; the longest labels fit."""
    transcript = info[yt2html.TRANSCRIPT_KEY]
    for code in ("de", "fr"):
        transcript["translations"][code] = {"language": code, "cues": transcript["cues"]}
    page = open_player(chromium, tmp_path, render(info, [("timed", None), ("dual", "pl"),
                                                          ("dual", "de"), ("dual", "fr")]),
                       {"width": 1920, "height": 1000})
    page.click("[data-do=follow]")
    for _ in range(3):
        page.click("[data-do=subtitles]")              # Subtitles with two dots
    rows = page.evaluate("""() => ['.player .speed button', '.player .buttons.follow button']
        .map(s => [...document.querySelectorAll(s)].map(b => {
            const r = b.getBoundingClientRect();
            return [r.left, r.right, r.top, b.scrollWidth > b.clientWidth]; }))""")
    speeds, follow = rows
    langs = follow[3:]
    assert len(langs) == 3
    assert [(l, r) for l, r, _, _ in langs[:2]] == [(speeds[6][0], speeds[6][1]),
                                                   (speeds[7][0], speeds[7][1])]
    assert langs[2][0] == langs[1][1] + 8
    assert not any(over for *_, over in follow)                     # every label fits
    page.close()


@pytest.mark.browser
def test_the_buttons_stay_put_when_the_sentences_show(info, chromium, tmp_path):
    """The extra audio tracks' row comes before the sentences: Subtitles and
    Chapters show under the last row of buttons and move none of them."""
    info[yt2html.VIDEO_KEY] = {"extra_audio": [
        {"audio": "pl", "file": "Title [TESTVIDEO01].pl.auto-dubbed.m4a", "role": "auto-dubbed",
         "size": 16_000_000}]}
    page = open_player(chromium, tmp_path, render(info, [("timed", None)]))
    rows = ("Array.from(document.querySelectorAll('.player .buttons'))"
            ".map(r => [r.className, r.getBoundingClientRect().top])")
    before = page.evaluate(rows)
    assert [name for name, _ in before] == ["buttons", "buttons speed", "buttons follow", "buttons audio"]
    for _ in range(3):                             # the sentence with two lines around it
        page.click("[data-do=subtitles]")
    page.click("[data-do=chapters]")
    assert page.inner_text(".now-playing .current") == "Hello and welcome"
    assert page.evaluate(rows) == before
    last, box = page.locator(".buttons.audio").bounding_box(), page.locator(".now-playing").bounding_box()
    assert box["y"] >= last["y"] + last["height"]
    page.close()


@pytest.mark.browser
def test_follow_survives_a_short_scroll_and_ends_with_a_long_one(info, chromium, tmp_path):
    """A short scroll (under 1 s) that leaves the marked sentence in view keeps
    Follow: the mark moves on, the page does not, and 0.5 s after the scroll
    the page goes back to the sentence. A longer scroll, or one that takes the
    sentence out of view, ends Follow and the page stays."""
    info[yt2html.TRANSCRIPT_KEY]["cues"] = (
        [{"start": 0.0, "text": "The first sentence"}, {"start": 1.0, "text": "The second sentence"}]
        + [{"start": 10.0 + i, "text": f"Sentence {i}"} for i in range(300)])
    page = open_player(chromium, tmp_path, render(info, [("timed", None)]))
    page.evaluate("(v => { v.pause(); v.currentTime = 0; })(document.querySelector('video'))")
    pressed = "document.querySelector('[data-do=follow]').getAttribute('aria-pressed')"
    centred = ("(() => { const r = document.querySelector('.transcript .now').getBoundingClientRect();"
               " return Math.abs(r.top + r.height / 2 - innerHeight / 2) < 5; })()")
    page.click("[data-do=follow]")
    page.wait_for_timeout(1700)                    # Follow's own scroll is over
    assert page.evaluate(centred) and "first" in page.inner_text(".transcript .now")
    page.mouse.move(900, 400)
    # short, the sentence still in view; meanwhile the next sentence is marked
    page.mouse.wheel(0, 150)
    page.wait_for_timeout(250)
    scrolled = page.evaluate("scrollY")
    page.evaluate("document.querySelector('video').currentTime = 1.2")
    page.wait_for_function("document.querySelector('.transcript .now').textContent.includes('second')")
    page.wait_for_timeout(100)
    assert page.evaluate("scrollY") == scrolled    # the mark moved, the page did not
    page.wait_for_timeout(1600)                    # 0.5 s, then the smooth way back
    assert page.evaluate(pressed) == "true" and page.evaluate(centred)
    # long (about 1.4 s, pauses under 0.5 s), the sentence in view all the time
    for _ in range(8):
        page.mouse.wheel(0, 25)
        page.wait_for_timeout(200)
    page.wait_for_timeout(900)
    assert page.evaluate(pressed) == "false"
    left = page.evaluate("scrollY")
    page.wait_for_timeout(700)
    assert page.evaluate("scrollY") == left        # the page stays where it was left
    # short, but out of view
    page.click("[data-do=follow]")
    page.wait_for_timeout(1700)
    page.mouse.wheel(0, 3000)
    page.wait_for_timeout(1200)
    assert page.evaluate(pressed) == "false"
    left = page.evaluate("scrollY")
    page.wait_for_timeout(700)
    assert page.evaluate("scrollY") == left
    # short, out of view upwards (the sentence below the window)
    page.click("[data-do=follow]")
    page.wait_for_timeout(1700)
    page.mouse.wheel(0, -1500)
    page.wait_for_timeout(1200)
    assert page.evaluate(pressed) == "false"
    page.close()


@pytest.mark.browser
def test_follow_s_own_long_scroll_is_not_scrolling_by_hand(info, chromium, tmp_path):
    """Follow's own smooth scroll to a sentence far down the page does not
    count as scrolling by hand, however long it takes: Follow stays on."""
    info[yt2html.TRANSCRIPT_KEY]["cues"] = [{"start": i / 1000, "text": f"Sentence {i}"} for i in range(1000)]
    page = open_player(chromium, tmp_path, render(info, [("timed", None)]))
    page.evaluate("document.querySelector('video').currentTime = 1.4")   # the last sentence
    page.click("[data-do=follow]")
    page.wait_for_timeout(2500)
    assert page.evaluate("document.querySelector('[data-do=follow]').getAttribute('aria-pressed')") == "true"
    page.close()


@pytest.mark.browser
def test_a_dub_s_own_subtitles_follow_its_audio(info, chromium, tmp_path):
    """While a dub plays whose speech has automatic subtitles on the page, the
    sentences under the video and ↺ are its own (its timed transcript before
    its plain one), the translations (lines of the original) are off, and
    Follow on at the switch goes to its transcript, and back to the one
    followed before when the original plays again. A dub without them, or
    with the author's subtitles only, keeps the original's (the user,
    29.11.2026)."""
    auto = lambda code, *texts: {"language": code, "name": code, "kind": "auto-generated",
                                 "cues": [{"start": i / 10, "text": x} for i, x in enumerate(texts)]}
    info[yt2html.TRANSCRIPT_KEY]["tracks"] = {
        "de.auto-generated": auto("de", "Hallo", "Weiter geht's"),
        "it.auto-generated": auto("it", "Ciao"),
        "fr.author": {"language": "fr", "name": "French", "kind": "author",
                      "cues": [{"start": 0.0, "text": "Bonjour"}]}}
    codes = ("de-DE", "es-US", "fr-FR", "it")
    info[yt2html.VIDEO_KEY] = {"extra_audio": [
        {"audio": code, "file": f"Title [TESTVIDEO01].{code}.auto-dubbed.m4a", "role": "auto-dubbed",
         "size": 1} for code in codes]}
    for code in codes:
        shutil.copy(SHORT, tmp_path / f"Title [TESTVIDEO01].{code}.auto-dubbed.m4a")
    # Follow's transcripts: 1 original, 2 pl, 3 de timed, 4 de plain, 5 it, 6 fr (author)
    html = render(info, [("timed", None), ("dual", "pl"), ("timed", "de.auto-generated"),
                         ("plain", "de.auto-generated"), ("timed", "it.auto-generated"),
                         ("timed", "fr.author")])
    assert html.count(' data-dub data-columns="track">') == 3                           # only the dubs' own speech
    page = open_player(chromium, tmp_path, html)
    page.evaluate("(v => { v.pause(); v.currentTime = 0; })(document.querySelector('video'))")
    current = lambda: page.inner_text(".now-playing .current")
    translation = lambda: page.inner_text(".now-playing .translation")
    follow = lambda: page.inner_text("[data-do=follow]")
    audio = lambda code: page.click(f'[data-audio][data-lang="{code}"]')
    pl = page.locator(".langs .lang")
    page.click("[data-do=subtitles]")
    pl.click()
    page.click("[data-do=follow]")
    assert (current(), translation(), follow()) == ("Hello and welcome", "pl: hello", "Follow 1/6")
    # the German dub: its sentences, no translation, Follow on its timed transcript
    audio("de-DE")
    assert (current(), translation(), follow()) == ("Hallo", "", "Follow 3/6")
    assert pl.is_disabled() and "Hallo" in page.inner_text("section[data-dub] .now")
    for _ in range(4):                                  # Subtitles round again: still off
        page.click("[data-do=subtitles]")
    assert pl.is_disabled() and current() == "Hallo"
    # ↺ goes by the dub's sentences: 1.3 s into "Weiter geht's", its start
    page.evaluate("document.querySelector('video').currentTime = 1.4")
    page.wait_for_function("document.querySelector('.now-playing .current').textContent.includes('Weiter')")
    page.click("[data-do=repeat]")
    assert abs(page.evaluate("document.querySelector('video').currentTime") - 0.1) < 0.02
    # another dub with its own subtitles, then the original: Follow back to the first one
    audio("it")
    assert (current(), follow()) == ("Ciao", "Follow 5/6")
    page.click('[data-audio=""]')
    assert (current(), translation(), follow()) == ("Hello and welcome", "", "Follow 1/6")
    assert not pl.is_disabled()             # the translation was turned off with Subtitles
    # Spanish, no subtitles of its own; French, the author's: the original's
    audio("es-US")
    assert follow() == "Follow 1/6" and not pl.is_disabled()
    pl.click()
    assert translation() == "pl: hello"
    audio("fr-FR")
    assert (translation(), follow()) == ("pl: hello", "Follow 1/6")
    # pressed to another transcript while the dub plays, then the original
    audio("de-DE")
    page.click("[data-do=follow]")
    assert follow() == "Follow 4/6"
    page.click('[data-audio=""]')
    assert follow() == "Follow 1/6"
    # Follow off at the switch stays off
    for _ in range(6):
        page.click("[data-do=follow]")
    assert page.evaluate("document.querySelector('[data-do=follow]').getAttribute('aria-pressed')") == "false"
    audio("de-DE")
    assert current() == "Weiter geht's" and follow() == "Follow"   # at 0.1 s since ↺
    # turned on while the dub plays: its transcript, as at a switch; then the original
    page.click("[data-do=follow]")
    assert follow() == "Follow 3/6"
    page.click('[data-audio=""]')
    assert follow() == "Follow 1/6"
    # followed last: pl (Follow ended by scrolling, which keeps it); on during the dub, back to pl
    page.click("[data-do=follow]")
    assert follow() == "Follow 2/6"
    page.wait_for_timeout(1700)
    page.mouse.move(900, 400)
    page.mouse.wheel(0, 3000)
    page.wait_for_timeout(1200)
    assert follow() == "Follow"
    audio("de-DE")
    page.click("[data-do=follow]")
    assert follow() == "Follow 3/6"
    page.click("[data-do=follow]")                 # on to the next while the dub plays
    assert follow() == "Follow 4/6"
    page.click('[data-audio=""]')
    assert follow() == "Follow 2/6"
    # the original playing: Follow starts where it did before
    for _ in range(5):
        page.click("[data-do=follow]")
    page.click("[data-do=follow]")
    assert follow() == "Follow 1/6"

    def scroll_off():
        page.wait_for_timeout(1700)
        page.mouse.wheel(0, -3000 if page.evaluate("scrollY") > 3000 else 3000)
        page.wait_for_timeout(1200)
        assert follow() == "Follow"
    # switched with Follow on, ended by scrolling, on again during the dub: back to pl
    page.click("[data-do=follow]")
    audio("de-DE")
    assert follow() == "Follow 3/6"
    scroll_off()
    page.click("[data-do=follow]")
    assert follow() == "Follow 3/6"
    page.click('[data-audio=""]')
    assert follow() == "Follow 2/6"
    # followed last a dub's transcript, on during the dub: back to the original's
    page.click("[data-do=follow]")
    assert follow() == "Follow 3/6"                # the original plays: by pressing
    scroll_off()
    audio("de-DE")
    page.click("[data-do=follow]")
    page.click('[data-audio=""]')
    assert follow() == "Follow 1/6"
    page.close()


@pytest.mark.browser
def test_follow_after_a_round_during_a_dub_starts_with_the_first(info, chromium, tmp_path):
    """The user, 06.12.2026: turned on while a dub with its own subtitles
    plays, Follow starts with the dub's transcript (29.11.2026) and goes on to
    the last, then off; pressed again it starts with the first, as on the
    original, so every transcript can be reached. A new switch of the audio
    starts with the dub's transcript again."""
    info[yt2html.TRANSCRIPT_KEY]["tracks"] = {"de.auto-generated": {
        "language": "de", "name": "de", "kind": "auto-generated",
        "cues": [{"start": 0.0, "text": "Hallo"}]}}
    info[yt2html.VIDEO_KEY] = {"extra_audio": [
        {"audio": "de-DE", "file": "Title [TESTVIDEO01].de-DE.auto-dubbed.m4a",
         "role": "auto-dubbed", "size": 1}]}
    shutil.copy(SHORT, tmp_path / "Title [TESTVIDEO01].de-DE.auto-dubbed.m4a")
    html = render(info, [("plain", None), ("timed", "de.auto-generated"), ("dual", "pl")])
    page = open_player(chromium, tmp_path, html)
    page.evaluate("(v => { v.pause(); v.currentTime = 0; })(document.querySelector('video'))")
    follow = lambda: page.inner_text("[data-do=follow]")

    def presses(*expected):
        for text in expected:
            page.click("[data-do=follow]")
            assert follow() == text
    presses("Follow 1/3", "Follow 2/3", "Follow 3/3", "Follow")      # the original
    page.click('[data-audio][data-lang="de-DE"]')
    presses("Follow 2/3", "Follow 3/3", "Follow",                    # the dub's first
            "Follow 1/3", "Follow 2/3", "Follow 3/3", "Follow", "Follow 1/3")   # then as usual
    presses("Follow 2/3", "Follow 3/3", "Follow")
    page.click('[data-audio=""]')
    page.click('[data-audio][data-lang="de-DE"]')                    # switched again
    presses("Follow 2/3")
    # switched with Follow on: on the dub's, after the last from the first too
    presses("Follow 3/3", "Follow")
    page.click('[data-audio=""]')
    presses("Follow 1/3")
    page.click('[data-audio][data-lang="de-DE"]')
    assert follow() == "Follow 2/3"
    presses("Follow 3/3", "Follow", "Follow 1/3")
    page.close()


# Review B4, B5, D3, E3 (07.12.2026) --------------------------------------------------------

def test_the_original_of_the_other_kind_is_named(info):
    """timed:en.auto-generated when the original is the author's captions:
    shown is the author's, named as for dual (review B4)."""
    transcript = info[yt2html.TRANSCRIPT_KEY]
    transcript["kind"] = "manual"
    versions, notes, _ = yt2html.resolve_versions([("timed", "en.auto-generated")], transcript)
    assert versions == [("timed", None)]
    assert notes == [f"timed:en.auto-generated: the original is {transcript['name']} (author); "
                     "shown as timed"]
    assert yt2html.resolve_versions([("timed", "en.author")], transcript)[1] == []
    transcript["kind"] = "auto"
    assert yt2html.resolve_versions([("plain", "en.auto-generated")], transcript)[1] == []
    assert yt2html.resolve_versions([("plain", "en.author")], transcript)[1] == [
        f"plain:en.author: the original is {transcript['name']} (auto-generated); shown as plain"]


def test_a_dual_without_its_translation_is_the_original_as_timed(info):
    """dual:pl refused: dual:pl is the original beside pl, so the original
    stays as timed, with a note, and the Transcript row says why (the
    user, 09.12.2026: case 4; review B5's "the original shown instead" is
    gone); with timed asked too, once."""
    transcript = info[yt2html.TRANSCRIPT_KEY]
    transcript.get("translations", {}).pop("pl", None)
    info[yt2html.NOT_SAVED_KEY] = {"transcript pl": {"reason": "YouTube refused it", "again": False}}
    html = render(info, [("dual", "pl")])
    assert sections(html) == [("transcript with-timestamps original", ' data-columns="original"')]
    assert row(html, "Transcript") == ("Original: English, auto-generated (×1); "
                                       "pl, auto-translated: not available (YouTube refused it)")
    assert sections(render(info, [("dual", "pl"), ("timed", None)])) == [
        ("transcript with-timestamps original", ' data-columns="original"')]
    # a plain or timed version not there: nothing, not even the original
    assert sections(render(info, [("timed", "pl")])) == []


def test_a_dual_needs_no_hidden_copy(info):
    """The player takes the original from a dual's first column (review E3)."""
    assert sections(render(info, [("dual", "pl")])) == [("transcript bilingual", ' data-columns="original pl"')]
    assert sections(render(info, [("plain", "pl")]))[-1] == ("transcript with-timestamps original",
                                                             ' hidden data-columns="original"')


def test_a_note_of_the_translation_is_not_one_of_subtitles(info):
    """plain:pl.author missing, the Polish translation refused: the refusal is
    not the author's subtitles' reason (review D3)."""
    info[yt2html.NOT_SAVED_KEY] = {"transcript pl": {"reason": "YouTube refused it", "again": False}}
    text = row(render(info, [("plain", None), ("plain", "pl.author")]), "Transcript")
    assert "pl, by the author: not available (not in the saved data)" in text
    assert "refused" not in text
    info[yt2html.TRANSCRIPT_KEY].get("translations", {}).pop("pl", None)
    assert "pl, auto-translated: not available (YouTube refused it)" in row(
        render(info, [("plain", None), ("plain", "pl")]), "Transcript")


def test_resolve_versions_edges(info):
    transcript = info[yt2html.TRANSCRIPT_KEY]
    assert yt2html.resolve_versions([("srt", None)], transcript) == ([], [], [])   # nothing asked
    assert yt2html.resolve_versions([("dual", "fi")], transcript)[0] == [("timed", None)]


def test_ovr_names_an_own_translation_into_the_new_language(capsys, info):
    transcript = info[yt2html.TRANSCRIPT_KEY]
    cues = [{"start": c["start"], "text": "x"} for c in transcript["cues"]]
    yt2html.drop_own_versions(transcript, {transcript["language"]: {"cues": cues}}, None, None)
    assert (f"your own versions are dropped: {transcript['language']} (does not fit: the "
            "transcript is now in that language)") in capsys.readouterr().out
    yt2html.drop_own_versions(transcript, {}, None, None)
    assert capsys.readouterr().out == ""                         # nothing own: nothing said


def test_a_translation_s_note_for_its_translated_version(info):
    info[yt2html.TRANSCRIPT_KEY].get("translations", {}).pop("pl", None)
    info[yt2html.NOT_SAVED_KEY] = {"transcript pl": {"reason": "YouTube refused it", "again": False}}
    assert "pl, auto-translated: not available (YouTube refused it)" in row(
        render(info, [("plain", None), ("plain", "pl.translated")]), "Transcript")


# The player reads what each column holds (data-columns; the user, 13.12.2026,
# before pairs in dual): the press sequences of cases A-F agreed with him. -----

def columns_page(info, tmp_path, sections_html):
    """The page of the info with its transcript sections replaced by these."""
    html = render(info, [("timed", "pl")])
    start = html.index('<section class="transcript')
    end = html.index("</section>", html.rindex('<section class="transcript')) + len("</section>")
    path = tmp_path / "Title [TESTVIDEO01].html"
    path.write_text(html[:start] + "".join(sections_html) + html[end:], encoding="utf-8")
    shutil.copy(SHORT, tmp_path / "Title [TESTVIDEO01].webm")
    return path


def pair(info, left_prefix, right_prefix, columns):
    """A dual section whose columns are the original's lines with these
    prefixes, saying they hold `columns`."""
    cues = info[yt2html.TRANSCRIPT_KEY]["cues"]
    left = {"cues": [{"start": c["start"], "text": f"{left_prefix}{c['text']}"} for c in cues]}
    right = {"language": "x", "cues": [{"start": c["start"], "text": f"{right_prefix}{c['text']}"}
                                       for c in cues]}
    html = yt2html.render_bilingual_transcript(left, right, [], "TESTVIDEO01")
    return re.sub(r'data-columns="[^"]*"', f'data-columns="{columns}"', html, count=1)


def single(info, prefix, columns, hidden=False):
    cues = info[yt2html.TRANSCRIPT_KEY]["cues"]
    html = yt2html.render_transcript(
        {"cues": [{"start": c["start"], "text": f"{prefix}{c['text']}"} for c in cues]},
        [], "TESTVIDEO01", True, hidden=hidden)
    return re.sub(r'data-columns="[^"]*"', f'data-columns="{columns}"', html, count=1)


@pytest.mark.browser
def test_the_columns_say_what_feeds_the_lines_and_the_buttons(info, chromium, tmp_path):
    first = info[yt2html.TRANSCRIPT_KEY]["cues"][0]["text"]
    cases = {
        # B: dual:de+pl alone (the original hidden, as the carrier)
        "B": ([pair(info, "de: ", "pl: ", "de pl"), single(info, "", "original", hidden=True)],
              ["de", "pl"], [("de", f"de: {first}"), ("de", ""), ("pl", f"pl: {first}"),
                             ("de", f"de: {first}")]),
        # C: dual:pl.own+pl.translated: one language, two versions from one card
        "C": ([pair(info, "own: ", "pl: ", "pl+own pl"), single(info, "", "original", hidden=True)],
              ["pl1"], [("pl1", f"own: {first}"), ("pl", f"pl: {first}"), ("pl", f"own: {first}")]),
        # D: dual:en.auto-generated+en.fixed: under the video the right column, no buttons
        "D": ([pair(info, "yt: ", "", "youtube original")], [], []),
        # E: timed:en.auto-generated with corrections: the corrected original hidden
        "E": ([single(info, "yt: ", "youtube"), single(info, "", "original", hidden=True)], [], []),
        # F: dual:de.author+pl: the author's lines have no button
        "F": ([pair(info, "author: ", "pl: ", "track pl"), single(info, "", "original", hidden=True)],
              ["pl"], [("pl", f"pl: {first}")]),
    }
    for name, (sections_html, buttons, presses) in cases.items():
        page = chromium.new_page()
        try:
            page.goto(columns_page(info, tmp_path, sections_html).as_uri())
            page.click(".fact.play")
            page.wait_for_function("document.querySelector('video').readyState >= 1")
            page.evaluate("document.querySelector('video').pause()")
            page.click("[data-do=subtitles]")
            assert page.locator(".langs .lang").all_inner_texts() == buttons, name
            # the line under the video: always the original (with corrections)
            assert page.inner_text(".now-playing .current") == first, name
            for button, shown in presses:
                page.locator(".langs .lang").filter(has_text=re.compile("^" + button)).click()
                assert page.inner_text(".now-playing .translation") == shown, (name, button)
        finally:
            page.close()


# Any two versions side by side: dual:LEFT+RIGHT (the user, 08-09.12.2026;
# step 5b, 13.12.2026) ------------------------------------------------------------

def with_pairs(info, fixes=False):
    """The fixture's transcript with German too (YouTube's), Polish of one's
    own beside YouTube's, the author's German subtitles at other times and
    the author's French at the same ones; with one's own corrections."""
    transcript = info[yt2html.TRANSCRIPT_KEY]
    cues = transcript["cues"]
    transcript["translations"]["de"] = {"language": "de", "name": "German",
                                        "cues": [{"start": c["start"], "text": "de: " + c["text"]}
                                                 for c in cues]}
    with_own(info)
    transcript["tracks"] = {
        "de.author": {"language": "de", "name": "German", "kind": "author",
                      "cues": [{"start": 0.5, "text": "Hallo"}]},
        "fr.author": {"language": "fr", "name": "French", "kind": "author",
                      "cues": [{"start": c["start"], "text": "fr: " + c["text"]} for c in cues]}}
    if fixes:
        transcript["fixed"] = {"file": "Title [TESTVIDEO01].en.fixed.srt", "date": "2026-11-25",
                               "cues": [{"start": c["start"], "text": "fixed: " + c["text"]}
                                        for c in cues]}
    return transcript


def test_each_title_in_the_words_of_the_transcript_row(info):
    """Each section's title is its source in the words of the Transcript row
    (the user, 16 and 19.12.2026): the original's kind, "fixed" for one's own
    corrections (without it, YouTube's text), and always the version, "plain"
    or "timestamps"; the two sides of dual joined with " + "."""
    with_pairs(info, fixes=True)
    info[yt2html.TRANSCRIPT_KEY]["kind"] = "author"
    html = render(info, [("plain", None), ("timed", None), ("timed", "en.author"),
                         ("plain", "fr.author"), ("timed", "fr.author"), ("timed", "de.author"),
                         ("plain", "pl"), ("dual", "pl.own+pl.translated")])
    assert titles(html) == [
        "English, by the author, fixed, plain", "English, by the author, fixed, timestamps",
        "English, by the author, timestamps", "French, by the author, plain",
        "French, by the author, timestamps", "German, by the author, timestamps",
        "Polish, own translation, plain", "Polish, own translation + Polish, auto-translated"]
    assert row(html, "Transcript").startswith(
        "Original: English, by the author, fixed (25.11.2026, ×2); "
        "English, by the author (×1); ")


def test_the_titles_of_translations_and_of_the_hidden_original(info):
    # a translation the data do not name: the name of its language, as in the row
    info[yt2html.TRANSLATIONS_KEY] = {"fr": "French"}
    transcript = info[yt2html.TRANSCRIPT_KEY]
    transcript["translations"]["fr"] = {"language": "fr", "cues": [
        {"start": c["start"], "text": "fr: " + c["text"]} for c in transcript["cues"]]}
    html = render(info, [("plain", "fr"), ("timed", "fr"), ("timed", "pl")])
    assert titles(html) == ["French, auto-translated, plain", "French, auto-translated, timestamps",
                            "Polish, auto-translated, timestamps"]
    assert row(html, "Transcript") == ("Original: English, auto-generated (not shown); "
                                       "French, auto-translated (×2); Polish, auto-translated (×1)")
    # the original under the video: its own title, out of sight
    assert re.search(r'<section class="transcript with-timestamps original" hidden[^>]*><h2>'
                     r'Transcript <span class="source">English, auto-generated, timestamps</span>'
                     r'</h2>', html)


def toc(html):
    """Each shown section's table of contents: (its id, [(title, link or
    None for the bold one)])."""
    found = []
    for attrs, nav in re.findall(r'<section class="transcript[^"]*"([^>]*)><h2>Transcript</h2>'
                                 r'<nav class="toc">(.*?)</nav>', html):
        items = [(m[1] or m[2], m[0] or None)
                 for m in re.findall(r'<a href="#([^"]+)">([^<]*)</a>|<b>([^<]*)</b>', nav)]
        found.append((re.search(r' id="([^"]+)"', attrs).group(1), items))
    return found


def test_toc_lists_every_section_under_each_heading(info):
    """--transcript toc (the user, 16.12.2026): under each heading the titles
    of all sections, separated by middle dots, the others links to them, its
    own bold; no title beside the heading; the hidden original not listed."""
    with_own(info)
    html = render(info, [("dual", "pl"), ("timed", "pl.translated"), ("plain", "pl.own"),
                         ("toc", None)])
    names = ["English, auto-generated + Polish, own translation",
             "Polish, auto-translated, timestamps", "Polish, own translation, plain"]
    assert toc(html) == [(f"transcript-{i + 1}",
                          [(name, None if j == i else f"transcript-{j + 1}")
                           for j, name in enumerate(names)]) for i in range(3)]
    assert html.count('<span class="sep">\u00b7</span>') == 6 and titles(html) == []
    assert html.count('id="transcript-') == 3 and '<a href="#transcript-' in html
    # the hidden original (here: dual's left column is it, so a plain:pl page)
    html = render(info, [("plain", "pl.own"), ("timed", "pl.translated"), ("toc", None)])
    assert [entry[0] for entry in toc(html)] == ["transcript-1", "transcript-2"]
    assert re.search(r'<section class="transcript with-timestamps original" hidden[^>]*><h2>'
                     r'Transcript <span class="source">English, auto-generated, timestamps</span>'
                     r'</h2>', html)
    # in the Command row as asked
    assert re.search(r'<code class="command">(.*?)</code>', html).group(1).endswith(
        "--transcript timed:pl.translated,toc")


def test_toc_with_one_section_is_its_title(info):
    for spec in ([("plain", None), ("toc", None)], [("timed", "pl"), ("toc", None)]):
        html = render(info, spec)
        assert toc(html) == [] and 'class="toc"' not in html and 'id="transcript-' not in html
        assert len(titles(html)) == 1


def test_toc_comes_before_the_note_on_an_uncertain_original(info):
    from test_transcript import without_audio_tracks
    info.update(without_audio_tracks())
    info[yt2html.TRANSCRIPT_KEY]["original"] = True
    html = render(info, [("plain", None), ("timed", None), ("toc", None)])
    assert html.count("note uncertain") == 1
    assert re.search(r'id="transcript-1"[^>]*><h2>Transcript</h2><nav class="toc">.*?</nav>'
                     r'<div class="note uncertain"', html)


@pytest.mark.browser
def test_toc_in_the_browser(info, chromium, tmp_path):
    """The table of contents: 8 px to the first chapter as beside a title
    (the user, 30.11.2026), a click goes to the section, each title whole on
    a line on a computer and one per line on a phone; with the player open
    on a narrow screen, the section starts below the player."""
    with_own(info)
    html = render(info, [("plain", None), ("timed", None), ("dual", "pl"),
                         ("timed", "pl.translated"), ("toc", None)])
    path = tmp_path / "page.html"
    path.write_text(html, encoding="utf-8")
    for width in (700, 360):
        page = chromium.new_page(viewport={"width": width, "height": 600})
        page.goto(path.as_uri())
        shape = page.evaluate("""() => [...document.querySelectorAll('section.transcript')]
            .filter(s => !s.hidden).map(s => {
              const nav = s.querySelector('.toc'), h3 = s.querySelector('h3');
              return {gap: h3.getBoundingClientRect().top - nav.getBoundingClientRect().bottom,
                      lines: [...nav.querySelectorAll('a,b')].map(e => e.getClientRects().length),
                      tops: new Set([...nav.querySelectorAll('a,b')]
                                    .map(e => e.getBoundingClientRect().top)).size,
                      full: [...nav.querySelectorAll('a,b')].every(e =>
                          e.getBoundingClientRect().width === nav.getBoundingClientRect().width)}; })""")
        assert [card["gap"] for card in shape] == [8, 8, 8, 8]
        if width == 700:    # whole titles, the list over two lines
            assert all(lines == [1, 1, 1, 1] for lines in (c["lines"] for c in shape))
            assert {c["tops"] for c in shape} == {2}
        else:               # one per line, the whole width to tap
            assert {c["tops"] for c in shape} == {4} and all(c["full"] for c in shape)
            assert page.is_hidden(".toc .sep")
        page.click("#transcript-1 .toc a[href='#transcript-4']")
        assert page.evaluate("location.hash") == "#transcript-4"
        assert abs(page.evaluate(
            "document.getElementById('transcript-4').getBoundingClientRect().top")) < 1
        page.close()
    page = open_player(chromium, tmp_path, html, {"width": 360, "height": 700})
    page.click("#transcript-1 .toc a[href='#transcript-3']")
    top, player = page.evaluate("""() => [document.getElementById('transcript-3')
        .getBoundingClientRect().top, document.querySelector('.player').getBoundingClientRect().bottom]""")
    assert player > 100 and abs(top - player) < 1
    page.close()


@pytest.mark.parametrize("value, expected", [
    ("dual:de+pl", [("dual", "de+pl")]),
    ("dual:DE.author+pl.own", [("dual", "de.author+pl.own")]),
    ("dual:pl+de,dual:de+pl", [("dual", "pl+de"), ("dual", "de+pl")]),   # swapped: two cards
    ("timed:en.fixed,dual:en.auto-generated+en.fixed",
     [("timed", "en.fixed"), ("dual", "en.auto-generated+en.fixed")]),
])
def test_pairs_in_the_spec(value, expected):
    assert yt2html.transcript_spec(value) == expected


@pytest.mark.parametrize("value, message", [
    ("dual:+pl", "'dual:+pl': a version on each side of the +"),
    ("dual:de+", "'dual:de+': a version on each side of the +"),
    ("dual:de+pl+fr", "'dual:de+pl+fr': dual shows two versions, not 3"),
    ("dual:pl+PL", "'dual:pl+pl': the same version on both sides; timed:pl shows it once"),
    ("timed:de+pl", "'timed:de+pl': only dual shows two versions side by side"),
    ("dual:de+pl,dual:DE+pl", "'dual:de+pl' is given more than once"),
    ("dual:de+pl.dubbed", "the kind after the code is one of"),
])
def test_pair_errors_only_what_the_words_show(value, message):
    import argparse
    with pytest.raises(argparse.ArgumentTypeError, match=re.escape(message)):
        yt2html.transcript_spec(value)


def test_the_row_names_each_transcript_once(info, tmp_path):
    """About this copy, Transcript (the user, 16.12.2026): the transcripts, not
    the sections; the original first with how many sections show it (×N);
    one asked for in dual but not shown, its lines differing; srt when its
    file is next to the page, whoever made it."""
    transcript = with_pairs(info)
    text = lambda spec, **kw: row(yt2html.render_page(info, None, {}, dt.date(2026, 11, 5),
                                                      transcript_spec=spec, **kw), "Transcript")
    assert text([("dual", "de"), ("dual", "pl"), ("timed", None), ("dual", "de.author")]) == (
        "Original: English, auto-generated (×3); German, auto-translated (×1); Polish, own "
        "translation (×1); German, by the author: not shown (lines differ from the original)")
    assert text([("dual", "de.author+pl")]) == (
        "Original: English, auto-generated (not shown); German, by the author (×1); Polish, own "
        "translation: not shown (lines differ from German, by the author)")
    # shown in another section: not "not shown"; asked for twice and missing: once
    assert text([("dual", "de.author"), ("timed", "de.author")]) == (
        "Original: English, auto-generated (×1); German, by the author (×1)")
    assert text([("timed", "fi"), ("dual", "fi")]) == (
        "Original: English, auto-generated (×1); fi, auto-translated: not available "
        "(not in the saved data)")
    # srt: the original's written now, one's own translation's .own.srt found beside
    assert text([("dual", "pl"), ("srt", None)]) == (
        "Original: English, auto-generated (srt, ×1); Polish, own translation (×1)")
    (tmp_path / "Title [TESTVIDEO01].pl.own.srt").write_text("x", encoding="utf-8")
    assert text([("dual", "pl"), ("srt", None)], srt_folder=tmp_path) == (
        "Original: English, auto-generated (srt, ×1); Polish, own translation (srt, ×1)")
    assert text([("dual", "pl")], srt_folder=tmp_path) == (
        "Original: English, auto-generated (×1); Polish, own translation (srt, ×1)")
    # the SRT file of each: the original with corrections is the file they came from
    assert yt2html.srt_suffix(transcript, None) == ".en.auto-generated.srt"
    transcript["fixed"] = {"cues": [{"start": 0, "text": "x"}]}
    assert yt2html.srt_suffix(transcript, None) == ".en.fixed.srt"
    assert yt2html.srt_suffix(transcript, yt2html.ORIGINAL_YOUTUBE) == ".en.auto-generated.srt"
    assert yt2html.srt_suffix(transcript, "de.author") == ".de.author.srt"
    assert yt2html.srt_suffix(transcript, "de") == ".de.translated.srt"
    # an HTTP error by its code alone, with the day of a refusal
    entry = {"reason": "YouTube refused to send it (HTTP Error 429: Too Many Requests)",
             "date": "2026-12-16", "again": True}
    assert yt2html.short_gap(entry) == "HTTP 429, 16.12.2026"
    assert yt2html.short_gap({**entry, "reason": "YouTube refused it"}) == "YouTube refused it, 16.12.2026"


def test_the_six_cases_of_a_pair(info):
    transcript = with_pairs(info)
    resolve = lambda *spec: yt2html.resolve_versions(list(spec), transcript)
    # (1) both there, the same lines: dual; swapped columns are another card
    assert resolve(("dual", "de+pl"), ("dual", "pl+de"))[0] == [
        ("dual", ("de", "pl.own")), ("dual", ("pl.own", "de"))]
    assert resolve(("dual", "pl.own+pl.translated"))[0] == [("dual", ("pl.own", "pl"))]
    assert resolve(("dual", "fr.author+pl"))[0] == [("dual", ("fr.author", "pl.own"))]
    # (2) lines at other times: the left as timed
    assert resolve(("dual", "de.author+pl")) == (
        [("timed", "de.author")], ["dual:de.author+pl: their lines do not match; shown as "
                                   "timed:de.author"], [])
    # (3) both the same source: timed
    transcript["own"].clear()
    assert resolve(("dual", "pl+pl.translated")) == (
        [("timed", "pl")], ["dual:pl+pl.translated: both are pl; shown as timed:pl"], [])
    # (4) one not there: the other as timed, and named as not available
    assert resolve(("dual", "de+it")) == (
        [("timed", "de")], ["dual:de+it: it not available; shown as timed:de"], [("dual:de+it", "it")])
    # a side without a kind in dual: a translation only (not the author's French)
    assert resolve(("dual", "fr+pl"))[1] == ["dual:fr+pl: fr not available; shown as timed:pl"]
    # (5) neither: left out
    assert resolve(("dual", "it+fi")) == ([], [], [("dual:it+fi", "it"), ("dual:it+fi", "fi")])
    # (6) the same card as one before: once (dual:XX is the original beside XX)
    assert resolve(("dual", "pl"), ("dual", "en+pl")) == (
        [("dual", (None, "pl"))], ["dual:en+pl: the same as dual:en+pl; shown once"], [])
    # the original on the right
    assert resolve(("dual", "pl+en"))[0] == [("dual", ("pl", None))]


def test_the_original_with_and_without_corrections(info):
    transcript = with_pairs(info, fixes=True)
    resolve = lambda *spec: yt2html.resolve_versions(list(spec), transcript)
    # without a kind and .fixed: with them; its own kind: YouTube's text
    assert resolve(("timed", None), ("timed", "en.fixed"))[0] == [("timed", None)]
    assert resolve(("timed", "en.auto-generated"))[0] == [("timed", yt2html.ORIGINAL_YOUTUBE)]
    assert resolve(("dual", "en.auto-generated+en.fixed"))[0] == [
        ("dual", (yt2html.ORIGINAL_YOUTUBE, None))]
    # without corrections: its own kind is the original as it is, .fixed not there
    transcript.pop("fixed")
    assert resolve(("timed", "en.auto-generated"), ("timed", None)) == (
        [("timed", None)], ["timed: the same as timed; shown once"], [])
    assert resolve(("timed", "en.fixed")) == ([], [], [("timed:en.fixed", yt2html.ORIGINAL_FIXED)])
    html = render(info, [("plain", None), ("timed", "en.fixed")])
    assert row(html, "Transcript") == ("Original: English, auto-generated (×1); "
                                       "English, auto-generated, fixed: not available "
                                       "(no fixes in the saved data)")


def test_pairs_on_the_page(info):
    transcript = with_pairs(info, fixes=True)
    html = render(info, [("dual", "de+pl.translated"), ("dual", "en.auto-generated+en"),
                         ("dual", "fr.author+pl")])
    found = sections(html)
    assert found == [("transcript bilingual", ' data-columns="de pl"'),
                     ("transcript bilingual", ' data-columns="youtube original"'),
                     ("transcript bilingual", ' data-columns="track pl+own"')]
    assert titles(html) == ["German, auto-translated + Polish, auto-translated",
                            # without "fixed": YouTube's text (19.12.2026)
                            "English, auto-generated + English, auto-generated, fixed",
                            "French, by the author + Polish, own translation"]
    assert row(html, "Transcript") == (
        "Original: English, auto-generated, fixed (25.11.2026, ×1); German, auto-translated (×1); "
        "Polish, auto-translated (×1); English, auto-generated (×1); "
        "French, by the author (×1); Polish, own translation (×1)")
    first = transcript["cues"][0]["text"]
    pair = html[html.index('data-columns="youtube original"'):]
    assert pair.index(f">{first}<") < pair.index(f">fixed: {first}<")   # YouTube's left
    # no card with the original (corrected): it comes hidden for the lines under the video
    assert sections(render(info, [("dual", "de+pl")]))[-1] == (
        "transcript with-timestamps original", ' hidden data-columns="original"')
    assert len(sections(render(info, [("dual", "de+en")]))) == 1      # the original beside de
    assert len(sections(render(info, [("timed", "en.auto-generated")]))) == 2   # YouTube's: hidden too


def test_pairs_and_the_srt_files_the_command_and_what_is_asked_for(info):
    transcript = with_pairs(info, fixes=True)
    spec = [("dual", "de+pl.own"), ("dual", "pl+de"), ("dual", "en.auto-generated+fr.author"),
            ("timed", "en.fixed")]        # (pl without a kind: one's own first)
    # SRT: YouTube's of each column, never one's own or the corrections
    assert [t[:2] for t in yt2html.srt_tracks(info, spec)] == [
        ("de", "translated"), ("en", "auto-generated"), ("fr", "author")]
    assert yt2html.source_keys([("timed", "de.fixed"), ("dual", "pl+en.fixed")], None) == ["pl"]
    # Command (step 5c): what YouTube gives from scratch
    html = render(info, spec)
    assert re.search(r'<code class="command">(.*?)</code>', html).group(1).endswith(
        "--transcript timed:de,dual:fr.author,timed")
    # --json add asks for each side as dual would (one's own and corrections: nothing)
    assert yt2html.source_keys([("dual", "de+pl.own"), ("dual", "it+fr.author")], "en") == [
        "de", "it", "fr.author"]


@pytest.mark.browser
def test_pairs_made_by_the_program_in_the_player(info, chromium, tmp_path):
    with_pairs(info, fixes=True)
    first = info[yt2html.TRANSCRIPT_KEY]["cues"][0]["text"]
    for spec, buttons in (([("dual", "de+pl.translated")], ["de", "pl"]),
                          ([("dual", "en.auto-generated+en")], [])):
        path = tmp_path / "Title [TESTVIDEO01].html"
        path.write_text(render(info, spec), encoding="utf-8")
        shutil.copy(SHORT, tmp_path / "Title [TESTVIDEO01].webm")
        page = chromium.new_page()
        try:
            page.goto(path.as_uri())
            page.click(".fact.play")
            page.wait_for_function("document.querySelector('video').readyState >= 1")
            page.evaluate("document.querySelector('video').pause()")
            page.click("[data-do=subtitles]")
            assert page.locator(".langs .lang").all_inner_texts() == buttons
            # under the video the original with one's own corrections, never YouTube's text
            assert page.inner_text(".now-playing .current") == f"fixed: {first}"
            if buttons:
                page.locator(".langs .lang").nth(0).click()
                assert page.inner_text(".now-playing .translation") == f"de: {first}"
        finally:
            page.close()


@pytest.mark.parametrize("spec, command", [
    # the user's table of 13.12.2026 (YovHdlRN7VM: de, fr, es of one's own)
    ("timed,dual:de+fr,dual:pl.own+pl.translated,dual:es+es.auto-generated",
     "timed,timed:pl.translated,timed:es.auto-generated"),
    ("plain,dual:pl", "plain"),                             # pl without a kind: one's own
    ("timed,dual:en.auto-generated+en.fixed", "timed"),     # the original twice, once
    ("dual:en.fixed+pl.translated", "dual:pl.translated"),  # the original beside X: dual:X
    ("dual:it+pl.translated", "dual:it+pl.translated"),     # YouTube's: as written
    ("dual:pl.translated+en.fixed", "dual:pl.translated+en"),
    ("plain:en.fixed,timed:fr.author,dual:fr.author+fr", "plain,timed:fr.author"),
    ("dual:en", "timed"),            # the page shows it as timed (17.12.2026: shown_spec())
    ("dual:en.fixed", "timed"),      # the original beside itself (dual needs a code)
])
def test_the_command_keeps_what_youtube_gives(info, spec, command):
    transcript = info[yt2html.TRANSCRIPT_KEY]
    for code in ("de", "fr", "es"):
        yt2html.set_own(transcript, code, {"language": code, "cues": transcript["cues"],
                                           "own": {"file": f"x.{code}.own.srt", "date": "2026-12-01"}})
    with_own(info)
    # every version above is there, so that what is tested is what YouTube gives
    cues = transcript["cues"]
    transcript["fixed"] = {"cues": [dict(c, text="fixed: " + c["text"]) for c in cues],
                           "file": "x.en.fixed.srt", "date": "2026-12-01"}
    transcript["translations"]["it"] = {"language": "it", "name": "Italian", "cues": cues}
    transcript["tracks"] = {key: {"language": key[:2], "kind": key[3:], "cues": cues}
                            for key in ("es.auto-generated", "fr.author")}
    assert yt2html.format_transcript_spec(yt2html.command_versions(
        transcript, yt2html.transcript_spec(spec))) == command


@pytest.mark.parametrize("spec, command", [
    # the user's rule of 17.12.2026: the Command row makes the page as it is
    ("plain,timed,dual:es.translated,dual:pl.translated,srt,toc",
     "plain,timed,dual:pl.translated,srt,toc"),             # es not there: dual:es is timed
    ("plain,dual:de.author", "plain,timed"),                # lines that differ: the left
    ("plain,dual:fr.author+es", "plain,timed:fr.author"),   # one side not there: the other
    ("dual:es+fr.author,timed:it", "timed:fr.author"),      # the side as written; it not there
    ("plain,timed:it.translated,dual:pl", "plain"),         # dual:pl: one's own
    ("timed,dual:en,dual:de", "timed,dual:de"),             # the original twice: timed
    ("timed:it,srt", None),                                 # nothing shown: no --transcript
    ("dual:pl.own,srt,toc", None),                          # one's own alone, with srt too
])
def test_the_command_makes_the_page_as_it_is(info, spec, command):
    with_pairs(info)
    html = render(info, yt2html.transcript_spec(spec))
    row = re.search(r'<code class="command">(.*?)</code>', html).group(1)
    found = re.search(r"--transcript(?: (\S+))?", row)
    assert (found and (found.group(1) or "plain")) == (command or None)


def test_no_advice_about_subtitles_the_command_names(fake_ydl, capsys):
    """--json add asks only for what the saved data lack, so subtitles of
    their own already saved are not among its keys; named in the command,
    they are not advised either (the user, 30.12.2026)."""
    info = with_polish()
    transcript = yt2html.fetch_transcript(fake_ydl(), info, {}, [])
    url = yt2html.json3_url(yt2html.choose_caption_track(info)[2])
    capsys.readouterr()

    def refused(**named):
        yt2html.caption_cache.clear()
        yt2html.add_sources(fake_ydl(fail_translations=99), info, transcript, url, ["pl"], {},
                            **named)
        return capsys.readouterr().out

    assert "To show them, name the kind: plain:pl.author." in refused()
    assert "subtitles of their own" not in refused(named=["pl.author"])
    assert "To show them, name the kind: plain:pl.author." in refused(named=["de.author"])


def test_json_add_tells_add_sources_what_the_command_names(saved, monkeypatch):
    data = json.loads(saved.read_text("utf-8"))
    transcript = data[yt2html.TRANSCRIPT_KEY]
    transcript["tracks"] = {"fr.author": {"language": "fr", "name": "French", "kind": "author",
                                          "cues": [{"start": 0.5, "text": "Salut"}]}}
    data[yt2html.NOT_SAVED_KEY] = {"transcript pl": {"reason": "refused", "again": True}}
    args = yt2html.parse_args(["TESTVIDEO01", "--json", "add", "--transcript",
                               "dual:pl,timed:fr.author"])
    whole, targets = yt2html.missing_for_update(data, args)
    assert (whole, targets) == (False, ["pl"])   # the subtitles are there: not fetched
    seen = {}
    monkeypatch.setattr(yt2html, "add_sources",
                        lambda *a, **kw: seen.update(keys=a[4], named=a[7] if len(a) > 7
                                                     else kw.get("named")))
    fresh = {"id": "TESTVIDEO01",
             "automatic_captions": {"en-orig": caption_formats("English (Original)")}}
    yt2html.update_transcript(data, args, whole, targets, fresh=fresh, started=0.0)
    assert seen == {"keys": ["pl"], "named": ["fr.author"]}
