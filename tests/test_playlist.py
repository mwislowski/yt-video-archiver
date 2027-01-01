"""Playlists: all videos of a playlist URL are archived."""

import pytest
import yt_dlp

from yt2html import cli, common, datafile, fetching, videofile
from conftest import url

PLAYLIST = "https://www.youtube.com/playlist?list=PLtest1234567890"


def entry(n: int, **extra) -> dict:
    """A flat playlist entry as yt-dlp's YouTube tab extractor gives it."""
    return {"_type": "url", "ie_key": "Youtube", "id": f"TESTVIDEO0{n}",
            "url": url(n), "title": f"Episode {n}", **extra}


@pytest.fixture
def youtube(monkeypatch, info):
    """Fake fetch_info and fetch_playlist; records what was fetched.

    `youtube.playlists` maps playlist URLs to their entries, `youtube.broken`
    holds video ids that fail as unavailable videos do."""

    class FakeYouTube:
        playlists = {PLAYLIST: [entry(1), entry(2), entry(3)]}
        broken = set()
        fetched = []

    def fetch_info(source, args):
        FakeYouTube.fetched.append(source)
        video_id = common.video_id_from_url(source)
        if video_id in FakeYouTube.broken:
            raise yt_dlp.utils.DownloadError("Private video")
        return {**info, "id": video_id}

    def fetch_playlist(source, args):
        FakeYouTube.fetched.append(source)
        if source not in FakeYouTube.playlists:
            raise yt_dlp.utils.DownloadError("The playlist does not exist")
        return {"title": "Test playlist", "entries": FakeYouTube.playlists[source]}

    monkeypatch.setattr(cli, "fetch_info", fetch_info)
    monkeypatch.setattr(fetching, "fetch_playlist", fetch_playlist)
    return FakeYouTube


def pages(folder):
    return sorted(p.name for p in folder.glob("*.html"))


