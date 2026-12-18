"""Comment order, threads and the comments section."""

import json
import re

import pytest

import yt2html
from conftest import make_comment, make_comments, watch_page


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


# --------------------------------------------------------------------------
# YouTube's exact comment count: the comment section's header (0.16.3)
# --------------------------------------------------------------------------

def comment_section(token="TOKEN"):
    """The watch page's comment section, as YouTube gives it (the token of its first part)."""
    return {"contents": {"twoColumnWatchNextResults": {"results": {"results": {"contents": [
        {"itemSectionRenderer": {"sectionIdentifier": "something-else", "contents": [
            {"continuationItemRenderer": {"continuationEndpoint": {
                "continuationCommand": {"token": "NOT THIS"}}}}]}},
        {"itemSectionRenderer": {"sectionIdentifier": "comment-item-section", "contents": [
            {"continuationItemRenderer": {"trigger": "CONTINUATION_TRIGGER_ON_ITEM_SHOWN",
                                          "continuationEndpoint": {"continuationCommand": {
                                              "token": token, "request": "CONTINUATION_REQUEST_TYPE_WATCH_NEXT"}}}}]}},
    ]}}}}, "engagementPanels": [{"engagementPanelSectionListRenderer": {
        "panelIdentifier": "engagement-panel-comments-section",
        "header": {"engagementPanelTitleHeaderRenderer": {"contextualInfo": {"runs": [{"text": "2K"}]}}}}}]}


def header_answer(text, action="reloadContinuationItemsCommand", key="countText"):
    """YouTube's answer to the comment section's first request."""
    return {"onResponseReceivedEndpoints": [
        {"clickTrackingParams": "x"},
        {action: {"targetId": "comments-section", "continuationItems": [
            {"commentsHeaderRenderer": {key: {"runs": [{"text": text[0]}, {"text": text[1]}]}}}]}}]}


def test_the_token_of_the_comment_section():
    assert yt2html.comment_section_token(comment_section("ABC")) == "ABC"
    data = comment_section("ABC")    # a command without a token first: the next one's
    section = data["contents"]["twoColumnWatchNextResults"]["results"]["results"]["contents"][1]
    section["itemSectionRenderer"]["contents"].insert(0, {"x": {"continuationCommand": {}}})
    assert yt2html.comment_section_token(data) == "ABC"
    assert yt2html.comment_section_token({}) is None
    data = comment_section()
    data["contents"]["twoColumnWatchNextResults"]["results"]["results"]["contents"].pop()
    assert yt2html.comment_section_token(data) is None          # only the comment section's


@pytest.mark.parametrize("answer, count", [
    (header_answer(("1,522,077", " Comments")), "1522077"),    # Waka Waka, 18.12.2026
    (header_answer(("2,163", " Comments"), "appendContinuationItemsAction"), "2163"),
    (header_answer(("2\u00a0163", " komentarze"), key="commentsCount"), "2163"),
    (header_answer(("1", " Comment")), "1"),
    (header_answer(("No comments", "")), "0"),
    (header_answer(("1.5K", " Comments")), None),              # a short form: not exact
    (header_answer(("2K", " Comments")), None),
    (header_answer(("Comments", "")), None),
    ({"onResponseReceivedEndpoints": [{"reloadContinuationItemsCommand": {
        "continuationItems": [{"commentThreadRenderer": {}}]}}]}, None),
    ({}, None),
])
def test_the_count_of_the_header(answer, count):
    assert yt2html.header_count(answer) == count


def render(info):
    import datetime as dt
    return yt2html.render_page(info, None, {}, dt.date(2026, 12, 18))


class Extractor:
    def extract_ytcfg(self, video_id, webpage):
        return {"INNERTUBE_CONTEXT": {"client": {"clientName": "WEB", "hl": "en"}}}

    def generate_api_headers(self, ytcfg=None):
        return {"X-YouTube-Client-Name": "1", "X-Origin": "https://www.youtube.com"}


def counting_ydl(fake_ydl, answer, fail=False, ytcfg=True):
    """A fake yt-dlp that also answers the comment section's request."""
    class YDL(fake_ydl):
        requests = []

        def get_info_extractor(self, name):
            assert name == "Youtube"
            extractor = Extractor()
            if not ytcfg:
                extractor.extract_ytcfg = lambda video_id, webpage: {}
            return extractor

        def urlopen(self, url):
            if isinstance(url, str):
                return super().urlopen(url)
            self.requests.append(url)
            if fail:
                raise OSError("HTTP Error 429")
            from conftest import FakeResponse
            return FakeResponse(json.dumps(answer).encode())
    return YDL(webpage=watch_page(comment_section("TOKEN"), {}))


def test_the_exact_count_in_the_data_and_on_the_page(info, fake_ydl):
    """One request in yt-dlp's session (its headers, the page's context and
    the section's token); its exact number in the data, the tile formatted."""
    ydl = counting_ydl(fake_ydl, header_answer(("2,163", " Comments")))
    yt2html.add_watch_page_data(ydl, info)
    request, = ydl.requests
    assert request.url == "https://www.youtube.com/youtubei/v1/next?prettyPrint=false"
    assert json.loads(request.data) == {"context": {"client": {"clientName": "WEB", "hl": "en"}},
                                        "continuation": "TOKEN"}
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["X-YouTube-Client-Name"] == "1"
    assert info[yt2html.YT_COUNT_KEY] == "2163"
    assert yt2html.youtube_comment_count(info) == ("2\u00a0163", 2163)
    assert '<div class="fact"><div class="value">2\u00a0163</div><div class="label">Comments' \
        in render(info)
    # the header not read: the panel's short form, as before
    for ydl in (counting_ydl(fake_ydl, None, fail=True),
                counting_ydl(fake_ydl, header_answer(("1.5K", " Comments"))),
                counting_ydl(fake_ydl, None, ytcfg=False)):
        yt2html.add_watch_page_data(ydl, info)
        assert info[yt2html.YT_COUNT_KEY] == "2K"
    assert yt2html.youtube_comment_count(info) == ("2K", 2000)
    # no comment section on the page (turned off): no request
    ydl = counting_ydl(fake_ydl, header_answer(("5", " Comments")))
    ydl.webpage = watch_page({}, {})
    yt2html.add_watch_page_data(ydl, info)
    assert ydl.requests == [] and info[yt2html.YT_COUNT_KEY] is None


def test_a_count_of_billions_is_in_the_smaller_type(info):
    """The tiles' one rule for long numbers holds for Comments too."""
    info[yt2html.YT_COUNT_KEY] = "1234567890"
    assert ('<div class="fact long"><div class="value">1\u00a0234\u00a0567\u00a0890</div>'
            '<div class="label">Comments') in render(info)
    info[yt2html.YT_COUNT_KEY] = "123456789"
    assert '<div class="fact"><div class="value">123\u00a0456\u00a0789</div>' in render(info)
