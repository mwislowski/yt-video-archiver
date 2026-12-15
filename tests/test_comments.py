"""Comment order, threads and the comments section."""

import re

import yt2html
from conftest import make_comment, make_comments


def ids(comments):
    return [c["id"] for c in comments]


def test_top_level_oldest_first_with_the_pinned_one_first():
    roots, _ = yt2html.build_comment_tree(make_comments())
    # yt-dlp order is pinned, newest ... oldest; the page shows the pinned
    # comment first, as YouTube does (the user, 20.11.2026), then oldest first
    assert ids(roots) == ["P", "N3", "N2", "N1"]


def test_a_pinned_comment_youtube_no_longer_sends_keeps_its_place(info):
    # after --json refresh: the old pinned one gone, another one pinned now
    comments = make_comments()
    comments[0] = {**comments[0], yt2html.MISSING_SINCE_KEY: "2026-11-20"}
    comments[2] = {**comments[2], "is_pinned": True}               # N2
    roots, _ = yt2html.build_comment_tree(comments)
    assert ids(roots) == ["N2", "N3", "P", "N1"]
    html = yt2html.render_page({**info, "comments": comments}, None, {},
                               yt2html.dt.date(2026, 11, 20))
    assert html.count("📌 Pinned by Channel") == 2               # its mark stays


def test_equal_estimated_times_keep_youtube_order_reversed():
    # YouTube's relative times are coarse ("1 year ago"), so many comments get
    # the same estimate; their exact order comes from YouTube (newest first).
    comments = [{"id": i, "parent": "root", "timestamp": 100} for i in ("c", "b", "a")]
    roots, _ = yt2html.build_comment_tree(comments)
    assert ids(roots) == ["a", "b", "c"]


def test_replies_oldest_first_and_nested():
    _, children = yt2html.build_comment_tree(make_comments())
    assert ids(children["N2"]) == ["N2r1", "N2r2"]
    assert ids(children["N2r2"]) == ["N2r2a"]


def test_missing_timestamp_keeps_position():
    items = [{"id": "a", "timestamp": 10}, {"id": "b", "timestamp": None}, {"id": "c", "timestamp": 20}]
    assert ids(yt2html.chronological(items)) == ["a", "b", "c"]


def test_orphan_reply_is_shown_at_top_level():
    comments = [{"id": "x", "parent": "missing", "timestamp": 1}]
    roots, _ = yt2html.build_comment_tree(comments)
    assert ids(roots) == ["x"]


def test_page_renders_threads_in_order(info):
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    order = re.findall(r'id="comment-([^"]+)"', html)
    assert order == ["P", "N3", "N2", "N2r1", "N2r2", "N2r2a", "N1"]
    assert "📌 Pinned by Channel" in html
    assert "nested reply &lt;b&gt;&amp;&lt;/b&gt;" in html


def test_avatar_embedded_once_per_author(info):
    images = {c["author_thumbnail"]: "data:image/png;base64,AAAA"
              for c in info["comments"] if c.get("author_thumbnail")}
    html = yt2html.render_page(info, None, images, yt2html.dt.date(2026, 11, 5))
    # @Channel commented twice and is also the channel avatar: one CSS class
    assert html.count("data:image/png;base64,AAAA") == len(images)
    # the comment without an avatar gets a letter placeholder
    assert '--hue:' in html


def comments_section(html):
    """What the Comments section holds under its heading."""
    return html.split("<h2>Comments</h2>")[1].split("</section>")[0].strip()


def test_comment_count_note(info):
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    assert ("7 downloaded (YouTube shows 9): 4 threads, 3 replies · oldest first · comment "
            "dates are relative to 05.11.2026") in html
    assert "No comments." not in html
    info["comments"] = [c for c in info["comments"] if c["id"] in ("N2", "N2r1")]
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    assert "2 downloaded (YouTube shows 9): 1 thread, 1 reply · oldest first" in html


def test_no_comments_note_only_when_really_none(info):
    info.update(comments=[], comment_count=0)
    info[yt2html.YT_COUNT_KEY] = "0"
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    assert comments_section(html) == '<div class="note">No comments.</div>'   # nothing to count
    # YouTube counts some, none came (hidden, held for review): the numbers, not "No comments."
    info[yt2html.YT_COUNT_KEY] = "5"
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    assert '<div class="note">0 downloaded (YouTube shows 5)</div>' in html and "No comments." not in html
    # Ctrl+C before the first comment: the numbers too
    info.update(comment_count=None)
    info[yt2html.YT_COUNT_KEY] = "0"
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    assert '<div class="note">0 downloaded</div>' in html and "No comments." not in html


def test_limited_download_does_not_claim_no_comments(info):
    info.update(comments=[], comment_count=0)
    info[yt2html.LIMIT_KEY] = 0
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    assert '<div class="note">0 downloaded (YouTube shows 9)</div>' in html   # no order, no dates
    assert "No comments." not in html
    # no CLI parameters on the page, except in the Command row of "About this copy"
    import re
    assert "--max-comments" not in re.sub(r'<code class="command">.*?</code>', "", html)


def test_no_comments_section_with_no_comments_option(info):
    del info["comments"]
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    assert "<h2>Comments</h2>" not in html


