"""Transcript: choosing the track, captions, versions, bilingual and translations."""

import argparse
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from yt2html import cli, common, fetching, merge, render, show, transcripts, videofile

from conftest import (ORIGINAL_CAPTIONS, FakeHTTPError, FakeYDL, caption_formats,
                      translated_captions, watch_page)

# imRB4Y2ShoM (23.11.2026), the page saved in the user's browser: Polish
# original, an English auto-dub; only the caption list and the audio tracks
# (no addresses), and three of the translation languages
DUBBED_PLAYER = json.loads((Path(__file__).parent / "data" / "dubbed_player_response.json")
                           .read_text(encoding="utf-8"))


def asr(*languages):
    return [{"languageCode": lang, "kind": "asr"} for lang in languages]


class TestDefaultCaptionTrack:
    def test_auto_dubbed_video_uses_the_original_audio(self):
        # Original English plus dubs; defaultAudioTrackIndex points to the original.
        audio = ["fr-FR.10", "ar.10", "en-US.4"]
        player = {"captions": {"playerCaptionsTracklistRenderer": {
            "captionTracks": asr("ar", "bn", "nl", "en"),
            "audioTracks": [{"audioTrackId": a, "defaultCaptionTrackIndex": 3} for a in audio],
            "defaultAudioTrackIndex": 2}}}
        assert fetching.default_caption_track(player) == {"language": "en", "kind": "asr"}

    def test_original_audio_marked_in_streams(self):
        # Polish original, English dub played by default.
        player = {"captions": {"playerCaptionsTracklistRenderer": {
            "captionTracks": asr("pl"),
            "audioTracks": [{"audioTrackId": "en-US.10"}, {"audioTrackId": "pl.4"}],
            "defaultAudioTrackIndex": 1}},
            "streamingData": {"adaptiveFormats": [
                {"audioTrack": {"id": "en-US.10", "displayName": "English (US)", "audioIsDefault": True}},
                {"audioTrack": {"id": "pl.4", "displayName": "Polish original"}}]}}
        assert fetching.default_caption_track(player) == {"language": "pl", "kind": None}
        # the player starting with the dub: the stream's mark still names the original
        player["captions"]["playerCaptionsTracklistRenderer"]["defaultAudioTrackIndex"] = 0
        assert fetching.default_caption_track(player) == {"language": "pl", "kind": None}

    def test_single_track(self):
        player = {"captions": {"playerCaptionsTracklistRenderer": {
            "captionTracks": asr("pl"), "audioTracks": [{"captionTrackIndices": [0]}],
            "defaultAudioTrackIndex": 0}}}
        assert fetching.default_caption_track(player) == {"language": "pl", "kind": "asr"}

    def test_no_captions(self):
        assert fetching.default_caption_track({}) is None


