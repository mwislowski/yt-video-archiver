"""The page of a video: its look (CSS, themes), its parts (comments, tiles,
people, cards, markers, the transcript's sections), its own record (the
metadata and the options written into it, read back from a page made
before), About this copy at its bottom, and the page as a whole
(render_page()).

Of the program's modules it imports common, fetching, transcripts, datafile,
videofile and player.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import html
import json
import re
from pathlib import Path

import yt_dlp

import yt2html
from yt2html import common, datafile, fetching, player, transcripts, videofile


# --------------------------------------------------------------------------
# The look of the page: CSS and themes
# --------------------------------------------------------------------------

CSS = """
:root{
  --bg:#0f0f0f; --text:#f1f1f1; --muted:#aaaaaa; --panel:#272727;
  --line:#3f3f3f; --link:#3ea6ff; --chip:#3a3a3a; --media-bg:#000;
  --tag-bg:#b4b4b4; --tag-fg:#2b2b2b; --warn-bg:#3f2a2a; --warn-fg:#c09a9a; --age:#c97a7a;
  --accent:#0e8f85; --on-accent:#fff; --accent-text:#3cc8b4;
  --accent-soft:rgba(14,143,133,.28); --hover:brightness(1.15);
  --planned:#9cc3e8; --chosen:#ffd54a; --audio:#6d5bd0;
  --badge-bg:rgba(0,0,0,.8); --badge-fg:#fff;
  /* the player's panel on the side: never narrower than its rows of buttons,
     456 px + 48 px padding + 1 px border, so they stay in one line (the user,
     29.12.2026; until then 320 px, two lines in windows of 901-1262 px) */
  --player-w:clamp(505px,40vw,720px);
  color-scheme:dark;
}
*{box-sizing:border-box}
html{background:var(--bg)}
body{margin:0;background:var(--bg);color:var(--text);
  font-family:Roboto,"Segoe UI",Arial,sans-serif;font-size:14px;line-height:20px}
a{color:var(--link);text-decoration:none}
a:hover{text-decoration:underline}
.page{max-width:1280px;margin:0 auto;padding:24px}
.thumbnail{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;
  border-radius:12px;background:var(--media-bg)}
.thumbnail.missing{display:flex;align-items:center;justify-content:center;color:var(--muted)}
h1.title{font-size:20px;line-height:28px;font-weight:700;margin:12px 0 0;
  overflow-wrap:anywhere}
