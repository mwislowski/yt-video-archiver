"""Reply threads YouTube sends empty, also when yt-dlp asks again (the
user, 29.12.2026): marked on their comment (REPLIES_MISSING_KEY), said on
the page and in the console, and a refresh does not take their saved
replies for gone."""

import json
import re

import pytest

from yt2html import cli, common, datafile, fetching, show
from test_about import rendered, row

DAY = "2026-12-29"
NOTE = "    Downloading comment API JSON reply thread 3 (3/~7)"


def give_up(extractor):
    """yt-dlp's own words when the replies come empty: its RetryManager, as
    _extract_response() uses it, asks again and then goes on."""
    for retry in extractor.RetryManager(fatal=False):
        retry.error = cli.yt_dlp.utils.ExtractorError("Incomplete data received",
                                                      expected=True)


def test_the_empty_thread_is_seen_as_yt_dlp_reports_it(capsys):
    with cli.yt_dlp.YoutubeDL({}) as ydl:
        empty = fetching.watch_empty_replies(ydl)
        extractor = ydl.get_info_extractor("Youtube")
        give_up(extractor)                                  # no thread named: not counted
        extractor.to_screen(NOTE)
        extractor.to_screen("Sleeping 1 seconds ...")          # not a request: the thread stays
        give_up(extractor)
        extractor.to_screen("Downloading comment API JSON page 2 (5/~7)")
        give_up(extractor)                                  # a page of comments, not replies
        extractor.to_screen("    Downloading comment API JSON reply thread 1 (6/~7)")
        extractor.report_warning("Incomplete data received. Retrying (1/3)...")
        extractor.to_screen("    Downloading comment API JSON reply thread 2 (7/~7)")
    assert empty == [3]                                     # then it came: nothing
    out, err = capsys.readouterr()
    assert err.count("Incomplete data received. Giving up after 3 retries") == 3   # still printed
    assert f"[youtube] {NOTE}\n" in out


@pytest.fixture
def comments(info):
    return json.loads(json.dumps(info["comments"]))


def test_the_thread_of_the_number(capsys, info):
    fetching.mark_empty_replies(info, [3, 5, 99, 0], DAY)    # N2; N2r2, a reply of N2; none
    marked = [c["id"] for c in info["comments"] if c.get(common.REPLIES_MISSING_KEY)]
    assert marked == ["N2"] and info["comments"][2][common.REPLIES_MISSING_KEY] == DAY
    assert capsys.readouterr().out.strip().endswith(
        "Note: YouTube sent the replies of 1 comment thread empty (also after 3 retries); "
        "the page says where.")
    fetching.mark_empty_replies(info, [1, 7], DAY)
    assert "replies of 2 comment threads empty" in capsys.readouterr().out
    # a reply whose thread is not there, parents that go round: the reply itself
    loop = [{"id": "a", "parent": "b"}, {"id": "b", "parent": "a"}]
    assert fetching.thread_of(loop[0], {c["id"]: c for c in loop})["id"] in ("a", "b")
    assert fetching.thread_of({"id": "r", "parent": "x"}, {})["id"] == "r"
    capsys.readouterr()
    fetching.mark_empty_replies(info, [99], DAY)
    fetching.mark_empty_replies(info, [], DAY)
    assert capsys.readouterr().out == ""


def test_fetch_info_marks_them(monkeypatch, info, capsys):
    monkeypatch.setattr(fetching, "add_watch_page_data", lambda ydl, i, cards=True: None)

    class Fake:
        def __init__(self, opts): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def to_screen(self, message, *a, **k): pass
        def report_warning(self, message, *a, **k): pass
        def sanitize_info(self, i): return i
        def get_info_extractor(self, name): return None

        def extract_info(self, url, download):
            self.to_screen(f"[youtube] {NOTE}")
            self.report_warning("[youtube] Incomplete data received. Giving up after 3 retries")
            return json.loads(json.dumps(info))

    monkeypatch.setattr(cli.yt_dlp, "YoutubeDL", Fake)
    fetched = cli.fetch_info("u", cli.parse_args(["u"]))
    assert [c["id"] for c in fetched["comments"] if c.get(common.REPLIES_MISSING_KEY)] == ["N2"]
    assert fetched["comments"][2][common.REPLIES_MISSING_KEY] == fetched[common.ARCHIVED_KEY]
    assert "replies of 1 comment thread empty" in capsys.readouterr().out
    # kept in the saved data
    saved = datafile.saved_form(fetched)
    assert saved["comments"][2][common.REPLIES_MISSING_KEY] == fetched[common.ARCHIVED_KEY]


def test_the_page_says_where(info):
    info["comments"][2][common.REPLIES_MISSING_KEY] = DAY    # N2
    html = rendered(info)
    n2 = html[html.index('id="comment-N2"'):html.index('id="comment-N2r1"')]
    # beside replies that came before: with the day (the user, 31.12.2026)
    assert f"2 replies · replies not received on {common.format_date(DAY)}</div>" in n2
    assert html.count("replies not received") == 1
    assert row(html, "Comments").endswith("; complete; replies of 1 thread not received")
    info["comments"][0][common.REPLIES_MISSING_KEY] = DAY    # no replies saved: no day
    html = rendered(info)
    assert html.count("replies not received</div>") == 1
    assert "; replies of 2 threads not received" in row(html, "Comments")
    # --json show
    texts = show.contents_comments(info, {})[0][2]
    assert texts[0].endswith(", replies of 2 threads not received")


def test_the_page_without_them(info):
    html = rendered(info)
    assert "not received" not in html
    assert "not received" not in show.contents_comments(info, {})[0][2][0]


def test_a_refresh_does_not_take_their_replies_for_gone(comments):
    fresh = [c for c in comments if c["id"] not in ("N2r1", "N2r2", "N2r2a")]
    empty = json.loads(json.dumps(fresh))
    next(c for c in empty if c["id"] == "N2")[common.REPLIES_MISSING_KEY] = DAY
    merged, stats = datafile.merge_comments(comments, empty, True, DAY)
    assert [c["id"] for c in merged] == [c["id"] for c in comments]   # in their place
    assert stats["gone"] == 0 and not any(c.get(common.MISSING_SINCE_KEY) for c in merged)
    assert next(c for c in merged if c["id"] == "N2")[common.REPLIES_MISSING_KEY] == DAY
    # the replies did not come, and YouTube sent the thread: they are gone
    merged, stats = datafile.merge_comments(comments, fresh, True, DAY)
    assert stats["gone"] == 3
    # the mark is the last download's: they came, it goes
    merged, _ = datafile.merge_comments(merged_marked := [
        {**c, common.REPLIES_MISSING_KEY: "2026-12-01"} if c["id"] == "N2" else c
        for c in comments], comments, True, DAY)
    assert merged_marked[2][common.REPLIES_MISSING_KEY] == "2026-12-01"
    assert not any(c.get(common.REPLIES_MISSING_KEY) for c in merged)
