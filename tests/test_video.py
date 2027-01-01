"""--video: the video file itself, after its page. yt-dlp, ffmpeg and YouTube
are faked: no test downloads anything."""

import argparse
import datetime as dt
import json
import os
import re
import urllib.parse
from pathlib import Path

import pytest

import yt2html
from yt2html import cli, common, datafile, fetching, player, render, show, transcripts, videofile
from conftest import vfmt

URL = "https://www.youtube.com/watch?v=TESTVIDEO01"
MB = 1_000_000
TODAY = dt.date.today().strftime(common.DATE_FORMAT)


def afmt(fid, acodec, size, language="en", preference=10):
    return {"format_id": fid, "ext": "m4a" if acodec.startswith("mp4a") else "webm",
            "vcodec": "none", "acodec": acodec, "filesize": size, "language": language,
            "language_preference": preference}


FORMATS = [vfmt("399", 1080, "av01.0.08M.08", 300 * MB), vfmt("137", 1080, "avc1.640028", 400 * MB),
           vfmt("398", 720, "av01.0.05M.08", 150 * MB), vfmt("136", 720, "avc1.4d401f", 200 * MB),
           afmt("140", "mp4a.40.2", 9 * MB), afmt("251", "opus", 8 * MB)]


def row(html, name):
    match = re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", html)
    assert match, f"no row {name}"
    return re.sub(r"<[^>]+>", "", match.group(1))


def marked(html, mark):
    """The texts of the cells with a mark (planned: blue, chosen: yellow)."""
    return re.findall(rf'<td class="[^"]*\b{mark}\b[^"]*">(.*?)</td>', html)


@pytest.fixture
def youtube(monkeypatch, info):
    """YouTube, ffmpeg, Deno and yt-dlp's download, faked; what happened is kept."""
    seen = {"fetches": 0, "downloads": [], "sleeps": []}

    def fetch_info(source, args):
        return {**json.loads(json.dumps(info)), "id": common.video_id_from_url(source),
                "formats": json.loads(json.dumps(FORMATS)),
                common.DOWNLOAD_KEY: {"deno": True}}

    def fetch_formats(source, args):
        seen["fetches"] += 1
        assert common.video_id_from_url(source), f"not a video address: {source}"
        fresh = {"id": common.video_id_from_url(source), "duration": 600,
                 "formats": json.loads(json.dumps(seen.get("fresh", FORMATS)))}
        videofile.note_no_formats(fresh, [seen["said"]] if seen.get("said") else [])
        return fresh

    def yt_download(fresh, opts):
        seen["downloads"].append(opts)
        if seen.get("error"):
            raise cli.yt_dlp.utils.DownloadError("ERROR: HTTP Error 403: Forbidden")
        if opts["format"] in seen.get("fail", {}):   # one format fails: {format_id: error}
            error = seen["fail"][opts["format"]]
            if error is OFFLINE:   # a lost connection: YouTube's own name is gone too
                monkeypatch.setattr(fetching, "connected", lambda: False)
            raise error
        # the name is a yt-dlp template ("%" must come as "%%"); the extension
        # is the merged mp4, or the single format's own (m4a for audio)
        ext = "mp4" if "+" in opts["format"] else next(
            f["ext"] for f in fresh["formats"] if f["format_id"] == opts["format"])
        Path(opts["outtmpl"]["default"] % {"ext": ext}).write_bytes(b"x" * 1234)

    monkeypatch.setattr(cli, "fetch_info", fetch_info)
    monkeypatch.setattr(videofile, "fetch_formats", fetch_formats)
    monkeypatch.setattr(videofile, "yt_download", yt_download)
    monkeypatch.setattr(videofile.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(cli.time, "sleep", seen["sleeps"].append)
    monkeypatch.setattr(cli.random, "uniform", lambda a, b: 9.0)
    return seen


def page(folder):
    return next(folder.glob("*TESTVIDEO01*.html"))


# Parameters ------------------------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    ("", (None, None, False)),
    ("720p", (720, None, False)),          # any frame rate, the highest first
    ("720P30", (720, 30, False)),          # any case of letters
    (" ovr , 480p ", (480, None, True)),
    ("1080p60", (1080, 60, False)),
])
def test_video_parameters(value, expected):
    spec = cli.video_spec(value)
    assert (spec["height"], spec["fps"], spec["ovr"]) == expected
    assert spec["text"] == value.strip().lower()


@pytest.mark.parametrize("value, message", [
    (URL, "is not a parameter (use a quality such as 720p or 720p30, audio:CODE, ovr or "
          "formats; subtitles: --transcript srt); the video's address goes before --video"),
    ("720p,formats", "'formats' lists the formats and downloads nothing, so it goes alone: "
                     "--video formats"),
    ("FORMATS,", "'formats' lists the formats"),
    ("audio:pl!", "'audio:pl!': write audio:CODE or audio:CODE.ROLE"),
    ("audio:pl.auto_dubbed", "write audio:CODE or audio:CODE.ROLE, e.g. audio:pl"),
    ("audio:", "'audio:' is not a parameter"),
    ("hd", "'hd' is not a parameter"),
    ("700p", "'700p' is not a parameter"),            # not a quality YouTube names
    ("2160p", "'2160p' is above 1080p; yt2html downloads up to 1080p"),
    ("720p,480p", "give one quality only"),
    ("720p0", "no such frame rate"),
    ("ovr,ovr", "'ovr' is given more than once"),
    ("720p,,ovr", "empty item"),
])
def test_video_parameter_errors(value, message):
    with pytest.raises(argparse.ArgumentTypeError, match=re.escape(message)):
        cli.video_spec(value)


def test_video_option_order(capsys):
    # the documented way: the address first
    args = cli.parse_args([URL, "--video"])
    assert args.sources == [URL] and args.video["height"] is None
    # with parameters the order is free; "=" works too
    assert cli.parse_args(["--video", "720p30", URL]).video["fps"] == 30
    assert cli.parse_args(["--video=720p", URL]).video["height"] == 720
    assert cli.parse_args(["--video", "--json", "add", URL]).video["text"] == ""
    assert cli.parse_args([URL]).video is None
    # the one mistake: the address taken as the parameters
    with pytest.raises(SystemExit):
        cli.parse_args(["--video", URL])
    assert "the video's address goes before --video" in capsys.readouterr().err


@pytest.mark.parametrize("options, message", [
    (["--json", "use:given"], "--video needs YouTube, so it cannot be used with --json use"),
    (["--index-only", "list.txt"], "--index-only downloads nothing and only makes the index, "
                                   "so it cannot be used with --video"),
    (["--video", "formats"], "--video is given more than once"),   # one --video: download or list
])
def test_video_refuses_options(capsys, options, message):
    with pytest.raises(SystemExit):
        cli.parse_args([URL, "--video", *options])
    assert message in capsys.readouterr().err


def test_formats_is_a_listing_not_a_download():
    # --video formats (--video-formats until 0.17.0; the user, 28.12.2026)
    args = cli.parse_args([URL, "--video", "Formats"])
    assert args.video_formats and args.video is None
    args = cli.parse_args([URL, "--video", "720p"])
    assert not args.video_formats and args.video["height"] == 720
    assert not cli.parse_args([URL]).video_formats


# The download ----------------------------------------------------------------

def test_video_after_the_page(tmp_path, youtube, capsys):
    # the fresh list (one more format than the page had) replaces the old one
    youtube["fresh"] = FORMATS + [vfmt("135", 480, "avc1.4d401e", 50 * MB)]
    assert cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"]) == 0
    html_path = page(tmp_path)
    video = html_path.with_suffix(".mp4")
    assert video.read_bytes() == b"x" * 1234           # named like the page
    opts = youtube["downloads"][0]
    assert opts["format"] == "399+140" and opts["merge_output_format"] == "mp4"
    assert opts["quiet"] and not opts["noprogress"] and not opts["overwrites"]
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if line.startswith("[yt2html] ")]
    steps = [line.split(":")[0] for line in lines if re.match(r"\[yt2html\] (Saved|Video|Updated)", line)]
    assert steps == ["[yt2html] Saved metadata", "[yt2html] Saved page", "[yt2html] Video",
                     "[yt2html] Video", "[yt2html] Saved video", "[yt2html] Updated metadata",
                     "[yt2html] Updated page"]
    assert "[yt2html] Video: fetching the current list of formats..." in out
    assert "[yt2html] Video: 1080p, 25 fps av1 + en aac, mp4, ~309 MB" in out
    assert f"[yt2html] Saved video: {video} (1 MB)" not in out    # 1234 bytes: "<1 MB"
    assert f"[yt2html] Saved video: {video} (<1 MB)" in out
    # the page again: what was downloaded, in yellow
    html = html_path.read_text("utf-8")
    assert row(html, "Video file") == (f"downloaded {TODAY}: 1080p, 25 fps av1 + en aac, mp4, "
                                       "&lt;1 MB; Deno at download: yes")
    assert marked(html, "chosen") == ["~309 MB", "~9 MB"] and marked(html, "planned") == []
    # the data: the result and the list it was chosen from
    saved = json.loads(html_path.with_suffix(".info.json").read_text("utf-8"))
    assert saved[common.VIDEO_KEY] == {
        "date": dt.date.today().isoformat(), "parameters": "", "video": {
            "file": video.name, "size": 1234, "date": dt.date.today().isoformat(),
            "quality": "1080p, 25 fps", "codec": "av1", "video_format": "399",
            "audio": "en", "audio_codec": "aac", "audio_format": "140"}}
    assert [f["format_id"] for f in saved["formats"]] == [f["format_id"] for f in FORMATS] + ["135"]
    # the Command row: the files belong to the copy, right after the id
    assert row(html, "Command").startswith("yt2html TESTVIDEO01 --video")


def test_video_limit_and_both_marks(tmp_path, youtube):
    assert cli.main([URL, "-o", str(tmp_path), "--video", "720p"]) == 0
    assert youtube["downloads"][0]["format"] == "398+140"
    html = page(tmp_path).read_text("utf-8")
    # downloaded in yellow, the planned default stays blue
    assert marked(html, "chosen") == ["~159 MB", "~9 MB"] and marked(html, "planned") == ["~309 MB"]
    assert row(html, "Video file").startswith(f"downloaded {TODAY}: 720p, 25 fps av1 + en aac")


def test_video_frame_rate_limit(info):
    info["formats"] = [vfmt("302", 720, "avc1.4d401f", 90 * MB, fps=60),
                       vfmt("136", 720, "avc1.4d401f", 60 * MB, fps=30), afmt("140", "mp4a.40.2", 9 * MB)]
    choice = videofile.video_choice(info)
    take = lambda value: videofile.choose_variant(choice, cli.video_spec(value))["format"]["format_id"]
    assert take("720p") == "302" and take("720p30") == "136" and take("") == "302"
    assert videofile.choose_variant(choice, cli.video_spec("480p")) is None
    assert videofile.limit_text(cli.video_spec("720p30")) == "720p30"
    assert videofile.limit_text(cli.video_spec("")) == "1080p"


def test_video_file_already_there(tmp_path, youtube, capsys):
    cli.main([URL, "-o", str(tmp_path), "--video"])
    capsys.readouterr()
    # again: the page is skipped, the video too, and YouTube is not asked
    assert cli.main([URL, "-o", str(tmp_path), "--video"]) == 0
    out = capsys.readouterr().out
    assert "Skipped (page exists)" in out
    assert f"Video skipped (file exists): {page(tmp_path).with_suffix('.mp4')}. Add \"ovr\" " \
           "to --video to download it again." in out
    assert youtube["fetches"] == 1
    # again: downloaded again, yt-dlp told to overwrite
    assert cli.main([URL, "-o", str(tmp_path), "--video", "ovr"]) == 0
    assert youtube["fetches"] == 2 and youtube["downloads"][-1]["overwrites"] is True


def test_video_for_an_existing_page(tmp_path, youtube, capsys):
    cli.main([URL, "-o", str(tmp_path)])
    before = page(tmp_path).read_text("utf-8")
    capsys.readouterr()
    # the page is there: only the video is downloaded, the page stays as it is
    assert cli.main([URL, "-o", str(tmp_path), "--video"]) == 0
    out = capsys.readouterr().out
    assert "Saved video:" in out and "Updated page" not in out
    assert page(tmp_path).read_text("utf-8") == before