class TestChooseTrack:
    def test_dubbed_video_picks_the_original_not_the_first_orig_track(self):
        auto = {}
        for lang in ("ar", "en", "pl"):
            auto[f"{lang}-orig"] = caption_formats(f"{lang} (Original)")
            auto[lang] = caption_formats(lang)
        info = {"automatic_captions": auto, common.CAPTION_KEY: {"language": "en", "kind": "asr"}}
        assert transcripts.choose_caption_track(info)[:2] == ("auto", "en")

    def test_author_subtitles_preferred(self):
        info = {"subtitles": {"en-US": caption_formats("English"), "live_chat": [{"ext": "json"}]},
                "automatic_captions": {"en-orig": caption_formats("English (Original)")}}
        assert transcripts.choose_caption_track(info)[:2] == ("manual", "en-US")

    def test_subtitles_in_another_language_are_not_the_transcript(self):
        info = {"subtitles": {"de": caption_formats("German")},
                "automatic_captions": {"en-orig": caption_formats("English (Original)")}}
        assert transcripts.choose_caption_track(info)[:2] == ("auto", "en")

    def test_original_language_from_yt_dlp_formats(self):
        auto = {f"{l}-orig": caption_formats(l) for l in ("ar", "en")}
        info = {"automatic_captions": auto,
                "formats": [{"language": "ar", "language_preference": -1},
                            {"language": "en-US", "language_preference": 10}]}
        assert transcripts.choose_caption_track(info)[:2] == ("auto", "en")

    def test_nothing_available(self):
        assert transcripts.choose_caption_track({}) is None

    def test_the_original_wins_over_a_dubs_default(self):
        # 8etkFuBLGZ0 (20.11.2026): Polish original, an English auto-dub; for
        # yt-dlp's English request the page named the dub's captions default
        auto = {f"{lang}-orig": caption_formats(f"{lang} (Original)") for lang in ("pl", "en-US")}
        auto.update({lang: caption_formats(lang) for lang in ("pl", "en", "de")})
        formats = [{"format_id": "140-0", "language": "pl", "language_preference": 10},
                   {"format_id": "140-1", "language": "en-US", "language_preference": -1}]
        info = {"automatic_captions": auto, "formats": formats,
                common.CAPTION_KEY: {"language": "en-US", "kind": "asr"}}
        assert transcripts.transcript_language(info) == "pl"
        assert transcripts.choose_caption_track(info)[:2] == ("auto", "pl")
        # the author's Polish subtitles first: the dub's kind (asr) does not decide
        info["subtitles"] = {"pl": caption_formats("Polish")}
        assert transcripts.choose_caption_track(info)[:2] == ("manual", "pl")
        # marked only by YouTube's kind in the address (no language preference)
        del info["subtitles"]
        address = "https://x/videoplayback?xtags=acont%3D"
        info["formats"] = [{"language": "pl", "url": address + "original%3Alang%3Dpl&n=1"},
                           {"language": "en-US", "url": address + "dubbed-auto%3Alang%3Den-US"}]
        assert transcripts.choose_caption_track(info)[:2] == ("auto", "pl")

    def test_the_pages_default_stands_when_it_agrees_or_nothing_is_marked(self):
        auto = {f"{lang}-orig": caption_formats(lang) for lang in ("en", "pl")}
        default = {common.CAPTION_KEY: {"language": "en", "kind": "asr"}}
        # the same language in another variant (en-US original, "en" captions)
        info = {"automatic_captions": auto, **default,
                "formats": [{"language": "en-US", "language_preference": 10}]}
        assert transcripts.transcript_language(info) == "en"
        # one audio language, nothing marked (the video's "language" is a guess)
        info = {"automatic_captions": auto, **default, "language": "pl",
                "formats": [{"language": "pl", "language_preference": -1}]}
        assert transcripts.transcript_language(info) == "en"
        # no default: a mark without a language is passed over; else the video's language
        info = {"automatic_captions": auto, "language": "pl",
                "formats": [{"language_preference": 10},
                            {"language": "en-US", "language_preference": 10}]}
        assert transcripts.transcript_language(info) == "en-US"
        info["formats"] = []
        assert transcripts.transcript_language(info) == "pl"


def test_json3_captions():
    cues = transcripts.parse_json3_captions(ORIGINAL_CAPTIONS)
    assert cues == [{"start": 0.0, "text": "Hello and welcome"},
                    {"start": 6.0, "text": "first line second line"},
                    {"start": 120.0, "text": "[Music]"}]


def english_info():
    return {"automatic_captions": {"en-orig": caption_formats("English (Original)")},
            common.TRANSLATIONS_KEY: {"pl": "Polish", "de": "German"}}


