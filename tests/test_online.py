"""Checks against real YouTube pages (reference videos).

Skipped unless pytest runs with --online. They download real data, so they
take a minute or two and can fail when YouTube is slow or blocks requests;
a failure here usually means YouTube changed something the program reads,
or yt-dlp needs an update. Run them now and then, not on every change.
"""

import datetime as dt
import re
import warnings

import pytest

import yt2html
from yt2html import cli, common, fetching, index, render, transcripts, videofile

pytestmark = pytest.mark.online

URL = "https://www.youtube.com/watch?v="


def archive(tmp_path, video_id, *options):
    code = cli.main([URL + video_id, "-o", str(tmp_path), "--page", "comments:5,avatars:no",
                     "--json", "add", *options])
    assert code == 0, "yt2html failed; see its output above"
    page = next(tmp_path.glob(f"*[[]{video_id}[]].html"))
    data = next(tmp_path.glob(f"*[[]{video_id}[]].info.json"))
    import json
    info = json.loads(data.read_text(encoding="utf-8"))
    # Everything below depends on it; a clear message instead of a TypeError later.
    assert fetching.watch_page_status(info) == "read", (
        "the video page could not be read (see 'Could not read them' above); "
        "usually temporary: run the test again")
    return page.read_text(encoding="utf-8"), info


def test_description_chapters_summary_podcast_and_dubbed_transcript(tmp_path):
    html, info = archive(tmp_path, "Z8lf5oWKfj0", "--transcript")
    chapters = info[common.MARKERS_KEY][0]
    assert chapters["id"] == "chapters" and chapters["source"] == "description"
    types = [e["type"] for e in info[common.EXTRAS_KEY]]
    assert "video_summary" in types and "playlists" in types
    # YouTube showed the podcast in two forms on 23.11.2026; which one, in the
    # warnings summary at the end of every run (YOUTUBE.local.md 10.1)
    podcast = next(e for e in info[common.EXTRAS_KEY] if e["type"] == "playlists")
    newer = podcast["title"] != "Explore the podcast"
    warnings.warn(f"Z8lf5oWKfj0: the podcast section came in YouTube's "
                  f"{'newer card' if newer else 'older'} form ({podcast['title']!r}), "
                  f"{dt.date.today().strftime('%d.%m.%Y')}")
    # auto-dubbed video: the transcript must be the original English one
    assert info[common.TRANSCRIPT_KEY]["language"].startswith("en")
    assert "from description" in html
    # data behind "About this copy": written by yt-dlp and by the program
    assert isinstance(info["epoch"], int) and info["_version"]["version"]
    assert info[common.DOWNLOAD_KEY]["yt2html"] == yt2html.__version__
    assert fetching.watch_page_status(info) == "read" and common.NOT_SAVED_KEY not in info
    assert info[common.TRANSCRIPT_KEY]["original"] is True
    # the watch page names the original audio too (23.11.2026: not known whether
    # the page yt2html reads always carries the audio tracks; this tells)
    assert (info[common.ORIGINAL_AUDIO_KEY] or "").startswith("en"), (
        "the watch page named no original audio track")
    assert info[common.PLAYLIST_KEY] is None
    assert "<dt>Video page</dt><dd>read</dd>" in html
    # metadata for the index, incl. YouTube's small cover (mqdefault)
    page = next(tmp_path.glob("*[[]Z8lf5oWKfj0[]].html"))
    meta = render.read_page_metadata(page)
    assert meta["yt2html:metadata"] == render.METADATA_VERSION
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", meta["yt2html:archived"])
    assert re.fullmatch(r"\d{4}-\d\d-\d\d", meta["yt2html:published"])
    assert int(meta["yt2html:duration"]) == round(info["duration"])
    assert meta["yt2html:language"].startswith("en")
    assert meta["yt2html:cover"].startswith("data:image/jpeg;base64,")
    assert re.search(r"<dt>Images</dt><dd>thumbnail \d+×\d+;", html)  # size read from the image


def test_auto_chapters(tmp_path):
    _, info = archive(tmp_path, "qyqCTMirNWg")
    assert info[common.MARKERS_KEY][0]["source"] == "auto"


def test_walkthroughs_and_polish_transcript(tmp_path):
    _, info = archive(tmp_path, "hz6-3-7GGyI", "--transcript")
    titles = [m["title"] for m in info[common.MARKERS_KEY]]
    assert "Walkthroughs" in titles and "Chapters" not in titles
    assert info[common.TRANSCRIPT_KEY]["language"].startswith("pl")


def test_people_mentioned(tmp_path):
    _, info = archive(tmp_path, "9uSXOr-AdAU")
    people = [e for e in info[common.EXTRAS_KEY] if e["type"] == "people"]
    assert people and people[0]["people"]
    assert common.TRANSCRIPT_KEY not in info          # no --transcript: none downloaded


def test_license(tmp_path):
    _, info = archive(tmp_path, "KZtvWKpXPro")
    assert "Creative Commons" in info[common.LICENSE_KEY]["runs"][0]["text"]