def test_video_part_files_are_not_a_video(tmp_path, youtube):
    cli.main([URL, "-o", str(tmp_path)])
    # one format of an interrupted download: not taken as the video
    (tmp_path / (page(tmp_path).stem + ".f399.mp4")).write_bytes(b"x")
    # yt-dlp's file of a joining that did not finish (Ctrl+C, a full disk): cut short
    (tmp_path / (page(tmp_path).stem + ".temp.mp4")).write_bytes(b"half")
    assert videofile.video_files_for({"id": "TESTVIDEO01"}, tmp_path) == []
    assert cli.main([URL, "-o", str(tmp_path), "--video"]) == 0
    assert youtube["downloads"]


def test_video_without_ffmpeg(tmp_path, youtube, monkeypatch, capsys):
    monkeypatch.setattr(videofile.shutil, "which", lambda name: None)
    monkeypatch.setattr(cli.sys, "platform", "win32")
    assert cli.main([URL, "-o", str(tmp_path), "--video"]) == 0   # the page is made
    out = capsys.readouterr().out
    assert ("Video skipped: ffmpeg not found (it joins image and sound). Install it: "
            "winget install --id Gyan.FFmpeg -e, then open a new terminal.") in out
    assert page(tmp_path) and youtube["fetches"] == 0 and not youtube["downloads"]
    monkeypatch.setattr(cli.sys, "platform", "darwin")
    assert videofile.install_hint("ffmpeg") == "brew install ffmpeg"
    monkeypatch.setattr(cli.sys, "platform", "freebsd")      # other systems: Linux's
    assert videofile.install_hint("deno").startswith("curl -fsSL https://deno.land")


def test_video_nothing_to_take(tmp_path, youtube, capsys):
    youtube["fresh"] = [vfmt("244", 480, "vp9", 50 * MB), afmt("140", "mp4a.40.2", 9 * MB)]
    assert cli.main([URL, "-o", str(tmp_path), "--video", "480p"]) == 0
    assert ("Video skipped: no AV1 or H.264 image up to 480p (see Video formats on the page)."
            in capsys.readouterr().out)
    youtube["fresh"] = [{"format_id": "sb0", "ext": "mhtml", "vcodec": "none", "acodec": "none"}]
    assert cli.main([URL, "-o", str(tmp_path), "--video", "ovr"]) == 0
    assert ("Video skipped, YouTube sent no video or audio formats without a message. This "
            "usually passes, so try again later.\n" in capsys.readouterr().out)
    youtube["fresh"] = [vfmt("399", 1080, "av01.0.08M.08", 300 * MB)]
    cli.main([URL, "-o", str(tmp_path), "--video", "ovr"])
    assert "Video skipped: no audio track in the list." in capsys.readouterr().out
    assert not youtube["downloads"]


def test_video_download_fails(tmp_path, youtube, capsys):
    youtube["error"] = True
    assert cli.main([URL, "-o", str(tmp_path), "--video"]) == 1
    out = capsys.readouterr().out
    assert ("Video FAILED: HTTP Error 403: Forbidden. The page is saved; run the same command "
            "again to retry.") in out
    assert row(page(tmp_path).read_text("utf-8"), "Video file").startswith("not downloaded")


def test_video_notes_once(tmp_path, youtube, monkeypatch, capsys):
    monkeypatch.setattr(videofile.shutil, "which", lambda name: None if name == "deno" else name)
    monkeypatch.setattr(cli.yt_dlp.version, "__version__", "2020.01.01")
    playlist = "https://www.youtube.com/playlist?list=PLtest1234567890"
    entries = [{"_type": "url", "id": f"TESTVIDEO0{n}", "title": f"Episode {n}",
                "url": f"https://www.youtube.com/watch?v=TESTVIDEO0{n}"} for n in (1, 2)]
    monkeypatch.setattr(fetching, "fetch_playlist", lambda source, args: {"title": "Test playlist",
                                                                   "entries": entries})
    assert cli.main([playlist, "-o", str(tmp_path), "--video"]) == 0
    out = capsys.readouterr().out
    assert out.count("Note: no JavaScript runtime (Deno) found, so YouTube may offer fewer "
                     "formats. Install it: ") == 1
    assert out.count("days old; if the download fails, update: uv tool upgrade "
                     "yt-video-archiver") == 1
    # a pause between the two videos, not before the first or after the last
    assert youtube["sleeps"] == [9.0] and out.count("Waiting 9 s before the next video...") == 1
    assert ("Done: 2 saved, 0 skipped (page exists), 0 failed. Videos: 2 downloaded, "
            "0 skipped, 0 failed.") in out
    # again: nothing asked of YouTube, so no pause; the files there count as skipped
    youtube["sleeps"].clear()
    cli.main([playlist, "-o", str(tmp_path), "--video"])
    assert youtube["sleeps"] == []
    assert "Videos: 0 downloaded, 2 skipped, 0 failed." in capsys.readouterr().out


def test_video_title_with_percent_and_unknown_language(tmp_path, youtube, monkeypatch):
    fetch = cli.fetch_info
    monkeypatch.setattr(cli, "fetch_info", lambda source, args: {**fetch(source, args),
                                                                "title": "100% real"})
    youtube["fresh"] = [vfmt("399", 1080, "av01.0.08M.08", 300 * MB),
                        afmt("140", "mp4a.40.2", 9 * MB, language=None, preference=None)]
    assert cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"]) == 0
    html_path = page(tmp_path)
    assert html_path.name.startswith("100% real") and html_path.with_suffix(".mp4").exists()
    saved = json.loads(html_path.with_suffix(".info.json").read_text("utf-8"))
    assert saved[common.VIDEO_KEY]["video"]["audio"] is None   # no language in the data
    assert " av1 + aac, mp4, " in row(html_path.read_text("utf-8"), "Video file")


def test_yt_dlp_age():
    today = dt.date(2026, 11, 12)
    assert videofile.yt_dlp_age("2026.10.26", today) == 17
    assert videofile.yt_dlp_age("2026.09.01.1", today) == 72    # a fourth part
    assert videofile.yt_dlp_age("unknown", today) is None


# Extra audio tracks (audio:) ------------------------------------------------------

def dub(fid, language, kind, acodec="mp4a.40.2", size=9 * MB):
    """An audio format with YouTube's kind of track in its address, as in real data."""
    xtags = urllib.parse.quote(f"acont={kind}:lang={language}")
    return {**afmt(fid, acodec, size, language=language, preference=-1),
            "url": f"https://rr.googlevideo.com/videoplayback?itag=140&xtags={xtags}&mime=audio"}


DUBS = [vfmt("399", 1080, "av01.0.08M.08", 300 * MB),
        dub("140", "en", "original"), dub("251", "en", "original", "opus", 8 * MB),
        dub("140-1", "pl", "dubbed"), dub("140-2", "pl", "dubbed-auto"),
        dub("140-3", "de-DE", "dubbed-auto"), dub("140-4", "es-US", "dubbed"),
        dub("140-5", "es-ES", "dubbed"), dub("140-6", "ru", "descriptive"),
        dub("251-7", "fr", "dubbed", "opus"), dub("140-8", "ja", "commentary")]


def test_audio_parameters():
    spec = cli.video_spec("720p,Audio:PL,audio:de-de.Auto-Dubbed")
    assert spec["audio"] == [("pl", None, "Audio:PL"), ("de-DE", "auto-dubbed",
                                                        "audio:de-de.Auto-Dubbed")]
    assert spec["height"] == 720


@pytest.mark.parametrize("text, expected", [
    ("audio:pl", ["pl", "dubbed"]),                 # by the author before YouTube's
    ("audio:pl.auto-dubbed", ["pl", "auto-dubbed"]),
    ("audio:de", ["de-DE", "auto-dubbed"]),         # the language finds the region
    ("audio:de-de", ["de-DE", "auto-dubbed"]),      # any case
    ("audio:es", ["es-ES", "dubbed"]),              # two regions: the first by code
    ("audio:es-US", ["es-US", "dubbed"]),
    ("audio:ru.descriptive", ["ru", "descriptive"]),
    ("audio:ja.commentary", ["ja", "commentary"]),  # a kind this video has
    ("audio:de-AT", '"audio:de-AT" not available'),   # another region: no
    ("audio:ru", '"audio:ru" not available'),         # an audio description only if asked
    ("audio:fr", '"audio:fr" not available'),         # no aac format to add
    ("audio:fil", '"audio:fil" not available'),
    ("audio:it.commentary", '"audio:it.commentary" not available'),
    ("audio:pl.autodubbed", '"audio:pl.autodubbed" not recognised'),
    ("audio:en", '"audio:en" is already in the video'),
    ("audio:en.original", '"audio:en.original" is already in the video'),
])
def test_audio_resolution(info, text, expected):
    info["formats"] = json.loads(json.dumps(DUBS))
    choice = videofile.video_choice(info)
    found, messages, _, _ = videofile.resolve_audio(choice, cli.video_spec(text)["audio"])
    assert (found, messages) == (([tuple(expected)], []) if isinstance(expected, list)
                                 else ([], [expected]))


def test_audio_one_track_twice(info):
    # two codes for one track (the language finds its region): taken once, with a message
    info["formats"] = json.loads(json.dumps(DUBS))
    choice = videofile.video_choice(info)
    found, messages, _, _ = videofile.resolve_audio(choice, cli.video_spec("audio:de,audio:de-DE")["audio"])
    assert found == [("de-DE", "auto-dubbed")]
    assert messages == ['"audio:de-DE" gives the same track as "audio:de"; taken once']
    # two roles of one language: two tracks
    found, *_ = videofile.resolve_audio(choice, cli.video_spec("audio:pl.dubbed,audio:pl.auto-dubbed")["audio"])
    assert found == [("pl", "dubbed"), ("pl", "auto-dubbed")]


@pytest.mark.parametrize("value, message", [
    ("audio:jp", "'audio:jp': 'jp' is not a language code (e.g. pl, en, pt-BR)"),
    ("audio:pl,audio:PL", "'audio:PL' is given more than once"),
    ("audio:pl,audio:pl.dubbed", "'audio:pl' and 'audio:pl.dubbed': give the language alone or "
                                 "with a role each time, not both"),
])
def test_audio_items_checked_at_once(value, message):
    # a mistyped language or an unclear repetition: before anything is fetched
    with pytest.raises(argparse.ArgumentTypeError, match=re.escape(message)):
        cli.video_spec(value)


def test_audio_with_the_video(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl,audio:en",
                     "--json", "add"]) == 0
    html_path = page(tmp_path)
    track = html_path.with_name(html_path.stem + ".pl.dubbed.m4a")
    assert track.exists() and html_path.with_suffix(".mp4").exists()
    assert [o["format"] for o in youtube["downloads"]] == ["399+140", "140-1"]
    out = capsys.readouterr().out
    assert ('[yt2html] Audio: "audio:en" is already in the video.\n'
            "[yt2html]   Tracks to add: dubbed: es-ES, es-US, pl; auto-dubbed: de-DE, pl; "
            "descriptive: ru; commentary: ja\n") in out
    assert "[yt2html] Audio: pl (dubbed), m4a, ~9 MB" in out
    assert f"[yt2html] Saved audio: {track} (<1 MB)" in out
    html = html_path.read_text("utf-8")
    assert row(html, "Video file") == (f"downloaded {TODAY}: 1080p, 25 fps av1 + en aac, mp4, "
                                       "&lt;1 MB; extra audio m4a: pl (dubbed), &lt;1 MB; "
                                       "Deno at download: yes")
    assert marked(html, "chosen") == ["~309 MB", "~9 MB", "~9 MB"]   # image, en, pl
    saved = json.loads(html_path.with_suffix(".info.json").read_text("utf-8"))
    assert saved[common.VIDEO_KEY]["extra_audio"] == [
        {"audio": "pl", "role": "dubbed", "file": track.name, "size": 1234,
         "date": dt.date.today().isoformat(), "audio_format": "140-1"}]


