"""--json refresh and the top of the page (the user, 29.12.2026): what the
watch page read now gives, the refresh keeps (the description extras, the
license, the channel's avatar, the info cards), not the transcript's track
and languages, which go with the saved transcript."""

import datetime as dt
import json

from yt2html import cli, common, datafile

SUMMARY = {"type": "video_summary", "title": "AI-generated video summary",
           "paragraphs": ["A fresh summary."]}
LICENSE = {"title": "License", "runs": [{"text": "Creative Commons", "url": None}]}
AVATAR = "https://yt3.ggpht.test/fresh=s176"
CARD = [{"title": "A card", "url": "https://www.youtube.com/watch?v=CARDVIDEO01"}]


def run(capsys, *argv):
    code = cli.main(list(argv))
    return code, capsys.readouterr().out


def read_now(**more):
    """Fresh data whose watch page was read now."""
    return {"id": "TESTVIDEO01", common.MARKERS_KEY: [], common.EXTRAS_KEY: [SUMMARY],
            common.LICENSE_KEY: LICENSE, common.CHANNEL_AVATAR_KEY: AVATAR,
            common.CAPTION_KEY: {"language": "de", "kind": "asr"},
            common.ORIGINAL_AUDIO_KEY: "de", common.TRANSLATIONS_KEY: {"xx": "X"}, **more}


def test_a_watch_page_read_now_gives_the_top(info):
    info.update({common.EXTRAS_KEY: [], common.LICENSE_KEY: {"title": "License", "runs": []},
                 common.CHANNEL_AVATAR_KEY: "https://yt3.ggpht.test/old",
                 common.CAPTION_KEY: {"language": "en", "kind": "asr"},
                 common.ORIGINAL_AUDIO_KEY: "en", common.TRANSLATIONS_KEY: {"pl": "Polish"},
                 common.NOT_SAVED_KEY: {"cards": {"reason": "the video page was not read"},
                                        "watch page": {"reason": "could not be read (x)"}}})
    datafile.refresh_saved(info, read_now(**{common.CARDS_KEY: CARD}))
    assert info[common.EXTRAS_KEY] == [SUMMARY] and info[common.LICENSE_KEY] == LICENSE
    assert info[common.CHANNEL_AVATAR_KEY] == AVATAR and info[common.CARDS_KEY] == CARD
    # the cards came: their note goes; the page's own note is the download's
    assert set(info[common.NOT_SAVED_KEY]) == {"watch page"}
    # the transcript's track and languages stay those of the saved transcript
    assert info[common.CAPTION_KEY] == {"language": "en", "kind": "asr"}
    assert (info[common.ORIGINAL_AUDIO_KEY], info[common.TRANSLATIONS_KEY]) == ("en", {"pl": "Polish"})
    assert not any(key in entry for entry in info.get(common.PREVIOUS_KEY) or []
                   for key in (common.EXTRAS_KEY, common.LICENSE_KEY))   # no history of these
    # no license now: none; the avatar not found: the saved one; the cards not asked: kept
    datafile.refresh_saved(info, read_now(**{common.LICENSE_KEY: None,
                                             common.CHANNEL_AVATAR_KEY: None}))
    assert info[common.LICENSE_KEY] is None and info[common.CHANNEL_AVATAR_KEY] == AVATAR
    assert info[common.CARDS_KEY] == CARD
    datafile.refresh_saved(info, read_now(**{common.CARDS_KEY: []}))   # none now: none
    assert info[common.CARDS_KEY] == []


def test_a_watch_page_not_read_now_changes_nothing(info):
    info.update({common.EXTRAS_KEY: [SUMMARY], common.LICENSE_KEY: LICENSE,
                 common.CHANNEL_AVATAR_KEY: AVATAR, common.CARDS_KEY: CARD})
    before = json.loads(json.dumps(info))
    datafile.refresh_saved(info, {"id": "TESTVIDEO01", common.MARKERS_KEY: None,
                                  common.EXTRAS_KEY: None, common.LICENSE_KEY: None,
                                  common.CHANNEL_AVATAR_KEY: None, common.CARDS_KEY: None})
    for key in (common.EXTRAS_KEY, common.LICENSE_KEY, common.CHANNEL_AVATAR_KEY,
                common.CARDS_KEY):
        assert info[key] == before[key]


def test_the_page_after_a_refresh_shows_them(capsys, saved, youtube, monkeypatch, info):
    def fetch_info(source, args):
        fresh = json.loads(json.dumps(info))
        fresh.update(read_now())
        fresh[common.ARCHIVED_KEY] = dt.date.today().isoformat()
        return fresh
    monkeypatch.setattr(cli, "fetch_info", fetch_info)
    code, out = run(capsys, "TESTVIDEO01", "-o", str(saved.parent), "--json", "refresh",
                    "--transcript")
    assert code == 0, out
    data = json.loads(saved.read_text("utf-8"))
    assert data[common.EXTRAS_KEY] == [SUMMARY] and data[common.LICENSE_KEY] == LICENSE
    html = next(saved.parent.glob("*[[]TESTVIDEO01[]].html")).read_text("utf-8")
    assert "A fresh summary." in html and "Creative Commons" in html
