"""A lost connection (the user's run of 25.11.2026): the run stops before anything of
the video is written; a refusal (HTTP 429) or another failure does not stop it."""

import json
import socket
import urllib.error

import pytest
import requests
import urllib3
import yt_dlp
from yt_dlp.networking.exceptions import TransportError

from yt2html import cli, common, fetching, transcripts, videofile
from conftest import REAL_CONNECTED, caption_formats

DNS = "[Errno 11001] getaddrinfo failed"


def run(capsys, *argv):
    code = cli.main(list(argv))
    return code, capsys.readouterr().out


def page(folder):
    return next(folder.glob("*[[]TESTVIDEO01[]].html"))


def with_page(capsys, saved):
    """The page from the saved data (no YouTube), as a run before left it."""
    code, _ = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "use",
                  "--transcript", "timed")
    assert code == 0
    return saved.read_bytes(), page(saved.parent).read_bytes()


def failing(monkeypatch, error):
    """Translations (tlang) fail with `error`; the rest is YouTube as faked."""
    real = transcripts.read_url

    def read_url(ydl, url):
        if "tlang=" in url:
            raise error
        return real(ydl, url)

    monkeypatch.setattr(transcripts, "read_url", read_url)


def test_a_translation_without_connection_stops_and_writes_nothing(capsys, saved, youtube,
                                                                   monkeypatch):
    data, html = with_page(capsys, saved)
    failing(monkeypatch, urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")))
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "timed,dual:pl")
    assert code == 1
    assert (f"FAILED: no connection to YouTube (<urlopen error {DNS}>). The run stops here: "
            "this video and the ones after it are as they were. Run the same command again "
            "when the connection is back.") in out
    assert "Done: 0 saved, 0 skipped (page exists), 1 failed, stopped: no connection." in out
    # nothing written: the page keeps its images, the data do not note a refusal
    assert saved.read_bytes() == data and page(saved.parent).read_bytes() == html
    assert "Updated metadata" not in out and "No translation" not in out


def test_the_connection_lost_before_the_page(capsys, saved, youtube, monkeypatch):
    data, html = with_page(capsys, saved)
    monkeypatch.setattr(fetching, "connected", lambda: False)
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "timed,dual:pl")
    assert code == 1 and "Downloading transcript translation (Polish" in out
    assert ("no connection to YouTube (the connection was lost before the page was made "
            "again)") in out
    assert saved.read_bytes() == data and page(saved.parent).read_bytes() == html
    # without a page to replace, or from the saved data alone, it is not asked
    asked = []
    monkeypatch.setattr(fetching, "connected", lambda: asked.append(1) or False)
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "use",
                    "--transcript", "timed")
    assert code == 0 and not asked
    page(saved.parent).unlink()
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "timed,dual:pl")
    assert code == 0 and not asked and "Saved page: " in out


RESET = "An existing connection was forcibly closed by the remote host"


def reset_by_network():
    """The error of a connection reset when the network went away (the user's run of
    14.12.2026: Wi-Fi off while waiting): yt-dlp's TransportError over requests'
    ConnectionError over urllib3's ProtocolError over ConnectionResetError 10054,
    whose words name no lost connection."""
    inner = ConnectionResetError(10054, RESET, None, 10054, None)
    try:
        try:
            raise requests.exceptions.ConnectionError(
                urllib3.exceptions.ProtocolError("Connection aborted.", inner))
        except requests.exceptions.ConnectionError as error:
            raise TransportError(cause=error) from error
    except TransportError as error:
        return error


def test_a_reset_with_youtube_out_of_reach_stops_at_once(capsys, saved, youtube, monkeypatch):
    """Not first the note of a translation left out, then the stop (the user's run of
    14.12.2026): a failure other than a refusal is a lost connection when YouTube's
    name no longer resolves; the reason in the system's words, in one pair of brackets."""
    data, html = with_page(capsys, saved)
    failing(monkeypatch, reset_by_network())
    monkeypatch.setattr(fetching, "connected", lambda: False)
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "timed,dual:pl")
    assert code == 1
    assert f"FAILED: no connection to YouTube ({RESET}). The run stops here" in out
    assert "No translation" not in out and "counts as finished" not in out
    assert "Transcript: dual:pl" not in out
    assert saved.read_bytes() == data and page(saved.parent).read_bytes() == html


def test_a_reset_with_youtube_in_reach_is_a_failed_download(capsys, saved, youtube,
                                                             monkeypatch):
    failing(monkeypatch, reset_by_network())
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert code == 0
    assert f"No translation into 'pl': the download failed ({RESET})." in out