class TestFetching:
    def test_transcript(self, fake_ydl):
        transcript = transcripts.fetch_transcript(fake_ydl(), english_info(), {})
        assert transcript["name"] == "English" and transcript["kind"] == "auto"
        assert len(transcript["cues"]) == 3

    def test_two_translations_keep_timing(self, fake_ydl):
        ydl = fake_ydl()
        transcript = transcripts.fetch_transcript(ydl, english_info(), {}, ["pl", "de"])
        assert set(transcript["translations"]) == {"pl", "de"}
        assert any("tlang=pl" in url for url in ydl.urls)
        texts = render.align_translation(transcript["cues"], transcript["translations"]["pl"]["cues"])
        assert texts == ["pl: hello", "pl: lines", "pl: music"]

    def test_refused_translation_is_left_out_with_a_note(self, fake_ydl, capsys):
        # asked once, not retried: the page is made without it (it counts as finished)
        ydl = fake_ydl(fail_translations=1)
        gaps = {}
        transcript = transcripts.fetch_transcript(ydl, english_info(), gaps, ["pl", "de"])
        assert set(transcript["translations"]) == {"de"}
        assert gaps == {
            "transcript pl": {"reason": "YouTube refused to send it (HTTP 429 Too Many Requests)",
                              "date": dt.date.today().isoformat(), "again": True}}
        assert sum("tlang=pl" in url for url in ydl.urls) == 1
        out = capsys.readouterr().out
        assert ("No translation into 'pl': YouTube refused to send it (HTTP 429 Too Many "
                "Requests).\n[yt2html]   The page is made without it and counts as finished; "
                "to add the translation later: --json add (keeps the comments) or "
                "--page ovr. YouTube refuses auto-translated captions to downloads at times (HTTP 429); try again "
                "later.") in out

    def test_other_failure_of_a_translation(self, fake_ydl):
        class Broken(fake_ydl):
            def urlopen(self, url):
                if "tlang" in url:
                    raise OSError("ERROR: [youtube] X: offline\nmore")
                return super().urlopen(url)
        gaps = {}
        transcripts.fetch_transcript(Broken(), english_info(), gaps, ["pl"])
        assert gaps["transcript pl"]["reason"] == "the download failed (offline)"
        assert gaps["transcript pl"]["again"] is True

    @pytest.fixture
    def clock(self, monkeypatch):
        """A clock that moves only by waiting: time.monotonic() and time.sleep()."""
        now = [100.0]
        monkeypatch.setattr(cli.time, "monotonic", lambda: now[0])
        monkeypatch.setattr(cli.time, "sleep", lambda seconds: now.__setitem__(0, now[0] + seconds))
        monkeypatch.setattr(transcripts, "translation_wait", lambda: 75.0)
        return now

    def test_each_translation_waits_after_the_one_before(self, fake_ydl, clock, capsys):
        # the first 80 s after the video's data (fetched from 100 s on, its 20 s
        # spent there, so 60 s of real waiting), each next one 75 s after the one
        # before (the user, 29.11.2026); the original does not wait. The console
        # gives the gap YouTube sees and the real wait (the user, 15.12.2026).
        clock[0] = 120.0
        transcripts.fetch_transcript(fake_ydl(), english_info(), {}, ["pl", "de"],
                                     not_before=transcripts.Deadline(100.0, 80.0))
        out = capsys.readouterr().out
        assert out.count("  Waiting 80 s (real 60 s)...") == 1
        assert out.count("  Waiting 75 s (real 75 s)...") == 1
        assert "requested too soon" not in out
        assert clock[0] == 255.0
        transcripts.fetch_transcript(fake_ydl(), english_info(), {}, ["pl", "de"],
                                     not_before=transcripts.Deadline(100.0, 80.0))
        assert "Waiting" not in capsys.readouterr().out      # downloaded already: no wait

    def test_the_next_video_s_translation_waits_after_this_one_s(self, fake_ydl, clock, capsys):
        # in one run (a list): the wait counts from the last translation asked for,
        # refused ones too, when that ends later than the video's own wait
        transcripts.fetch_transcript(fake_ydl(fail_translations=1), english_info(), {}, ["pl"],
                                     not_before=transcripts.Deadline(30.0, 70.0))
        assert clock[0] == 100.0
        assert "  Waiting 70 s (real 0 s)..." in capsys.readouterr().out   # said even so
        transcripts.caption_cache.clear()                        # another video
        transcripts.fetch_transcript(fake_ydl(), english_info(), {}, ["de"],
                                     not_before=transcripts.Deadline(60.0, 70.0))
        assert "  Waiting 75 s (real 75 s)..." in capsys.readouterr().out and clock[0] == 175.0

    def test_a_gap_already_longer_is_given_as_it_is(self, fake_ydl, clock, capsys):
        # drawn 52 s, but the video's data took 70 s: YouTube sees 70 s, not 52
        clock[0] = 170.0
        transcripts.fetch_transcript(fake_ydl(), english_info(), {}, ["pl"],
                                     not_before=transcripts.Deadline(100.0, 52.0))
        assert "  Waiting 70 s (real 0 s)..." in capsys.readouterr().out

    def test_wait_is_random_within_the_range(self, monkeypatch):
        monkeypatch.setattr(cli.random, "uniform", lambda a, b: (a, b))
        assert transcripts.translation_wait() == (10, 20)

    @pytest.mark.parametrize("target, kwargs, message", [
        ("fr", {}, "(available: de, pl)"),
        ("pl", {"empty_translation": True}, "no translation into 'pl'"),
    ])
    def test_translation_not_there(self, fake_ydl, target, kwargs, message, capsys):
        # what YouTube does not have: the transcript without it, with the reason
        gaps = {}
        transcript = transcripts.fetch_transcript(fake_ydl(**kwargs), english_info(), gaps,
                                                  [target, "de"])
        assert target not in transcript["translations"]
        assert ("de" in transcript["translations"]) is not bool(kwargs)   # the others still come
        assert message in gaps[f"transcript {target}"]["reason"]
        assert gaps[f"transcript {target}"]["again"] is False
        out = capsys.readouterr().out
        # said once: the reason names the translation itself (the user, 01.01.2027)
        assert f"[yt2html] {gaps[f'transcript {target}']['reason']}.\n" in out
        assert "No translation into" not in out and "--page ovr" not in out

    def test_no_translation_into_the_original_itself(self, fake_ydl, capsys):
        # plain:en of an English video is the original: nothing to ask, nothing missing
        gaps = {}
        transcript = transcripts.fetch_transcript(fake_ydl(), english_info(), gaps, ["en-GB", "de"])
        assert list(transcript["translations"]) == ["de"] and gaps == {}
        assert "en-GB" not in capsys.readouterr().out

    def test_no_transcript(self, fake_ydl):
        gaps = {}
        assert transcripts.fetch_transcript(fake_ydl(), {}, gaps, ["pl"]) is None   # a note, no error
        assert gaps == {"transcript": {"reason": "the video has no captions",
                                       "date": dt.date.today().isoformat(), "again": False}}

    @pytest.mark.parametrize("signed_in, age, formats, reason, again", [
        (False, 18, [], transcripts.AGE_GATE_REASON, True),       # kept back: asked again
        (True, 18, [], "the video has no captions", False),   # signed in: none indeed
        (False, 18, [{"format_id": "18"}], "the video has no captions", False),  # it came
        (False, 0, [], "the video has no captions", False),
    ])
    def test_captions_kept_back_for_age(self, fake_ydl, capsys, signed_in, age, formats,
                                        reason, again):
        # bzamlt6rbPM, 28.12.2026: age-restricted, not to be embedded, no cookies
        class Ydl(fake_ydl):
            def get_info_extractor(self, key):
                return type("Extractor", (), {"is_authenticated": signed_in})()
        gaps = {}
        info = {"age_limit": age, "formats": formats}
        assert transcripts.fetch_transcript(Ydl(), info, gaps, []) is None
        assert gaps["transcript"]["reason"] == reason and gaps["transcript"]["again"] is again
        hint = "; try with --cookies BROWSER" in capsys.readouterr().out
        assert hint is again
        # a yt-dlp that cannot tell: not signed in
        if age and not formats:
            gaps = {}
            transcripts.fetch_transcript(fake_ydl(), info, gaps, [])
            assert gaps["transcript"]["reason"] == transcripts.AGE_GATE_REASON

    def test_failed_download_stops(self, fake_ydl):
        class Broken(fake_ydl):
            def urlopen(self, url):
                raise OSError("offline")
        # may pass: nothing saved, so the next run tries again
        with pytest.raises(transcripts.TranscriptError,
                           match=r"could not download the transcript \(offline\); nothing was saved"):
            transcripts.fetch_transcript(Broken(), english_info(), {})