def test_audio_files_on_their_own(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path)])           # the page only
    (tmp_path / (page(tmp_path).stem + ".mp4")).write_bytes(b"v")   # a video already there
    capsys.readouterr()
    # the video is skipped, the track is added (YouTube asked for the list)
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:de"]) == 0
    out = capsys.readouterr().out
    assert "Video skipped (file exists)" in out and "Saved audio:" in out
    assert [o["format"] for o in youtube["downloads"]] == ["140-3"]
    assert "Updated page" not in out                   # the page existed: left as it is
    # again: both there, nothing downloaded; "ovr" takes both again
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:de"]) == 0
    out = capsys.readouterr().out
    assert "Audio skipped (file exists): " in out and 'Add "ovr" to --video' in out
    assert len(youtube["downloads"]) == 1
    args = cli.parse_args([URL, "-o", str(tmp_path), "--video", "audio:de"])
    result, _, new = videofile.download_video(URL, args, page(tmp_path), set())
    assert not new and result["extra_audio"] == [            # nothing new, both described
        {"audio": "de-DE", "role": "auto-dubbed", "file": page(tmp_path).stem
         + ".de-DE.auto-dubbed.m4a", "size": 1234}]
    assert result["video"] == {"file": page(tmp_path).stem + ".mp4", "size": 1}
    (tmp_path / (page(tmp_path).stem + ".de-DE.auto-dubbed.m4a")).unlink()
    assert videofile.download_video(URL, args, page(tmp_path), set())[2]   # the track: new
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:de,ovr"])
    assert [o["format"] for o in youtube["downloads"][-2:]] == ["399+140", "140-3"]
    assert all(o["overwrites"] for o in youtube["downloads"][-2:])


def test_audio_only_with_a_new_page(tmp_path, youtube, monkeypatch):
    # the page is made now, the video was there before: the row names both
    youtube["fresh"] = DUBS
    monkeypatch.setattr(common, "existing_page", lambda folder, ident: None)
    name = videofile.output_path({**cli.fetch_info(URL, None)}, tmp_path)
    Path(name).with_suffix(".mp4").write_bytes(b"v")
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl.auto-dubbed"]) == 0
    html = Path(name).read_text("utf-8")
    assert row(html, "Video file").startswith(
        f"downloaded {TODAY}: extra audio m4a: pl (auto-dubbed), &lt;1 MB; "
        f"next to the page: video {Path(name).stem}.mp4, &lt;1 MB; ")
    assert marked(html, "chosen") == ["~9 MB"]          # only the track downloaded now


def test_audio_needs_no_image_within_the_limit(tmp_path, youtube):
    # the video is there; the list has no AV1 or H.264 within 480p: the track still comes
    youtube["fresh"] = [vfmt("244", 480, "vp9", 50 * MB)] + DUBS[1:]
    cli.main([URL, "-o", str(tmp_path)])
    (tmp_path / (page(tmp_path).stem + ".mp4")).write_bytes(b"v")
    assert cli.main([URL, "-o", str(tmp_path), "--video", "480p,audio:pl"]) == 0
    assert [o["format"] for o in youtube["downloads"]] == ["140-1"]


# The player with another audio track ----------------------------------------------

def test_player_audio_switches(info):
    # none without extra tracks
    assert 'class="buttons audio"' not in player.render_page_player(["x"], language="en")
    html = player.render_page_player(
        ["x"], language="en-US", original_label="English (US), original",
        audio_tracks=[("pl", "T [id].pl.auto-dubbed.m4a", "Polish, auto-dubbed",
                       "01 T [id].pl.auto-dubbed.m4a", ".pl.auto-dubbed.m4a"),
                      ("de-DE", "a&b.m4a", "German (DE), auto-dubbed", "", ".de-DE.auto-dubbed.m4a")])
    row_html = re.search(r'<div class="buttons audio">(.*?)</div>', html).group(1)
    # codes on the buttons; the language and role only as the spoken name (aria-label)
    assert row_html == (
        '<button type="button" class="original" data-audio="" data-lang="en-US" aria-pressed="true" '
        'aria-label="English (US), original">en-US</button>'
        '<button type="button" data-audio="T [id].pl.auto-dubbed.m4a" data-lang="pl" '
        'data-found="01 T [id].pl.auto-dubbed.m4a" data-suffix=".pl.auto-dubbed.m4a" '
        'aria-pressed="false" aria-label="Polish, auto-dubbed">pl</button>'
        '<button type="button" data-audio="a&amp;b.m4a" data-lang="de-DE" data-found="" '
        'data-suffix=".de-DE.auto-dubbed.m4a" aria-pressed="false" '
        'aria-label="German (DE), auto-dubbed">de-DE</button>')
    # the buttons' rows first, the sentences under the last one (the user, 29.11.2026)
    assert html.index('class="buttons audio"') < html.index('class="now-playing"') < html.index('</aside>')
    # an original of an unknown language
    assert 'aria-label="Original audio">orig</button>' in player.render_page_player(
        ["x"], audio_tracks=[("pl", "p.m4a", "Polish, dubbed", "", ".pl.dubbed.m4a")])
    assert 'aria-label="a&lt;b">a&lt;b</button>' in player.render_page_player(
        ["x"], audio_tracks=[("a<b", "p.m4a", "a<b", "", ".a<b.m4a")])
    # the page: the tracks --video downloaded with it, not files found next to it
    info["formats"] = json.loads(json.dumps(DUBS))
    assert 'class="buttons audio"' not in render_page(info)
    info[common.VIDEO_KEY] = {"date": "2026-11-12", "parameters": "audio:pl", "extra_audio": [
        {"audio": "pl", "role": "dubbed", "file": "T.pl.dubbed.m4a", "size": 1, "audio_format": "140-1"}]}
    page_html = render_page(info)
    assert ('<button type="button" class="original" data-audio="" data-lang="en" aria-pressed="true" '
            'aria-label="en, original">en</button>'
            '<button type="button" data-audio="T.pl.dubbed.m4a" data-lang="pl" data-found="" '
            'data-suffix=".pl.dubbed.m4a" aria-pressed="false" '
            'aria-label="pl, dubbed">pl</button>' in page_html)   # names: the table's (here codes)
    # with names in the data (yt-dlp's format note), the table's language name
    for f in info["formats"]:
        if f["format_id"] == "140-1":
            f["format_note"] = "Polish, medium"
        if f["format_id"] == "140":
            f["format_note"] = "English original (default), medium"
    page_html = render_page(info)
    assert 'aria-label="Polish, dubbed">pl</button>' in page_html
    assert 'aria-label="English, original">en</button>' in page_html
    # the script (the tracks found, greyed, played: test_players.py): a file
    # that fails only when its track is turned on gives way to the next name,
    # the last one to the original
    js = player.PAGE_PLAYER_JS
    assert "if (i + 1 < names.length) { load(i + 1); return; }" in js
    assert "button.disabled = true;" in js and "setAudio(panel.querySelector('[data-audio=\"\"]'));" in js
    # averaged over a second, corrected only between 80 and 20 ms (each speed
    # change can click), set to the video's time only when a second off
    assert "gaps = gaps.concat(dub.currentTime - video.currentTime).slice(-4);" in js
    assert "if (Math.abs(off) > 1) { dub.currentTime = video.currentTime; gaps = []; return; }" in js
    assert "if (Math.abs(off) > 0.08) nudging = true;" in js
    assert "else if (Math.abs(off) < 0.02) nudging = false;" in js
    assert "if (dub.playbackRate !== rate) dub.playbackRate = rate;" in js


def render_page(info):
    return render.render_page(info, None, {}, dt.date(2026, 11, 12))


# Subtitles in the list of formats ----------------------------------------------------------

TT = "https://www.youtube.com/api/timedtext?v=TESTVIDEO01&expire=1&lang="
HLS = "https://manifest.googlevideo.com/api/manifest/hls_timedtext_playlist/id/1"
SUBTITLES = {
    "subtitles": {"en": [{"ext": "json3", "url": TT + "en&fmt=json3"}],
                  "pt-BR": [{"ext": "json3", "url": TT + "pt-BR&fmt=json3"}],
                  "my": [{"ext": "vtt", "url": HLS, "protocol": "m3u8_native"}],   # HLS only
                  "live_chat": [{"ext": "json", "url": "https://example.com/chat"}]},
    "automatic_captions": {"en-orig": [{"ext": "json3", "url": TT + "en&kind=asr&fmt=json3"}],
                           "de-orig": [{"ext": "json3", "url": TT + "de&kind=asr&fmt=json3"}],
                           "pl": [{"ext": "json3", "url": TT + "en&kind=asr&tlang=pl"}]},  # yt-dlp's
}
PAGE_DATA = {common.CAPTION_KEY: {"language": "en", "kind": "asr"},
             common.TRANSLATIONS_KEY: {"en": "English", "pl": "Polish", "de": "German",
                                       "fr": "French"}}


def sub_data():
    return {**json.loads(json.dumps(SUBTITLES)), **PAGE_DATA,
            "formats": json.loads(json.dumps(FORMATS))}


def json3(text: str) -> bytes:
    """One cue in YouTube's json3 format (what a subtitles track is fetched as)."""
    return json.dumps({"events": [{"tStartMs": 1000, "dDurationMs": 1000,
                                   "segs": [{"utf8": text}]}]}).encode()


def test_video_formats_lists_subtitles(info):
    info.update(sub_data())
    lines = videofile.format_list(info)
    assert lines[-3:] == ["subtitles (srt):", "  by the author: en, pt-BR", "  auto-generated: de, en"]
    info["subtitles"], info["automatic_captions"] = {}, {}
    assert videofile.format_list(info)[-1] == "subtitles: none"


def test_player_spoken_names_and_speeds():
    html = player.render_page_player(["x"])
    for label in ("Position", "To the start", "10 seconds back", "Repeat sentence", "Play",
                  "10 seconds forward", "To the end"):
        assert f'aria-label="{label}">' in html
    assert re.findall(r'aria-label="Speed ([0-9.]+)">', html) == list(player.PLAYER_SPEEDS)
    assert player.PLAYER_SPEEDS == ("0.25", "0.5", "0.75", "1", "1.25", "1.5", "1.75", "2")
    # the extra track never slower than 0.25× (Firefox mutes slower sound)
    assert "var rate = Math.max(0.25, video.playbackRate * (nudging" in player.PAGE_PLAYER_JS


def test_language_names_and_the_guessed_original(info):
    # an audio track without a language, the author's subtitles with names (as TED)
    info["formats"] = [vfmt("399", 1080, "av01.0.08M.08", 300 * MB),
                       afmt("140", "mp4a.40.2", 9 * MB, language=None, preference=None)]
    info["subtitles"] = {"en": [{"ext": "json3", "url": TT + "en", "name": "English"}],
                         "zh-CN": [{"ext": "json3", "url": TT + "zh-CN", "name": "Chinese (China)"}],
                         "pt-BR": [{"ext": "json3", "url": TT + "pt-BR", "name": "Portuguese (Brazil)"}]}
    info["automatic_captions"] = {}
    info[common.CAPTION_KEY] = {"language": "en", "kind": "manual"}
    info[common.TRANSLATIONS_KEY] = {"en": "English", "pt": "Portuguese"}
    html = render_page(info)
    table = re.search(r"<caption>languages</caption>(.*?)</table>", html).group(1)
    names = re.findall(r"<tr><td>([^<]*)</td><td>([^<]*)</td>", table)
    # the original: the transcript's language; names from the author's subtitles
    # before YouTube's list ("Portuguese (Brazil)", not "Portuguese")
    assert names == [("en", "English"), ("pt-BR", "Portuguese (Brazil)"), ("zh-CN", "Chinese (China)")]
    assert "<td>original</td>" in table and "original audio: en" in html
    assert "<caption>image (sizes include the audio: en aac)</caption>" in html
    # a note of the audio format comes before the subtitles' name
    info["formats"][1].update(language="en-US", format_note="English (US) original (default), medium")
    assert ("<td>en-US</td><td>English (US)</td>" in render_page(info))
    # nothing to go by: unknown, as before
    info["formats"][1].update(language=None, format_note=None)
    info[common.CAPTION_KEY] = None
    assert "<td>–</td><td>unknown</td>" in render_page(info)


def test_video_guesses_the_language_with_the_page(tmp_path, youtube, monkeypatch, capsys):
    # the fresh list has no language; the page's data (made now) gives the guess
    youtube["fresh"] = [vfmt("399", 1080, "av01.0.08M.08", 300 * MB),
                        afmt("140", "mp4a.40.2", 9 * MB, language=None, preference=None)]
    fetch = cli.fetch_info
    monkeypatch.setattr(cli, "fetch_info", lambda s, a: {
        **fetch(s, a), "formats": json.loads(json.dumps(youtube["fresh"])),
        common.CAPTION_KEY: {"language": "en", "kind": "manual"},
        "subtitles": {"en": [{"ext": "json3", "url": TT + "en"}]}})
    assert cli.main([URL, "-o", str(tmp_path), "--video"]) == 0
    assert "[yt2html] Video: 1080p, 25 fps av1 + en aac, mp4, ~309 MB" in capsys.readouterr().out
    assert " av1 + en aac, mp4, " in row(page(tmp_path).read_text("utf-8"), "Video file")