def test_all_videos_are_archived_in_playlist_order(tmp_path, capsys, youtube):
    assert cli.main([PLAYLIST, "-o", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert youtube.fetched == [PLAYLIST, url(1), url(2), url(3)]
    assert 'Playlist "Test playlist": 3 videos.' in out
    assert "Done: 3 saved, 0 skipped (page exists), 0 failed." in out
    assert len(pages(tmp_path)) == 3


def test_a_video_of_a_playlist_without_data_is_passed_over(tmp_path, capsys, youtube):
    """Nobody named it, so it is no failure (the user, 01.01.2027)."""
    folder = ["-o", str(tmp_path)]
    assert cli.main([url(1), *folder]) == 0                    # a page alone
    capsys.readouterr()
    assert cli.main([PLAYLIST, *folder, "--json", "add"]) == 0
    out = capsys.readouterr().out
    assert f"Skipped (without saved data): {url(1)}\n" in out
    assert ("Done: 2 saved, 0 skipped (page exists), 0 failed, 1 without saved data." in out)
    assert cli.main([url(1), PLAYLIST, *folder, "--json", "add"]) == 1    # named
    assert f"FAILED: {url(1)}: page exists, no saved data to add to: " in capsys.readouterr().out


def test_video_twice_in_the_playlist(tmp_path, capsys, youtube):
    youtube.playlists[PLAYLIST] = [entry(1), entry(1), entry(2)]
    cli.main([PLAYLIST, "-o", str(tmp_path)])
    assert youtube.fetched == [PLAYLIST, url(1), url(2)]
    assert 'Playlist "Test playlist": 3 videos (1 duplicate ignored).' in capsys.readouterr().out


def test_existing_pages_are_skipped_and_rerun_fetches_only_the_list(tmp_path, capsys, youtube):
    (tmp_path / "Earlier [TESTVIDEO02].html").write_text("old")
    cli.main([PLAYLIST, "-o", str(tmp_path)])
    assert youtube.fetched == [PLAYLIST, url(1), url(3)]
    assert "Done: 2 saved, 1 skipped (page exists), 0 failed." in capsys.readouterr().out
    youtube.fetched.clear()
    cli.main([PLAYLIST, "-o", str(tmp_path)])
    assert youtube.fetched == [PLAYLIST]       # new episodes would be found here
    assert "Done: 0 saved, 3 skipped (page exists), 0 failed." in capsys.readouterr().out


def test_failed_video_does_not_stop_the_playlist_and_is_retried(tmp_path, capsys, youtube):
    youtube.broken = {"TESTVIDEO02"}
    assert cli.main([PLAYLIST, "-o", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert f"FAILED: {url(2)}" in out
    assert "Done: 2 saved, 0 skipped (page exists), 1 failed." in out
    youtube.broken, youtube.fetched = set(), []
    assert cli.main([PLAYLIST, "-o", str(tmp_path)]) == 0
    assert youtube.fetched == [PLAYLIST, url(2)]  # nothing remembered, only the pages


def test_video_given_before_the_playlist_is_archived_once(tmp_path, youtube):
    cli.main([url(2), PLAYLIST, "-o", str(tmp_path)])
    # the playlists are read first, then the videos, in the command's order
    assert youtube.fetched == [PLAYLIST, url(2), url(1), url(3)]


def test_video_given_after_the_playlist_is_archived_once(tmp_path, capsys, youtube):
    cli.main([PLAYLIST, url(2), "-o", str(tmp_path)])
    assert youtube.fetched == [PLAYLIST, url(1), url(2), url(3)]
    assert f"Ignored duplicate: {url(2)}" in capsys.readouterr().out


def test_two_playlists_with_a_common_video(tmp_path, capsys, youtube):
    other = "https://www.youtube.com/playlist?list=PLother123456789"
    youtube.playlists[other] = [entry(3), entry(4)]
    cli.main([PLAYLIST, other, "-o", str(tmp_path)])
    assert youtube.fetched == [PLAYLIST, other, url(1), url(2), url(3), url(4)]
    assert 'Playlist "Test playlist": 2 videos (1 duplicate ignored).' in capsys.readouterr().out


def test_playlist_that_cannot_be_read_counts_as_one_failure(tmp_path, capsys, youtube):
    missing = "https://www.youtube.com/playlist?list=PLmissing1234567"
    assert cli.main([missing, url(5), "-o", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert f"FAILED: {missing}" in out
    assert "Done: 1 saved, 0 skipped (page exists), 1 failed." in out


def test_empty_playlist(tmp_path, capsys, youtube):
    youtube.playlists[PLAYLIST] = []
    assert cli.main([PLAYLIST, "-o", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert 'Playlist "Test playlist": 0 videos.' in out
    assert "Done: 0 saved, 0 skipped (page exists), 0 failed." in out


def test_playlist_in_a_list_file(tmp_path, youtube):
    listing = tmp_path / "list.txt"
    listing.write_text(f"{url(5)}\n{PLAYLIST}\n", encoding="utf-8")
    cli.main(["--index", str(listing), "-o", str(tmp_path)])
    # the playlist is read first (before any download), then the videos in order
    assert youtube.fetched == [PLAYLIST, url(5), url(1), url(2), url(3)]


def test_bare_playlist_id(tmp_path, youtube):
    youtube.playlists["PLtest1234567890"] = [entry(1)]
    cli.main(["PLtest1234567890", "-o", str(tmp_path)])
    assert youtube.fetched == ["PLtest1234567890", url(1)]


def test_watch_url_with_list_is_one_video(tmp_path, youtube):
    single = f"{url(1)}&list=PLtest1234567890"
    cli.main([single, "-o", str(tmp_path)])
    assert youtube.fetched == [single]


@pytest.mark.parametrize("item, expected", [
    (entry(1), "TESTVIDEO01"),
    ({"_type": "url", "url": "https://www.youtube.com/watch?v=TESTVIDEO02"}, "TESTVIDEO02"),
    ({"_type": "url", "id": "TESTVIDEO03", "title": "[Private video]"}, "TESTVIDEO03"),
    ({"_type": "playlist", "id": "PLnested"}, None),
    ({"_type": "url", "url": "https://www.youtube.com/@channel"}, None),
])
def test_entry_video_id(item, expected):
    assert fetching.entry_video_id(item) == expected


class FakePlaylistYDL:
    """yt_dlp.YoutubeDL answering a playlist URL; records options and calls."""
    opts, calls = {}, []
    answers = {}

    def __init__(self, opts):
        FakePlaylistYDL.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download, process=True, ie_key=None):
        FakePlaylistYDL.calls.append((url, process))
        return FakePlaylistYDL.answers[url]


def test_fetch_playlist_reads_only_the_list(monkeypatch):
    def entries():  # yt-dlp gives the entries lazily
        yield entry(1)
        yield entry(2)

    FakePlaylistYDL.calls = []
    FakePlaylistYDL.answers = {
        "short": {"_type": "url", "url": "real", "ie_key": "YoutubeTab"},
        "real": {"_type": "playlist", "id": "PLx", "title": "Python course", "entries": entries()},
    }
    monkeypatch.setattr(cli.yt_dlp, "YoutubeDL", FakePlaylistYDL)
    args = cli.parse_args(["x", "--cookies", "firefox"])
    found = fetching.fetch_playlist("short", args)
    assert found["title"] == "Python course"
    assert [i["id"] for i in found["entries"]] == ["TESTVIDEO01", "TESTVIDEO02"]
    assert FakePlaylistYDL.calls == [("short", False), ("real", False)]
    assert FakePlaylistYDL.opts["extract_flat"] == "in_playlist"
    assert FakePlaylistYDL.opts["cookiesfrombrowser"] == ("firefox", None, None, None)
    assert FakePlaylistYDL.opts["extractor_args"] == {"youtube": fetching.WHOLE_LIST}


def test_a_list_sent_in_part_is_an_error_not_a_shorter_list():
    """yt-dlp's own retry loop for a later page of a list (YoutubeTabIE):
    YouTube's answer without the videos ends the list by default (None, a
    warning); with WHOLE_LIST it is an error, so the playlist counts as not
    read. A change in yt-dlp (the name of the argument) fails here."""
    from yt_dlp.extractor.youtube import YoutubeTabIE

    def later_page(opts):
        ie = YoutubeTabIE(cli.yt_dlp.YoutubeDL({**opts, "quiet": True,
                                                "no_warnings": True}))
        ie._call_api = lambda **kwargs: {}            # the answer, without the list
        ie._extract_context = lambda *a, **k: {}
        return ie._extract_response("PLx", {"continuation": "c"},
                                    check_get_keys="onResponseReceivedActions")

    assert later_page({}) is None
    with pytest.raises(cli.yt_dlp.utils.ExtractorError, match="Incomplete data received"):
        later_page({"extractor_args": {"youtube": fetching.WHOLE_LIST}})


def test_fetch_playlist_rejects_a_video(monkeypatch):
    FakePlaylistYDL.answers = {"v": {"id": "TESTVIDEO01", "title": "A video"}}
    monkeypatch.setattr(cli.yt_dlp, "YoutubeDL", FakePlaylistYDL)
    with pytest.raises(ValueError, match="does not lead to a playlist"):
        fetching.fetch_playlist("v", cli.parse_args(["x"]))


def test_ctrl_c_during_comments_saves_the_page_and_stops(tmp_path, capsys, youtube, info,
                                                         monkeypatch):
    """yt-dlp ends only the comments on Ctrl+C (comment_count None); the run stops."""
    plain_fetch = cli.fetch_info

    def fetch(source, args):
        result = plain_fetch(source, args)
        if source == url(2):
            result.update(comments=result["comments"][:2], comment_count=None)
        return result

    monkeypatch.setattr(cli, "fetch_info", fetch)
    assert cli.main([PLAYLIST, "-o", str(tmp_path)]) == 130
    out = capsys.readouterr().out
    assert youtube.fetched == [PLAYLIST, url(1), url(2)]   # episode 3 not started
    assert len(pages(tmp_path)) == 2
    assert "use --page ovr for this video" in out
    assert "Interrupted (Ctrl+C)" in out
    assert "Done: 2 saved, 0 skipped (page exists), 0 failed." in out


def test_ctrl_c_elsewhere_stops_with_a_summary(tmp_path, capsys, youtube, monkeypatch):
    plain_fetch = cli.fetch_info

    def fetch(source, args):
        if source == url(2):
            raise KeyboardInterrupt
        return plain_fetch(source, args)

    monkeypatch.setattr(cli, "fetch_info", fetch)
    assert cli.main([PLAYLIST, "-o", str(tmp_path)]) == 130
    out = capsys.readouterr().out
    assert len(pages(tmp_path)) == 1
    assert "Done: 1 saved, 0 skipped (page exists), 0 failed." in out


def test_disabled_comments_are_not_an_interruption(info):
    assert not datafile.comments_interrupted({**info, "comments": None, "comment_count": None})
    assert not datafile.comments_interrupted(info)
    assert datafile.comments_interrupted({**info, "comment_count": None})


def test_a_saved_data_file_after_its_playlist_is_a_duplicate(tmp_path, capsys, youtube, info):
    import json
    data = tmp_path / "Episode [TESTVIDEO01].info.json"
    data.write_text(json.dumps({**info, "id": "TESTVIDEO01"}), encoding="utf-8")
    assert cli.main([PLAYLIST, str(data), "-o", str(tmp_path), "--json", "add"]) == 0
    out = capsys.readouterr().out
    assert out.count(f"Reading {data}") == 1
    assert f"Ignored duplicate: {data} (already in a playlist above)" in out


# --take: the videos a run takes from YouTube ------------------------------------------------

def test_take_does_a_playlist_in_parts(tmp_path, capsys, youtube):
    assert cli.main([PLAYLIST, "-o", str(tmp_path), "--take", "2"]) == 0
    out = capsys.readouterr().out
    assert youtube.fetched == [PLAYLIST, url(1), url(2)]
    assert out.count("--take 2 reached: the other videos that need YouTube are left for the "
                     "next run (those that do not are still done).") == 1
    assert "Done: 2 saved, 0 skipped (page exists), 0 failed, 1 left for the next run." in out
    assert out.rstrip().endswith("--take 2: 2 of 3 videos that need YouTube were taken; run "
                                 "the same command again for the next ones.")
    youtube.fetched.clear()
    assert cli.main([PLAYLIST, "-o", str(tmp_path), "--take", "2"]) == 0
    out = capsys.readouterr().out
    assert youtube.fetched == [PLAYLIST, url(3)]   # the pages there do not count
    assert "Done: 1 saved, 2 skipped (page exists), 0 failed." in out and "--take 2:" not in out


def test_take_counts_failures_and_every_source(tmp_path, capsys, youtube):
    youtube.broken = {"TESTVIDEO01"}
    other = "https://www.youtube.com/playlist?list=PLother123456789"
    youtube.playlists[other] = [entry(4), entry(5)]
    assert cli.main([PLAYLIST, url(6), other, "-o", str(tmp_path), "--take", "3"]) == 1
    out = capsys.readouterr().out
    assert youtube.fetched == [PLAYLIST, other, url(1), url(2), url(3)]
    assert "Done: 2 saved, 0 skipped (page exists), 1 failed, 3 left for the next run." in out
    assert out.count("--take 3 reached") == 1
    assert "--take 3: 3 of 6 videos that need YouTube were taken;" in out


def test_take_with_page_ovr_says_the_same_ones_come_again(tmp_path, capsys, youtube):
    cli.main([PLAYLIST, "-o", str(tmp_path), "--page", "ovr", "--take", "1"])
    assert capsys.readouterr().out.rstrip().endswith(
        "--take 1: 1 of 3 videos that need YouTube were taken; --page ovr asks YouTube for "
        "every video, so the same command would take the same ones again: give --take 3 or "
        "--take all.")


def test_take_all_and_the_default(tmp_path, capsys, youtube, monkeypatch):
    monkeypatch.setattr(cli, "DEFAULT_TAKE", 2)
    cli.main([PLAYLIST, "-o", str(tmp_path)])
    assert youtube.fetched == [PLAYLIST, url(1), url(2)]
    youtube.fetched.clear()
    capsys.readouterr()
    cli.main([PLAYLIST, "-o", str(tmp_path), "--page", "ovr", "--take", "ALL"])
    assert youtube.fetched == [PLAYLIST, url(1), url(2), url(3)]
    assert "left for the next run" not in capsys.readouterr().out


def test_taking_counts_a_video_once():
    args = cli.parse_args(["u", "--take", "2"])
    assert (args.take, args.take_limit, args.taken) == (2, 2, set())
    fetching.taking(args, "A")
    fetching.taking(args, "A")          # the page and then its video: one
    assert not fetching.take_exhausted(args)
    fetching.taking(args, "B")
    assert fetching.take_exhausted(args)
    fetching.taking(args, "B")
    with pytest.raises(fetching.TakeReached):
        fetching.taking(args, "C")
    assert args.taken == {"A", "B"}
    assert cli.parse_args(["u"]).take_limit == cli.DEFAULT_TAKE == 100
    assert cli.parse_args(["u", "--take", "all"]).take_limit is None


@pytest.mark.parametrize("argv, message", [
    (["--take", "0"], "argument --take: '0': --take is how many videos a run takes from "
                      "YouTube, 1 or more, or all"),
    (["--take", "no"], "'no': --take is how many"),
    (["--take", "-3"], "'-3': --take is how many"),
    (["--take", "2.5"], "'2.5': --take is how many"),
    (["--take", "2", "--take", "3"], "--take is given more than once"),
    (["--take", "5", "--json", "use:given"], "--take counts the videos that need YouTube, and "
                                        "--json use asks YouTube for nothing; leave --take out"),
    (["--take", "5", "--json", "merge"], "and --json merge asks YouTube for nothing"),
])
def test_take_errors(capsys, argv, message):
    with pytest.raises(SystemExit):
        cli.parse_args(["u", *argv])
    assert message in capsys.readouterr().err


def test_take_with_video_formats(capsys, monkeypatch):
    asked = []
    monkeypatch.setattr(videofile, "fetch_formats",
                        lambda source, args: asked.append(source) or {"id": "x", common.DOWNLOAD_KEY: {"deno": True}})
    monkeypatch.setattr(videofile, "format_list", lambda info: ["listed"])
    args = cli.parse_args([url(1), url(2), url(3), "--video", "formats", "--take", "2"])
    assert cli.list_formats(args) == 0
    captured = capsys.readouterr()
    assert asked == [url(1), url(2)]
    assert captured.out.count("listed") == 2 and "listed\n\nlisted" in captured.out
    assert "--take 2: 2 of 3 videos that need YouTube were taken" in captured.out