class TestSpec:
    @pytest.mark.parametrize("value, expected", [
        ("plain", [("plain", None)]),
        ("", [("plain", None)]),            # the option alone
        ("timed,plain", [("timed", None), ("plain", None)]),
        (" plain , dual:pl,dual:pt-BR ",
         [("plain", None), ("dual", "pl"), ("dual", "pt-BR")]),
        # any case of letters; codes in the usual notation, as YouTube writes them
        ("Plain,TIMED,Dual:PL,dual:pt-br,dual:ZH-HANS,dual:es-419",
         [("plain", None), ("timed", None), ("dual", "pl"), ("dual", "pt-BR"),
          ("dual", "zh-Hans"), ("dual", "es-419")]),
        # any number of parts after "-", as in list files (the user, 28.12.2026)
        ("plain,dual:zh-hant-tw", [("plain", None), ("dual", "zh-Hant-TW")]),
        (" ", [("plain", None)]),
        # a language on every version; without one, the original, also later in the list
        ("plain:pl,timed,timed:DE,plain", [("plain", "pl"), ("timed", None), ("timed", "de"),
                                          ("plain", None)]),
        ("plain,plain:en", [("plain", None), ("plain", "en")]),   # the same only if en is it
        ("ovr", [("plain", None), ("ovr", None)]),               # the option alone, again
        ("timed,OVR", [("timed", None), ("ovr", None)]),
        ("toc", [("plain", None), ("toc", None)]),               # one section: no toc shown
        ("timed,dual:pl,TOC,srt", [("timed", None), ("dual", "pl"), ("toc", None), ("srt", None)]),
    ])
    def test_valid(self, value, expected):
        assert cli.transcript_spec(value) == expected

    def test_standard_code(self):
        # for --transcript now, for the codes of --video later
        assert [videofile.standard_code(c) for c in ("PL", "PT-br", "ZH-HANS", "es-419", "fil")] == [
            "pl", "pt-BR", "zh-Hans", "es-419", "fil"]

    def test_codes_with_more_parts_everywhere(self):
        # one pattern (the user, 28.12.2026): --olang, the names of SRT files too
        assert cli.olang_code("zh-hant-tw") == "zh-Hant-TW"
        found = merge.OWN_SRT.search("Title [TESTVIDEO01].zh-Hant-TW.own.srt")
        assert found.groups() == ("zh-Hant-TW", "own")
        found = show.SRT_KIND.search("Title [TESTVIDEO01].zh-Hant-TW.translated.srt")
        assert found.group(1) == "zh-Hant-TW"
        assert not common.LANGUAGE_CODE.fullmatch("zh-Hant-T")

    @pytest.mark.parametrize("value", [
        "plain,", "plain,plain", "dual", "dual:", "plain:", "dual:polish!", "block",
        "dual:pl,dual:PL", "dual:jp", "dual:pl-", "dual:pl-a", "dual:pl_PL", "bilingual:pl",
        "ovr,ovr", "ovr:yes",
    ])
    def test_invalid(self, value):
        with pytest.raises(argparse.ArgumentTypeError):
            cli.transcript_spec(value)

    @pytest.mark.parametrize("value, message", [
        # anything unknown, "none" too (without the option there is no transcript)
        ("none", "'none' is not a parameter (use plain, timed, dual:CODE, dual:CODE+CODE, srt, toc or ovr, a "
                 "version with :CODE for a language)"),
        ("https://www.youtube.com/watch?v=x", "is not a parameter (use plain, timed, dual:CODE, "
                                              "dual:CODE+CODE, srt, toc or ovr, a version with :CODE for a language); "
                                              "the video's address goes before --transcript"),
        ("dual:jp", "'dual:jp': 'jp' is not a language code (e.g. pl, en, pt-BR)"),
        ("plain:jp", "'plain:jp': 'jp' is not a language code"),
        ("dual", "'dual' needs a language code, e.g. dual:pl"),
        ("timed:", "'timed:': a language code goes after the colon"),
        ("plain,PLAIN", "'plain' is given more than once"),
    ])
    def test_messages(self, value, message):
        with pytest.raises(argparse.ArgumentTypeError, match=re.escape(message)):
            cli.transcript_spec(value)