def rename_all(folder, prefix):
    """The user's numbering: every file of the video gets the same prefix."""
    for path in sorted(folder.glob("*TESTVIDEO01*")):
        path.rename(path.with_name(prefix + path.name))


def test_ovr_starts_from_scratch_with_the_files_found(tmp_path, youtube, capsys):
    # day 1: page, video and a track, with the data; day 2: everything again from YouTube
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"])
    data_path = page(tmp_path).with_suffix(".info.json")
    day = common.format_date(json.loads(data_path.read_text("utf-8"))[common.ARCHIVED_KEY])
    data = json.loads(data_path.read_text("utf-8"))   # a note --video makes anew now
    data[common.NOT_SAVED_KEY] = {"audio de": {"reason": "r", "again": True}}
    data_path.write_text(json.dumps(data), encoding="utf-8")
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--page", "ovr", "--video", "audio:pl",
                     "--json", "add"]) == 0
    out = capsys.readouterr().out
    assert len(youtube["downloads"]) == 2                     # nothing downloaded again
    assert "Audio skipped (file exists)" in out and "Updated page" in out
    # the saved data are not read: what they said about the files is named as lost
    assert (f"Replacing the saved data from {day}: {data_path} (lost: the record of the "
            "video file (1080p, 25 fps av1) and of extra audio pl (dubbed))") in out
    html = page(tmp_path).read_text("utf-8")
    assert row(html, "Video file").startswith("next to the page: video ")
    assert 'data-audio="' + page(tmp_path).stem + '.pl.dubbed.m4a"' in html   # the switch
    saved = json.loads(data_path.read_text("utf-8"))
    assert "date" not in saved[common.VIDEO_KEY]["video"]
    assert list(tmp_path.glob("*.info.json")) == [data_path]     # replaced in its file


def test_without_json_the_saved_data_are_not_read(tmp_path, youtube, capsys):
    # data saved earlier describe the files; a page made without --json does not read them
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"])
    data_path = page(tmp_path).with_suffix(".info.json")
    data = data_path.read_bytes()
    assert cli.main([URL, "-o", str(tmp_path), "--page", "ovr", "--video", "audio:pl"]) == 0
    assert row(page(tmp_path).read_text("utf-8"), "Video file").startswith("next to the page: ")
    assert data_path.read_bytes() == data                      # and not written either


def test_json_write_with_nothing_missing_leaves_page_and_files(tmp_path, youtube, capsys):
    # the files and the data are there: nothing is asked, nothing is written
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"])
    data_path, html_path = page(tmp_path).with_suffix(".info.json"), page(tmp_path)
    before = data_path.stat().st_mtime_ns, html_path.stat().st_mtime_ns
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    out = capsys.readouterr().out
    assert "the page stays as it is unless --video adds files" in out
    assert "Updated page" not in out and "Saved page" not in out
    assert "not made from these saved data" not in out
    assert (data_path.stat().st_mtime_ns, html_path.stat().st_mtime_ns) == before
    assert len(youtube["downloads"]) == 2
    # the data changed without the page: it is made again from them, the files stay
    edited = data_path.read_text("utf-8").replace('"title": "', '"title": "Edited ', 1)
    data_path.write_text(edited, encoding="utf-8")
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    assert "Edited " in html_path.read_text("utf-8") and len(youtube["downloads"]) == 2
    assert data_path.read_text("utf-8") == edited
    # a track that is not there yet: downloaded, then the data and the page follow
    (tmp_path / (html_path.stem + ".pl.dubbed.m4a")).unlink()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    out = capsys.readouterr().out
    assert len(youtube["downloads"]) == 3 and "Updated page" in out
    assert "describe them now" not in out                         # (downloaded: said by itself)
    assert (render.read_page_metadata(html_path)["yt2html:data"]
            == render.data_mark(data_path.read_bytes()))          # made again from them
    saved = json.loads(data_path.read_text("utf-8"))
    assert saved[common.VIDEO_KEY]["video"]["date"] == dt.date.today().isoformat()  # kept


def test_renamed_files_are_found_and_described(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"])
    rename_all(tmp_path, "01 ")
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--page", "ovr", "--video", "audio:pl",
                     "--json", "add"]) == 0
    assert len(youtube["downloads"]) == 2                     # recognised under the new names
    html_path = page(tmp_path)
    assert html_path.name.startswith("01 ")                   # the page keeps its name
    html = html_path.read_text("utf-8")
    track = html_path.stem + ".pl.dubbed.m4a"
    assert f'data-audio="{track}" data-lang="pl" data-found="{track}"' in html
    assert row(html, "Video file").startswith("next to the page: video 01 ")   # ovr: from scratch
    assert sorted(p.name[:3] for p in tmp_path.iterdir()) == ["01 "] * 4   # html, json, mp4, m4a


def test_a_rebuild_finds_renamed_tracks(tmp_path, youtube):
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"])
    old = page(tmp_path).stem
    rename_all(tmp_path, "02 ")
    assert cli.main(["--json", "use:given", "TESTVIDEO01", "-o", str(tmp_path)]) == 0
    html = page(tmp_path).read_text("utf-8")
    # the saved name stays as the last try; the file found by id and ending comes first
    assert f'data-audio="{old}.pl.dubbed.m4a" data-lang="pl" data-found="02 {old}.pl.dubbed.m4a"' in html
    # gone: nothing found, the page's own name and the saved one are still tried
    (tmp_path / f"02 {old}.pl.dubbed.m4a").unlink()
    cli.main(["--json", "use:given", "TESTVIDEO01", "-o", str(tmp_path)])
    assert f'data-audio="{old}.pl.dubbed.m4a" data-lang="pl" data-found="" ' in page(tmp_path).read_text("utf-8")


def test_files_found_without_saved_data(tmp_path, youtube):
    # downloaded without --json add: made again, the files are only found
    youtube["fresh"] = DUBS + [dub("251-9", "pl", "dubbed", "opus")]
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl"])
    assert cli.main([URL, "-o", str(tmp_path), "--page", "ovr", "--video", "audio:pl"]) == 0
    html = page(tmp_path).read_text("utf-8")
    assert row(html, "Video file").startswith(
        f"next to the page: video {page(tmp_path).stem}.mp4, &lt;1 MB; "
        "extra audio m4a: pl (dubbed), &lt;1 MB; Deno at download")
    # yellow: the track's aac (code and role are certain), not the image (its variant is not)
    assert marked(html, "chosen") == ["~9 MB"]
    assert ('<td>pl</td><td>pl</td><td>dubbed</td><td class="size chosen">~9 MB</td>'
            '<td class="size">~9 MB</td>') in html             # its opus not
    assert 'data-audio="' + page(tmp_path).stem + '.pl.dubbed.m4a"' in html


def test_the_video_only_found_keeps_the_list_of_formats(tmp_path, youtube):
    cli.main([URL, "-o", str(tmp_path), "--video"])
    assert cli.main([URL, "-o", str(tmp_path), "--page", "ovr", "--video"]) == 0
    assert youtube["fetches"] == 1                            # no list needed for a file there
    html = page(tmp_path).read_text("utf-8")
    assert row(html, "Video file").endswith("; Deno at download: yes")
    assert marked(html, "planned") == ["~309 MB", "~9 MB"]   # the page's own list of formats


def test_described_only_the_same_file():
    old = [{"audio": "pl", "role": "dubbed", "file": "a.m4a", "size": 5, "date": "2026-11-12",
            "audio_format": "140-1"}]
    entry = {"audio": "pl", "role": "dubbed", "file": "01 a.m4a", "size": 5}
    assert videofile.described(entry, old, "audio", "role") == {**old[0], "file": "01 a.m4a"}
    assert videofile.described({**entry, "size": 6}, old, "audio", "role") == {**entry, "size": 6}
    assert videofile.described({**entry, "role": None}, old, "audio", "role") == {**entry, "role": None}
    assert videofile.described(entry, [{**old[0], "date": None}], "audio", "role") == entry


ID = "TESTVIDEO01"


def test_replaced_data_note(tmp_path):
    """Review A8 (the user, 27.11.2026): everything only the old data had is
    named, part by part; the history of the changes on YouTube is not (it is
    carried into the fresh data), nor the record of a file deleted."""
    path = tmp_path / f"Title [{ID}].info.json"
    path.write_text("not json", encoding="utf-8")
    assert cli.replaced_data_note(path, {}) == f"Replacing saved data that could not be read: {path}"
    own = {"language": "pl", "cues": [], "own": {"file": "x.pl.own.srt", "date": "2026-11-01"}}
    youtube = {"language": "de", "cues": []}
    old = {"id": ID, common.ARCHIVED_KEY: "2026-10-12",
           common.TRANSCRIPT_KEY: {"language": "en", "translations": {"de": youtube,
                                                                      "fr": youtube},
                                   "own": {"pl": own, "it": own},
                                   "fixed": {"cues": [{"start": 0, "text": "x"}]},
                                   "tracks": {"pl.author": {}, "es.auto-generated": {}}},
           "comments": [{"id": "a"}, {"id": "b", common.MISSING_SINCE_KEY: "2026-11-02",
                                      common.EDITS_KEY: [{"text": "y", "until": "2026-11-01"}]},
                        {"id": "c", common.EDITS_KEY: [{"text": "x", "until": "2026-11-03"}]},
                        {"id": "d", common.TIME_KEY: {     # added by a refresh
                            "first": {"text": "", "date": "2026-11-04"}, "seen": "2026-11-04"}},
                        {"id": "e", "_time_text": "1 month ago", common.TIME_KEY: {
                            "first": {"text": "3 days ago", "date": "2026-10-12"},
                            "seen": "2026-11-04"}}],   # an earlier, more exact time
           "comment_count": 5,
           common.COMMENTS_CLOSED_KEY: [{"from": "2026-11-05", "until": "2026-11-06"}],
           common.CARDS_KEY: [{"type": "video"}, {"type": "link"}],
           common.VIDEO_KEY: {"video": {"file": f"Title [{ID}].mp4", "quality": "1080p",
                                        "codec": "av1"},
                              "extra_audio": [{"audio": "pl", "role": "dubbed"},
                                              {"audio": "de", "role": None}]},
           common.NOT_SAVED_KEY: {"transcript fr": {"reason": "r", "again": True},
                                  "audio es": {"reason": "r", "again": True}},
           common.UPDATES_KEY: [{"date": "2026-11-20", "added": ["translation pl"]}],
           common.PREVIOUS_KEY: [{"until": "2026-11-21", "title": "Old"}]}
    path.write_text(json.dumps(old), encoding="utf-8")
    (tmp_path / f"Title [{ID}].mp4").write_bytes(b"x")
    (tmp_path / f"Title [{ID}].pl.dubbed.m4a").write_bytes(b"x")   # de: deleted by hand
    fresh = {common.TRANSCRIPT_KEY: {"translations": {"fr": youtube},
                                     "tracks": {"es.auto-generated": {}}},
             "comments": [{"id": "a"}], common.CARDS_KEY: []}
    assert cli.replaced_data_note(path, fresh) == (
        f"Replacing the saved data from 12.10.2026: {path} (lost: own translations it, pl; "
        "own corrections of the transcript; YouTube's translation into de; subtitles pl.author; "
        "1 comment no longer on YouTube; the history of 3 comments; when the comments were "
        "turned off; the record of the video file (1080p av1) and of extra audio pl (dubbed); "
        "the notes of what did not come: audio es, transcript fr)")
    # what this run does not ask for at all: the transcript, the comments, the cards;
    # --video given: its notes are made anew, not lost
    assert cli.replaced_data_note(path, {}, video=True) == (
        f"Replacing the saved data from 12.10.2026: {path} (lost: the transcript in 'en'; "
        "YouTube's translations into de, fr; own translation it (x.pl.own.srt); own translation "
        "pl (x.pl.own.srt); own corrections; subtitles es.auto-generated, pl.author; 5 comments; "
        "when the comments were turned off; 2 info cards; the record of the video file "
        "(1080p av1) and of extra audio pl (dubbed); the notes of what did not come: "
        "transcript fr)")
    # the video file deleted by hand: its record is not named either
    (tmp_path / f"Title [{ID}].mp4").unlink()
    assert "the record of extra audio pl (dubbed);" in cli.replaced_data_note(path, fresh)
    path.write_text(json.dumps({"comments": [], "comment_count": 0}), encoding="utf-8")
    assert cli.replaced_data_note(path, {}) == f"Replacing the saved data: {path}"