def test_a_refusal_does_not_ask_whether_youtube_resolves(capsys, saved, youtube, monkeypatch):
    youtube["fail_translations"] = 1
    monkeypatch.setattr(fetching, "connected", lambda: False)   # (not asked: 429 is no loss)
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert "No translation into 'pl': YouTube refused to send it" in out


def test_the_transcript_and_subtitles_stop_on_a_reset_out_of_reach(monkeypatch):
    class Reset:
        def urlopen(self, url):
            raise reset_by_network()

    monkeypatch.setattr(fetching, "connected", lambda: False)
    info = {"automatic_captions": {"en-orig": caption_formats("English (Original)")},
            "subtitles": {"pl": caption_formats("Polish")}}
    with pytest.raises(fetching.NoConnection, match=RESET):
        transcripts.fetch_transcript(Reset(), info, {})
    with pytest.raises(fetching.NoConnection, match=RESET):
        transcripts.add_tracks(Reset(), info, {"language": "en", "cues": []}, ["pl.author"], {})
    monkeypatch.setattr(fetching, "connected", lambda: True)   # in reach: as before
    with pytest.raises(transcripts.TranscriptError,
                       match=f"could not download the transcript \\({RESET}\\); nothing"):
        transcripts.fetch_transcript(Reset(), info, {})


def test_the_system_s_words_wherever_they_are():
    reset = ConnectionResetError(10054, RESET)
    assert fetching.system_words(reset_by_network()) == RESET
    held = RuntimeError("('Connection aborted.', …)", reset)        # among its arguments
    assert fetching.system_words(held) == RESET
    caused = RuntimeError("(…)")
    caused.__cause__ = reset                                        # raised from it
    assert fetching.system_words(caused) == RESET
    during = RuntimeError("(…)")
    during.__context__ = reset                                      # raised while handling it
    assert fetching.system_words(during) == RESET
    assert fetching.system_words(RuntimeError("(…)", OSError("no words"))) is None
    assert fetching.failure_reason(held) == RESET
    assert fetching.failure_reason(RuntimeError("(no system words)")) == "(no system words)"
    assert fetching.failure_reason(OSError(5, "Input/output error")) == "[Errno 5] Input/output error"


def test_another_failure_is_a_refusal_with_its_own_hint(capsys, saved, youtube, monkeypatch):
    failing(monkeypatch, urllib.error.HTTPError("u", 500, "Internal Server Error", {}, None))
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert code == 0
    assert ("No translation into 'pl': the download failed (HTTP Error 500: Internal Server "
            "Error).") in out
    assert "or --page ovr. Try again later." in out and "(HTTP 429)" not in out


def test_429_keeps_its_hint(capsys, saved, youtube):
    youtube["fail_translations"] = 1
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "add",
                    "--transcript", "dual:pl")
    assert code == 0 and common.TRANSLATION_HINT in out


@pytest.fixture
def two(monkeypatch):
    """Two videos to download; archive() as given by the test, the calls kept."""
    calls = []

    def use(archive):
        calls.clear()

        def wrapper(source, args, playlist, outcome):
            calls.append(source)
            return archive(source, args, outcome)
        monkeypatch.setattr(cli, "archive", wrapper)
        return calls
    return use


def test_the_videos_after_it_are_not_tried(capsys, tmp_path, two):
    def archive(source, args, outcome):
        raise yt_dlp.utils.DownloadError(f"ERROR: [youtube] AAAAAAAAAAA: Unable to download "
                                         f"webpage: Failed to resolve 'www.youtube.com' ({DNS})")
    calls = two(archive)
    code, out = run(capsys, "AAAAAAAAAAA", "BBBBBBBBBBB", "-o", str(tmp_path))
    assert code == 1 and calls == ["AAAAAAAAAAA"]
    assert "Done: 0 saved, 0 skipped (page exists), 1 failed, stopped: no connection." in out
    # another failure: that video fails, the next is tried
    def archive(source, args, outcome):
        raise yt_dlp.utils.DownloadError("ERROR: [youtube] AAAAAAAAAAA: Video unavailable")
    calls = two(archive)
    code, out = run(capsys, "AAAAAAAAAAA", "BBBBBBBBBBB", "-o", str(tmp_path))
    assert calls == ["AAAAAAAAAAA", "BBBBBBBBBBB"] and "stopped" not in out, (calls, out)
    # an error of the program's own with the sign in it
    def archive(source, args, outcome):
        raise transcripts.TranscriptError(f"could not download the transcript ({DNS})")
    calls = two(archive)
    code, out = run(capsys, "AAAAAAAAAAA", "BBBBBBBBBBB", "-o", str(tmp_path))
    assert calls == ["AAAAAAAAAAA"] and "stopped: no connection" in out