def sections(info, spec):
    html = render.render_page(info, None, {}, cli.dt.date(2026, 11, 5), transcript_spec=spec)
    import re
    return re.findall(r'<section class="(transcript[^"]*)"[ >]', html), html


class TestRendering:
    def test_default_plain_split_by_chapters(self, info):
        found, html = sections(info, None)
        assert found == ["transcript original"]
        import re
        visible = re.sub(r"<span data-c=\"[0-9.]+\">|</span>", "", html)  # the text as shown
        assert "<h3>Intro</h3><p>Hello and welcome first line second line</p>" in visible
        assert "<h3>Second part</h3><p>[Music]</p>" in visible
        # one invisible span per cue with its start, for the player
        assert '<p><span data-c="0">Hello and welcome</span> <span data-c=' in html

    def test_versions_in_given_order(self, info):
        found, html = sections(info, [("timed", None), ("plain", None), ("dual", "pl")])
        assert found == ["transcript with-timestamps original", "transcript original",
                         "transcript bilingual"]
        assert "English, auto-generated, timestamps" in html
        assert "English, auto-generated, plain" in html
        assert "English, auto-generated + Polish, auto-translated" in html

    def test_none_hides_a_saved_transcript(self, info):
        assert sections(info, [])[0] == []


class TestSpeakerChanges:
    """YouTube's ">>" (new speaker) becomes our grey mark."""

    MARK = render.SPEAKER_MARK

    def test_marks_are_replaced(self):
        assert render.speaker_html(">> Hello & bye") == (f"{self.MARK} Hello &amp; bye", True)
        assert render.speaker_html("Right. >> Yes.") == (f"Right. {self.MARK} Yes.", True)
        assert render.speaker_html(">>> New topic")[0] == f"{self.MARK} New topic"
        assert render.speaker_html("No change") == ("No change", False)
        assert render.speaker_html(">> Start", at_start=False) == ("Start", True)

    def render(self, info, spec):
        info[common.TRANSCRIPT_KEY]["cues"][0]["text"] = ">> Hello and welcome"
        info[common.TRANSCRIPT_KEY]["cues"][1]["text"] = "first line >> second voice"
        return render.render_page(info, None, {}, dt.date(2026, 11, 7), transcript_spec=spec)

    def test_timestamps_and_bilingual(self, info):
        html = self.render(info, [("timed", None), ("dual", "pl")])
        assert "&gt;&gt;" not in html
        assert f'<span class="text">{self.MARK} Hello and welcome</span>' in html
        assert f'<span class="text">first line {self.MARK} second voice</span>' in html
        # the translation of a cue that starts a new speaker gets the mark too
        assert html.count(f'<span class="text">{self.MARK} ') >= 3

    def test_plain_uses_a_grey_bar_but_not_at_the_start(self, info):
        html = self.render(info, [("plain", None)])
        assert "&gt;&gt;" not in html
        assert '<p><span data-c="0">Hello and welcome</span>' in html      # start of a part
        assert f"first line {render.PLAIN_SPEAKER_MARK} second voice" in html