def test_comments_turned_off(info):
    # YouTube's message from the watch page, alone: no numbers, order or dates
    info["comments"] = None
    info[yt2html.COMMENTS_MESSAGE_KEY] = "Comments are turned off."
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    assert comments_section(html) == '<div class="note">Comments are turned off.</div>'
    # without it, the reason is not known
    info[yt2html.COMMENTS_MESSAGE_KEY] = None
    html = yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))
    assert comments_section(html) == '<div class="note">Comments are unavailable.</div>'
    info[yt2html.COMMENTS_MESSAGE_KEY] = "a <b>"
    assert "a &lt;b&gt;" in yt2html.render_page(info, None, {}, yt2html.dt.date(2026, 11, 5))


DAY = "2026-12-15"


def at_noon(day: str) -> int:
    """A Unix timestamp on `day` (DD.MM.YYYY) at noon, local time."""
    return int(yt2html.dt.datetime.strptime(day, "%d.%m.%Y").replace(hour=12).timestamp())


def time_of(html: str) -> tuple[str, str]:
    """The comment's time text and the date of its tooltip."""
    m = re.search(r'<span class="time" title="≈ ([^"]*)">([^<]*)</span>', html)
    return m.group(2), m.group(1)


def test_a_comment_from_an_earlier_day_says_from_when():
    """A comment that did not come the day the comment times count from (a
    refresh with a limit, gone from YouTube): its first time and the day it
    counts from; the tooltip always has the first, most exact date (the
    user, 15.12.2026). Replies the same."""
    first = {"text": "3 days ago", "date": "2026-11-15", "timestamp": at_noon("12.11.2026")}
    frozen = make_comment("A", "root", "@a", "Hi", 30, "3 days ago",
                          **{yt2html.TIME_KEY: {"first": first, "seen": "2026-11-15"}})
    came = make_comment("B", "root", "@b", "Hi", 30, "1 month ago",
                        **{yt2html.TIME_KEY: {"first": first, "seen": DAY}})
    reply = make_comment("Br", "B", "@c", "Hi", 30, "1 month ago",
                         **{yt2html.TIME_KEY: {"first": first, "seen": "2026-11-15"}})
    old = make_comment("C", "root", "@d", "Hi", 30, "1 month ago", timestamp=at_noon("15.11.2026"))
    avatars = yt2html.AvatarStyles({})
    render = lambda c, children={}: yt2html.render_comment(c, children, avatars, "TESTVIDEO01",
                                                            600, "Channel", DAY)
    assert time_of(render(frozen)) == ("3 days ago (relative to 15.11.2026)", "12.11.2026")
    assert time_of(render(came)) == ("1 month ago", "12.11.2026")        # YouTube's text now
    assert ("1 month ago", "12.11.2026") == time_of(render(came, {"B": [reply]}))
    assert ">3 days ago (relative to 15.11.2026)</span>" in render(came, {"B": [reply]})
    reply_now = {**reply, yt2html.TIME_KEY: {"first": first, "seen": DAY}}
    assert ">1 month ago</span>" in render(frozen, {"A": [reply_now]})
    assert time_of(render(old)) == ("1 month ago", "15.11.2026")   # saved before: as it was
    gone = {**frozen, yt2html.MISSING_SINCE_KEY: DAY}
    assert ('>3 days ago (relative to 15.11.2026)</span><span class="gone">not on YouTube on '
            '15.12.2026</span>') in render(gone)


def test_comments_sort_by_the_first_time():
    # the first time is exact ("3 days ago"); the one now is coarse ("1 year ago")
    a = make_comment("A", "root", "@a", "x", 10, "1 year ago",
                     **{yt2html.TIME_KEY: {"first": {"text": "3 days ago", "timestamp": 200},
                                           "seen": DAY}})
    b = make_comment("B", "root", "@b", "x", 10, "1 year ago",
                     **{yt2html.TIME_KEY: {"first": {"text": "5 days ago", "timestamp": 100},
                                           "seen": DAY}})
    assert [c["id"] for c in yt2html.chronological([a, b])] == ["B", "A"]


def test_a_comment_author_links_by_channel_id():
    """As the channel of the video: by id ("UC…"); without one, no link (the handle
    as an address is not kept: the user, 14.12.2026)."""
    by_id = make_comment("A", "root", "@alice", "Hi", 1, "1 day ago",
                         author_id="UCw3L8lysSdQpNaeGLBqnr5A")
    handle_only = make_comment("B", "root", "@bob", "Hi", 1, "1 day ago",
                               author_url="https://www.youtube.com/@bob")
    avatars = yt2html.AvatarStyles({})
    first = yt2html.render_comment(by_id, {}, avatars, "TESTVIDEO01", 600, "Channel", DAY)
    second = yt2html.render_comment(handle_only, {}, avatars, "TESTVIDEO01", 600, "Channel", DAY)
    assert ('<a href="https://www.youtube.com/channel/UCw3L8lysSdQpNaeGLBqnr5A" target="_blank" '
            'rel="noopener noreferrer">@alice</a>') in first and "youtube.com/@alice" not in first
    assert "@bob" in second and ">@bob</a>" not in second and "youtube.com/@bob" not in second


def test_a_comment_keeps_no_handle_address():
    """author_url (the handle as an address, which YouTube sends only without
    cookies) is not kept; author and author_id are (the user, 14.12.2026)."""
    comment = make_comment("A", "root", "@alice", "Hi", 1, "1 day ago",
                           author_id="UCw3L8lysSdQpNaeGLBqnr5A",
                           author_url="https://www.youtube.com/@alice")
    kept = yt2html.saved_form({"id": "TESTVIDEO01", "comments": [comment]})["comments"][0]
    assert "author_url" not in kept
    assert kept["author"] == "@alice" and kept["author_id"] == "UCw3L8lysSdQpNaeGLBqnr5A"