def test_again_downloads_into_the_renamed_files(tmp_path, youtube):
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl"])
    stem = page(tmp_path).stem
    for ext in (".mp4", ".pl.dubbed.m4a"):   # only the video and the track renamed
        (tmp_path / (stem + ext)).rename(tmp_path / ("03 " + stem + ext))
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl,ovr"])
    names = [o["outtmpl"]["default"] for o in youtube["downloads"][2:]]
    assert names == [str(tmp_path / f"03 {stem}.%(ext)s"), str(tmp_path / f"03 {stem}.pl.dubbed.%(ext)s")]


def test_audio_files_for(tmp_path):
    info = {"id": "TESTVIDEO01", common.VIDEO_KEY: {"extra_audio": [
        {"audio": "pt-BR", "role": "dubbed", "file": "x", "size": 1},
        {"audio": "pl", "role": None, "file": "y", "size": 1},
        {"audio": "de", "role": "auto-dubbed", "file": "z", "size": 1}]}}
    (tmp_path / "1 T [TESTVIDEO01].PT-BR.DUBBED.M4A").write_bytes(b"a")   # any case
    (tmp_path / "1 T [TESTVIDEO01].pl.m4a").write_bytes(b"a")
    (tmp_path / "1 T [TESTVIDEO01].pl.dubbed.m4a").write_bytes(b"a")    # another version
    (tmp_path / "T [OTHERVIDEO].de.auto-dubbed.m4a").write_bytes(b"a")  # another video
    assert videofile.audio_files_for(info, tmp_path) == {
        ("pt-BR", "dubbed"): "1 T [TESTVIDEO01].PT-BR.DUBBED.M4A",
        ("pl", None): "1 T [TESTVIDEO01].pl.m4a"}


def test_video_file_row_by_day():
    info = {"id": "TESTVIDEO01", common.VIDEO_KEY: {
        "date": "2026-11-13", "parameters": "audio:de",
        "video": {"file": "v.mp4", "size": 293 * MB, "date": "2026-11-12", "quality": "1080p, 30 fps",
                  "codec": "av1", "video_format": "399", "audio": "en", "audio_codec": "aac",
                  "audio_format": "140"},
        "extra_audio": [{"audio": "de", "role": "auto-dubbed", "file": "d.m4a", "size": 70 * MB,
                         "date": "2026-11-13", "audio_format": "140-3"},
                        {"audio": "pl", "role": "dubbed", "file": "p.m4a", "size": 69 * MB}]}}
    assert render.about_video_file(info, ["01 v.mp4"], 293 * MB) == (
        "downloaded 12.11.2026: 1080p, 30 fps av1 + en aac, mp4, 293 MB; "
        "downloaded 13.11.2026: extra audio m4a: de (auto-dubbed), 70 MB; "
        "next to the page: extra audio m4a: pl (dubbed), 69 MB; YouTube sent no video or audio "
        "formats without a message. This usually passes, so make the page again later.")
    # the video only found: from the data when nothing was found when building
    info[common.VIDEO_KEY]["video"] = {"file": "v.mp4", "size": 2 * MB}
    assert render.about_video_file(info).startswith("downloaded 13.11.2026: extra audio m4a: de (auto-dubbed)"
                                                    ", 70 MB; next to the page: video v.mp4, 2 MB; extra")
    assert render.about_video_file({"id": "x"}) == (
        "not downloaded; YouTube sent no video or audio formats without a message. This usually "
        "passes, so make the page again later.")


def test_update_json_records_the_files(tmp_path, youtube, capsys):
    # the page and its data first; then --json add --video adds the files to the data
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add"]) == 0
    data_path = page(tmp_path).with_suffix(".info.json")
    data = json.loads(data_path.read_text("utf-8"))
    data[common.LIMIT_KEY] = 7                 # downloaded with a limit (YouTube counts 9)
    data_path.write_text(json.dumps(data), encoding="utf-8")
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add", "--video", "audio:pl",
                     "--page", "comments:100"]) == 0
    out = capsys.readouterr().out
    assert f"Updated metadata: {data_path}" in out
    assert out.count("The saved data have 7 of 9 comments; ") == 1       # told once
    data = json.loads(data_path.read_text("utf-8"))
    assert len(data["comments"]) == 7
    assert [a["audio"] for a in data[common.VIDEO_KEY]["extra_audio"]] == ["pl"]
    assert data[common.UPDATES_KEY][-1]["added"] == ["video", "extra audio pl (dubbed)"]
    html = page(tmp_path).read_text("utf-8")
    assert row(html, "Video file").startswith(f"downloaded {TODAY}: 1080p")
    assert f"; updated {TODAY} {data[common.UPDATES_KEY][-1]['time']}</dd>" in html
    # again, all files there: nothing new to record
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add", "--video", "audio:pl",
                     "--page", "comments:2"]) == 0
    data = json.loads(data_path.read_text("utf-8"))
    assert len(data[common.UPDATES_KEY]) == 1                 # no new entry
    assert len(data["comments"]) == 7          # the page shows fewer, the data keep all


def test_update_json_narrows_only_the_page(tmp_path, youtube):
    # cards:no with --video: the data are saved again after the files, still with the cards
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add"]) == 0
    data_path = page(tmp_path).with_suffix(".info.json")
    data = json.loads(data_path.read_text("utf-8"))
    card = {"type": "video", "title": "Card", "url": "https://www.youtube.com/watch?v=abcdefghijk"}
    data[common.CARDS_KEY] = [card]
    data_path.write_text(json.dumps(data), encoding="utf-8")
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add", "--video",
                     "--page", "cards:no"]) == 0
    assert json.loads(data_path.read_text("utf-8"))[common.CARDS_KEY] == [card]
    assert row(page(tmp_path).read_text("utf-8"), "Info cards") == "left out"


def test_json_write_with_renamed_data_keeps_what_the_files_were(tmp_path, youtube):
    # the data read now describe the files, under whatever name they have in -o
    youtube["fresh"] = DUBS
    out = tmp_path / "out"
    assert cli.main([URL, "-o", str(out), "--json", "add", "--video"]) == 0
    data_path = page(out).with_suffix(".info.json")
    renamed = data_path.with_name("Old name [TESTVIDEO01].info.json")
    data_path.rename(renamed)
    assert cli.main([str(renamed), "-o", str(out), "--json", "add", "--video",
                     "audio:pl"]) == 0
    files = json.loads(renamed.read_text("utf-8"))[common.VIDEO_KEY]
    assert all(entry.get("date") == dt.date.today().isoformat()
               for entry in [files["video"], *files["extra_audio"]])
    assert json.loads(renamed.read_text("utf-8"))[common.UPDATES_KEY][-1]["added"] == [
        "extra audio pl (dubbed)"]


def test_interrupted_writes_leave_no_cut_files(tmp_path, youtube, monkeypatch):
    # an SRT file: nothing is left (not even the temporary file), so the next page
    # writes it again
    def interrupted(source, target):
        raise KeyboardInterrupt
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add"]) == 0
    monkeypatch.setattr(cli.os, "replace", interrupted)
    with pytest.raises(KeyboardInterrupt):
        transcripts.write_srt_files(json.loads(page(tmp_path).with_suffix(".info.json").read_text("utf-8")),
                                    [("plain", None), ("srt", None)], page(tmp_path))
    assert not list(tmp_path.glob("*.srt"))
    assert not list(tmp_path.glob("*.part"))


def test_files_all_there_ask_youtube_nothing(tmp_path, youtube, monkeypatch, capsys):
    subtitles = youtube
    """A page left as it is, with the video and every track and subtitles asked
    for next to it: no list of formats, so no pause before the next video
    either (the user, 20.11.2026: a run that only fills gaps in a playlist)."""
    subtitles["fresh"] = DUBS
    playlist = "https://www.youtube.com/playlist?list=PLtest1234567890"
    entries = [{"_type": "url", "id": f"TESTVIDEO0{n}", "title": f"Episode {n}",
                "url": f"https://www.youtube.com/watch?v=TESTVIDEO0{n}"} for n in (1, 2)]
    monkeypatch.setattr(fetching, "fetch_playlist", lambda source, args: {"title": "Test playlist",
                                                                   "entries": entries})
    command = [playlist, "-o", str(tmp_path), "--video", "audio:de"]
    assert cli.main(command) == 0
    fetches, downloads = subtitles["fetches"], len(subtitles["downloads"])
    subtitles["sleeps"].clear()
    capsys.readouterr()
    assert cli.main(command) == 0
    out = capsys.readouterr().out
    assert subtitles["fetches"] == fetches and subtitles["sleeps"] == []
    assert "fetching the current list of formats" not in out
    assert out.count("Audio skipped (file exists): ") == 2
    assert "Videos: 0 downloaded, 2 skipped, 0 failed." in out
    assert len(subtitles["downloads"]) == downloads
    # one file missing: that video asks for the list and takes only that file
    next(tmp_path.glob("*TESTVIDEO02*.de-DE.auto-dubbed.m4a")).unlink()
    assert cli.main(command) == 0
    assert subtitles["fetches"] == fetches + 1
    assert len(subtitles["downloads"]) == downloads + 1
    # a page made again takes the fresh list (it tells which formats the files came from)
    assert cli.main(command + ["--page", "ovr"]) == 0
    assert subtitles["fetches"] == fetches + 3
    # --json add with nothing missing in the data leaves the page as it is: nothing
    # to ask either (until 0.16.8 each video's formats were asked for)
    assert cli.main(command + ["--page", "ovr", "--json", "add"]) == 0   # with the data
    fetches = subtitles["fetches"]
    subtitles["sleeps"].clear()
    capsys.readouterr()
    assert cli.main(command + ["--json", "add"]) == 0
    out = capsys.readouterr().out
    assert out.count("Nothing to add to the saved data") == 2
    assert subtitles["fetches"] == fetches and subtitles["sleeps"] == []
    assert "fetching the current list of formats" not in out
    assert out.count("Audio skipped (file exists): ") == 2


def test_files_at_hand_rules(tmp_path):
    def found(value):
        at_hand = videofile.files_at_hand(tmp_path, "TESTVIDEO01", cli.video_spec(value))
        return None if at_hand is None else [(key, path.name) for key, path in at_hand]

    def make(*names):
        for name in names:
            (tmp_path / name).write_bytes(b"x")

    assert found("720p") == []                                       # nothing asked
    make("Title [TESTVIDEO01].mp4", "Title [TESTVIDEO01].f140.m4a")   # not an extra track
    assert found("audio:de") is None
    make("Title [TESTVIDEO01].de.temp.m4a")     # a fix-up that did not finish (a track
    assert found("audio:de") is None            # without a role: "temp" is no role)
    make("Title [TESTVIDEO01].de.descriptive.m4a")
    assert found("audio:de") is None                    # an audio description only if asked
    assert found("audio:de.descriptive") == [(("de", "descriptive"),
                                              "Title [TESTVIDEO01].de.descriptive.m4a")]
    make("04 Title [TESTVIDEO01] (copy).es-US.dubbed.m4a")           # renamed, regional
    assert found("audio:es") == [(("es-US", "dubbed"),
                                  "04 Title [TESTVIDEO01] (copy).es-US.dubbed.m4a")]
    assert found("audio:es-ES") is None                 # a code with a region: exactly
    make("Title [TESTVIDEO01].de-DE.dubbed.m4a")        # as resolve_audio(): an exact code
    assert found("audio:de") is None                    # ("de") hides the regional ones
    make("Title [TESTVIDEO01].pt-BR.auto-generated.srt")   # subtitles: not --video's
    assert found("audio:es-US") == [(("es-US", "dubbed"),
                                     "04 Title [TESTVIDEO01] (copy).es-US.dubbed.m4a")]
    # two tracks of one language: resolve_audio()'s order (dubbed, then auto-dubbed,
    # then other kinds), not the names' (".auto-dubbed" before ".dubbed")
    make("Title [TESTVIDEO01].pl.auto-dubbed.m4a", "Title [TESTVIDEO01].pl.original.m4a")
    assert found("audio:pl") == [(("pl", "auto-dubbed"), "Title [TESTVIDEO01].pl.auto-dubbed.m4a")]
    make("Title [TESTVIDEO01].pl.dubbed.m4a")
    assert found("audio:pl") == [(("pl", "dubbed"), "Title [TESTVIDEO01].pl.dubbed.m4a")]
    assert found("audio:pl.auto-dubbed") == [(("pl", "auto-dubbed"),
                                              "Title [TESTVIDEO01].pl.auto-dubbed.m4a")]
    make("Title [TESTVIDEO01].fr-CA.dubbed.m4a", "Title [TESTVIDEO01].fr-BE.original.m4a")
    assert found("audio:fr") == [(("fr-CA", "dubbed"), "Title [TESTVIDEO01].fr-CA.dubbed.m4a")]