h1.title a{color:var(--text)}
.channel{display:flex;align-items:center;gap:12px;margin-top:12px}
.channels{display:flex;flex-wrap:wrap;column-gap:24px}
.channel .name{font-size:16px;font-weight:700;line-height:22px}
.channel .name a{color:var(--text)}
.channel .subs{color:var(--muted);font-size:12px;line-height:18px}
.badge{color:var(--muted);font-size:12px;margin-left:4px}
.facts{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
/* Every tile of one size: a text longer than the tile is cut, never widening
   it; a number of a billion or more in a smaller type (LONG_NUMBER_DIGITS),
   so 999 999 999 999 fits whole */
.fact{position:relative;background:var(--panel);border-radius:12px;padding:10px;
  width:120px;height:60px;flex:none}
.fact .value,.fact .label{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fact .value{font-size:16px;font-weight:700;line-height:22px}
.fact .label{color:var(--muted);font-size:12px;line-height:18px}
.fact.long .value{font-size:12px}
/* A mark in the top right corner (18+ on the Access tile), within the margin: its
   right edge on it, the top of its digits level with the top of the value's
   letters; kept clear of the value */
.fact .corner{position:absolute;top:12px;right:10px;font-size:11px;font-weight:700;
  line-height:14px;color:var(--age)}
.fact.marked .value{margin-right:22px}
.fact.extra .value{color:var(--muted)}
/* The video is no longer on YouTube: the Refreshed tile, red emerging from grey */
.fact.warn{background:var(--warn-bg)}
.fact.warn .value{color:var(--warn-fg)}
/* Panels below the facts share one look */
.description,.desc-extra,.markers,.transcript{background:var(--panel);border-radius:12px;
  padding:12px;margin-top:12px}
.desc-extra h2,.markers h2,.transcript h2{font-size:16px;line-height:22px;font-weight:700;
  margin:0 0 8px}
h2 .source{color:var(--muted);font-size:12px;font-weight:400;margin-left:6px}
.desc-extra p{margin:0 0 8px;white-space:pre-wrap;overflow-wrap:anywhere}
.desc-extra p:last-child{margin-bottom:0}
.desc-extra .subtitle{color:var(--muted);font-size:12px;line-height:18px;margin-top:-6px}
.desc-extra .info{color:var(--muted);font-size:12px;line-height:18px;margin-top:2px}
.people-list{display:flex;flex-wrap:wrap;gap:12px;margin-top:12px}
.person{width:150px}
.person .photo{display:flex;width:150px;height:150px;object-fit:cover;border-radius:12px;
  background:var(--chip)}
.person .name{font-weight:600;margin-top:6px;overflow-wrap:anywhere}
.person .about{color:var(--muted);font-size:12px;line-height:18px;overflow-wrap:anywhere}
.img-placeholder{align-items:center;justify-content:center;
  color:var(--muted);font-size:40px;font-weight:500;user-select:none}
.playlist{display:flex;gap:16px;align-items:flex-start;margin-top:4px}
.playlist + .playlist{margin-top:12px}
/* the cover as wide as the info cards' images, as tall as its shape makes
   it: a podcast's square 160x160, a course's 16:9 160x90 (YouTube uses
   both); none downloaded: 16:9, the most common shape */
.playlist .cover{display:flex;width:160px;height:auto;flex:none;
  border-radius:8px;background:var(--chip)}
.playlist .cover.img-placeholder{height:90px}
.playlist .name{font-size:14px;line-height:20px;font-weight:700;overflow-wrap:anywhere}
.playlist .name a{color:var(--text)}
.playlist .meta{color:var(--muted);font-size:12px;line-height:18px}
/* Info cards: 160x90 images (the area of a 120x120 podcast cover), channel round */
.cards ol{list-style:none;margin:0;padding:0}
.cards li{display:flex;gap:12px;align-items:flex-start;padding:6px 0}
.cards .time{flex:none;min-width:56px;font-variant-numeric:tabular-nums;font-weight:600}
.cards .card-image{display:flex;flex:none;width:160px;height:90px;object-fit:cover;
  border-radius:8px;background:var(--chip)}
.cards .card-image.round{width:90px;height:90px;margin:0 35px;border-radius:50%}
.cards .details{min-width:0}
.cards .name{font-weight:700;overflow-wrap:anywhere}
.cards .name a{color:var(--text)}
.cards .meta{color:var(--muted);font-size:12px;line-height:18px;overflow-wrap:anywhere}
.markers ol{list-style:none;margin:0;padding:0}
.markers li{display:flex;gap:12px;padding:3px 0}
.markers .time{flex:none;min-width:56px;font-variant-numeric:tabular-nums;font-weight:600}
.markers .label{overflow-wrap:anywhere}
.transcript h3{font-size:14px;line-height:20px;font-weight:700;margin:16px 0 4px}
.transcript h2 + h3{margin-top:4px}
/* --transcript toc: every section's title under each heading, the current
   one bold; each title whole on a line, one per line on phones */
.toc{margin:-4px 0 8px;font-size:13px;line-height:20px;color:var(--muted)}
.transcript .toc + h3{margin-top:4px}
.toc b{color:var(--text);font-weight:600}
.toc a,.toc b{white-space:nowrap}
.toc .sep{margin:0 2px}
.transcript p{margin:0;overflow-wrap:anywhere}
.transcript .cue{display:flex;gap:12px;padding:1px 0}
.transcript .cue .time{flex:none;min-width:56px;font-variant-numeric:tabular-nums;font-weight:600}
.transcript .cue .text{overflow-wrap:anywhere}
.transcript .bi-row{display:grid;grid-template-columns:56px 1fr 1fr;column-gap:12px;
  padding:2px 0}
.transcript .bi-row .time{font-variant-numeric:tabular-nums;font-weight:600}
.transcript .bi-row .text{overflow-wrap:anywhere}
.transcript .bi-row .text + .text{border-left:1px solid var(--line);padding-left:12px}
/* Speaker change (">>" in YouTube's captions): grey mark */
.transcript .speaker{color:var(--muted)}
/* a speech bubble outline, drawn in the grey text colour through a mask */
.transcript .cue .speaker::before,.transcript .bi-row .speaker::before{content:"";
  display:inline-block;width:.95em;height:.95em;vertical-align:-.12em;background:currentColor;
  -webkit-mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M2 3.5A1.5 1.5 0 0 1 3.5 2h9A1.5 1.5 0 0 1 14 3.5v6a1.5 1.5 0 0 1-1.5 1.5H7l-3 3v-3h-.5A1.5 1.5 0 0 1 2 9.5z' fill='none' stroke='black' stroke-width='1.4' stroke-linejoin='round'/%3E%3C/svg%3E") center/contain no-repeat;
  mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M2 3.5A1.5 1.5 0 0 1 3.5 2h9A1.5 1.5 0 0 1 14 3.5v6a1.5 1.5 0 0 1-1.5 1.5H7l-3 3v-3h-.5A1.5 1.5 0 0 1 2 9.5z' fill='none' stroke='black' stroke-width='1.4' stroke-linejoin='round'/%3E%3C/svg%3E") center/contain no-repeat}
.description{white-space:pre-wrap;overflow-wrap:anywhere}
.description.empty{color:var(--muted)}
.comments{margin-top:24px}
.comments h2{font-size:20px;line-height:28px;font-weight:700;margin:0}
.comments .note{color:var(--muted);font-size:12px;margin:4px 0 16px}
.transcript .note{color:var(--muted);font-size:12px;margin:-4px 0 8px}
.transcript .note + h3{margin-top:4px}
.comments .note.closed{margin-bottom:0}
.comment{display:flex;gap:16px;margin-top:16px}
.comment .body{min-width:0;flex:1}
.comment .head{font-size:13px;line-height:18px}
.comment .author{font-weight:600}
.comment .author a{color:var(--text)}
.comment .author.owner{background:var(--chip);border-radius:12px;padding:1px 6px}
.comment .time{color:var(--muted);margin-left:4px}
.comment .gone{background:var(--tag-bg);color:var(--tag-fg);font-size:12px;margin-left:8px;
  padding:1px 7px;border-radius:9px;line-height:16px;white-space:nowrap}
.comment .pinned{color:var(--muted);font-size:12px;line-height:18px}
.comment .text{margin-top:2px;white-space:pre-wrap;overflow-wrap:anywhere}
.comment .foot{color:var(--muted);font-size:12px;line-height:18px;margin-top:4px}
.comment .heart{color:#ff4e45}
.avatar{flex:none;width:40px;height:40px;border-radius:50%;
  background-color:hsl(var(--hue,0) 45% 40%);background-size:cover;background-position:center;
  display:flex;align-items:center;justify-content:center;
  font-size:18px;font-weight:500;color:#fff;user-select:none}
.replies{margin-left:56px;padding-left:12px;border-left:2px solid var(--line)}
.replies .avatar{width:24px;height:24px;font-size:12px}
.replies .comment{gap:12px;margin-top:12px}
.replies .replies{margin-left:36px}
/* Video formats and About this copy: folded at the bottom; open, only the
   title stays in the summary */
.formats-info,.copy-info{margin-top:32px;padding-top:12px;border-top:1px solid var(--line);
  color:var(--muted);font-size:12px;line-height:18px}
.formats-info+.copy-info{margin-top:12px}
.formats-info summary,.copy-info summary{cursor:pointer;width:max-content;max-width:100%}
.formats-info[open] summary .rest,.copy-info[open] summary .rest{display:none}
.copy-info dl{display:grid;grid-template-columns:max-content 1fr;gap:6px 16px;margin:10px 0 0 14px}
.copy-info dt{font-weight:600}
.copy-info dd{margin:0;overflow-wrap:anywhere}
/* Video formats: tables, scrolled sideways on narrow screens; the planned default marked */
.formats-info .formats{overflow-x:auto;max-width:100%;margin:10px 0 0 14px}
.formats-info .formats table{border-collapse:collapse}
.formats-info .formats caption{caption-side:top;text-align:left;font-weight:600;padding-bottom:2px}
.formats-info .formats th,.formats-info .formats td{border:1px solid var(--line);padding:1px 8px;
  text-align:left;vertical-align:top;font-weight:400}
.formats-info .formats th{font-weight:600;white-space:nowrap}
.formats-info .formats .size{text-align:right;white-space:nowrap}
.formats-info .formats .planned{color:var(--planned)}
.formats-info .formats .chosen,.formats-info .translation .chosen{color:var(--chosen)}
.formats-info .translation,.formats-info .none{margin:4px 0 0 14px}
.copy-info a{color:var(--muted);text-decoration:underline;text-underline-offset:2px}
.copy-info .command{font-family:ui-monospace,Consolas,"Cascadia Mono",monospace;font-size:12px;
  background:var(--chip);border-radius:4px;padding:1px 6px;
  -webkit-box-decoration-break:clone;box-decoration-break:clone}
@media (max-width:600px){
  .copy-info dl{grid-template-columns:1fr;gap:0;margin-left:0}
  .copy-info dd{margin-bottom:8px}
}
.footer{color:var(--muted);font-size:12px;margin-top:32px;padding-top:12px;
  border-top:1px solid var(--line)}
""" + player.PLAYER_CSS + """/* Phones */
@media (max-width:600px){
  .page{padding:12px}
  .replies{margin-left:20px}
  .replies .replies{margin-left:12px}
  .transcript .bi-row{grid-template-columns:48px 1fr}
  .cards .card-image{width:112px;height:63px}
  .cards .card-image.round{width:63px;height:63px;margin:0 24.5px}
  .transcript .bi-row .text + .text{grid-column:2;border-left:0;padding-left:0;color:var(--muted)}
  .toc a,.toc b{display:block;white-space:normal;padding:3px 0}
  .toc .sep{display:none}
}
"""


# Light colours, as on YouTube's light theme; the dark ones are in CSS above.
LIGHT_VARIABLES = """
  --bg:#ffffff; --text:#0f0f0f; --muted:#606060; --panel:#f2f2f2;
  --line:#e5e5e5; --link:#065fd4; --chip:#e5e5e5; --media-bg:#e5e5e5;
  --tag-bg:#5f5f5f; --tag-fg:#ececec; --warn-bg:#edd9d9; --warn-fg:#7d4c4c; --age:#b55a5a;
  --accent:#0f766e; --accent-text:#0f766e; --accent-soft:rgba(15,118,110,.16);
  --hover:brightness(.92); --planned:#2f6a9e; --chosen:#9a6700; --audio:#5b47c4;
  --badge-bg:rgba(0,0,0,.8); --badge-fg:#fff;
  color-scheme:light;
"""

THEMES = ("dark", "light", "auto")
COLOR_SCHEMES = {"dark": "dark", "light": "light", "auto": "dark light"}


def theme_css(theme: str) -> str:
    """CSS that switches the dark base colours to the chosen theme.

    "auto" follows the device setting (prefers-color-scheme), like YouTube's
    "Use device theme"; the page then changes along with the system.
    """
    if theme == "light":
        return f":root{{{LIGHT_VARIABLES}}}"
    if theme == "auto":
        return f"@media (prefers-color-scheme: light){{:root{{{LIGHT_VARIABLES}}}}}"
    return ""


# --------------------------------------------------------------------------
# The parts of the page: comments, tiles, people, cards, markers
# --------------------------------------------------------------------------

class AvatarStyles:
    """Stores each embedded avatar once, as a CSS class."""

    def __init__(self, data_uris: dict[str, str]):
        self.data_uris = data_uris
        self.classes: dict[str, str] = {}

    def html(self, url: str | None, name: str, attrs: str = "") -> str:
        data_uri = self.data_uris.get(url or "")
        if data_uri:
            cls = self.classes.setdefault(url, f"av{len(self.classes)}")
            return f'<span class="avatar {cls}"{attrs} aria-hidden="true"></span>'
        return (f'<span class="avatar"{attrs} style="--hue:{common.avatar_hue(name or "")}" '
                f'aria-hidden="true">{common.esc(common.initial_of(name))}</span>')

    def css(self) -> str:
        return "\n".join(
            f'.{cls}{{background-image:url("{self.data_uris[url]}")}}/*{fetching.image_key(url)}*/'
            for url, cls in self.classes.items()
        )


def render_comment(c: dict, children: dict, avatars: AvatarStyles,
                   video_id: str, duration, uploader: str, day: str) -> str:
    """One comment and, below it, its replies (recursively). `day` is the day
    of the comments (comments_date()): a comment that did not come that day
    shows the time it came with the first time and the day it counts from
    (the user, 15.12.2026); the date in the tooltip is always the first one."""
    author = c.get("author") or "(unknown)"
    author_html = common.esc(author)
    address = common.channel_address(c.get("author_id"))
    if address:
        author_html = common.link(address, author)
    owner = " owner" if c.get("author_is_uploader") else ""
    verified = ' <span class="badge" title="Verified">✓</span>' if c.get("author_is_verified") else ""

    time = datafile.comment_time(c, day)
    first = time["first"]
    time_text = c.get("_time_text") or ""
    if time.get("seen") != day:
        time_text = (f'{first.get("text") or ""} '
                     f'(relative to {common.format_date(first.get("date") or day)})').lstrip()
    approx = common.format_timestamp(first.get("timestamp"))
    time_title = f' title="≈ {approx}"' if approx else ""

    parts = [f'<article class="comment" id="comment-{common.esc(c.get("id", ""))}">',
             avatars.html(c.get("author_thumbnail"), c.get("author") or ""),
             '<div class="body">']
    if c.get("is_pinned"):
        parts.append(f'<div class="pinned">📌 Pinned by {common.esc(uploader)}</div>')
    gone = c.get(common.MISSING_SINCE_KEY)
    gone_html = (f'<span class="gone">not on YouTube on {common.esc(common.format_date(gone))}</span>'
                 if gone else "")
    parts.append(f'<div class="head"><span class="author{owner}">{author_html}</span>'
                 f'{verified}<span class="time"{time_title}>{common.esc(time_text)}</span>'
                 f'{gone_html}</div>')
    parts.append(f'<div class="text">{common.linkify(c.get("text") or "", video_id, duration)}</div>')

    foot = []
    likes = c.get("like_count")
    if likes:
        foot.append(f'{common.format_compact(likes)} {"like" if likes == 1 else "likes"}')
    if c.get("is_favorited"):
        foot.append(f'<span class="heart">♥</span> by {common.esc(uploader)}')
    replies = children.get(c.get("id"), [])
    if replies:
        foot.append(f'{len(replies)} {"reply" if len(replies) == 1 else "replies"}')
    if c.get(common.REPLIES_MISSING_KEY):   # no more words (the user, 29.12.2026)
        foot.append("replies not received")
    if foot:
        parts.append(f'<div class="foot">{" · ".join(foot)}</div>')
    parts.append("</div></article>")

    if replies:
        parts.append('<div class="replies">')
        for reply in replies:
            parts.append(render_comment(reply, children, avatars, video_id, duration,
                                        uploader, day))
        parts.append("</div>")
    return "\n".join(parts)


def fact(label: str, value: str, extra: bool = False, warn: bool = False,
         corner: str = "") -> str:
    """One fact tile, every one of the same size (the CSS cuts a longer text);
    extra=True marks information added by this program (grey), warn=True a
    warning (the video no longer on YouTube), `corner` a mark in the top
    right corner (18+ on the Access tile); a number of LONG_NUMBER_DIGITS
    digits or more gets the smaller type (class long)."""
    long = (re.fullmatch(r"[\d\s]+", value) is not None
            and sum(c.isdigit() for c in value) >= LONG_NUMBER_DIGITS)
    cls = "fact" + (" extra" if extra else "") + (" warn" if warn else "") \
        + (" marked" if corner else "") + (" long" if long else "")
    mark = f'<div class="corner">{common.esc(corner)}</div>' if corner else ""
    return (f'<div class="{cls}">{mark}<div class="value">{common.esc(value)}</div>'
            f'<div class="label">{common.esc(label)}</div></div>')


# A number from this many digits on (a billion) is shown in a smaller type:
# 16 px fits 999 999 999 in a tile, 12 px fits 999 999 999 999 (measured
# in Chromium, 27.11.2026: 91 and 92 px of 100).
LONG_NUMBER_DIGITS = 10


# Who could watch the video on YouTube (yt-dlp's availability: one value, by
# priority: private, premium_only, subscriber_only, needs_auth, unlisted,
# public; with YouTube needs_auth comes from an age limit of 18), its age
# limit, whether it was broadcast live (yt-dlp's live_status; a premiere is
# not_live: mzZzzBU6lrM, the user's test of 28.12.2026). The Access tile (only when not plainly public) and the On
# YouTube row of About this copy.
ACCESS_VALUES = {"unlisted": "Unlisted", "private": "Private", "subscriber_only": "Members",
                 "premium_only": "Premium", "needs_auth": "Sign-in"}
ADULT_AGE = 18
AVAILABILITY_TEXT = {"public": "public", "unlisted": "unlisted", "private": "private",
                     "subscriber_only": "members only", "premium_only": "YouTube Premium only",
                     "needs_auth": "sign-in required"}
LIVE_TEXT = {"not_live": "not broadcast live",
             "was_live": "broadcast live",
             "post_live": "broadcast live",
             "is_live": "live during the copy",
             "is_upcoming": "scheduled to be broadcast live"}


def adult(age) -> bool:
    return isinstance(age, int) and age >= ADULT_AGE


def access_tile(info: dict) -> str:
    """The Access tile, only for a video that was not plainly public: who
    could watch it, 18+ in the corner when age-restricted (which on YouTube
    means signing in)."""
    restricted = adult(info.get("age_limit"))
    value = ACCESS_VALUES.get(info.get("availability")) or ("Sign-in" if restricted else None)
    return fact("Access", value, corner="18+" if restricted else "") if value else ""


# Grey note next to a chapter heading; only for a source the program verified.
SOURCE_NOTES = {"description": "from description", "auto": "auto-generated"}


def render_attributed(info: dict) -> str:
    """Attributed text as HTML, with its web links clickable."""
    text = info.get("text") or ""
    # YouTube counts positions in UTF-16 code units, like JavaScript.
    units = text.encode("utf-16-le")
    piece = lambda a, b: units[2 * a:2 * b].decode("utf-16-le", errors="replace")
    out, pos = [], 0
    for item in sorted(info.get("links") or [], key=lambda x: x["start"]):
        start, end = item["start"], item["start"] + item["length"]
        if start < pos:
            continue
        out.append(common.esc(piece(pos, start)))
        out.append(common.link(item["url"], piece(start, end)))
        pos = end
    out.append(common.esc(piece(pos, len(units) // 2)))
    return "".join(out)


def image_or_placeholder(url: str | None, images: dict[str, str], label: str, cls: str) -> str:
    """An embedded image, or a grey box with the first letter of `label`."""
    data_uri = images.get(url or "")
    if data_uri:
        return f'<img class="{cls}" src="{data_uri}" data-key="{fetching.image_key(url)}" alt="">'
    return f'<div class="{cls} img-placeholder" aria-hidden="true">{common.esc(common.initial_of(label))}</div>'


def render_people(extra: dict, images: dict[str, str]) -> str:
    cards = []
    for person in extra.get("people") or []:
        # Not "description": that class styles the video description box.
        description = (f'<div class="about">{common.esc(person["description"])}</div>'
                       if person.get("description") else "")
        cards.append(f'<div class="person">'
                     f'{image_or_placeholder(person.get("image"), images, person["name"], "photo")}'
                     f'<div class="name">{common.esc(person["name"])}</div>{description}</div>')
    subtitle = f'<div class="subtitle">{common.esc(extra["subtitle"])}</div>' if extra.get("subtitle") else ""
    info = f'<div class="info">{render_attributed(extra["info"])}</div>' if extra.get("info") else ""
    return (f'<section class="desc-extra people"><h2>{common.esc(extra.get("title") or "")}</h2>'
            f'{subtitle}{info}<div class="people-list">{"".join(cards)}</div></section>')


def render_playlists(extra: dict, images: dict[str, str]) -> str:
    rows = []
    for item in extra.get("items") or []:
        cover = image_or_placeholder(item.get("image"), images, item.get("title") or "", "cover")
        title = common.esc(item.get("title") or "")
        if item.get("url"):
            cover = common.link_html(item["url"], cover)
            title = common.link_html(item["url"], title)
        lines = "".join(f'<div class="meta">{common.esc(item[key])}</div>'
                        for key in ("byline", "count") if item.get(key))
        rows.append(f'<div class="playlist">{cover}<div class="details">'
                    f'<div class="name">{title}</div>{lines}</div></div>')
    return (f'<section class="desc-extra playlists"><h2>{common.esc(extra.get("title") or "")}</h2>'
            f'{"".join(rows)}</section>')


CARD_LABELS = {"video": "Video", "playlist": "Playlist", "channel": "Channel", "link": "Link"}


def render_cards(cards: list[dict], video_id: str, images: dict[str, str]) -> str:
    """The "Info cards" section: time, image, title linking to the target and
    a grey line with the kind, details and the author's message."""
    rows = []
    for card in cards:
        start = card.get("start")
        time = common.time_link(video_id, start) if start is not None else ""
        cls = "card-image round" if card.get("type") == "channel" else "card-image"
        image = image_or_placeholder(card.get("image"), images, card.get("title") or "", cls)
        title = common.esc(card.get("title") or "")
        if card.get("url"):
            image = common.link_html(card["url"], image)
            title = common.link_html(card["url"], title)
        meta = " · ".join([CARD_LABELS.get(card.get("type"), "Card"), *(card.get("details") or [])])
        if card.get("message"):
            meta += f" · “{card['message']}”"
        rows.append(f'<li><span class="time">{time}</span>{image}<div class="details">'
                    f'<div class="name">{title}</div><div class="meta">{common.esc(meta)}</div></div></li>')
    return (f'<section class="desc-extra cards" id="info-cards"><h2>Info cards</h2>'
            f'<ol>{"".join(rows)}</ol></section>')


def render_description_extras(extras: list[dict], video_id: str, duration,
                              images: dict[str, str] | None = None) -> str:
    """Extra description elements: AI summary, People mentioned, podcast."""
    images = images or {}
    sections = []
    for extra in extras:
        kind = extra.get("type")
        if kind == "video_summary":
            paragraphs = "".join(f"<p>{common.linkify(p, video_id, duration)}</p>"
                                 for p in extra.get("paragraphs") or [])
            sections.append(f'<section class="desc-extra video-summary">'
                            f'<h2>{common.esc(extra.get("title") or "")}</h2>{paragraphs}</section>')
        elif kind == "people":
            sections.append(render_people(extra, images))
        elif kind == "playlists":
            sections.append(render_playlists(extra, images))
    return "\n".join(sections)


def render_marker_lists(lists: list[dict], video_id: str) -> str:
    """Timestamp lists (Walkthroughs, Chapters, ...) as plain vertical lists."""
    sections = []
    for marker_list in lists:
        rows = []
        for item in marker_list.get("items") or []:
            start = item.get("start_time")
            time_html = (common.time_link(video_id, start, item.get("time_text")) if start is not None
                         else common.esc(item.get("time_text") or ""))
            rows.append(f'<li><span class="time">{time_html}</span>'
                        f'<span class="label">{common.esc(item.get("title") or "")}</span></li>')
        list_id = re.sub(r"[^a-z0-9-]+", "-", (marker_list.get("id") or "markers").lower())
        note = common.note_html(SOURCE_NOTES.get(marker_list.get("source")))
        sections.append(f'<section class="markers" id="{common.esc(list_id)}">'
                        f'<h2>{common.esc(marker_list.get("title") or "Chapters")}{note}</h2>'
                        f'<ol>{"".join(rows)}</ol></section>')
    return "\n".join(sections)


def render_license(license_info: dict) -> str:
    text = "".join(common.link(r["url"], r["text"]) if r.get("url") else common.esc(r["text"])
                   for r in license_info["runs"])
    return (f'<section class="desc-extra license">'
            f'<h2>{common.esc(license_info.get("title") or "License")}</h2><p>{text}</p></section>')


# The page's script after the player's (player.py), in the same
# <script>. The channel avatar under the video opens at full size in a new
# tab (the user, 13.12.2026); the page keeps it in a <template>, so it is not
# drawn.
# A blob: address, since browsers do not open a data: address in a tab.
AVATAR_JS = r"""
(function () {
  // each channel's avatar with data-full: its image in the <template> after the channel
  document.querySelectorAll('.channel .avatar[data-full]').forEach(function (avatar) {
    var full = avatar.closest('.channel').nextElementSibling;
    avatar.title = 'Open the full-size avatar';
    avatar.style.cursor = 'pointer';
    avatar.addEventListener('click', function () {
      var src = full.content.querySelector('img').getAttribute('src');
      var bytes = atob(src.slice(src.indexOf(',') + 1)), data = new Uint8Array(bytes.length);
      for (var i = 0; i < bytes.length; i++) data[i] = bytes.charCodeAt(i);
      var type = src.slice(5, src.indexOf(';'));
      window.open(URL.createObjectURL(new Blob([data], {type: type})), '_blank');
    });
  });
})();
"""


# --------------------------------------------------------------------------
# The transcript's sections
# --------------------------------------------------------------------------

def source_transcript(transcript: dict, source: str | None) -> dict:
    """A source as a transcript of its own, for a section or a column: the
    original as the page shows it (fixed_view()), YouTube's text of the
    original, subtitles of their own, a translation (the original's lines)."""
    if source is None:
        return fixed_view(transcript)
    if source == transcripts.ORIGINAL_YOUTUBE:   # (not the lines under the video: "youtube")
        return {**{key: value for key, value in transcript.items() if key != "fixed"},
                "youtube": True}
    tracks = transcript.get("tracks") or {}
    if source in tracks:
        return track_transcript(tracks[source])
    return translated_transcript(fixed_view(transcript), transcripts.translation_entry(transcript, source))


def render_transcripts(transcript: dict, chapters: list[dict], video_id: str,
                       spec: list[tuple[str, str | None]], info: dict | None = None) -> list[str]:
    """One transcript section per version, in the order of the spec as this
    video resolves it (resolve_versions()); a version the data lack is left
    out (the Transcript row says why).

    Each section says what its columns hold (column_tokens()): the
    original's column feeds the lines under the video; a page where no
    section shows the original (with one's own corrections) gets it as a
    hidden section for that (the user, 09.12.2026: only as the carrier, and
    none when the page shows no transcript). A translation's columns give
    the buttons beside Subtitles.

    Each section has its own title, the grey note beside its heading
    (section_title(); the user, 16 and 19.12.2026): the words of the
    Transcript row for its source and, always, the version: ", plain" or
    ", timestamps"; two sources of dual joined with " + " (as dual:de+pl
    names them), without a word. A title depends on nothing else on the page
    and no two are the same. With "toc" in the spec
    each heading has the titles of all sections under it
    (transcript_heading()), each section its anchor, id="transcript-N".
    """
    versions = transcripts.resolve_versions(spec, transcript)[0]
    titles = [section_title(transcript, entry, info) for entry in versions]
    toc = ("toc", None) in spec and len(titles) > 1
    sections = []
    for i, (version, source) in enumerate(versions):
        heading = transcript_heading(titles, i, toc)
        anchor = f' id="transcript-{i + 1}"' if toc else ""
        if version == "dual":
            left, right = (source_transcript(transcript, s) for s in source)
            sections.append(render_dual_transcript(left, right, chapters, video_id, heading, anchor))
        else:
            sections.append(render_transcript(source_transcript(transcript, source), chapters,
                                              video_id, version == "timed", heading,
                                              anchor=anchor))
    if versions and None not in (s for entry in versions for s in transcripts.entry_sources(entry)):
        sections.append(render_transcript(fixed_view(transcript), chapters, video_id, True,
                                          transcript_heading([section_title(
                                              transcript, ("timed", None), info)], 0, False),
                                          hidden=True))
    return sections


def track_transcript(track: dict) -> dict:
    """Subtitles of their own in another language as a transcript (plain:pl
    from the author's Polish subtitles): their lines and times."""
    return {"language": track.get("language"), "track": True, "cues": track.get("cues") or [],
            "speech": track.get("kind") != "author"}


def translated_transcript(transcript: dict, translation: dict) -> dict:
    """A translation as a transcript of its own (plain:CODE, timed:CODE): the
    original's lines and times with the translated text (translated_texts())."""
    cues = transcript.get("cues") or []
    return {"language": translation.get("language"), "translation": True,
            "own": bool(translation.get("own")),
            "cues": [{"start": cue["start"], "text": text}
                     for cue, text in zip(cues, translated_texts(cues, translation))]}


def translated_texts(cues: list[dict], translation: dict) -> list[str]:
    """The translation's text for each of the original's lines (matched by
    their start, align_translation()), with the original's change of speaker
    (">>") where the translation lost it: one rule for every version that
    shows a translation."""
    texts = align_translation(cues, translation.get("cues") or [])
    return [f">> {text}" if ">>" in (cue.get("text") or "") and ">>" not in text else text
            for cue, text in zip(cues, texts)]


# YouTube's automatic captions start a new speaker's words with ">>" (">>>" for
# a new topic), a convention of TV captions. The page shows its own grey mark.
SPEAKER_RE = re.compile(r"\s*>>>?\s*")
SPEAKER_MARK = '<span class="speaker" aria-hidden="true"></span>'
PLAIN_SPEAKER_MARK = '<span class="speaker">|</span>'


def speaker_html(text: str, mark: str = SPEAKER_MARK, at_start: bool = True) -> tuple[str, bool]:
    """(escaped text with each ">>" replaced by `mark`, whether there was one).
    A mark at the very start is left out when `at_start` is false."""
    parts = SPEAKER_RE.split(text or "")
    if len(parts) == 1:
        return common.esc(text or ""), False
    pieces = []
    for i, part in enumerate(parts):
        if i and (pieces or at_start):
            pieces.append(mark)
        if part:
            pieces.append(common.esc(part))
    return " ".join(pieces), True


def cue_start(cue: dict) -> str:
    """A cue's start for its data-c attribute: seconds with two decimals."""
    return f"{float(cue.get('start') or 0):.2f}".rstrip("0").rstrip(".")


def group_by_chapters(cues: list[dict], chapters: list[dict]) -> list[dict]:
    """[{title or None, cues}]: cues under the last chapter starting before them."""
    starts = [c.get("start_time") or 0 for c in chapters]
    groups = [{"title": None, "cues": []}] + [{"title": c.get("title") or "", "cues": []}
                                              for c in chapters]
    for cue in cues:
        index = 0
        for i, start in enumerate(starts):
            if cue["start"] >= start:
                index = i + 1
        groups[index]["cues"].append(cue)
    return [g for g in groups if g["cues"]]


def source_words(transcript: dict, source: str | None, info: dict | None = None) -> str:
    """A source of the transcript in words, the same in the Transcript row
    and in the titles of the sections (transcript_title(); the user,
    16.12.2026): the language and the kind, "English, by the author",
    "English, auto-generated" (also ORIGINAL_YOUTUBE: the user, 19.12.2026,
    words without "fixed" are always YouTube's text as it gives it), "English,
    auto-generated, fixed" (ORIGINAL_FIXED, which the data lack), "Polish, by
    the author" / "Polish, auto-generated" (subtitles of their own: the
    speech YouTube recognised, here of the dub), "Polish, auto-translated" /
    "Polish, own translation". A language the data do not name by its code:
    language_name()."""
    name = transcript.get("name") or transcript.get("language") or ""
    kind = "auto-generated" if transcript.get("kind") == "auto" else "by the author"
    if source is None or source == transcripts.ORIGINAL_YOUTUBE:
        return f"{name}, {kind}"
    if source == transcripts.ORIGINAL_FIXED:
        return f"{name}, {kind}, fixed"
    code, its_kind = transcripts.split_code(source)
    if its_kind in transcripts.TRACK_KINDS:
        track = (transcript.get("tracks") or {}).get(source) or {}
        words = "by the author" if its_kind == "author" else "auto-generated"
        return f"{track.get('name') or videofile.language_name(info or {}, [], code)}, {words}"
    entry = transcripts.translation_entry(transcript, source) or {}
    words = "own translation" if its_kind == "own" else "auto-translated"
    return f"{entry.get('name') or videofile.language_name(info or {}, [], code)}, {words}"


def transcript_title(transcript: dict, source: str | None, info: dict | None = None) -> str:
    """A source in the words of the page's titles and of the Transcript row:
    its words (source_words()), the original with one's own corrections
    ", fixed" (the user, 19.12.2026: without it, YouTube's text)."""
    words = source_words(transcript, source, info)
    return f"{words}, fixed" if source is None and transcripts.has_fixes(transcript) else words


def fixed_view(transcript: dict) -> dict:
    """The transcript as the page shows it: with the text of one's own
    corrections (--json merge of "Title [ID].en.fixed.srt", the user,
    25.11.2026) where the data have them, at YouTube's times; the data keep
    YouTube's text (the SRT file of --transcript srt is made from it)."""
    fixed = (transcript.get("fixed") or {}).get("cues")
    cues = transcript.get("cues") or []
    if not fixed or len(fixed) != len(cues):
        return transcript
    return {**transcript, "cues": [{**cue, "text": line["text"]} for cue, line in zip(cues, fixed)]}


def align_translation(cues: list[dict], translated: list[dict]) -> list[str]:
    """Translated text for each original cue, matched by start time.

    The translation keeps the original timing, so normally each translated
    cue starts with an original one; a translated cue goes to the last
    original cue that starts at or before it.
    """
    texts = [[] for _ in cues]
    starts = [c["start"] for c in cues]
    for cue in translated:
        index = 0
        for i, start in enumerate(starts):
            if start <= cue["start"] + 0.001:
                index = i
            else:
                break
        texts[index].append(cue["text"])
    return [" ".join(t) for t in texts]


def column_tokens(versions: list[dict]) -> str:
    """What each column of a transcript section holds, for the player
    (data-columns; the user's decisions of 13.12.2026, before pairs in
    dual): "original" (the original as the audio, with one's own
    corrections: the lines under the video), "LANG" or "LANG+own" (a
    translation: a language button), "track" (lines of their own, of the
    author or of a dub: neither)."""
    def token(version: dict) -> str:
        if version.get("translation"):
            return (version.get("language") or "") + ("+own" if version.get("own") else "")
        if version.get("track"):
            return "track"
        return "youtube" if version.get("youtube") else "original"
    return " ".join(token(version) for version in versions)


VERSION_WORDS = {"plain": "plain", "timed": "timestamps"}   # the end of a section's title


def section_title(transcript: dict, entry: tuple, info: dict | None = None) -> str:
    """The title of a section (render_transcripts()): its source's words
    (transcript_title()) and its version, "English, auto-generated, plain",
    "Polish, own translation, timestamps"; dual "English, auto-generated +
    Polish, auto-translated" (the + is dual, as in dual:de+pl)."""
    version, source = entry
    if version == "dual":
        return " + ".join(transcript_title(transcript, side, info) for side in source)
    return f"{transcript_title(transcript, source, info)}, {VERSION_WORDS[version]}"


def transcript_heading(titles: list[str], current: int, toc: bool) -> str:
    """A section's heading: "Transcript" with its title in grey beside it;
    with toc (--transcript toc, the user, 16.12.2026; render_transcripts()
    asks for it only with more than one section), the titles of all of them
    under it instead, separated by middle dots: the others links to their
    sections (#transcript-N), the current one bold."""
    if not toc:
        return f"<h2>Transcript{common.note_html(titles[current])}</h2>"
    items = [f"<b>{common.esc(title)}</b>" if i == current
             else f'<a href="#transcript-{i + 1}">{common.esc(title)}</a>'
             for i, title in enumerate(titles)]
    return ('<h2>Transcript</h2><nav class="toc">'
            + ' <span class="sep">\u00b7</span> '.join(items) + "</nav>")


def render_bilingual_transcript(transcript: dict, translation: dict,
                                chapters: list[dict], video_id: str) -> str:
    """Timestamped transcript with the translation in a second column."""
    return render_dual_transcript(transcript, translated_transcript(transcript, translation),
                                  chapters, video_id)


def render_dual_transcript(left: dict, right: dict, chapters: list[dict], video_id: str,
                           heading: str = "<h2>Transcript</h2>", anchor: str = "") -> str:
    """Two versions of the same lines side by side, each a transcript of its
    own (source_transcript()): the left one's times, both columns described
    in the heading (transcript_heading()) and in data-columns (the user,
    08-09.12.2026)."""
    rows = list(zip(left.get("cues") or [], right.get("cues") or []))
    beside = {id(cue): other for cue, other in rows}
    parts = []
    for group in group_by_chapters([cue for cue, _ in rows], chapters):
        if group["title"] is not None:
            parts.append(f'<h3>{common.esc(group["title"])}</h3>')
        for cue in group["cues"]:
            first, _ = speaker_html(cue["text"])
            second, _ = speaker_html(beside[id(cue)]["text"])
            parts.append(f'<div class="bi-row" data-c="{cue_start(cue)}"><span class="time">'
                         f'{common.time_link(video_id, cue["start"])}</span>'
                         f'<span class="text">{first}</span>'
                         f'<span class="text">{second}</span></div>')
    # Both columns in their order, beside the heading like plain and timed
    # (the user, 30.11.2026).
    return (f'<section class="transcript bilingual"{anchor} '
            f'data-columns="{common.esc(column_tokens([left, right]))}">{heading}{"".join(parts)}</section>')


def render_transcript(transcript: dict, chapters: list[dict], video_id: str,
                      timestamps: bool, heading: str = "<h2>Transcript</h2>",
                      hidden: bool = False, anchor: str = "") -> str:
    """Transcript, split under chapter headings when the video has chapters.

    Without timestamps each part is one continuous text (cues joined with
    spaces, no added paragraphs); with timestamps every cue is its own line.
    The original's section is marked "original" (`hidden`: only there for
    the lines under the video); a translation's (translated_transcript())
    carries its language.
    """
    parts = []
    for group in group_by_chapters(transcript.get("cues") or [], chapters):
        if group["title"] is not None:
            parts.append(f"<h3>{common.esc(group['title'])}</h3>")
        if timestamps:
            rows = []
            for cue in group["cues"]:
                rows.append(f'<div class="cue" data-c="{cue_start(cue)}"><span class="time">'
                            f'{common.time_link(video_id, cue["start"])}</span>'
                            f'<span class="text">{speaker_html(cue["text"])[0]}</span></div>')
            parts.append(f'<div class="cues">{"".join(rows)}</div>')
        else:
            # One invisible span per cue, so the player can mark and seek it.
            # A speaker change is a grey " | " (none at the start of a part).
            parts.append("<p>" + " ".join(
                f'<span data-c="{cue_start(c)}">'
                f'{speaker_html(c["text"], PLAIN_SPEAKER_MARK, at_start=i > 0)[0]}</span>'
                for i, c in enumerate(group["cues"])) + "</p>")

    css = "transcript with-timestamps" if timestamps else "transcript"
    columns = f' data-columns="{common.esc(column_tokens([transcript]))}"'
    if transcript.get("translation"):
        attributes = ""   # (its language: data-columns)
    elif transcript.get("track"):   # other lines than the original's: no language button
        # data-dub: YouTube's automatic subtitles, made from the speech of the
        # audio track in that language, so the player shows them under the
        # video while that track plays (the user, 29.11.2026)
        attributes = (f' data-track="{common.esc(transcript.get("language") or "")}"'
                      + (" data-dub" if transcript.get("speech") else ""))
    elif transcript.get("youtube"):   # the original as YouTube gave it: not the lines under the video
        attributes = ""
    else:
        css += " original"
        attributes = " hidden" if hidden else ""
    return f'<section class="{css}"{anchor}{attributes}{columns}>{heading}{"".join(parts)}</section>'


def uncertain_note(info: dict) -> str:
    """The grey note at the top of the transcript when original_uncertain():
    in which language it is, and what may help (no option names on pages)."""
    transcript = info.get(common.TRANSCRIPT_KEY) or {}
    name = transcript.get("name") or transcript.get("language") or "an unknown language"
    return (f'<div class="note uncertain">Original language uncertain: YouTube did not send '
            f'the audio tracks that tell it from the dubs, so this transcript is in '
            f'{common.esc(name)}, the captions YouTube opens with. Make the page again later; if '
            f'YouTube asked to confirm you are not a bot, with your browser&#x27;s cookies.</div>')


def uncertain_warning(info: dict) -> str:
    """The console's warning when original_uncertain(); the advice does not
    promise that cookies help."""
    language = transcripts.transcript_language(info) or "unknown"
    what = ("the transcript and the page's language are" if info.get(common.TRANSCRIPT_KEY)
            else "the page's language is")
    # when YouTube did ask, the note after the fetch has said so (note_bot_check())
    return (f"  Warning: the original language is uncertain: YouTube sent no audio tracks to "
            f"tell it from the dubs, so {what} taken as '{language}' (the captions YouTube "
            f"opens with). If you know the original language, give it: --olang CODE; or make "
            f"the page again later" + ("." if info.get(fetching.BOT_CHECK_KEY) else
                                       "; if YouTube asked you to confirm you're not a bot, "
                                       "try with --cookies."))


# --------------------------------------------------------------------------
# The page's own record: written into it, read back from it
# --------------------------------------------------------------------------

# The set of yt2html:... tags a page has (DEVELOPMENT, *Page metadata*). A
# page with this version has every tag whose value is known; an absent tag
# means the value is unknown (refreshed, unavailable: it did not happen).
# Pages without it were made by older versions: make them again.
METADATA_VERSION = "3"   # 3: yt2html:options (0.16.2)


def run_moment(update: dict) -> str:
    """When a run of --json add / --json refresh was: YYYY-MM-DDTHH:MM."""
    return f"{update['date']}T{update['time']}"


def page_metadata(info: dict, archived: dt.date, cover: str | None = None,
                  data: str | None = None, not_saved: dict | None = None,
                  options: dict | None = None) -> dict[str, str]:
    """Data for the index, kept invisibly in the page's <head> as
    <meta name="yt2html:..."> (read back by read_page_metadata()). Only the
    values that are known: an empty one is left out, never written empty.
    Times are local, of the computer that downloaded or refreshed."""
    epoch = info.get("epoch")
    refreshes = [u for u in info.get(common.UPDATES_KEY) or [] if u.get("refreshed")]
    published = common.published_day(info)
    duration = info.get("duration")
    playlist = info.get(common.PLAYLIST_KEY) or {}
    tags = {
        "yt2html:metadata": METADATA_VERSION,
        "yt2html:video-id": info.get("id"),
        "yt2html:title": info.get("title"),
        # the moment of the download (as the Downloaded row), else the day
        "yt2html:archived": (dt.datetime.fromtimestamp(epoch).strftime("%Y-%m-%dT%H:%M")
                             if epoch else archived.isoformat()),
        "yt2html:refreshed": run_moment(refreshes[-1]) if refreshes else None,
        "yt2html:unavailable": (run_moment(unavailable_checks(info)[-1])
                                if info.get(common.UNAVAILABLE_KEY) else None),
        "yt2html:published": published.isoformat() if published else None,
        "yt2html:duration": str(round(duration)) if duration is not None else None,
        "yt2html:language": transcripts.transcript_language(info),
        "yt2html:comments-status": datafile.comment_status(info),
        "yt2html:comments-downloaded": str(len(info.get("comments") or [])),
        "yt2html:comments-youtube": fetching.youtube_comment_count(info)[0],  # as on the Comments tile
        # the playlist the video was downloaded from and its place there: the index
        # keeps the video when the playlist no longer has it
        "yt2html:playlist": playlist.get("id"),
        "yt2html:playlist-position": (str(playlist["position"])
                                      if playlist.get("id") and playlist.get("position")
                                      else None),
        "yt2html:data": data,   # the saved data it is made from (data_mark())
        # the images the page lacks (image_gaps()), {} for none
        PAGE_NOTES_TAG: None if not_saved is None else json.dumps(not_saved,
                                                                   ensure_ascii=False),
        # what shaped the page (page_options())
        OPTIONS_TAG: None if options is None else json.dumps(options, ensure_ascii=False),
        "yt2html:cover": cover,   # last: by far the longest
    }
    return {name: value for name, value in tags.items() if value}


META_RE = re.compile(r'<meta name="(yt2html:[a-z-]+)" content="([^"]*)">')
PAGE_NOTES_TAG = "yt2html:not-saved"   # the images a page lacks, as NOT_SAVED_KEY's notes
OPTIONS_TAG = "yt2html:options"   # what shaped the page: page_options()
INDEX_TAG = "yt2html:index"       # an index page (index.render_index()), since the first
OPTIONS_SCHEMA = 1
PAGE_PARAMETERS = ("comments", "snap", "cards", "avatars", "theme")   # of --page, in this order


def format_page_spec(spec: dict | None) -> str:
    """The --page parameters given (page_spec()) as they shape a page, in
    PAGE_PARAMETERS' order: without ovr and load (how, not what)."""
    given = (spec or {}).get("given") or set()
    parts = []
    for name in PAGE_PARAMETERS:
        if name in given:
            value = spec[name]
            parts.append(f"{name}:{('yes' if value else 'no') if isinstance(value, bool) else value}")
    return ",".join(parts)


def section_text(transcript: dict, entry: tuple) -> str:
    """A section of the page in the words of --transcript, each source with
    its kind (a translation .translated, YouTube's text of the original its
    own kind): the same in any data. The original: no code, in dual its
    language on the right."""
    version, source = entry
    language = transcript.get("language") or "und"

    def token(source):
        if source is None or source == transcripts.ORIGINAL_FIXED:
            return None
        if source == transcripts.ORIGINAL_YOUTUBE:
            return f"{language}.{transcripts.original_kind(transcript)}"
        return source if transcripts.split_code(source)[1] else f"{source}.translated"

    if version != "dual":
        return transcripts.version_text(version, token(source))
    left, right = (token(side) for side in source)
    return f"dual:{right or language}" if left is None else f"dual:{left}+{right or language}"


def page_options(info: dict, spec: list | None, page: str = "") -> dict:
    """What shaped the page, kept in it (OPTIONS_TAG; the user, 17.12.2026:
    complete, unambiguous, ready for uses to come; read back by
    read_page_options()). Its rules: a snapshot of the moment the page was
    made, never changed afterwards; every key always there, "" for nothing
    (false for no); values in the words of the options, ready to be given
    again; a new key raises "schema", a key never changes its meaning.
    - transcript: --transcript as given (srt and toc too; not ovr), "" without it
    - sections: the transcript sections the page shows, in order (section_text())
    - page: --page as given (format_page_spec()), "" for the defaults
    - original: olang (--olang the data keep, "" none), uncertain (the
      Transcript row's "Original (uncertain)"), transcript (the saved
      original's language.kind, "" none), fixed (the date of one's own
      corrections, "" none)
    The language of the original is yt2html:language."""
    spec = spec or []
    transcript = info.get(common.TRANSCRIPT_KEY) or {}
    sections = transcripts.resolve_versions(spec, transcript)[0] if transcript.get("cues") else []
    language, kind = transcript.get("language"), transcripts.original_kind(transcript)
    return {
        "schema": OPTIONS_SCHEMA,
        "transcript": format_transcript_spec(spec),
        "sections": ",".join(section_text(transcript, entry) for entry in sections),
        "page": page,
        "original": {
            "olang": info.get(common.OLANG_KEY) or "",
            "uncertain": bool(transcript and not transcript.get("original", True)
                              or transcripts.original_uncertain(info)),
            "transcript": f"{language}.{kind}" if language and transcript.get("cues") else "",
            "fixed": ((transcript.get("fixed") or {}).get("date") or "") if transcripts.has_fixes(transcript)
                     else "",
        },
    }


def read_page_options(path: Path | None) -> dict | None:
    """The page's OPTIONS_TAG (page_options()), None for no page or none in
    it."""
    try:
        options = json.loads(read_page_metadata(path).get(OPTIONS_TAG) or "null") if path else None
    except ValueError:
        return None
    return options if isinstance(options, dict) else None
# The images of a page that can be missing, in this order (image_gaps()), and
# how each note's reason names them.
IMAGE_PARTS = ("thumbnail", "cover", "channel avatar", "channel avatar full size", "avatars",
               "images")
IMAGES_MISSING = " could not be downloaded"


def image_gaps(info: dict, thumbnail: str | None, cover: str | None,
               avatar_uris: dict[str, str], extra_images: dict[str, str], no_avatars: bool,
               before: dict | None = None) -> dict:
    """The images the page asks for and lacks (notes 5.4, the user's decisions
    26.11.2026: kept in the page, where the images are, as PAGE_NOTES_TAG, in
    the form of NOT_SAVED_KEY): {"avatars": {reason, date, again: true}, …}.
    Each build of the page tries them again; a reason that stays keeps the
    first day from `before` (the notes of the page made again). The comment
    avatars left out (--page avatars:no) are not missing."""
    today = dt.date.today().isoformat()
    gaps = {}

    def note(key: str, what: str) -> None:
        old = (before or {}).get(key) or {}
        reason = what + IMAGES_MISSING
        gaps[key] = {"reason": reason, "date": old.get("date") if old.get("reason") == reason
                     and old.get("date") else today, "again": True}

    if not thumbnail:
        note("thumbnail", "thumbnail")
    if not cover:
        note("cover", "cover")
    channels = [url for url in fetching.channel_avatar_urls(info) if url]
    for key, wanted, got, name in (
            ("channel avatar", channels, avatar_uris, "channel avatar"),
            ("channel avatar full size", [full for full in map(fetching.full_avatar_url, channels) if full],
             extra_images, "full-size channel avatar")):
        missing = sum(1 for url in wanted if url not in got)
        if missing:
            note(key, name if len(wanted) == 1 else f"{missing} of {len(wanted)} {name}s")
    for key, wanted, got, name in (
            ("avatars", set() if no_avatars else fetching.comment_avatar_urls(info), avatar_uris,
             "comment avatars"),
            ("images", fetching.extra_image_urls(info), extra_images, "other images")):
        missing = sum(1 for url in wanted if url not in got)
        if missing:
            note(key, f"{missing} of {len(wanted)} {name}")
    return gaps


def page_image_notes(path: Path | None) -> dict | None:
    """The image notes a page keeps (PAGE_NOTES_TAG); None without a page."""
    value = read_page_metadata(path).get(PAGE_NOTES_TAG) if path else None
    try:
        notes = json.loads(value) if value is not None else None
    except ValueError:
        return None
    return notes if isinstance(notes, dict) else None
META_READ_BYTES = 65536  # read in pieces until <title>: the metadata is above it


def data_mark(content: bytes) -> str:
    """The mark of saved data (the bytes of their file) that a page made from
    them keeps as yt2html:data: the first 12 hex digits of their SHA-256."""
    return hashlib.sha256(content).hexdigest()[:12]


# --json add or --json show, when a page's yt2html:data is not that of its data
PAGE_BEHIND_NOTE = ("  The page was not made from these saved data (after --json merge, an "
                    "interrupted run or an edit of the file); --json use makes it again from "
                    "them.")


def page_shows(page: Path | None, data_path: Path, source: str | None = None) -> bool:
    """Whether the page already shows what --json merge would point to: it
    was made from the saved data as they are now (made_from()) and, for a
    version in another language (`source`, e.g. "pl.own"), one of its
    sections has it (page_options()). The way to make the page is then not
    said (the user, 30.12.2026: it would make the same page)."""
    if not page or not made_from(page, data_mark(data_path.read_bytes())):
        return False
    if source is None:
        return True
    sections = ((read_page_options(page) or {}).get("sections") or "").split(",")
    return any(source in section.partition(":")[2].split("+") for section in sections)


def made_from(page: Path, mark: str | None) -> bool:
    """Whether the page was made from the saved data with `mark` (its
    yt2html:data)."""
    return read_page_metadata(page).get("yt2html:data") == mark


def read_page_metadata(path: Path) -> dict[str, str]:
    """The yt2html:... metadata of a page made by this program ({} if none)."""
    head = b""
    try:
        with open(path, "rb") as file:
            while b"<title>" not in head and (piece := file.read(META_READ_BYTES)):
                head += piece
    except OSError:
        return {}
    head = head.split(b"<title>")[0].decode("utf-8", errors="ignore")
    return {name: html.unescape(value) for name, value in META_RE.findall(head)}


def not_a_page(source: str) -> str | None:
    """Why an .html file that is there cannot be a video's page, for --json
    use, add, refresh and show (the user, 30.12.2026: "*.html" in a folder
    with an index): an index made by this program (its INDEX_TAG, whatever
    its name), or a name without a video's id (how pages, data and files are
    found). None for a page, and for anything that is not such a file."""
    path = Path(source)
    if "://" in source or path.suffix.lower() != ".html" or not path.is_file():
        return None
    if INDEX_TAG in read_page_metadata(path):
        return "an index, not a video's page"
    if not common.id_in_name(path.name, playlists=False):
        return "not a video's page: no [VIDEO_ID] in its name"
    return None


PAGE_THUMBNAIL_RE = re.compile(r'<img class="thumbnail" src="(data:image/[^"]+)"')
# an avatar's CSS class with its key (AvatarStyles), another image with its key
PAGE_AVATAR_RE = re.compile(r'\{background-image:url\("(data:image/[^"]+)"\)\}/\*([0-9a-f]+)\*/')
PAGE_IMAGE_RE = re.compile(r'<img class="[^"]*" src="(data:image/[^"]+)" data-key="([0-9a-f]+)"')


def images_of_page(path: Path | None) -> dict:
    """The images of an existing page, for the page made again (review A5:
    not downloaded again, nor lost when they cannot be): {"thumbnail": data
    URI, "cover": data URI, "keyed": {image_key(): data URI}} (the avatars
    and the other images, by the key the page keeps beside each; a page made
    by 0.12.3 or before has none), only what the page has."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore") if path else ""
    except OSError:
        return {}
    found = PAGE_THUMBNAIL_RE.search(text)
    images = {"cover": read_page_metadata(path).get("yt2html:cover")} if text else {}
    if found:
        images["thumbnail"] = found.group(1)
    images["keyed"] = {key: uri for regex in (PAGE_AVATAR_RE, PAGE_IMAGE_RE)
                       for uri, key in regex.findall(text)}
    return {kind: uri for kind, uri in images.items() if uri}


def note_undescribed_files(folder: Path, ident: str | None) -> None:
    """--page ovr without saved data and without --video: the record of the
    files --video downloaded was in the page alone, so the page made now
    plays the video by its name but has no switches for the extra audio and
    no details of the file (the user's choice 29.12.2026, variant C of
    20.11: a note, nothing kept elsewhere)."""
    endings = [path.suffix.lstrip(".") for path in videofile.video_files(folder, ident)]
    endings += [path.name[path.name.rindex(f"[{ident}]") + len(ident) + 3:]
                for path in common.files_with_id(folder, ident, (".m4a",))
                if not videofile.FORMAT_PART_RE.search(path.name)]
    if endings:
        common.log(f"  Note: without saved data the page does not describe the video files next to "
                   f"it ({', '.join(endings)}); --video with the same parameters describes them "
                   f"again (with --json add also in the saved data).")


# --------------------------------------------------------------------------
# About this copy (the folded block at the bottom of the page)
# --------------------------------------------------------------------------

REPOSITORY = "https://github.com/mwislowski/yt-video-archiver"
COPYRIGHT = "© 2026 Mateusz Wisłowski"
DISCLAIMER = ("The video, its texts and images belong to their authors and to the commenters. "
              "This copy is meant for personal use; please support the authors by watching "
              "and subscribing on YouTube. The software comes without any warranty; the user "
              "is responsible for complying with YouTube's terms and the law.")
UNREAD_PAGE = "the video page could not be read"


def cookies_argument(spec: str) -> str:
    """Checked when the command is read, before anything is downloaded."""
    try:
        fetching.cookies_spec(spec)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None
    return spec


def image_size(data_uri: str | None) -> tuple[int, int] | None:
    """(width, height) of an embedded JPEG, PNG, WebP or GIF image."""
    try:
        data = base64.b64decode(data_uri.split(",", 1)[1])
    except Exception:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8 ":
            return (int.from_bytes(data[26:28], "little") & 0x3FFF,
                    int.from_bytes(data[28:30], "little") & 0x3FFF)
        if chunk == b"VP8L":
            bits = int.from_bytes(data[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if chunk == b"VP8X":
            return (int.from_bytes(data[24:27], "little") + 1,
                    int.from_bytes(data[27:30], "little") + 1)
        return None
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
                i += 1 if marker == 0xFF else 2
                continue
            length = int.from_bytes(data[i + 2:i + 4], "big")
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                return (int.from_bytes(data[i + 7:i + 9], "big"),
                        int.from_bytes(data[i + 5:i + 7], "big"))
            i += 2 + length
    return None


def cards_asked(info: dict) -> bool:
    """Whether a command asked for the info cards: they are there, or their note."""
    return common.CARDS_KEY in info or common.CARDS_GAP in (info.get(common.NOT_SAVED_KEY) or {})


def date_time(moment: dt.datetime) -> str:
    return moment.strftime(f"{common.DATE_FORMAT} %H:%M")


def about_downloaded(info: dict, archived: dt.date) -> str:
    epoch = info.get("epoch")
    when = date_time(dt.datetime.fromtimestamp(epoch)) if epoch else archived.strftime(common.DATE_FORMAT)
    video_id = info.get("id") or ""
    source = f'<a href="{common.esc(f"{common.YOUTUBE}/watch?v={video_id}")}">youtube.com/watch?v={common.esc(video_id)}</a>'
    programs = []
    version = (info.get(common.DOWNLOAD_KEY) or {}).get("yt2html")
    if version:
        programs.append(f"yt2html {common.esc(version)}")
    ytdlp = (info.get("_version") or {}).get("version")
    if ytdlp:
        programs.append(f"yt-dlp {common.esc(ytdlp)}")
    text = f"{when} from {source}" + (f" with {' and '.join(programs)}" if programs else "")
    if (info.get(common.DOWNLOAD_KEY) or {}).get("signed_in"):   # (the default unsaid)
        text += " (signed in)"
    updates, before, first = datafile.copy_runs(info)
    unavailable = info.get(common.UNAVAILABLE_KEY)
    last_check = max((i for i, u in enumerate(updates) if u.get("unavailable")), default=None)
    # the later runs, folded (what they did: in the data, --json show); YouTube's
    # words once, after the last check, while it lasts
    words = {last_check: unavailable.get("reason") or ""} if unavailable else {}
    text += "".join(f"; {part}" for part in folded_runs(updates, words))
    if first:   # made again with --page ovr: the copies before it
        text += f";<br>before it: downloaded {common.esc(common.format_date(first))}" + "".join(
            f"; {part}" for part in folded_runs(before, {}))
    return text


FOLD_DAYS = 180   # a period of runs in the Downloaded row (the user, 05.12.2026)


def folded_runs(updates: list[dict], words: dict) -> list[str]:
    """The runs of UPDATES_KEY for the Downloaded row (the user, 05.12.2026):
    updated and refreshed runs in periods of up to FOLD_DAYS days from the
    first run of each; a period of one run as it is ("updated 05.12.2026
    21:43"), of more as their number, days and the last one ("updated or
    refreshed 13× (29.11–03.12.2026), last 03.12.2026 04:07"). A copy made
    again and a check that found the video no longer on YouTube stand on
    their own and close the period; `words`: YouTube's words after the run
    with that index (escaped for the page; --json show gives none, and the
    days and times need no escaping)."""
    parts, period = [], []

    def one(update: dict) -> str:
        return (f"{datafile.run_event(update)} {common.format_date(update['date'])} "
                f"{update.get('time') or ''}").rstrip()

    def close() -> None:
        if len(period) == 1:
            parts.append(one(period[0]))
        elif period:
            kinds = [kind for kind in ("updated", "refreshed")
                     if any(datafile.run_event(update) == kind for update in period)]
            first, last = (dt.date.fromisoformat(period[i]["date"]) for i in (0, -1))
            days = (first.strftime(common.DATE_FORMAT) if first == last else
                    f"{first.strftime('%d.%m' if first.year == last.year else common.DATE_FORMAT)}–"
                    f"{last.strftime(common.DATE_FORMAT)}")
            parts.append(f"{' or '.join(kinds)} {len(period)}× ({days}), last "
                         + one(period[-1]).split(" ", 1)[1])
        period.clear()

    for i, update in enumerate(updates):
        if update.get("replaced") or update.get("unavailable"):
            close()
            parts.append(one(update) + (f" “{common.esc(words[i])}”" if i in words else ""))
            continue
        if period and (dt.date.fromisoformat(update["date"])
                       - dt.date.fromisoformat(period[0]["date"])).days > FOLD_DAYS:
            close()
        period.append(update)
    close()
    return parts


def age_text(age) -> str:
    if not isinstance(age, int):
        return "age restriction not known"
    return f"age-restricted ({age}+)" if age > 0 else "no age restriction"


def about_on_youtube(info: dict) -> str:
    """The On YouTube row: who could watch the video, its age limit, whether
    it was broadcast live (STATUS_KEYS), each with what it was before a
    --json refresh changed it ("unlisted (public until 03.12.2026)")."""
    if not any(key in info for key in common.STATUS_KEYS):
        return "not recorded in the saved data"
    texts = {"availability": lambda v: AVAILABILITY_TEXT.get(v) or "who could watch it not known",
             "age_limit": age_text,
             "live_status": lambda v: LIVE_TEXT.get(v) or "live broadcast not known"}

    def part(key: str) -> str:
        earlier = [f"{texts[key](p[key])} until {common.format_date(p['until'])}"
                   for p in info.get(common.PREVIOUS_KEY) or [] if key in p]
        return texts[key](info.get(key)) + (f" ({', '.join(earlier)})" if earlier else "")
    parts = [part(key) for key in common.STATUS_KEYS]
    if info.get("availability") == "needs_auth" and adult(info.get("age_limit")):
        # one fact: signing in because of the age limit; yt-dlp names no more
        parts[:2] = [f"{parts[0]}: {parts[1]}, so whether public or unlisted is not known"]
    return common.esc("; ".join(parts))


def about_page_built(from_json: bool, built: dt.datetime) -> str:
    if not from_json:
        return "at download"
    return f"{date_time(built)} from the saved data, with yt2html {yt2html.__version__}"


def about_playlist(info: dict) -> str:
    playlist = info.get(common.PLAYLIST_KEY)
    if not playlist:
        return "none"
    url = f"{common.YOUTUBE}/playlist?list={playlist.get('id') or ''}"
    return (f'video {playlist.get("position") or "?"} of {playlist.get("count") or "?"} in '
            f'<a href="{common.esc(url)}">{common.esc(playlist.get("title") or playlist.get("id") or "")}</a>')


def format_transcript_spec(spec: list[tuple[str, str | None]]) -> str:
    return ",".join(version if language is None else f"{version}:{language}"
                    for version, language in spec)


def video_parameters(info: dict) -> str:
    """The --video parameters that shaped the files of the data, as they
    would be given today: defaults and "ovr" (how, not what) left out."""
    return ",".join(item.strip() for item in
                    ((info.get(common.VIDEO_KEY) or {}).get("parameters") or "").split(",")
                    if item.strip() and item.strip() not in ("ovr", f"{videofile.DEFAULT_MAX_HEIGHT}p"))


def shown_spec(transcript: dict, spec: list) -> list[tuple[str, str | None]]:
    """The versions of `spec` as this page shows them (the user, 17.12.2026:
    the Command row makes the page as it is, not as it was asked for): a
    version not there is left out (a refused translation, captions not in
    the data), a dual shown as timed (one side not there, lines that differ,
    the same source twice) is that timed, its side as written; the rest and
    the parameters that are no version (srt, toc) stay as written."""
    shown = []
    for version, token in spec:
        if version not in transcripts.TRANSCRIPT_SWITCHES:
            resolved = transcripts.resolve_versions([(version, token)], transcript)[0]
            if not resolved:
                continue
            kind, source = resolved[0]
            if kind != version:   # a dual shown as timed: the side shown
                sides = token.split("+") if "+" in token else [None, token]
                token = next(side for side in sides
                             if transcripts.column_source(transcript, side, True) == source)
                version = kind
        shown.append((version, token))
    return shown


def command_versions(transcript: dict, spec: list) -> list[tuple[str, str | None]]:
    """The --transcript versions of the Command row: what makes from YouTube
    alone a copy equivalent to this page (the user's decisions of 13.12.2026,
    variant (b)), from the versions it shows (shown_spec()). A side YouTube cannot give, one's own translation (by name,
    or as the data take a side without a kind), is left out: a pair keeps its
    other side as timed, a version or a pair of one's own alone goes. One's
    own corrections are YouTube's text from scratch: .fixed and the
    original's own kind are the original without a kind (a pair of the
    original twice is timed, the original beside X dual:X). A version that
    turns out the same as one before is written once (the command would
    stop on it). The rest stays as written: the data decide it the same way
    from scratch."""
    language = transcript.get("language")

    def own(version: str, token: str) -> bool:
        return transcripts.split_code(transcripts.version_source(transcript, token))[1] == "own"

    def youtube(token: str) -> str | None:   # the original from scratch: None
        code, kind = transcripts.split_code(token)
        if (language and kind in ("fixed",) + transcripts.TRACK_KINDS
                and transcripts.base_language(code) == transcripts.base_language(language)):
            return None
        return token

    versions = []
    for version, token in shown_spec(transcript, spec):
        if not token:
            entry = (version, token)
        else:
            sides = token.split("+")
            kept = [youtube(side) for side in sides if not own(version, side)]
            if not kept:
                continue
            if version != "dual":
                entry = (version, kept[0])
            elif len(sides) == 2 and len(kept) == 1:   # its other side alone
                entry = ("timed", kept[0])
            elif len(kept) == 2 and kept[0] is None:   # the original beside X
                entry = ("timed", None) if kept[1] is None else ("dual", kept[1])
            elif len(kept) == 2:
                entry = ("dual", f"{kept[0]}+{kept[1] or language}")
            else:
                entry = ("timed", None) if kept[0] is None else ("dual", kept[0])
        if entry not in versions:
            versions.append(entry)
    # srt or toc alone would mean the original (transcript_spec()): with no
    # version the page shows, none
    return versions if any(v not in transcripts.TRANSCRIPT_SWITCHES for v, _ in versions) else []


def about_command(info: dict, spec: list, theme: str, show_snapshot: bool,
                  no_avatars: bool) -> str:
    """The command that makes an equivalent copy today: the settings that
    shaped this page, from the download and (for a page built from saved
    data) from the build; defaults are left out, but for comments and avatars,
    always given (the user, 27.12.2026: a change of the defaults does not
    change what the command makes); paths never appear."""
    video_id = info.get("id") or ""
    parts = ["yt2html", common.command_source(video_id) if video_id else f"{common.YOUTUBE}/watch?v="]
    if common.VIDEO_KEY in info:   # the files are part of the copy; "ovr" is not (how, not what)
        kept = video_parameters(info)
        parts += ["--video"] + ([kept] if kept else [])
    # --page: what differs from its defaults; ovr is not part of the copy (how, not what)
    page = []
    limit, given = info.get(common.LIMIT_KEY), info.get(common.LIMIT_GIVEN_KEY, True)
    asked = info.get(common.BUILD_LIMIT_KEY)   # given for this build: the narrower one counts
    if asked is not None and (limit is None or asked < limit):
        limit, given = asked, True
    if "comments" not in info:
        page.append("comments:no")
    elif limit is None:
        page.append("comments:all")
    elif not given and len(info["comments"] or []) <= common.AVATARS_UP_TO:
        page.append(f"comments:{common.AVATARS_UP_TO}")   # the default: all, within the avatars' range
    else:
        page.append(f"comments:{limit}")   # a limit given is shown as it was given
    if not show_snapshot:
        page.append("snap:no")
    if not cards_asked(info):
        page.append("cards:no")
    if "comments" in info and limit != 0:   # avatars only where comments can be
        page.append("avatars:" + ("no" if no_avatars else "yes"))
    if theme != "auto":
        page.append(f"theme:{theme}")
    if page:
        parts += ["--page", ",".join(page)]
    # what YouTube cannot give is left out (command_versions()), and
    # --transcript too when nothing else is
    spec = command_versions(info.get(common.TRANSCRIPT_KEY) or {}, spec)
    if transcripts.transcript_asked(info) and spec:   # the option alone means plain
        versions = format_transcript_spec(spec)
        parts += ["--transcript"] + ([versions] if versions != "plain" else [])
    if info.get(common.OLANG_KEY):   # (no --cookies: a session, not the copy; the user, 16.12.2026)
        parts += ["--olang", info[common.OLANG_KEY]]
    return f'<code class="command">{common.esc(" ".join(parts))}</code>'


def about_video_page(info: dict) -> str:
    status = fetching.watch_page_status(info)
    if status == "read":
        return "read"
    if status == "partial":
        return "read, without the player data (transcript language guessed)"
    return (f"{UNREAD_PAGE}: this copy may lack the AI summary, other timestamp lists, "
            "info cards, People mentioned and the podcast; chapters without their origin, "
            "the license without its link, YouTube's comment count unknown, the channel "
            "avatar only from the author's comments")


CHAPTER_ORIGINS = {"description": "from the description", "auto": "auto-generated by YouTube"}


def about_markers(info: dict) -> str:
    """The "Markers" row: chapters and the other timestamp lists YouTube shows
    (e.g. Walkthroughs, points in the video, not a division of it), each named
    in lower case with its count in brackets; "none" when the page has no list."""
    lists = fetching.marker_lists_of(info)
    chapters = next((m for m in lists if m.get("id") == "chapters"), None)
    others = [m for m in lists if m.get("id") != "chapters"]
    read = fetching.watch_page_status(info) != "failed"
    if chapters:
        count = len(chapters.get("items") or [])
        origin = (CHAPTER_ORIGINS.get(chapters.get("source"), "origin unclear") if read
                  else f"origin unknown ({UNREAD_PAGE})")
        parts = [f"chapters ({count}), {origin}"]
    elif not read:
        parts = [f"none in the yt-dlp data ({UNREAD_PAGE})"]
    else:
        # Deliberately simple: lines with a time, not a check of YouTube's rules.
        timed = sum(1 for line in (info.get("description") or "").splitlines()
                    if fetching.CLOCK_RE.search(line))
        parts = [f"no chapters; {timed} lines of the description contain times, but YouTube "
                 "made no chapters from them"] if timed >= 3 else (["no chapters"] if others else [])
    # list names in lower case, like every other row ("walkthroughs")
    parts += [f'{common.esc((m.get("title") or "timestamps").lower())} ({len(m.get("items") or [])})'
              for m in others]
    earlier = fetching.earlier_markers(info)   # not on the page: the copy shows YouTube's of its day
    return "; ".join(parts or ["none"]) + (
        f"; earlier, kept in the saved data: {common.esc(earlier)}" if earlier else "")


def about_cards(info: dict) -> str:
    if not cards_asked(info):
        return "left out"
    cards = info.get(common.CARDS_KEY)
    if cards is None:
        return f"unknown ({UNREAD_PAGE})"
    if not cards:
        return "none"
    kinds = []
    for kind in fetching.CARD_TYPES.values():  # video, playlist, channel, link
        count = sum(1 for c in cards if c.get("type") == kind)
        if not count:
            continue
        text = common.plural(count, kind)
        if kind == "link":  # only links can fail: resolving the redirect
            redirects = sum(1 for c in cards if c.get("type") == "link"
                            and "youtube.com/redirect" in (c.get("url") or ""))
            text += (" (all to their websites)" if not redirects else
                     f" ({redirects} kept as a YouTube redirect)" if redirects == 1 else
                     f" ({redirects} kept as YouTube redirects)")
        kinds.append(text)
    parts = [f"{common.plural(len(cards), 'card')}: {', '.join(kinds)}"]
    if all(c.get("start") is None for c in cards):
        parts.append("times not shown (YouTube's data did not match)")
    return "; ".join(parts)


def about_transcript(info: dict, spec: list, folder: Path | None = None,
                     srt_written: bool = True) -> str:
    """The transcripts the page is made of, each once (the user, 16.12.2026:
    not its sections, which the page shows): the original first, the
    reference of all the others (translations have its lines), with
    "Original:" (uncertain, or set in the command, in brackets), then the
    others in the order the page first shows them, each in the words of the
    titles (transcript_title(): the original with one's own corrections
    "…, fixed", the user, 19.12.2026); in brackets the date of the
    corrections, `srt` (its SRT file is next
    to the page: written now with srt, unless this run writes none
    (`srt_written`, kept_args()), or found in `folder`, whoever made
    it) and the number of sections that show it, `×N` (the original
    `not shown` when none does). At the end a transcript asked for and
    not shown, its lines differing from those of the other side of dual,
    and one the data lack, `not available (why)`, an HTTP error with its
    code only. Like every row, it describes the page, not what a saved data
    file holds besides."""
    if not transcripts.transcript_asked(info) or not spec:
        return "left out"
    transcript = info.get(common.TRANSCRIPT_KEY)
    if not transcript:
        gap = transcripts.transcript_gap(info) or {}
        return f"none: {common.esc(short_gap({**gap, 'again': False}))}" if gap.get("reason") else "none"
    # (data saved before the check of original_uncertain() may say original)
    marks = ([] if transcript.get("original", True) and not transcripts.original_uncertain(info)
             else ["uncertain"]) + (["set in the command"] if info.get(common.OLANG_KEY) else [])

    shown, _, absent = transcripts.resolve_versions(spec, transcript)
    sections = {None: 0}   # source -> the sections showing it, in the order first shown
    for entry in shown:
        for source in transcripts.entry_sources(entry):   # (dual of one source is timed)
            sections[source] = sections.get(source, 0) + 1
    written = ({transcripts.sub_suffix(code, k) for code, k, _ in transcripts.srt_tracks(info, spec)}
               if srt_written and ("srt", None) in spec else set())

    def has_srt(source):
        suffix = srt_suffix(transcript, source)
        return suffix in written or bool(
            folder and common.file_by_suffix(folder, info.get("id"), suffix, "subtitle files"))

    parts = []
    for source, count in sections.items():
        date = (transcript.get("fixed") or {}).get("date") if source is None else None
        extras = [common.format_date(date)] if date and transcripts.has_fixes(transcript) else []
        extras += ["srt"] if has_srt(source) else []
        extras.append(f"×{count}" if count else "not shown")
        label = ("Original" + (f" ({', '.join(marks)})" if marks else "") + ": "
                 if source is None else "")
        parts.append(f"{label}{common.esc(transcript_title(transcript, source, info))} "
                     f"({', '.join(extras)})")
    for right, left in unpaired(spec, transcript):
        if right not in sections:
            beside = ("the original" if transcripts.source_starts(transcript, left)
                      == transcripts.source_starts(transcript, None) else source_words(transcript, left, info))
            parts.append(f"{common.esc(source_words(transcript, right, info))}: "
                         f"not shown (lines differ from {common.esc(beside)})")
            sections[right] = 0
    missing = transcripts.transcript_gaps(info)
    for _, source in absent:
        if source in sections:
            continue
        sections[source] = 0
        if source == transcripts.ORIGINAL_FIXED:
            why = "no fixes in the saved data"
        else:
            entry = why_missing(missing, source)
            why = short_gap(entry) if entry else "not in the saved data"
        parts.append(f"{common.esc(source_words(transcript, source, info))}: not available ({common.esc(why)})")
    return "; ".join(parts)


def unpaired(spec: list, transcript: dict) -> list[tuple]:
    """The sides of dual both there and different, as (right, left): the right
    one not shown anywhere (about_transcript()) is so only because the
    lines of the two differ (resolve_versions() case 2)."""
    pairs = []
    for version, language in spec:
        if version != "dual":
            continue
        tokens = language.split("+") if "+" in language else [None, language]
        left, right = [transcripts.column_source(transcript, token, True) for token in tokens]
        if left != right and transcripts.available(transcript, left) and transcripts.available(transcript, right):
            pairs.append((right, left))
    return pairs


def srt_suffix(transcript: dict, source: str | None) -> str:
    """The ending of a transcript's SRT file next to the page: the original
    `.en.author.srt` (with one's corrections `.en.fixed.srt`, the file they
    came from), YouTube's translation `.pl.translated.srt`, one's own
    `.pl.own.srt` (the file it came from), subtitles of their own
    `.pl.author.srt`."""
    language = transcript.get("language") or "und"
    kind = "auto-generated" if transcript.get("kind") == "auto" else "author"
    if source is None:
        return transcripts.sub_suffix(language, "fixed" if transcripts.has_fixes(transcript) else kind)
    if source in (transcripts.ORIGINAL_YOUTUBE, transcripts.ORIGINAL_FIXED):
        return transcripts.sub_suffix(language, kind if source == transcripts.ORIGINAL_YOUTUBE else "fixed")
    code, its_kind = transcripts.split_code(source)
    if its_kind in transcripts.TRACK_KINDS:
        track = (transcript.get("tracks") or {}).get(source) or {}
        return transcripts.sub_suffix(track.get("language") or code, its_kind)
    return transcripts.sub_suffix(code, "own" if its_kind == "own" else "translated")


def short_gap(entry: dict) -> str:
    """gap_text() for the About row: an HTTP error by its code alone
    ("HTTP 429, 16.12.2026"; the user, 16.12.2026)."""
    http = re.search(r"\bHTTP (?:Error )?(\d{3})\b", entry.get("reason") or "")
    return gap_text({**entry, "reason": f"HTTP {http.group(1)}"} if http else entry)


def why_missing(missing: dict, source: str) -> dict | None:
    """The note (NOT_SAVED_KEY entry) on why a version's source is not saved.
    A note of the language alone is its translation's: only a source without
    a kind (or the translation) falls back to it (review D3)."""
    code, kind = transcripts.split_code(source)
    return missing.get(source) or (missing.get(code) if kind in (None, "translated") else None)


def gap_text(entry: dict) -> str:
    """Why something is not saved (a NOT_SAVED_KEY entry); one asked for
    again (a refusal) with the day it was refused."""
    if entry.get("again") and entry.get("date"):
        return f"{entry['reason']}, {common.format_date(entry['date'])}"
    return entry.get("reason") or "unknown"


def about_comments(info: dict) -> str:
    status = datafile.comment_status(info)
    if status == "not-downloaded":
        return "left out"
    if status in ("turned-off", "unavailable"):
        return status.replace("-", " ")
    comments = info["comments"]
    if not comments and status == "complete":
        return "no comments"
    roots, _ = datafile.build_comment_tree(comments)
    replies = len(comments) - len(roots)
    count_text, _ = fetching.youtube_comment_count(info)
    amount = (f"{common.format_int(len(comments))} of {common.esc(count_text)}" if count_text
              else f"{common.format_int(len(comments))} downloaded, YouTube's count unknown")
    state = {"complete": "complete", "interrupted": "interrupted (Ctrl+C)",
             "limited": f"limited to {common.format_int(info.get(common.LIMIT_KEY) or 0)}"}[status]
    gone = gone_comments(comments)
    empty = empty_threads(comments)
    return (f"{amount}; {common.format_int(len(roots))} thread{'' if len(roots) == 1 else 's'}, "
            f"{common.format_int(replies)} repl{'y' if replies == 1 else 'ies'}; {state}"
            + (f"; replies of {common.format_int(empty)} thread{'' if empty == 1 else 's'} not received"
               if empty else "")
            + (f"; {common.format_int(gone)} no longer on YouTube" if gone else "")
            + (f"; {'turned off' if closed['turned_off'] else 'no longer shown'} on YouTube "
               f"as of {common.esc(common.format_date(closed['from']))}"
               if (closed := comments_closed(info)) else ""))


def comments_closed(info: dict) -> dict | None:
    """The entry of COMMENTS_CLOSED_KEY when the comments are off on YouTube now."""
    closed = info.get(common.COMMENTS_CLOSED_KEY) or []
    return closed[-1] if closed and "until" not in closed[-1] else None


def closed_note(closed: dict) -> str:
    when = common.esc(common.format_date(closed["from"]))
    if closed.get("turned_off"):
        return (f"As of {when}, comments on this video are turned off on YouTube; "
                "the ones below can no longer be seen there.")
    return (f"As of {when}, YouTube no longer shows comments on this video; "
            "the ones below can no longer be seen there.")


def empty_threads(comments: list[dict]) -> int:
    """How many comments' replies YouTube sent empty (REPLIES_MISSING_KEY)."""
    return sum(1 for c in comments if c.get(common.REPLIES_MISSING_KEY))


def gone_comments(comments: list[dict]) -> int:
    """How many saved comments --json refresh no longer found on YouTube."""
    return sum(1 for c in comments if c.get(common.MISSING_SINCE_KEY))


def unavailable_checks(info: dict) -> list[dict]:
    """The runs of --json refresh that found the video no longer on YouTube."""
    return [u for u in info.get(common.UPDATES_KEY) or [] if u.get("unavailable")]


def refreshed_tile(info: dict, archived: dt.date) -> str:
    """The Refreshed tile: the day of the last --json refresh, if not the copy's
    day; for a video no longer on YouTube the day of the last check, in the
    warning colour, always."""
    if info.get(common.UNAVAILABLE_KEY):
        day = dt.date.fromisoformat(unavailable_checks(info)[-1]["date"])
        return fact("Refreshed", day.strftime(common.DATE_FORMAT), extra=True, warn=True)
    refreshed = datafile.last_refresh(info)
    return fact("Refreshed", refreshed.strftime(common.DATE_FORMAT), extra=True) \
        if refreshed and refreshed != archived else ""


def about_images(info: dict, thumbnail: str | None, avatar_uris: dict[str, str],
                 extra_images: dict[str, str], no_avatars: bool) -> str:
    size = image_size(thumbnail) if thumbnail else None
    parts = [f"thumbnail {size[0]}×{size[1]}" if size else
             "thumbnail" if thumbnail else "no thumbnail"]
    channels = fetching.channel_avatar_urls(info)
    channel = channels[0]
    fulls = [fetching.full_avatar_url(url) for url in channels]
    if len(channels) > 1:   # a video made together: each channel's
        parts.append(f"channel avatars {sum(1 for u in channels if u in avatar_uris)} of "
                     f"{len(channels)}" + (", also at full size" if all(
                         full in extra_images for full in fulls) else
                         f", at full size {sum(1 for f in fulls if f in extra_images)}"
                         if any(f in extra_images for f in fulls) else ""))
    else:
        parts.append(("channel avatar" if channel in avatar_uris else
                      "channel avatar shown as a letter" if channel else "no channel avatar")
                     + (", also at full size" if fulls[0] in extra_images else ""))
    wanted = fetching.comment_avatar_urls(info)
    if no_avatars:
        parts.append("comment avatars left out")
    elif wanted:
        embedded = sum(1 for u in wanted if u in avatar_uris)
        missing = len(wanted) - embedded
        parts.append(f"comment avatars {embedded} of {len(wanted)}"
                     + (f" ({missing} shown as letters)" if missing else ""))
    else:
        parts.append("no comment avatars")
    others = fetching.extra_image_urls(info)
    if others:
        parts.append(f"other images {sum(1 for u in others if u in extra_images)} of {len(others)}")
    else:
        parts.append("no other images")
    return "; ".join(parts)


def about_software() -> str:
    return (f'<a href="{REPOSITORY}">yt2html</a> {yt2html.__version__}, {COPYRIGHT}, '
            f'<a href="{REPOSITORY}/blob/HEAD/LICENSE">MIT License</a> · '
            f'<a href="https://github.com/yt-dlp/yt-dlp">yt-dlp</a> {yt_dlp.version.__version__}, '
            '<a href="https://unlicense.org">Unlicense</a> (public domain); '
            "these licenses cover the programs, not the content of this copy.")


def formats_table(title: str, head: list[str], rows: list[list], sizes: range = range(0),
                  picks: set = frozenset(), chosen: set = frozenset()) -> str:
    """A small table of the Video formats section; an empty cell is a dash.
    Columns in `sizes` hold sizes: right-aligned, never wrapped; the rest
    wraps. Cells in `picks` ((row, column) of the data rows) are the planned
    default (blue), cells in `chosen` what was downloaded (yellow, which wins
    when they are the same cell)."""
    def cell(tag, r, i, value):
        classes = " ".join(["size"] * (i in sizes) + ["chosen"] * ((r, i) in chosen)
                           + ["planned"] * ((r, i) in picks and (r, i) not in chosen))
        attribute = f' class="{classes}"' if classes else ""
        return f"<{tag}{attribute}>{value if value is not None else '–'}</{tag}>"
    return (f'<div class="formats"><table><caption>{title}</caption>'
            "<tr>" + "".join(cell("th", -1, i, h) for i, h in enumerate(head)) + "</tr>"
            + "".join("<tr>" + "".join(cell("td", r, i, v) for i, v in enumerate(row)) + "</tr>"
                      for r, row in enumerate(rows))
            + "</table></div>")




def own_translations_line(own: list[tuple[str, str]]) -> str:
    """"own translations: de, en (added 22.11.2026), fr (added 25.11.2026)":
    the codes yellow (this copy has them), by the day they were added."""
    days = {}
    for language, day in sorted(own, key=lambda item: (item[1], item[0])):
        days.setdefault(day, []).append(f'<span class="chosen">{common.esc(language)}</span>')
    return "own translations: " + ", ".join(
        f'{", ".join(codes)} (added {common.esc(common.format_date(day))})' for day, codes in days.items())


def render_video_formats(info: dict, own: list[tuple[str, str]] = ()) -> str:
    """The Video formats section above "About this copy": folded to one grey
    line with the summary; open, the tables, and under them the translations
    of one's own the page shows (`own`: [(language, day added)]). Without
    formats, one line that says so (it looks like a fault of the page
    otherwise)."""
    overview = videofile.video_overview(info)
    if overview is None:
        return ('<details class="formats-info"><summary>Video formats<span class="rest"> · '
                f'none in the data</span></summary>\n<div class="none">'
                f'{common.esc(fetching.no_formats_text(info))}</div></details>')
    image, languages = overview["image"], overview["languages"]
    parts = []
    if image["rows"]:
        title = "image" + (f" (sizes include the audio: {image['audio']})" if image["audio"] else "")
        sized = len(image["columns"]) - image["columns"][-1:].count("HLS (sizes unknown)")
        parts.append(formats_table(title, ["quality", "resolution"] + image["columns"],
                                   [[quality, resolution, *cells]
                                    for quality, resolution, cells in image["rows"]],
                                   range(2, 2 + sized),
                                   {(r, 2 + c) for r, c in image["picks"]},
                                   {(r, 2 + c) for r, c in image["chosen"]}))
    if languages["rows"]:
        parts.append(formats_table("languages",
                                   ["code", "language", "audio"] + languages["columns"]
                                   + ["subtitles by the author", "auto-generated subtitles"],
                                   languages["rows"], range(3, 3 + len(languages["columns"])),
                                   {(r, 3 + c) for r, c in languages["picks"]},
                                   {(r, 3 + c) for r, c in languages["chosen"]}))
    parts.append(f'<div class="translation">{languages["translation"]}</div>')
    if own:
        parts.append(f'<div class="translation">{own_translations_line(own)}</div>')
    rest = f'<span class="rest"> · {overview["summary"]}</span>' if overview["summary"] else ""
    return (f'<details class="formats-info"><summary>Video formats{rest}</summary>\n'
            + "".join(parts) + "</details>")


def about_video_file(info: dict, video_files: list[str] | None = None,
                     video_size: int | None = None) -> str:
    """The "Video file" row: the files --video downloaded, by day (variant
    and size of the video, the extra tracks), then the files
    only found next to the page (a video file found when the page was built
    counts too), else "not downloaded"; then how the list of formats came
    about (Deno, signed in). The planned default shows in the tables (marked)
    and in --video formats, not here."""
    overview = videofile.video_overview(info)
    downloaded = info.get(common.VIDEO_KEY) or {}
    video = downloaded.get("video")
    extra = downloaded.get("extra_audio") or []

    def size(value):
        return common.esc(videofile.human_size(value).lstrip("~"))

    def files(video_text, tracks):
        # "…; extra audio m4a: pl (dubbed), 69 MB"
        parts = [video_text] if video_text else []
        if tracks:
            parts.append("extra audio m4a: "
                         + ", ".join(common.esc(a["audio"]) + (f" ({common.esc(a['role'])})" if a.get("role") else "")
                                     for a in tracks)
                         + f", {size(sum(a['size'] for a in tracks))}")
        return "; ".join(parts)

    groups = []
    for day in sorted({e["date"] for e in [video or {}, *extra] if e.get("date")}):
        same = video and video.get("date") == day
        text = (f"{common.esc(video['quality'])} {common.esc(video['codec'])} + "
                f"{videofile.track_text(video.get('audio') or videofile.UNKNOWN_LANGUAGE, common.esc(video.get('audio_codec') or ''))}"
                f", mp4, {size(video.get('size'))}") if same else ""
        groups.append(f"downloaded {dt.date.fromisoformat(day).strftime(common.DATE_FORMAT)}: "
                      + files(text, [a for a in extra if a.get("date") == day]))
    text = ""
    if not (video and video.get("date")):   # a video file only found
        name, found_size = ((video_files[0], video_size) if video_files else
                            (video["file"], video.get("size")) if video else (None, None))
        text = (f"video {common.esc(name)}" + (f", {size(found_size)}" if found_size else "")) if name else ""
    found = files(text, [a for a in extra if not a.get("date")])
    if found:
        groups.append(f"next to the page: {found}")
    text = "; ".join(groups) or "not downloaded"
    if overview is None:
        return f"{text}; {common.esc(fetching.no_formats_text(info))}"
    text += f"; Deno at download: {overview['deno']}"
    if overview["signed_in"]:
        text += "; signed in, so YouTube offered no HLS formats"
    return text


def render_about(info: dict, archived: dt.date, thumbnail: str | None,
                 avatar_uris: dict[str, str], extra_images: dict[str, str], spec: list,
                 theme: str, show_snapshot: bool, no_avatars: bool, from_json: bool,
                 built: dt.datetime, video_files: list[str] | None = None,
                 video_size: int | None = None, srt_folder: Path | None = None,
                 srt_written: bool = True) -> str:
    """"About this copy": how this copy was made, what worked and what did not.
    Every row is always there, in a fixed order (see docs/DEVELOPMENT.md).
    Folded, one line: the snapshot date and the version that built the page,
    written as in the Software row (the user's wish 19.12.2026)."""
    rows = [
        ("Downloaded", about_downloaded(info, archived)),
        ("On YouTube", about_on_youtube(info)),
        ("Page built", about_page_built(from_json, built)),
        ("Playlist", about_playlist(info)),
        ("Command", about_command(info, spec, theme, show_snapshot, no_avatars)),
        ("Video page", about_video_page(info)),
        ("Markers", about_markers(info)),
        ("Info cards", about_cards(info)),
        ("Transcript", about_transcript(info, spec, srt_folder, srt_written)),
        ("Comments", about_comments(info)),
        ("Images", about_images(info, thumbnail, avatar_uris, extra_images, no_avatars)),
        ("Video file", about_video_file(info, video_files, video_size)),
        ("Software", about_software()),
        ("Disclaimer", common.esc(DISCLAIMER)),
    ]
    items = "\n".join(f"<dt>{name}</dt><dd>{value}</dd>" for name, value in rows)
    return ('<details class="copy-info"><summary>About this copy<span class="rest"> · '
            f'Snapshot {archived.strftime(common.DATE_FORMAT)} · made with yt2html {yt2html.__version__}'
            '</span></summary>\n'
            f'<dl>\n{items}\n</dl></details>')


# --------------------------------------------------------------------------
# The page as a whole
# --------------------------------------------------------------------------

def render_page(info: dict, thumbnail: str | None, avatar_uris: dict[str, str],
                archived: dt.date, show_snapshot: bool = True,
                transcript_spec: list | None = None,
                extra_images: dict[str, str] | None = None,
                theme: str = "auto", no_avatars: bool = False,
                from_json: bool = False, built: dt.datetime | None = None,
                video_files: list[str] | None = None, video_size: int | None = None,
                audio_files: dict | None = None, cover: str | None = None,
                data: str | None = None, image_notes: dict | None = None,
                srt_folder: Path | None = None, page_options_text: str = "",
                srt_written: bool = True) -> str:
    """The whole HTML page. Images come as data URIs: `thumbnail`,
    `avatar_uris`, `extra_images` ({image url: data URI}) and `cover` (only
    in the metadata, for the index). `no_avatars`,
    `from_json` and `built` (the build time, default now) are only described
    in "About this copy". `video_files` and `audio_files` ({(code, role):
    file}) are what was found next to the page; `data` the mark of the saved
    data it is made from (data_mark(), in the metadata); `image_notes` those
    of the page made again (image_gaps()), for the first day of a note."""
    video_id = info.get("id") or ""
    title = info.get("title") or video_id
    duration = info.get("duration")
    url = info.get("webpage_url") or f"{common.YOUTUBE}/watch?v={video_id}"
    uploader = info.get("uploader") or info.get("channel") or "(unknown channel)"
    channel_url = info.get("channel_url") or info.get("uploader_url")   # by id, else the handle
    comments = info.get("comments") or []
    avatars = AvatarStyles(avatar_uris)

    channel_avatar = fetching.channel_avatar_url(info)

    body = ['<main class="page">']
    if thumbnail:
        body.append(f'<img class="thumbnail" src="{thumbnail}" alt="">')
    else:
        body.append('<div class="thumbnail missing">Thumbnail not available</div>')

    body.append(f'<h1 class="title">{common.link(url, title)}</h1>')

    def channel_block(name: str, url: str | None, is_verified: bool, subs, avatar: str | None,
                      letter: str) -> str:
        """A channel under the video: its avatar, name and subscribers; the
        avatar at full size after it, opened in a new tab by a click (AVATAR_JS)."""
        badge = ' <span class="badge" title="Verified">✓</span>' if is_verified else ""
        subs_text = f"{common.format_compact(subs)} subscribers" if subs is not None else ""
        full_url = fetching.full_avatar_url(avatar)
        full_uri = (extra_images or {}).get(full_url or "")
        return ('<div class="channel">'
                + avatars.html(avatar, letter, " data-full" if full_uri else "")
                + f'<div><div class="name">{common.link(url, name) if url else common.esc(name)}{badge}</div>'
                + f'<div class="subs">{common.esc(subs_text)}</div></div></div>'
                + (f'<template class="full-avatar"><img class="full-avatar" src="{full_uri}" '
                   f'data-key="{fetching.image_key(full_url)}" alt=""></template>' if full_uri else ""))

    owner = channel_block(uploader, channel_url, bool(info.get("channel_is_verified")),
                          info.get("channel_follower_count"), channel_avatar,
                          info.get("uploader") or info.get("channel") or "")
    together = info.get(common.COLLABORATORS_KEY) or []
    if len(together) > 1:   # a video made together: each channel the same way (the user, 13.12.2026)
        body.append('<div class="channels">' + owner + "".join(
            channel_block(c.get("name") or "", f"{common.YOUTUBE}/channel/{c['channel_id']}"
                          if c.get("channel_id") else None, bool(c.get("verified")),
                          c.get("subscribers"), c.get("avatar"), c.get("name") or "")
            for c in together[1:]) + "</div>")
    else:
        body.append(owner)

    body.append('<div class="facts">' + player.PLAYER_TILE
                + fact("Duration", common.format_duration(duration))
                + fact("Published", common.published_date(info))
                + access_tile(info)
                + fact("Views", common.format_int(info.get("view_count")))
                + fact("Likes", common.format_int(info.get("like_count")))
                + fact("Comments", fetching.youtube_comment_count(info)[0] or "—")
                + (fact("Snapshot", archived.strftime(common.DATE_FORMAT), extra=True)
                   if show_snapshot else "")
                + (refreshed_tile(info, archived) if show_snapshot else "")
                + "</div>")

    description = info.get("description") or ""
    if description.strip():
        body.append(f'<section class="description">{common.linkify(description, video_id, duration)}</section>')
    else:
        body.append('<section class="description empty">No description.</section>')

    # YouTube's order: summary, chapters, people mentioned, podcast, transcript.
    extras = info.get(common.EXTRAS_KEY) or []
    before = [e for e in extras if e.get("type") == "video_summary"]
    after = [e for e in extras if e.get("type") != "video_summary"]
    if before:
        body.append(render_description_extras(before, video_id, duration, extra_images))

    markers = fetching.marker_lists_of(info)
    if markers:
        body.append(render_marker_lists(markers, video_id))

    cards = info.get(common.CARDS_KEY)
    if cards:
        body.append(render_cards(cards, video_id, extra_images or {}))

    if after:
        body.append(render_description_extras(after, video_id, duration, extra_images))

    transcript = info.get(common.TRANSCRIPT_KEY)
    spec = [("plain", None)] if transcript_spec is None else transcript_spec
    if transcript and spec:  # "none" (an empty spec) also hides a stored one
        chapters = next((m.get("items") or [] for m in markers if m.get("id") == "chapters"), [])
        sections = render_transcripts(transcript, chapters, video_id, spec, info)
        if sections and transcripts.original_uncertain(info):   # once, under the first heading
            end = "</nav>" if '<nav class="toc">' in sections[0] else "</h2>"   # (and its toc)
            sections[0] = sections[0].replace(end, end + uncertain_note(info), 1)
        body.extend(sections)

    license_info = fetching.license_of(info)
    if license_info:
        body.append(render_license(license_info))

    if "comments" in info:
        roots, children = datafile.build_comment_tree(comments)
        replies = len(comments) - len(roots)
        body.append('<section class="comments">')
        count_text, expected = fetching.youtube_comment_count(info)
        shown = (f" (YouTube shows {count_text})"
                 if expected is not None and expected != len(comments) else "")
        status = datafile.comment_status(info)
        day = datafile.comments_date(info, archived)
        body.append("<h2>Comments</h2>")
        # Nothing to count: only why. A download cut short by the comment limit
        # or Ctrl+C must not claim "No comments.", and keeps its numbers.
        if info.get("comments") is None:
            body.append(f'<div class="note">'
                        f'{common.esc(info.get(common.COMMENTS_MESSAGE_KEY) or "Comments are unavailable.")}</div>')
        elif not comments and status == "complete" and not shown:
            body.append('<div class="note">No comments.</div>')
        else:
            gone = gone_comments(comments)
            closed = comments_closed(info)
            if closed:
                body.append(f'<div class="note closed">{closed_note(closed)}</div>')
            threads = f'{common.format_int(len(roots))} thread{"" if len(roots) == 1 else "s"}'
            answers = f'{common.format_int(replies)} repl{"y" if replies == 1 else "ies"}'
            body.append(f'<div class="note">{common.format_int(len(comments))} downloaded{shown}'
                        + (f': {threads}, {answers} · '
                           + (f'{common.format_int(gone)} no longer on YouTube · ' if gone else '')
                           + f'oldest first · comment dates are relative to '
                           f'{day.strftime(common.DATE_FORMAT)}'
                           if comments else '') + '</div>')
        for c in roots:
            body.append(render_comment(c, children, avatars, video_id, duration, uploader,
                                       day.isoformat()))
        body.append("</section>")

    body.append(render_video_formats(info, transcripts.own_shown(info.get(common.TRANSCRIPT_KEY), spec)))
    body.append(render_about(info, archived, thumbnail, avatar_uris, extra_images or {},
                             spec, theme, show_snapshot, no_avatars, from_json,
                             built or dt.datetime.now(), video_files, video_size, srt_folder,
                             srt_written))
    body.append("</main>")
    overview = videofile.video_overview(info)
    in_video = overview["in_video"] if overview else None
    # spoken names of the audio switches: the language as in the languages table
    # (by code and role: one language may have two tracks)
    names = {(html.unescape(r[0]), html.unescape(r[2] or "")): html.unescape(r[1])
             for r in (overview["languages"]["rows"] if overview else []) if r[0]}
    extra_audio = [(a["audio"], a["file"],
                    f"{names.get((a['audio'], a.get('role') or ''), a['audio'])}, "
                    f"{a.get('role') or 'audio'}",
                    (audio_files or {}).get((a["audio"], a.get("role")), ""),
                    videofile.audio_suffix((a["audio"], a.get("role"))))
                   for a in (info.get(common.VIDEO_KEY) or {}).get("extra_audio") or []]
    original = in_video[0] if in_video and in_video[0] != videofile.UNKNOWN_LANGUAGE else None
    body.insert(0, player.render_page_player(
        videofile.video_names(info), video_files, videofile.player_qualities(info), original, extra_audio,
        f"{names.get((original, in_video[1] or ''), original)}, original"
        if original else "Original audio"))
    body.append(f"<script>{player.PAGE_PLAYER_JS}{AVATAR_JS}</script>")

    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<meta name="generator" content="yt2html {yt2html.__version__} (yt-video-archiver)">',
        f'<meta name="source-url" content="{common.esc(url)}">',
        *(f'<meta name="{name}" content="{common.esc(value)}">'
          for name, value in page_metadata(
              info, archived, cover, data,
              image_gaps(info, thumbnail, cover, avatar_uris, extra_images or {}, no_avatars,
                         image_notes),
              page_options(info, transcript_spec, page_options_text)).items()),
        f"<title>{common.esc(title)}</title>",
        f'<meta name="color-scheme" content="{COLOR_SCHEMES.get(theme, "dark")}">',
        # The body is already rendered here, so every avatar class is known.
        f"<style>{CSS}\n{theme_css(theme)}\n{avatars.css()}\n</style>",
        "</head>",
        "<body>",
        *body,
        "</body>",
        "</html>",
        "",
    ])