def test_a_video_file_without_connection(capsys, tmp_path, two, monkeypatch):
    def archive(source, args, outcome):
        outcome["target"] = tmp_path / f"Title [{source}].html"
        return "saved"
    calls = two(archive)
    monkeypatch.setattr(videofile, "download_video", lambda *a, **k: (_ for _ in ()).throw(
        yt_dlp.utils.DownloadError(f"ERROR: unable to download video data: {DNS}")))
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True, raising=False)
    code, out = run(capsys, "AAAAAAAAAAA", "BBBBBBBBBBB", "-o", str(tmp_path), "--video")
    assert code == 1 and calls == ["AAAAAAAAAAA"] and "stopped: no connection" in out
    assert "Videos: 0 downloaded, 0 skipped, 1 failed." in out


def test_what_counts_as_a_lost_connection():
    lost = [urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")),
            OSError("[Errno -3] Temporary failure in name resolution"),
            OSError("[Errno 101] Network is unreachable"),
            OSError("[WinError 10065] A socket operation was attempted to an unreachable host")]
    for error in lost:
        assert fetching.no_connection(error), error
    try:   # the sign in an error it came from
        try:
            raise OSError("Failed to resolve 'www.youtube.com'")
        except OSError as inner:
            raise RuntimeError("download failed") from inner
    except RuntimeError as outer:
        assert fetching.no_connection(outer)
    try:   # raised while handling it, without "from"
        try:
            raise OSError("Failed to resolve 'www.youtube.com'")
        except OSError:
            raise RuntimeError("download failed")
    except RuntimeError as outer:
        assert fetching.no_connection(outer)
    wrapped = yt_dlp.utils.DownloadError("ERROR: failed", exc_info=(OSError, OSError(DNS), None))
    assert fetching.no_connection(wrapped)
    for error in (urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None),
                  TimeoutError("timed out"), ConnectionResetError("reset by peer"), None):
        assert not fetching.no_connection(error)


def test_subtitles_of_their_own_without_connection():
    class Offline:
        def urlopen(self, url):
            raise urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))

    info = {"subtitles": {"pl": caption_formats("Polish")}}
    transcript = {"language": "en", "cues": []}
    gaps = {}
    with pytest.raises(fetching.NoConnection):
        transcripts.add_tracks(Offline(), info, transcript, ["pl.author"], gaps)
    assert gaps == {} and "tracks" not in transcript


def test_whether_youtube_resolves(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: [("ok",)])
    assert REAL_CONNECTED()
    monkeypatch.setattr(socket, "getaddrinfo",
                        lambda *a: (_ for _ in ()).throw(socket.gaierror(11001, "failed")))
    assert not REAL_CONNECTED()


# --------------------------------------------------------------------------
# A file server YouTube names that does not exist (the user's run of
# 19.12.2026): that file fails, not the connection
# --------------------------------------------------------------------------

SERVER = "rr4---sn-2oh0j5-53.googlevideo.com"
COLOURED = yt_dlp.utils.DownloadError(
    f"\x1b[0;31mERROR:\x1b[0m \r[download] Got error: HTTPSConnection(host='{SERVER}', "
    f"port=443): Failed to resolve '{SERVER}' ([Errno 11001] getaddrinfo failed)")


def test_the_reason_of_a_coloured_error_after_a_carriage_return():
    # the user's console 19.12.2026 showed "(ERROR: )": the colours kept
    # "ERROR:" from being cut, and the "\r" ended the first line
    assert fetching.failure_reason(COLOURED) == (
        f"HTTPSConnection(host='{SERVER}', port=443): Failed to resolve '{SERVER}' "
        "([Errno 11001] getaddrinfo failed)")