def test_files_added_to_a_page_left_as_it_is_are_named(tmp_path, youtube, capsys):
    # without --json the page is not made again: the console says what that means
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path)])
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl"]) == 0
    assert ("  Warning: the page was not made again, so its Video file row does not list the "
            "new files and the player has no switch for the new audio tracks. To add them: "
            "--page ovr with the same --video (the page again from YouTube, the files as they "
            "are).") in capsys.readouterr().out
    # nothing new: nothing to say
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl"]) == 0
    assert "Warning: the page was not made again" not in capsys.readouterr().out


def test_files_added_without_json_come_into_the_data_later(tmp_path, youtube, capsys):
    """The saved data are left as they are too; the same command with --json add
    finds the files next to the page and describes them, downloading nothing
    and asking YouTube nothing (the user, 01.01.2027; until 0.18.1 only when
    the page was made again for another reason)."""
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path), "--json", "add", "--transcript"])
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl"]) == 0
    assert ("  Warning: the page was not made again, so its Video file row does not list the new "
            "files and the player has no switch for the new audio tracks. To add them: the same "
            "command with --json add (nothing is downloaded again, but their quality is no "
            "longer known). Next time, give --json add with --video.\n") in capsys.readouterr().out
    before = youtube["fetches"], len(youtube["downloads"])

    def add(*argv):
        assert cli.main([URL, "-o", str(tmp_path), "--json", "add", *argv]) == 0
        html = page(tmp_path).read_text("utf-8")
        return capsys.readouterr().out, html, page(tmp_path).stat().st_mtime_ns
    out, html, _ = add()                       # files are --video's: not looked for
    assert row(html, "Video file").startswith("not downloaded")
    out, html, stamp = add("--video", "audio:pl")
    assert "they and the page describe them now.\n" in out and "Updated page" in out
    assert row(html, "Video file").startswith("next to the page: video ")
    assert "extra audio m4a: pl (dubbed)" in row(html, "Video file") and "pl.dubbed.m4a" in html
    assert render.read_page_options(page(tmp_path))["transcript"] == "plain"
    data = json.loads(page(tmp_path).with_suffix(".info.json").read_text("utf-8"))
    assert "date" not in data[common.VIDEO_KEY]["video"] and common.UPDATES_KEY not in data
    # the same again: the data know them, both stay
    out, _, again = add("--video", "audio:pl")
    assert again == stamp and "describe them now" not in out
    assert (youtube["fetches"], len(youtube["downloads"])) == before


# --------------------------------------------------------------------------
# One track that fails does not lose the others (review A4); what --video
# asked for and did not get is noted in the data (NOT_SAVED_KEY)
# --------------------------------------------------------------------------

FORBIDDEN = cli.yt_dlp.utils.DownloadError("ERROR: HTTP Error 403: Forbidden")
OFFLINE = cli.yt_dlp.utils.DownloadError(
    "ERROR: Unable to download: [Errno 11001] getaddrinfo failed")
TRACKS = ["--video", "audio:pl,audio:de", "--json", "add"]
# a file server YouTube named that does not exist (the user's run of 19.12.2026),
# as yt-dlp words it on a console with colours: the reason after a "\r"
SERVER = "rr4---sn-2oh0j5-53.googlevideo.com"
DEAD = cli.yt_dlp.utils.DownloadError(
    f"\x1b[0;31mERROR:\x1b[0m \r[download] Got error: HTTPSConnection(host='{SERVER}', "
    f"port=443): Failed to resolve '{SERVER}' ([Errno 11001] getaddrinfo failed)")
NOT_FOUND = (f"YouTube's file server {SERVER} was not found (the name does not resolve; "
             "www.youtube.com does)")


def saved_data(folder):
    return json.loads(page(folder).with_suffix(".info.json").read_text("utf-8"))


def test_a_track_that_fails_does_not_lose_the_others(tmp_path, youtube, capsys):
    """Review A4: the error of one extra track ended --video for the video,
    and nothing of what was downloaded before it was recorded: the next run
    found the mp4 but could not tell its formats."""
    youtube["fresh"] = DUBS
    youtube["fail"] = {"140-3": FORBIDDEN}                 # de-DE, auto-dubbed
    code = cli.main([URL, "-o", str(tmp_path), *TRACKS])
    out = capsys.readouterr().out
    assert code == 1
    assert ("Audio FAILED: de-DE (auto-dubbed): HTTP Error 403: Forbidden. The other files go "
            "on; run the same command again to retry.") in out
    data = saved_data(tmp_path)
    record = data[common.VIDEO_KEY]
    assert record["video"]["quality"].startswith("1080p")  # described, with its formats
    assert [e["audio"] for e in record["extra_audio"]] == ["pl"]
    assert data[common.NOT_SAVED_KEY]["audio de"] == {
        "reason": "HTTP Error 403: Forbidden", "date": dt.date.today().isoformat(), "again": True}
    assert 'data-audio="' + page(tmp_path).stem + '.pl.dubbed.m4a"' in page(tmp_path).read_text(
        "utf-8")
    # the same command again: only the missing track, and its note goes
    youtube["fail"] = {}
    assert cli.main([URL, "-o", str(tmp_path), *TRACKS]) == 0
    assert [o["format"] for o in youtube["downloads"]][-1] == "140-3"
    data = saved_data(tmp_path)
    assert common.NOT_SAVED_KEY not in data
    assert [e["audio"] for e in data[common.VIDEO_KEY]["extra_audio"]] == ["pl", "de-DE"]


def test_a_lost_connection_keeps_what_was_downloaded(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    youtube["fail"] = {"140-3": OFFLINE}
    code = cli.main([URL, "-o", str(tmp_path), *TRACKS])
    out = capsys.readouterr().out
    assert code == 1
    assert ("Video: the connection was lost; saved what was downloaded: video, extra audio pl "
            "(dubbed); not downloaded: audio de.") in out
    assert ("The run stops here: this video is saved as far as it got, the ones after it are "
            "as they were.") in out
    assert "stopped: no connection" in out
    data = saved_data(tmp_path)
    assert [e["audio"] for e in data[common.VIDEO_KEY]["extra_audio"]] == ["pl"]
    assert data[common.NOT_SAVED_KEY]["audio de"]["reason"] == "no connection"
    assert render.read_page_metadata(page(tmp_path))["yt2html:data"] == render.data_mark(
        page(tmp_path).with_suffix(".info.json").read_bytes())   # the page with its data


def test_a_lost_connection_before_any_file_leaves_the_video_as_it_was(tmp_path, youtube,
                                                                     capsys):
    youtube["fresh"] = DUBS
    youtube["fail"] = {"399+140": OFFLINE}
    assert cli.main([URL, "-o", str(tmp_path), *TRACKS]) == 1
    out = capsys.readouterr().out
    assert "this video and the ones after it are as they were" in out
    assert common.VIDEO_KEY not in saved_data(tmp_path)


def test_a_file_server_that_does_not_resolve_fails_its_file_alone(tmp_path, youtube, capsys):
    """The user's run of 19.12.2026: YouTube named a file server that did not
    exist for about a day; the run stopped as if the computer were offline
    ("no connection to YouTube (ERROR: )"), the videos after it untouched."""
    youtube["fresh"] = DUBS
    youtube["fail"] = {"399+140": DEAD}
    second = URL.replace(common.video_id_from_url(URL), "TESTVIDEO02")
    code = cli.main([URL, second, "-o", str(tmp_path), "--video", "audio:pl",
                     "--json", "add"])
    out = capsys.readouterr().out
    assert code == 1
    assert out.count(f"Video FAILED: {NOT_FOUND}. The extra audio tracks go on; run the same "
                     "command again to retry.") == 2   # the run goes on to the next video
    assert "no connection" not in out and "Videos: 0 downloaded, 0 skipped, 2 failed" in out
    data = saved_data(tmp_path)
    assert [e["audio"] for e in data[common.VIDEO_KEY]["extra_audio"]] == ["pl"]
    assert data[common.NOT_SAVED_KEY]["video"] == {
        "reason": NOT_FOUND, "date": dt.date.today().isoformat(), "again": True}


def test_an_audio_server_that_does_not_resolve_fails_its_track_alone(tmp_path, youtube,
                                                                    capsys):
    youtube["fresh"] = DUBS
    youtube["fail"] = {"140-3": DEAD}                      # de-DE, auto-dubbed
    assert cli.main([URL, "-o", str(tmp_path), *TRACKS]) == 1
    out = capsys.readouterr().out
    assert (f"Audio FAILED: de-DE (auto-dubbed): {NOT_FOUND}. The other files go on; run the "
            "same command again to retry.") in out
    assert "no connection" not in out
    assert saved_data(tmp_path)[common.NOT_SAVED_KEY]["audio de"]["reason"] == NOT_FOUND


def test_a_server_name_that_does_not_resolve_while_offline_stops_the_run(tmp_path, youtube,
                                                                        monkeypatch, capsys):
    youtube["fresh"] = DUBS
    youtube["fail"] = {"399+140": DEAD}
    monkeypatch.setattr(fetching, "connected", lambda: False)   # www.youtube.com gone too
    assert cli.main([URL, "-o", str(tmp_path), *TRACKS]) == 1
    out = capsys.readouterr().out
    assert "this video and the ones after it are as they were" in out
    assert f"no connection to YouTube (HTTPSConnection(host='{SERVER}'" in out   # with a reason


def test_a_track_not_offered_is_noted_once(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    html = page(tmp_path).stat().st_mtime_ns
    # files there, a track YouTube does not offer: the note is saved (page and data)
    args = [URL, "-o", str(tmp_path), "--video", "audio:pl,audio:fr", "--json", "add"]
    assert cli.main(args) == 0
    data = saved_data(tmp_path)
    assert data[common.NOT_SAVED_KEY] == {"audio fr": {
        "reason": "YouTube offers no such audio track", "date": dt.date.today().isoformat(),
        "again": False}}
    assert page(tmp_path).stat().st_mtime_ns != html
    # the same again: nothing new, nothing written
    before = page(tmp_path).with_suffix(".info.json").stat().st_mtime_ns
    capsys.readouterr()
    assert cli.main(args) == 0
    assert "the page stays as it is unless --video adds files" in capsys.readouterr().out
    assert page(tmp_path).with_suffix(".info.json").stat().st_mtime_ns == before


def test_ovr_drops_the_old_notes_of_video_only(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    path = page(tmp_path).with_suffix(".info.json")
    data = json.loads(path.read_text("utf-8"))
    data[common.NOT_SAVED_KEY] = {"audio it": {"reason": "old", "again": True},
                                  "transcript pl": {"reason": "refused", "again": True}}
    path.write_text(json.dumps(data), encoding="utf-8")
    assert cli.main([URL, "-o", str(tmp_path), "--video", "ovr,audio:pl",
                     "--json", "add"]) == 0
    assert list(saved_data(tmp_path)[common.NOT_SAVED_KEY]) == ["transcript pl"]
    # without ovr a track there takes its own note away, the others stay
    data = saved_data(tmp_path)
    data[common.NOT_SAVED_KEY]["audio pl"] = {"reason": "old", "again": True}
    data[common.NOT_SAVED_KEY]["audio it"] = {"reason": "old", "again": True}
    path.write_text(json.dumps(data), encoding="utf-8")
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    assert list(saved_data(tmp_path)[common.NOT_SAVED_KEY]) == ["transcript pl", "audio it"]


def test_the_same_reason_keeps_its_first_day():
    old = {"audio de": {"reason": "r", "date": "2026-11-01", "again": True}}
    new = {"audio de": {"reason": "r", "date": "2026-11-26", "again": True}}
    assert videofile.video_gaps(old, new, ovr=False) == old
    other = {"audio de": {"reason": "s", "date": "2026-11-26", "again": True}}
    assert videofile.video_gaps(old, other, ovr=False) == other
    assert videofile.video_gaps(old, {"audio de": None}, ovr=False) == {}


def test_the_key_of_an_audio_note():
    assert videofile.audio_gap_key("pl", None) == "audio pl"
    assert videofile.audio_gap_key("pl", "dubbed") == "audio pl.dubbed"


def test_offline_names_only_what_this_run_downloaded(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    youtube["fail"] = {"140-4": OFFLINE}                   # es-US, after de-DE
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl,audio:de,audio:es-US",
                     "--json", "add"]) == 1
    out = capsys.readouterr().out
    assert ("saved what was downloaded: extra audio de-DE (auto-dubbed); not downloaded: "
            "audio es-US.") in out
    assert [e["audio"] for e in saved_data(tmp_path)[common.VIDEO_KEY]["extra_audio"]] == [
        "pl", "de-DE"]


def test_offline_before_anything_new_leaves_the_video_as_it_was(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    data = page(tmp_path).with_suffix(".info.json").read_bytes()
    youtube["fail"] = {"140-3": OFFLINE}
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:de", "--json", "add"]) == 1
    out = capsys.readouterr().out
    assert "this video and the ones after it are as they were" in out
    assert "saved what was downloaded" not in out
    assert page(tmp_path).with_suffix(".info.json").read_bytes() == data


def test_offline_with_a_page_left_as_it_is(tmp_path, youtube, capsys):
    """Without --json the page that was there is not made again: the files
    are there, the page and the data as they were."""
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path)]) == 0
    youtube["fail"] = {"140-3": OFFLINE}
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl,audio:de"]) == 1
    out = capsys.readouterr().out
    assert "saved what was downloaded: video, extra audio pl (dubbed)" in out
    assert "this video and the ones after it are as they were" in out