def test_bilingual_section_names_its_language(info):
    _, html = sections(info, [("dual", "pl")])
    assert ('<section class="transcript bilingual" data-columns="original pl"><h2>Transcript <span '
            'class="source">English, auto-generated + Polish, auto-translated</span></h2>') in html


# --------------------------------------------------------------------------
# The original language when yt-dlp has no audio tracks (imRB4Y2ShoM, 23.11.2026)
# --------------------------------------------------------------------------

def without_audio_tracks(**extra):
    """Data as from a run where YouTube asked to confirm one is not a bot:
    only the combined format 18 and storyboards, the watch page's default
    captions those of the English dub, speech recognised in both languages."""
    auto = {f"{lang}-orig": caption_formats(f"{lang} (Original)") for lang in ("en", "pl")}
    auto.update({lang: caption_formats(lang) for lang in ("en", "pl", "de")})
    formats = [{"format_id": f"sb{i}", "ext": "mhtml", "vcodec": "none", "acodec": "none"}
               for i in range(4)]
    formats.append({"format_id": "18", "ext": "mp4", "vcodec": "avc1.42001E",
                    "acodec": "mp4a.40.2", "height": 360})
    return {"automatic_captions": auto, "formats": formats, "language": "en",
            common.CAPTION_KEY: {"language": "en", "kind": "asr"}, **extra}