def test_a_video_made_together(tmp_path):
    # YouTube's Collaborations (x7Z_1miRWB8, "Masters of Scale and Reid Hoffman",
    # 10.12.2026): both channels from the watch page, the owner's count not yt-dlp's
    html, info = archive(tmp_path, "x7Z_1miRWB8")
    channels = info[common.COLLABORATORS_KEY]
    assert [c["channel_id"] for c in channels] == ["UCiemDAS1bXMBTx3jIIOukFg",
                                                   "UCmeNQxKCoV3cULPuPbcj7Ag"]
    assert all(c["subscribers"] and c["subscribers"] >= 10_000 and c["avatar"] for c in channels)
    assert info["channel_follower_count"] == channels[0]["subscribers"]
    assert html.count('<div class="channel">') == 2 and "full-avatar" in html


def test_info_cards(tmp_path):
    html, info = archive(tmp_path, "EBQzfbqFKN0")
    cards = info[common.CARDS_KEY]
    assert len(cards) >= 2
    assert cards[0]["type"] == "channel" and 60 < cards[0]["start"] < 75
    assert {c["type"] for c in cards[1:]} == {"video"}
    assert 'id="info-cards"' in html
    # the channel avatar comes from the row under the video, not from comments
    assert info[common.CHANNEL_AVATAR_KEY].startswith("https://yt3.")
    # YouTube's exact comment count, from the comment section's header (0.16.3;
    # ~774 on 15.12.2026), though only 5 comments were downloaded
    assert info[common.YT_COUNT_KEY].isdigit() and int(info[common.YT_COUNT_KEY]) > 700


def test_info_card_links_are_resolved(tmp_path):
    _, info = archive(tmp_path, "dkh1A_mAhY8")
    links = [c for c in info[common.CARDS_KEY] if c["type"] == "link"]
    assert links and all("youtube.com/redirect" not in c["url"] for c in links)


def test_comments_turned_off(tmp_path):
    # okT1dSP6gQQ had comments turned off on 13.11.2026; if the author turns them
    # on, choose another such video
    html, info = archive(tmp_path, "okT1dSP6gQQ")
    assert info[common.COMMENTS_MESSAGE_KEY] == "Comments are turned off."
    assert '<div class="note">Comments are turned off.</div>' in html


def test_srt_made_from_the_transcript_is_youtubes_srt():
    # --transcript srt makes the SRT file from the transcript's lines (the json3
    # track); it must have YouTube's own SRT's lines and times (a line break
    # inside a line becomes a space)
    import json
    import re
    import yt_dlp
    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        info = ydl.sanitize_info(ydl.extract_info(URL + "hz6-3-7GGyI", download=False))
        tracks = videofile.subtitle_tracks(info)
        url = next(iter(tracks["author"].values() or tracks["auto-generated"].values()))
        theirs = transcripts.read_url(ydl, transcripts.with_query(url, fmt="srt")).decode("utf-8")
        ours = transcripts.cues_srt(transcripts.parse_json3_captions(
            json.loads(transcripts.read_url(ydl, url)))).decode("utf-8")

    def blocks(text):
        return [re.sub(r"\s+", " ", block.strip()) for block in
                text.replace("\r\n", "\n").strip().split("\n\n")]
    assert blocks(ours) == blocks(theirs)


def test_a_removed_video_fails_and_saves_nothing(tmp_path, capsys):
    # removed for the Terms of Service (seen 17.11.2026; tests/data/gone_playability.json)
    code = cli.main(["r671hNQtok0", "-o", str(tmp_path), "--json", "add"])
    out = capsys.readouterr().out
    assert code == 1
    assert ("FAILED: r671hNQtok0: This video has been removed for violating YouTube's "
            "Terms of Service") in out
    assert not list(tmp_path.iterdir())


def test_channel_list_newest_and_a_day(tmp_path):
    """--channel (unofficial): the newest videos of a channel, then the day of
    the oldest of them (the list is written oldest first) as the period: the two
    steps must find it (the list gives only approximate dates, so this checks the
    margin on real data)."""
    channel = "UCw3L8lysSdQpNaeGLBqnr5A"     # getitjob, the Python course's channel
    newest = tmp_path / "newest.txt"
    assert cli.main(["--channel", channel, str(newest), "last:3"]) == 0
    ids = [item.ref for item in index.read_list_file(str(newest)).items()]
    assert len(ids) == 3
    args = cli.parse_args(["--channel", channel, str(tmp_path / "x.txt"), "last:1"])
    day, title = index.check_video(ids[0], args)
    assert day is not None and title
    period = tmp_path / "day.txt"
    assert cli.main(["--channel", channel, str(period),
                     day.strftime("%d.%m.%Y")]) == 0
    text = period.read_text(encoding="utf-8")
    assert f"= !date: {day.strftime('%d.%m.%Y')}\n{ids[0]}\n" in text
    assert "// ~" in newest.read_text(encoding="utf-8")           # last:N: approximate dates
    assert "; oldest first\n" in newest.read_text(encoding="utf-8")