def test_a_track_in_the_video_takes_its_note_away(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    path = page(tmp_path).with_suffix(".info.json")
    data = json.loads(path.read_text("utf-8"))
    data[common.NOT_SAVED_KEY] = {"audio en": {"reason": "old", "again": True}}
    path.write_text(json.dumps(data), encoding="utf-8")
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl,audio:en,audio:de",
                     "--json", "add"]) == 0
    assert common.NOT_SAVED_KEY not in saved_data(tmp_path)   # en is the video's own


# --------------------------------------------------------------------------
# The record of the files, merged file by file (review A3)
# --------------------------------------------------------------------------

def tracks_of(folder):
    return [(e["audio"], e.get("role")) for e in
            saved_data(folder)[common.VIDEO_KEY].get("extra_audio") or []]


def test_another_track_keeps_the_ones_recorded_before(tmp_path, youtube, capsys):
    """Review A3: the record of --video was replaced by the run's, so
    audio:de after audio:pl lost pl from the data, and the page its switch."""
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--video", "1080p,audio:pl",
                     "--json", "add"]) == 0
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:de", "--json", "add"]) == 0
    assert tracks_of(tmp_path) == [("pl", "dubbed"), ("de-DE", "auto-dubbed")]
    html = page(tmp_path).read_text("utf-8")
    for ending in (".pl.dubbed.m4a", ".de-DE.auto-dubbed.m4a"):
        assert 'data-audio="' + page(tmp_path).stem + ending + '"' in html
    record = saved_data(tmp_path)[common.VIDEO_KEY]
    assert record["parameters"] == "1080p,audio:pl,audio:de"   # the image's, both tracks'
    assert record["video"]["date"] == dt.date.today().isoformat()
    # the image downloaded again: its parameters are this run's
    assert cli.main([URL, "-o", str(tmp_path), "--video", "ovr,audio:es-us",
                     "--json", "add"]) == 0
    assert saved_data(tmp_path)[common.VIDEO_KEY]["parameters"] == (
        "ovr,audio:pl,audio:de,audio:es-us")


def test_a_refresh_with_video_keeps_the_tracks(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"]) == 0
    assert cli.main(["TESTVIDEO01", "-o", str(tmp_path), "--json", "refresh:given",
                     "--video"]) == 0
    assert tracks_of(tmp_path) == [("pl", "dubbed")]
    assert 'data-audio="' in page(tmp_path).read_text("utf-8")


def test_the_record_of_a_file_gone_stays(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl,audio:de",
                     "--json", "add"]) == 0
    (tmp_path / (page(tmp_path).stem + ".pl.dubbed.m4a")).unlink()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "audio:de,audio:es-US",
                     "--json", "add"]) == 0
    assert tracks_of(tmp_path) == [("pl", "dubbed"), ("de-DE", "auto-dubbed"),
                                   ("es-US", "dubbed")]
    html = page(tmp_path).read_text("utf-8")
    stem = page(tmp_path).stem
    # its switch stays, greyed out until the file is back (data-found empty)
    assert f'data-audio="{stem}.pl.dubbed.m4a" data-lang="pl" data-found=""' in html
    assert f'data-found="{stem}.de-DE.auto-dubbed.m4a"' in html


def test_merging_the_record():
    old = {"date": "2026-11-01", "parameters": "720p,audio:pl",
           "video": {"file": "a.mp4", "quality": "720p"},
           "extra_audio": [{"audio": "pl", "role": "dubbed", "file": "a.pl.m4a", "size": 1},
                           {"audio": "en", "role": None, "file": "a.en.m4a"}]}
    new = {"date": "2026-11-26", "parameters": "ovr,1080p,audio:pl,audio:de",
           "video": {"file": "a.mp4", "quality": "1080p"},
           "extra_audio": [{"audio": "pl", "role": "dubbed", "file": "a.pl.m4a", "size": 2},
                           {"audio": "de", "role": None, "file": "a.de.m4a"}]}
    merged = datafile.merge_video_record(old, new, image_new=True)
    assert merged["date"] == "2026-11-26" and merged["video"]["quality"] == "1080p"
    assert [(e["audio"], e.get("size")) for e in merged["extra_audio"]] == [
        ("pl", 2), ("en", None), ("de", None)]               # the run's over the saved, in order
    assert merged["parameters"] == "ovr,1080p,audio:pl,audio:de"
    # the image not downloaded now: its parameters stay
    assert datafile.merge_video_record(old, {**new, "parameters": "audio:pl,audio:de"},
                                       image_new=False)["parameters"] == "720p,audio:pl,audio:de"
    # without a video file in the run: the saved one
    without = {k: v for k, v in new.items() if k != "video"}
    assert datafile.merge_video_record(old, without, image_new=False)["video"] == old["video"]
    assert datafile.merge_video_record({}, new, image_new=True) is new
    assert "extra_audio" not in datafile.merge_video_record({"date": "x"}, {"date": "y"}, False)


# The video file noted when it does not come (notes 5.4, commit 5 of the series)

def test_a_video_file_that_fails_is_noted_and_the_tracks_go_on(tmp_path, youtube, capsys):
    youtube["fresh"] = DUBS
    youtube["fail"] = {"399+140": FORBIDDEN}
    assert cli.main([URL, "-o", str(tmp_path), *TRACKS]) == 1
    out = capsys.readouterr().out
    assert ("Video FAILED: HTTP Error 403: Forbidden. The extra audio tracks go on; run the same "
            "command again to retry.") in out
    assert [o["format"] for o in youtube["downloads"]] == ["399+140", "140-1", "140-3"]
    data = saved_data(tmp_path)
    assert data[common.NOT_SAVED_KEY] == {"video": {
        "reason": "HTTP Error 403: Forbidden", "date": dt.date.today().isoformat(), "again": True}}
    assert "video" not in data[common.VIDEO_KEY]
    assert [e["audio"] for e in data[common.VIDEO_KEY]["extra_audio"]] == ["pl", "de-DE"]
    lines, _ = show.show_block(data, page(tmp_path).with_suffix(
        ".info.json"))
    assert ("              video file          not saved: HTTP Error 403: Forbidden, "
            f"{dt.date.today().strftime('%d.%m.%Y')}") in lines
    assert (f'  (to try again: yt2html TESTVIDEO01 -o "{tmp_path}" --json add --video '
            f'audio:pl,audio:de)' in lines)
    # the same command again: the video comes, its note goes, the tracks are not asked again
    youtube["fail"], youtube["downloads"] = {}, []
    assert cli.main([URL, "-o", str(tmp_path), *TRACKS]) == 0
    assert [o["format"] for o in youtube["downloads"]] == ["399+140"]
    data = saved_data(tmp_path)
    assert common.NOT_SAVED_KEY not in data and data[common.VIDEO_KEY]["video"]["quality"]


def test_a_video_file_that_fails_alone_and_a_connection_lost_in_it(tmp_path, youtube, capsys):
    youtube["error"] = True
    assert cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"]) == 1
    assert ("Video FAILED: HTTP Error 403: Forbidden. The page is saved; run the same command "
            "again to retry.") in capsys.readouterr().out
    assert saved_data(tmp_path)[common.NOT_SAVED_KEY]["video"]["again"] is True
    # an error that is no Download error: its first line
    youtube["error"] = False
    youtube["fail"] = {"399+140": OSError("disk full\nmore")}
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"])
    assert saved_data(tmp_path)[common.NOT_SAVED_KEY]["video"]["reason"] == "disk full"
    # the connection lost in the video file: nothing new, as before (no note of it)
    youtube["fail"] = {"399+140": OFFLINE}
    before = page(tmp_path).with_suffix(".info.json").read_bytes()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"]) == 1
    assert page(tmp_path).with_suffix(".info.json").read_bytes() == before


def test_video_skipped_notes_what_it_asked_for(tmp_path, youtube, monkeypatch, capsys):
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add"]) == 0
    before = page(tmp_path).with_suffix(".info.json").read_bytes()
    monkeypatch.setattr(videofile.shutil, "which", lambda name: None)
    assert cli.main([URL, "-o", str(tmp_path), *TRACKS]) == 0
    assert "Video skipped: ffmpeg not found" in capsys.readouterr().out
    reason = "ffmpeg not found (it joins image and sound)"
    today = dt.date.today().isoformat()
    assert saved_data(tmp_path)[common.NOT_SAVED_KEY] == {
        key: {"reason": reason, "date": today, "again": True}
        for key in ("video", "audio pl", "audio de")}
    assert page(tmp_path).with_suffix(".info.json").read_bytes() != before
    # the same again: the notes do not change, so neither do the page and the data
    data_time = page(tmp_path).with_suffix(".info.json").stat().st_mtime_ns
    page_time = page(tmp_path).stat().st_mtime_ns
    assert cli.main([URL, "-o", str(tmp_path), *TRACKS]) == 0
    assert (page(tmp_path).with_suffix(".info.json").stat().st_mtime_ns,
            page(tmp_path).stat().st_mtime_ns) == (data_time, page_time)
    # nothing within the limit: YouTube does not have it
    monkeypatch.setattr(videofile.shutil, "which", lambda name: f"/usr/bin/{name}")
    youtube["fresh"] = [vfmt("244", 480, "vp9", 50 * MB), afmt("140", "mp4a.40.2", 9 * MB)]
    cli.main([URL, "-o", str(tmp_path), "--video", "480p,ovr", "--json", "add"])
    assert saved_data(tmp_path)[common.NOT_SAVED_KEY] == {"video": {
        "reason": "no AV1 or H.264 image up to 480p (see Video formats on the page)",
        "date": today, "again": False}}
    lines, _ = show.show_block(saved_data(tmp_path), page(tmp_path).with_suffix(".info.json"))
    assert not [line for line in lines if "to try again" in line]   # YouTube does not have it
    # no formats at all: noted too, to try again
    youtube["fresh"] = [{"format_id": "sb0", "ext": "mhtml", "vcodec": "none", "acodec": "none"}]
    cli.main([URL, "-o", str(tmp_path), "--video", "ovr", "--json", "add"])
    assert saved_data(tmp_path)[common.NOT_SAVED_KEY]["video"] == {
        "reason": "YouTube sent no video or audio formats without a message", "date": today,
        "again": True}


def test_video_skipped_without_saved_data_notes_nothing(tmp_path, youtube, monkeypatch, capsys):
    monkeypatch.setattr(videofile.shutil, "which", lambda name: None)
    written = []
    real = common.write_atomically
    monkeypatch.setattr(common, "write_atomically",
                        lambda path, content: (written.append(Path(path).suffix),
                                               real(path, content)))
    assert cli.main([URL, "-o", str(tmp_path), "--video"]) == 0
    assert not list(tmp_path.glob("*.info.json"))
    assert written == [".html"]   # the page once: nothing to note, so not made again