class TestOriginalFromTheWatchPage:
    def test_read_from_the_audio_tracks(self):
        assert fetching.page_original_language(DUBBED_PLAYER) == "pl"
        # the default captions there follow the original (the user's own browser)
        assert fetching.default_caption_track(DUBBED_PLAYER) == {"language": "pl", "kind": "asr"}

    def test_by_yt_dlps_rule(self):
        def player(*tracks):
            return {"streamingData": {"adaptiveFormats": [{"itag": 1}] + [
                {"itag": 140, "audioTrack": t} for t in tracks]}}
        assert fetching.page_original_language({}) is None
        assert fetching.page_original_language(player()) is None
        # the dub YouTube plays by default is not the original
        assert fetching.page_original_language(player(
            {"displayName": "English (US)", "id": "en-US.10", "audioIsDefault": True})) is None
        # an audio description is not the original, even when its name says so
        assert fetching.page_original_language(player(
            {"displayName": "English original descriptive", "id": "en.3"},
            {"displayName": "English ORIGINAL", "id": "en-GB.4"})) == "en-GB"
        assert fetching.page_original_language(player({"displayName": "Polish original"})) is None

    def test_saved_with_the_page_data(self):
        info = {"id": "imRB4Y2ShoM"}
        fetching.add_watch_page_data(FakeYDL(webpage=watch_page({}, DUBBED_PLAYER)), info)
        assert info[common.ORIGINAL_AUDIO_KEY] == "pl"
        # the page without the player data, or not read at all: unknown
        fetching.add_watch_page_data(FakeYDL(webpage=watch_page({})), info)
        assert info[common.ORIGINAL_AUDIO_KEY] is None
        info[common.ORIGINAL_AUDIO_KEY] = "pl"
        fetching.add_watch_page_data(FakeYDL(webpage="<html></html>"), info)
        assert info[common.ORIGINAL_AUDIO_KEY] is None

    def test_the_page_tells_the_original_when_the_formats_do_not(self):
        info = without_audio_tracks()
        assert transcripts.transcript_language(info) == "en"      # the dub's captions, as before
        info[common.ORIGINAL_AUDIO_KEY] = "pl"
        assert transcripts.marked_original_language(info) == "pl"
        assert transcripts.transcript_language(info) == "pl"
        assert transcripts.choose_caption_track(info)[:2] == ("auto", "pl")
        assert not transcripts.original_uncertain(info)
        # the formats' mark comes first
        info["formats"] = [{"language": "de", "language_preference": 10}]
        assert transcripts.transcript_language(info) == "de"

    def test_the_formats_table_takes_the_same_language(self):
        # an audio format without a language takes the original's (the guess of
        # the Transcript row); format 18 combines image and sound, no audio row
        info = without_audio_tracks(**{common.ORIGINAL_AUDIO_KEY: "pl"})
        info["formats"].append({"format_id": "140", "ext": "m4a", "vcodec": "none",
                                "acodec": "mp4a.40.2", "filesize": 1000})
        choice = videofile.video_choice(info)
        assert [choice.track(f)[0] for f in choice.audio] == ["pl"]

    def test_the_page_metadata_takes_the_same_language(self, info):
        info.update(without_audio_tracks(**{common.ORIGINAL_AUDIO_KEY: "pl"}))
        html = render.render_page(info, None, {}, dt.date(2026, 11, 5))
        assert '<meta name="yt2html:language" content="pl">' in html

    def test_fresh_data_get_the_pages_choices(self):
        page = {common.CAPTION_KEY: {"language": "en"}, common.ORIGINAL_AUDIO_KEY: "pl",
                common.TRANSLATIONS_KEY: {"de": "German"}, "title": "not taken"}
        fresh = {"id": "x", "title": "fresh", common.ORIGINAL_AUDIO_KEY: "stale"}
        assert transcripts.with_page_choices(fresh, page) == {
            "id": "x", "title": "fresh", common.CAPTION_KEY: {"language": "en"},
            common.ORIGINAL_AUDIO_KEY: "pl", common.TRANSLATIONS_KEY: {"de": "German"}}
        assert transcripts.with_page_choices(fresh, None)[common.ORIGINAL_AUDIO_KEY] is None