def test_a_server_not_found_only_while_youtube_resolves(monkeypatch):
    calls = []
    monkeypatch.setattr(fetching, "connected", lambda: calls.append(1) or True)
    assert fetching.server_not_found(COLOURED) == (
        f"YouTube's file server {SERVER} was not found (the name does not resolve; "
        "www.youtube.com does)")
    # a name that does not resolve, without the server's name in the words
    assert fetching.server_not_found(yt_dlp.utils.DownloadError(
        f"ERROR: Unable to download: {DNS}")) == (
        "YouTube's file server was not found (the name does not resolve; www.youtube.com does)")
    # one it came from
    wrapped = RuntimeError("download failed")
    wrapped.__cause__ = TransportError(f"Failed to resolve '{SERVER}' ({DNS})")
    assert SERVER in fetching.server_not_found(wrapped)
    # the name in the error, not in the one it came from: kept
    named = TransportError(f"Failed to resolve '{SERVER}' ({DNS})")
    named.__cause__ = OSError(11001, "getaddrinfo failed")
    assert SERVER in fetching.server_not_found(named)
    # another failure: not asked whether YouTube resolves
    calls.clear()
    assert fetching.server_not_found(yt_dlp.utils.DownloadError("ERROR: HTTP Error 403")) is None
    assert fetching.server_not_found(OSError(101, "Network is unreachable")) is None
    assert calls == []
    # YouTube's own name gone too: a lost connection
    monkeypatch.setattr(fetching, "connected", lambda: False)
    assert fetching.server_not_found(COLOURED) is None



# Two videos in a row refused with "not a bot" stop the run (the user, 28.12.2026) ------

BOT = "Sign in to confirm you’re not a bot. This helps protect our community"
IDS = ["AAAAAAAAAAA", "BBBBBBBBBBB", "CCCCCCCCCCC", "DDDDDDDDDDD", "EEEEEEEEEEE"]


def outcomes(*results):
    """archive() that gives, video by video, a refusal ("bot"), another
    failure ("other"), a page there ("skipped") or a page made ("saved")."""
    queue = list(results)

    def archive(source, args, outcome):
        result = queue.pop(0)
        if result == "bot":
            raise fetching.VideoUnavailable("LOGIN_REQUIRED", BOT)
        if result == "other":
            raise fetching.VideoUnavailable("ERROR", "Video unavailable")
        if result == "words":   # the words, but not a refusal of the video's data
            raise transcripts.TranscriptError(f"could not download the transcript ({BOT})")
        return result
    return archive


def test_two_refusals_in_a_row_stop_the_run(capsys, tmp_path, two):
    calls = two(outcomes("bot", "bot"))
    code, out = run(capsys, *IDS, "-o", str(tmp_path))
    assert code == 1 and calls == IDS[:2]
    assert ("FAILED: YouTube asked to confirm you're not a bot, for 2 videos in a row. The run "
            "stops here: the videos after them are as they were. Run the same command again "
            "later or with --cookies BROWSER.") in out
    assert "Done: 0 saved, 0 skipped (page exists), 2 failed, stopped: not a bot." in out
    # with the browser's cookies: only time helps
    calls = two(outcomes("bot", "bot"))
    code, out = run(capsys, *IDS, "-o", str(tmp_path), "--cookies", "firefox")
    assert calls == IDS[:2] and ("FAILED: YouTube asked to confirm you're not a bot even with "
                                 "your browser's cookies, for 2 videos in a row.") in out
    assert out.rstrip().count("Run the same command again later.") == 1


@pytest.mark.parametrize("results, tried", [
    (("bot", "saved", "bot", "saved", "bot"), 5),   # a page made between them: not in a row
    (("bot", "other", "bot", "saved", "saved"), 5),  # another failure between them too
    (("bot", "skipped", "bot"), 3),                  # a page there asks YouTube nothing
    (("bot", "words", "saved", "saved", "saved"), 5),  # only a refused video counts
    (("saved", "bot", "bot"), 3),
])
def test_only_refusals_in_a_row_count(capsys, tmp_path, two, results, tried):
    calls = two(outcomes(*results))
    code, out = run(capsys, *IDS, "-o", str(tmp_path))
    assert calls == IDS[:tried]
    assert ("stopped: not a bot" in out) is (results[-2:] == ("bot", "bot")
                                              or results == ("bot", "skipped", "bot"))


def test_the_index_is_made_after_the_stop(capsys, tmp_path, two):
    # as after a lost connection: the rows not done stand as not downloaded
    (tmp_path / "list.txt").write_text("# Series\n" + "\n".join(IDS[:3]) + "\n",
                                       encoding="utf-8")
    calls = two(outcomes("bot", "bot"))
    code, out = run(capsys, "--index", str(tmp_path / "list.txt"), "-o", str(tmp_path))
    assert code == 1 and [c[-11:] for c in calls] == IDS[:2] and "stopped: not a bot" in out
    html = (tmp_path / "list.html").read_text(encoding="utf-8")
    assert html.count("not downloaded") == 3
    assert all(f"line {n}: {v} not downloaded" in out for n, v in zip((2, 3, 4), IDS))