def test_a_video_file_found_there_clears_its_note(tmp_path, youtube, capsys):
    youtube["error"] = True
    cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"])
    assert "video" in saved_data(tmp_path)[common.NOT_SAVED_KEY]
    page(tmp_path).with_suffix(".mp4").write_bytes(b"x" * 10)   # put there by hand
    youtube["error"] = False
    assert cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"]) == 0
    assert common.NOT_SAVED_KEY not in saved_data(tmp_path)
    # with tracks, all there: the same
    data = saved_data(tmp_path)
    data[common.NOT_SAVED_KEY] = {"video": {"reason": "r", "again": True}}
    page(tmp_path).with_suffix(".info.json").write_text(json.dumps(data), encoding="utf-8")
    for code in ("pl.dubbed", "de-DE.auto-dubbed"):
        (tmp_path / f"{page(tmp_path).stem}.{code}.m4a").write_bytes(b"x")
    assert cli.main([URL, "-o", str(tmp_path), *TRACKS]) == 0
    assert "video" not in (saved_data(tmp_path).get(common.NOT_SAVED_KEY) or {})


def test_the_history_goes_into_the_copy_made_again(tmp_path, youtube, capsys):
    """--page ovr --json add (the user, 27.11.2026): the runs and the earlier
    titles and descriptions go into the fresh data, this run as the copy made
    again; the page and --json show list the runs before it apart."""
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add"]) == 0
    data_path = page(tmp_path).with_suffix(".info.json")
    data = json.loads(data_path.read_text("utf-8"))
    first = data[common.ARCHIVED_KEY]
    data["title"] = "The old title"
    data[common.UPDATES_KEY] = [
        {"date": "2026-11-20", "time": "18:02", "added": ["translation pl"]},
        {"date": "2026-11-22", "time": "21:15", "added": [], "refreshed": True,
         "comments": {"new": 2}}]
    data[common.PREVIOUS_KEY] = [{"until": "2026-11-21", "description": "Older text"}]
    data_path.write_text(json.dumps(data), encoding="utf-8")
    assert cli.main([URL, "-o", str(tmp_path), "--page", "ovr", "--json", "add"]) == 0
    data = json.loads(data_path.read_text("utf-8"))
    today = dt.date.today().isoformat()
    assert data[common.PREVIOUS_KEY] == [{"until": "2026-11-21", "description": "Older text"},
                                         {"until": today, "title": "The old title"}]
    runs = data[common.UPDATES_KEY]
    assert [r["date"] for r in runs[:2]] == ["2026-11-20", "2026-11-22"]
    assert runs[2]["replaced"] == first and runs[2]["date"] == today and len(runs) == 3
    assert (f";<br>before it: downloaded {common.format_date(first)}; updated or refreshed 2× "
            "(20.11–22.11.2026), last 22.11.2026 21:15</dd>") in page(tmp_path).read_text("utf-8")
    lines = show.show_data(data, "full")
    assert lines[0].endswith(", again (--page ovr)")
    assert lines[1:] == [f"before it: downloaded {common.format_date(first)}",
                         "before it: updated 20.11.2026 18:02 (translation pl)",
                         "before it: refreshed 22.11.2026 21:15 (2 new comments)"]
    # show:standard folds them, as the page does (the user, 13.12.2026)
    assert show.show_data(data)[1:] == [
        f"before it: downloaded {common.format_date(first)}",
        "before it: updated or refreshed 2× (20.11–22.11.2026), last 22.11.2026 21:15"]
    # a later run of this copy comes before "before it"; made again twice: the first copy
    data[common.UPDATES_KEY] += [{"date": "2026-11-28", "time": "09:00", "added": ["x"]}]
    assert show.show_data(data, "full")[1] == "updated 28.11.2026 09:00 (x)"
    data[common.UPDATES_KEY] += [{"date": "2026-11-29", "replaced": today}]
    lines = show.show_data(data, "full")
    assert lines[1:3] == [f"before it: downloaded {common.format_date(first)}",
                          "before it: updated 20.11.2026 18:02 (translation pl)"]
    assert re.fullmatch(rf"before it: downloaded again {common.format_date(today)} \d\d:\d\d",
                        lines[-2])
    assert lines[-1] == "before it: updated 28.11.2026 09:00 (x)"


def test_carry_history_without_any():
    fresh = {"title": "T"}
    datafile.carry_history({"title": "T"}, fresh)
    assert common.PREVIOUS_KEY not in fresh
    run = fresh[common.UPDATES_KEY][0]
    assert run["replaced"] == dt.date.today().isoformat() and run["added"] == []
    assert run["yt2html"] == yt2html.__version__
    assert datafile.copy_runs({}) == ([], [], None)


def test_the_saved_original_language_chooses_the_sound_with_nothing_missing(tmp_path, youtube,
                                                                            capsys):
    # review B7: --json add --video with nothing missing in the data put the
    # saved data aside and chose the sound without them: YouTube's original
    youtube["fresh"] = DUBS
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add"]) == 0
    data_path = page(tmp_path).with_suffix(".info.json")   # as --olang pl saves it
    data_path.write_text(json.dumps({**json.loads(data_path.read_text("utf-8")),
                                     common.OLANG_KEY: "pl"}), encoding="utf-8")
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add", "--video"]) == 0
    assert "Nothing to add to the saved data" in capsys.readouterr().out
    assert [d["format"] for d in youtube["downloads"]] == ["399+140-1"]   # the Polish track


def test_ovr_replaces_a_file_whose_ending_is_in_capitals(tmp_path, youtube):
    # review F1: yt-dlp writes ".mp4" and ".m4a"; where case counts, the new
    # file takes the name that was there (on Windows they are one file)
    youtube["fresh"] = DUBS
    cli.main([URL, "-o", str(tmp_path), "--video", "audio:pl", "--json", "add"])
    stem = page(tmp_path).stem
    for ending in (".mp4", ".pl.dubbed.m4a"):
        (tmp_path / (stem + ending)).rename(tmp_path / (stem + ending.upper()))
    youtube["downloads"].clear()
    assert cli.main([URL, "-o", str(tmp_path), "--video", "ovr,audio:pl",
                     "--json", "add"]) == 0
    assert len(youtube["downloads"]) == 2
    names = sorted(p.name for p in tmp_path.iterdir() if not p.name.endswith((".html", ".json")))
    assert names == sorted([stem + ".MP4", stem + ".PL.DUBBED.M4A"]) or os.name == "nt"
    data = json.loads(page(tmp_path).with_suffix(".info.json").read_text("utf-8"))
    assert data[common.VIDEO_KEY]["video"]["file"] == stem + ".MP4"
    assert data[common.VIDEO_KEY]["video"]["size"] == 1234


def test_into_name_leaves_one_file_alone(tmp_path, monkeypatch):
    # where case does not count (Windows), ".mp4" and ".MP4" are one file
    target = tmp_path / "Film [TESTVIDEO01].MP4"
    (tmp_path / "Film [TESTVIDEO01].mp4").write_bytes(b"new")
    target.write_bytes(b"old")
    moved = []
    monkeypatch.setattr(cli.os.path, "samefile", lambda a, b: True)
    monkeypatch.setattr(cli.os, "replace", lambda a, b: moved.append((a, b)))
    videofile.into_name(target)
    videofile.into_name(tmp_path / "Film [TESTVIDEO01].mp4")   # its own name
    assert moved == []


def test_a_video_skipped_does_not_make_the_page_again(tmp_path, youtube, capsys):
    # the page made in this run stays when --video only finds the files the
    # saved data describe: no second page, the run's day kept (the user, 11.12.2026)
    cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"])
    data_path = page(tmp_path).with_suffix(".info.json")
    data = json.loads(data_path.read_text("utf-8"))
    data[common.VIDEO_KEY]["date"] = "2026-11-20"   # the run that downloaded it
    data_path.write_text(json.dumps(data), encoding="utf-8")
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--json", "refresh:given", "--video"]) == 0
    out = capsys.readouterr().out
    assert "Video skipped (file exists)" in out
    assert out.count("Replaced page: ") == 1 and "Updated page: " not in out
    saved = json.loads(data_path.read_text("utf-8"))
    assert saved[common.VIDEO_KEY]["date"] == "2026-11-20"
    assert saved[common.VIDEO_KEY]["video"] == data[common.VIDEO_KEY]["video"]


# YouTube's reason for sending no formats (the user, 20.12.2026) --------------------------

SME = "Video unavailable. It was blocked due to the claimed content by SME."
STORYBOARD = [{"format_id": "sb0", "ext": "mhtml", "vcodec": "none", "acodec": "none"}]


def test_youtube_s_reason_for_no_formats_in_the_console_and_the_note(tmp_path, youtube, capsys):
    today = dt.date.today().isoformat()
    cli.main([URL, "-o", str(tmp_path), "--json", "add"])
    youtube["fresh"], youtube["said"] = STORYBOARD, SME
    capsys.readouterr()
    cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"])
    out = capsys.readouterr().out
    assert (f"Video skipped, YouTube sent no video or audio formats with the message: {SME}\n"
            in out)
    data = saved_data(tmp_path)
    assert data[common.NOT_SAVED_KEY]["video"] == {   # the whole message, as YouTube's
        "reason": f"YouTube sent no video or audio formats with the message: {SME}",
        "date": today, "again": True}
    assert fetching.NO_FORMATS_KEY not in data   # the saved data keep their formats


def test_a_video_run_with_formats_ends_the_reason(tmp_path, youtube):
    cli.main([URL, "-o", str(tmp_path), "--json", "add"])
    saved = page(tmp_path).with_suffix(".info.json")
    data = json.loads(saved.read_text("utf-8"))
    del data["formats"]
    data[fetching.NO_FORMATS_KEY] = {"date": "2026-12-14", "message": SME}
    saved.write_text(json.dumps(data), encoding="utf-8")
    cli.main([URL, "-o", str(tmp_path), "--video", "--json", "add"])
    data = saved_data(tmp_path)
    assert data["formats"] and fetching.NO_FORMATS_KEY not in data
    assert "YouTube sent no" not in page(tmp_path).read_text("utf-8")



def test_a_track_youtube_does_not_have_is_asked_for_once(tmp_path, youtube, capsys):
    """--json add does not ask again, as for captions; refresh and ovr do (the
    user, 01.01.2027; until 0.18.1 each run asked for the list of formats)."""
    youtube["fresh"] = DUBS

    def go(mode, video="audio:ko,audio:pl"):
        before = youtube["fetches"]
        assert cli.main([URL, "-o", str(tmp_path), "--json", mode, "--video", video]) == 0
        return youtube["fetches"] - before, capsys.readouterr().out
    assert go("add")[0] == 1
    said = ("No extra audio ko (YouTube offers no such audio track); not asked for again (--json "
            "refresh --video audio:ko asks).\n")
    asked, out = go("add")
    assert asked == 0 and said in out
    gaps = saved_data(tmp_path)[common.NOT_SAVED_KEY]
    assert gaps["audio ko"]["again"] is False
    asked, out = go("add", "audio:ko,audio:pl,ovr")
    assert asked == 1 and said not in out
    asked, out = go("refresh")
    assert asked == 1 and said not in out


def test_a_page_without_data_still_gets_its_files(tmp_path, youtube, capsys):
    """Nothing to add to, but --video has its files to add (the user, 01.01.2027)."""
    cli.main([URL, "-o", str(tmp_path)])
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add", "--video"]) == 0
    assert "Skipped (page exists, no saved data to add to: " in capsys.readouterr().out
    assert len(youtube["downloads"]) == 1


def test_add_with_video_keeps_the_page_as_it_was_made(tmp_path, youtube, capsys):
    """--json add --video (the user, 31.12.2026 and 01.01.2027): the files are
    added and the page is made again with its own --page and --transcript, not
    with the defaults of the command."""
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add", "--page", "theme:dark,cards:no",
                     "--transcript", "plain"]) == 0
    before = render.read_page_options(page(tmp_path))
    assert (before["page"], before["transcript"]) == ("cards:no,theme:dark", "plain")
    capsys.readouterr()
    assert cli.main([URL, "-o", str(tmp_path), "--json", "add", "--video"]) == 0
    assert len(youtube["downloads"]) == 1
    now = render.read_page_options(page(tmp_path))
    assert (now["page"], now["transcript"]) == (before["page"], before["transcript"])
    assert "Updated page: " in capsys.readouterr().out