class TestOriginalUncertain:
    def test_when(self):
        info = without_audio_tracks()
        assert transcripts.original_uncertain(info)
        # one language recognised: no dubs to mistake it for
        del info["automatic_captions"]["pl-orig"]
        assert not transcripts.original_uncertain(info)
        info["automatic_captions"]["pl-orig"] = []          # a track without formats
        assert not transcripts.original_uncertain(info)
        # marked: in the formats, or on the page
        assert not transcripts.original_uncertain(without_audio_tracks(
            formats=[{"language": "pl", "language_preference": 10}]))
        assert not transcripts.original_uncertain(without_audio_tracks(
            **{common.ORIGINAL_AUDIO_KEY: "pl"}))

    def test_the_transcript_is_not_called_original(self):
        info = without_audio_tracks()
        transcript = transcripts.fetch_transcript(FakeYDL(), info, {})
        assert transcript["language"] == "en" and transcript["original"] is False
        info[common.ORIGINAL_AUDIO_KEY] = "pl"
        transcript = transcripts.fetch_transcript(FakeYDL(), info, {})
        assert transcript["language"] == "pl" and transcript["original"] is True

    def test_on_the_page(self, info):
        info.update(without_audio_tracks())
        info[common.TRANSCRIPT_KEY]["original"] = True      # saved before the check
        spec = [("plain", None), ("timed", None), ("dual", "fr")]
        info[common.TRANSCRIPT_KEY]["translations"] = {
            "fr": {"language": "fr", "name": "French", "cues": info[common.TRANSCRIPT_KEY]["cues"]}}
        html = render.render_page(info, None, {}, dt.date(2026, 11, 5), transcript_spec=spec)
        note = ('<div class="note uncertain">Original language uncertain: YouTube did not send '
                'the audio tracks that tell it from the dubs, so this transcript is in English, '
                'the captions YouTube opens with. Make the page again later; if YouTube asked to '
                'confirm you are not a bot, with your browser&#x27;s cookies.</div>')
        assert html.count(note) == 1
        assert re.search(r'<section class="transcript original" data-columns="original"><h2>Transcript[^\n]*?</h2>'
                         + re.escape(note), html)
        assert "--cookies" not in html.split("<code")[0]          # no option names on the page
        assert re.search(r"<dt>Transcript</dt><dd>Original \(uncertain\): English, "
                         r"auto-generated \(×3\)", html)
        # known: no note, the row as before
        info[common.ORIGINAL_AUDIO_KEY] = "en"
        html = render.render_page(info, None, {}, dt.date(2026, 11, 5), transcript_spec=spec)
        assert "uncertain" not in html.split("</head>")[1]   # (the head's options say false)
        assert "<dd>Original: English, auto-generated (×3)" in html

    def test_no_transcript_section_no_note(self, info):
        # without a transcript section no note; a bilingual version YouTube could not
        # give, the only one, brings the original, with its usual note (review B5)
        info.update(without_audio_tracks())
        html = render.render_page(info, None, {}, dt.date(2026, 11, 5),
                                  transcript_spec=[("plain", None)])
        bare = render.render_page({**info, common.TRANSCRIPT_KEY: None}, None, {},
                                  dt.date(2026, 11, 5), transcript_spec=[("dual", "it")])
        assert 'class="note uncertain"' not in bare
        instead = render.render_page(info, None, {}, dt.date(2026, 11, 5),
                                     transcript_spec=[("dual", "it")])
        assert instead.count('class="note uncertain"') == html.count('class="note uncertain"') == 1

    def test_a_transcript_of_an_unknown_language(self, info):
        info.update(without_audio_tracks())
        del info[common.TRANSCRIPT_KEY]["name"]
        info[common.TRANSCRIPT_KEY]["language"] = ""
        html = render.render_page(info, None, {}, dt.date(2026, 11, 5))
        assert "so this transcript is in an unknown language, the captions" in html
        info[common.TRANSCRIPT_KEY]["language"] = "en"           # no name: the code
        html = render.render_page(info, None, {}, dt.date(2026, 11, 5))
        assert "so this transcript is in en, the captions" in html

    def test_the_console_warns(self, capsys, tmp_path, info):
        info.update(without_audio_tracks())
        data = tmp_path / "Title [TESTVIDEO01].info.json"
        data.write_text(json.dumps(info), encoding="utf-8")
        assert cli.main([str(data), "--json", "use:given", "-o", str(tmp_path), "--transcript"]) == 0
        warning = ("  Warning: the original language is uncertain: YouTube sent no audio tracks "
                   "to tell it from the dubs, so the transcript and the page's language are "
                   "taken as 'en' (the captions YouTube opens with). If you know the original "
                   "language, give it: --olang CODE; or make the page again later; if YouTube "
                   "asked you to confirm you're not a bot, try with --cookies.")
        out = capsys.readouterr().out
        assert warning in out and out.index("Saved page:") < out.index(warning)
        # without a transcript: only the page's language
        del info[common.TRANSCRIPT_KEY]
        info.pop(common.CAPTION_KEY)
        data.write_text(json.dumps(info), encoding="utf-8")
        assert cli.main([str(data), "--json", "use:given", "-o", str(tmp_path)]) == 0
        out = capsys.readouterr().out
        assert "so the page's language is taken as 'en' (the captions" in out
        # nothing to know it by at all
        info["language"] = None
        data.write_text(json.dumps(info), encoding="utf-8")
        cli.main([str(data), "--json", "use:given", "-o", str(tmp_path)])
        assert "taken as 'unknown'" in capsys.readouterr().out
        # known: no warning
        info[common.ORIGINAL_AUDIO_KEY] = "pl"
        data.write_text(json.dumps(info), encoding="utf-8")
        cli.main([str(data), "--json", "use:given", "-o", str(tmp_path)])
        assert "Warning" not in capsys.readouterr().out
