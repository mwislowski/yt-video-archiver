# Changelog

All notable changes to this project. Versions before 1.0: the third number for fixes and smaller changes, new features among them; the second for larger changes or a finished stage of work; where one ends and the other begins is the author's call (see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#version-packaging-releases)).

## [Unreleased]

## [0.18.5] - 2027-01-02

### Changed

- **The bar and the triangles of the players' symbols stand together** (to the start, to the end, the previous and next file), as such symbols usually do; 0.18.4 left a gap.

## [0.18.4] - 2027-01-02

### Added

- **A click on the picture plays and pauses** in both players, anywhere on it, also full screen. A double click is full screen as before, and the video goes on, or stays stopped, as it was.

### Changed

- **The symbols on the players' buttons are drawn, no longer characters of a font,** so they stand in the middle of their buttons and look the same in every browser. The arrows of ↺ and ↻ point back and forward. The buttons keep their sizes and places.
- **↺ goes to the previous sentence within the first 0.7 seconds of the current one** (it was half a second), counted in your time, whatever the speed.
- **USAGE and `--help` say which comments `--json refresh --page comments:N` brings:** the pinned comment's thread first, then the newest threads, replies counted (before, "the newest N"). What the program does is unchanged.

### Fixed

- **The next file button of the index's player** had a larger symbol than the previous file button.
- **↺ and ↻ stood low in their buttons,** and the word *Subtitles* a little to the left while it has no dots.

## [0.18.3] - 2027-01-01

### Added

- **`--json show` says with which options a page was made:** `page made with: --page comments:all --transcript plain,dual:pl,toc`, all that the page remembers, also your own translations and versions YouTube refused, which *Command* leaves out. So `--json use:given` can leave out one of them.

### Changed

- **`--json use` takes `--page` and `--transcript` too, added to those of the page**, as `--json add` and `--json refresh` do (before, an error that named `use:given`). `yt2html "*" --json use --page theme:dark` changes the theme of a folder without YouTube, every page with its own transcripts; `--json use --transcript timed` adds a transcript the saved data hold. Before, `--json add` did that, and asked YouTube for translations it had refused. The rule is now the same for all: the page's options and the command's, and with `:given` the command's alone.
- **`--json refresh --page comments:200` no longer narrows the page to 200 comments.** The number says how many of the newest to ask for; the page's own limit stays, unless the number is wider. To narrow a page: `--json use --page comments:200`.
- **SRT files of a page made with `srt` are written with `--json merge … --transcript` and `--json use --transcript …` too**, as with `--json refresh`.
- **The hints after `--json merge` are shorter:** `--json use --transcript dual:de` in place of the whole list of the page's options.
- **The wait before a machine translation is a random 10 to 20 seconds** (was 10 to 30), and the console gives only the time it still waits: `Waiting 9 s before asking YouTube...` (before: `Waiting 18 s (real 9 s)...`), with no line when that time has passed during the download.
- **What YouTube does not have is said once:** `YouTube has no subtitles by the author in 'pl'.` (before: `No subtitles by the author in 'pl': YouTube has no subtitles by the author in 'pl'.`); the same for a translation it does not offer.

## [0.18.2] - 2027-01-01

### Added

- **The guide has a part *How the program decides***: where a transcript comes from, what happens when something is missing, when YouTube is asked and which options a page gets, in four tables.

### Changed

- **`--json add` only adds to a page that is there:** it keeps the `--page` and `--transcript` it was made with and gets those of the command, a `--page` parameter in place of the page's own, the versions after its own. Before, the page was made with the options of the command alone when something was added (`--json add --transcript dual:pl` left that transcript only, `--json add --video` none), and not at all when nothing was missing. It also asks again for what the page lacks, such as translations YouTube refused, so `yt2html "*" --json add` completes the copies of a folder. `add:kept` is now the same as `add` and takes options too; a first download is as before.
- **`--json add:given` makes the page with the options of the command alone**, always, also when nothing is missing in the data.
- **`--json add` makes the page again from the data, without asking YouTube, when nothing is missing but the page is not what was asked for**, was made before the data changed (`--json merge`) or lacks an SRT file of `--transcript srt`. Before, it stayed, with the command that makes it.
- **`--json merge … --transcript` adds the versions to the page too**, instead of making it with them alone.
- **`--json add --transcript ovr` downloads again every version the page was asked for**, not only `plain`.
- **`--json refresh` takes options, added to those of the page as with `--json add`**, and `--video` and `--olang` too (before, they needed `refresh:given`). What the command names is asked for: `yt2html "*" --json refresh --page comments:all` refreshes the comments of a folder, every page with its own sections. Alone it refreshes the top of the page, as before.
- **The comments are refreshed only when the command names them** (`--page comments:N` or `comments:all`), also with `refresh:given`, which refreshed up to 5,000 by default. `refresh:given` and `refresh` now differ only in where the page's options come from.
- **`--json refresh` starts no copy:** without saved data and a page the video fails, with `--json add` named (`refresh:given` downloaded it).
- **What YouTube did not have is asked for again by `--json refresh` when the command names it**, e.g. subtitles the author added since: `--json refresh --transcript plain:pl.author`. Before, nothing but `--transcript ovr` asked. `--json add` still does not; it names the command that does, and now treats an extra audio track the same way (`--video audio:ko` asked YouTube for the list of formats in every run, though `--json show` said `not asked for again`).
- **A kind after a language code means that kind alone, in the original's language too:** `plain:en.author` of a video whose transcript is YouTube's automatic one is left out, and the console and the *Transcript* row say `not available (the original is English, auto-generated)`. Before, the automatic one was shown in its place.
- **A video without saved data, or without the page whose options are needed, fails when the command names it and is passed over when a pattern, a list file or a playlist brings it**, with `--json add`, `refresh` and `use` alike: `Skipped (without saved data): …`, `Skipped (without a page): …`, counted in the last line (`--json show` only counts it). Before, it depended on the parameter: `yt2html "*" --json use` ended with `FAILED` for data without a page, `--json add` skipped a page without data also when it was named.
- **`--json add --video` describes the files next to the page that the saved data do not know**, such as an audio track downloaded without `--json`: the page gets its switch and the *Video file* row, nothing is downloaded and YouTube is not asked. Before, this happened only when the page was made again for another reason, and the hint after `--video` named `--json add` alone, which did nothing. The hints now give the command that works.
- **`Nothing to add to the saved data`** in place of `Nothing missing in the saved data`, and when the command names comments or info cards the data do not hold, the console says that `--json refresh` gets them: `The saved data have 200 of 959 comments; --json refresh --page comments:all gets the rest.`
- **`--page ovr` without `--json` says that the saved data next to the page stay as they were**, so that `--json use` would bring the old page back.
- **The hints of `--json show` are shorter**, since `--json add` keeps the page: they name only a version the page was not asked for.
- **A comment whose replies YouTube did not send says on which day, when the page has replies that came before:** `1 reply · replies not received on 31.12.2026` (before: `1 reply · replies not received`, which read as a contradiction). Without earlier replies it stays `replies not received`.
- **After a refused translation `--json add` at a copy that is there only says to try again later.** Before, it said that the page is made without the translation, also when the page stayed as it was.
- **`--json show` writes the numbers of comments as the page does:** `1 189 of 1 177` (before: `1189 of 1 177`).

### Fixed

- **`--json refresh` no longer stops at a video whose comments were interrupted (`Ctrl+C`) in an earlier run.** It asked for no comments, but ended the run there, so the videos after it were not refreshed.
- **No more note about comment avatars the existing page did not have.** A page made with `avatars:no` holds the channel's own avatar; when the channel had commented too, a page of more than 500 comments made again by default said that it was made `without the comment avatars the existing page had`.

## [0.18.1] - 2026-12-31

### Added

- **`--json add:kept`** adds what the pages themselves ask for and their data lack: it takes `--page` and `--transcript` from each page, as `--json use` does, fetches what is missing (mostly translations YouTube refused before) and makes the page again as it was made. When nothing is missing, YouTube is not asked and the page stays. So `yt2html "*" --json add:kept` completes the copies of a folder; `--video` may go with it. `--json add` alone works as before, with the options of the command (`add:given`).

### Changed

- **`--json use` and `--json refresh` alone now make each page as it was made**, with the `--page` and `--transcript` the page keeps (what `use:kept` and `refresh:kept` did; both still mean the same). So `yt2html "*" --json use` makes a folder again, e.g. with a new version of yt2html, and `yt2html "*" --json refresh` refreshes the top of its pages (counts, title, description) without asking about the comments or the transcript. The options of the command now need `use:given` or `refresh:given`: `yt2html ID --json use:given --transcript plain,dual:pl`, and `--json refresh:given` to refresh the comments too; `--video` and `--olang` go with `refresh:given`. `--json use` or `--json refresh` with `--page` or `--transcript` is an error that says so, and a video without a page fails with `no existing page to take --page and --transcript from; give them with --json use:given`. The hints of the console give the new forms.
- **A pattern passes over everything that is not a video's file**, with `--json use`, `add`, `refresh` and `show`: besides the `.html` files it passed over before, any other file without a video's id in its name (`Skipped (not a video's file: no [VIDEO_ID] in its name): list.txt`) and a folder (`Skipped (a folder, not a video's file): more`). So `"*"` can name all the files of a folder. Named as it is, such a file fails with that reason (before: `no such file`, though it was there).
- **The program is a package** (inside the program: the folder `yt2html/` with modules, in place of the files `yt2html*.py`; the CSS and the scripts of the pages are files of their own in it). The installed command and the pages it makes are as before. In the source folder the program runs with `uv run yt2html` (no longer `uv run yt2html.py`).

## [0.18.0] - 2026-12-30

### Changed

- **The players of a video's page and of an index are one piece of code** (inside the program: the module `yt2html_player.py`, with one script core that both players build on). They look and work as before. Pages and indexes made from now on carry the new script, about 2 kilobytes more; those made before keep their own and work as they did.

## [0.17.5] - 2026-12-30

### Changed

- **`"*.html"` in a folder with an index no longer fails on it.** With `--json use`, `add`, `refresh` and `show`, an `.html` file matched by a pattern that is not a video's page is passed over with a line and is no failure: an index made by yt2html, whatever its name (`Skipped (an index, not a video's page): index.html`), and any other without a video's id in its name. Named as it is, such a file fails with that reason; before, `--json add` and `--json refresh` read it as saved data (`Expecting value: line 1 column 1 (char 0)`) and `--json use` said `no such file`.
- **`--json merge` leaves the data as they are when a file was merged before and has not changed** (the same lines from a file of the same name, a translation or corrections): its day and the history of the data stay, and the console says `The same as the own translation into 'pl' added on 29.11.2026; the saved data stay as they are.` A pattern such as `"*.own.srt"` can so name all the files of a video every time. After several files the summary counts files: `Done: 1 merged, 2 unchanged, 0 failed.` (before: `… saved, 0 skipped (page exists) …`).
- **A page made again with `--json use:kept` or `--json refresh:kept` keeps `srt` among its options** and in *Command*; the SRT files are still not written by these two. Before, `srt` was dropped from the page for good, so the `to try again` commands of `--json show` no longer asked for the files.
- **`--json add` with nothing missing gives the whole command that makes the page with its options:** `… the page stays as it is: … (to make it again with these options: yt2html ID --json use --transcript plain,dual:pl)`. Before, `(--json use makes it again from the data)`, which alone leaves the transcript out.

### Fixed

- **`--json merge` without `--transcript` no longer says how to show a translation or corrections the page already shows** (a page made from the data as they are now, the translation in one of its sections): the command would make the same page.
- **`--json show` gives each `to try again` command once.** A page that already had both of two refused translations got the same command twice.
- **After a refused translation, `--json add` no longer advises a kind of subtitles the command itself names** (`To show them, name the kind: plain:de.auto-generated` beside `timed:de.auto-generated`), as a first download already did not.

## [0.17.4] - 2026-12-29

### Changed

- **The third row of a video's player stands in the columns of the rows above:** *Follow*, *Chapters* and *Subtitles* are as wide as play/pause, each language as one button, so with two languages the row ends with the others.
- **The player's panel on the side is never narrower than its rows of buttons** (505 pixels), so in both players they stay in one line also in windows narrower than about 1260 pixels, down to the 900 pixels where the panel moves to the top.

## [0.17.3] - 2026-12-29

### Added

- **Full screen in both players:** `F` or a double click on the picture shows only the video, without buttons; the keys keep working, `Esc` or `F` goes back. On a video's page, with *Subtitles* on, the sentence and its translation stand at the bottom of the picture.
- **↻ next sentence** on a video's page, beside play/pause (`Shift`+`D`): the start of the next sentence, however far, so a pause or music between them is skipped; after the last one, or without a transcript, 5 seconds forward.
- **3-second steps in both players:** `Shift`+`←` / `Shift`+`→`, and `Shift`+click on `−10 s` / `+10 s`, whose labels read `−3 s` / `+3 s` while `Shift` is held; no new buttons.

### Changed

- **The buttons of a video's player stand in columns, as in the index's player:** every button 50 pixels wide, play/pause two buttons wide, so the first row and the speeds end together; the audio tracks too, the original first and as wide as the others.
- **↺ goes to the previous sentence within the first half second of the current one** (it was a second), counted in your time, whatever the speed, so a click soon after a sentence begins repeats it.
- **Repeat sentence is `Shift`+`S`** on a video's page (it was `Shift`+`←`, which now goes 3 seconds back).
- **A `.fixed` version without `--json` is an error before anything is downloaded**, as a `.own` one is: your corrections are only in the saved data, so the page could never show them. Either side of a `dual` pair counts, for `.own` too (`dual:pl.own+de` was let through).

## [0.17.2] - 2026-12-29

### Added

- **`--json use:kept` makes pages again as they were**, each with the `--page` and `--transcript` it was made with, which the page keeps: `yt2html "*.html" --json use:kept` makes a folder again with a new version of yt2html, every page with its own sections. `srt` is left out (the SRT files are not written again), a page made with the defaults gets the defaults of this version, a video without a page fails, and `--page` or `--transcript` cannot go with it. `--json use` is `use:given`, the options of the command, as before. The hints that make a page again as it is (`--json show` for a page older than its data, `--json merge` of corrections) give `--json use:kept`.
- **`--json refresh:kept` refreshes only the top of pages**: the counts and tiles, title, description, state, timestamp lists, thumbnail and cover and the extras of the video page, without asking anything about the comments or the transcript, each page made with the `--page` and `--transcript` it was made with: `yt2html "*.html" --json refresh:kept` refreshes a folder in a few requests a video. `--json refresh` is `refresh:given`, as before.
- **`--page ovr` without saved data says that the video files lose their description:** what `--video` downloaded is described only in the page then, so the page made again has no switches for extra audio tracks and no details of the file; the console names the files and says that `--video` with the same parameters describes them again.
- **Replies YouTube does not send are marked:** when YouTube answers the request for a thread's replies with none, also when asked again, the comment says `replies not received` below it, the *Comments* row of *About this copy* and `--json show` count such threads, and the console says so at the download. The mark is the last download's.

### Changed

- **`--json refresh` keeps what the video page shows now besides the counts:** the extras below the description (AI-generated summary, *People mentioned*, the podcast), the license, the channel's avatar and the info cards, which it read anyway; before, they stayed as on the day of the download.
- **Two videos refused in a row because YouTube asks to confirm you're not a bot stop the run**, as a lost connection does, since the next ones would be refused too; the console says so with the advice (`--cookies BROWSER`, or with cookies only to try later). With `--index` the index is still made, the videos not done standing in it as *not downloaded*.

### Fixed

- **`--json refresh` no longer marks replies as no longer on YouTube** when YouTube sent their thread empty: their absence proves nothing.
- **The *On YouTube* row says `broadcast live`** for a video broadcast live, without "or a premiere": YouTube gives a premiere as not broadcast live, so it never had these words.
- **An age-restricted video that cannot be embedded, downloaded without sign-in, no longer says it has no captions:** the note reads `YouTube sent no captions for this age-restricted video without sign-in` with the advice `--cookies BROWSER`, and it is asked for again, so `--json add --transcript --cookies firefox` adds the transcript without downloading everything anew.

## [0.17.1] - 2026-12-28

### Changed

- **Up to 5,000 comments by default** (1,000 before), **with their authors' avatars only when the page shows at most 500**, replies counted, and letters with more. `--page avatars:yes` or `avatars:no` decides it on purpose, and `--page comments:N` sets the limit as before. A page made again by default that has more than 500 comments, after a refresh say, loses the avatars it had; the console says so, and `avatars:yes` keeps them.
- **The *Command* row always names `comments` and `avatars`**, also as defaults (`--page comments:500,avatars:yes` for a page made by default with up to 500 comments, `comments:5000,avatars:no` with more; a limit given with `comments:N` as it was given; `comments:1000,avatars:yes` for data downloaded before), so that a later change of the defaults does not change what the command makes. The saved data note whether the limit was given (`yt2html_max_comments_given`).
- **A list file in UTF-16 is named in the error** (`is UTF-16 text; save it as UTF-8`, or `looks like UTF-16 text without a byte order mark` when it has none), in place of the general `is not UTF-8 text`; such a file is still not read.
- **Language codes with more parts** (`zh-Hant-TW`) are taken by `--transcript`, `--olang`, `--video audio:` and in the names of SRT files, as list files took them already.
- **`--video formats` lists the formats**, in place of the option `--video-formats`, which is no longer known: the listing is a parameter of `--video`, as `--json show` is one of `--json`. It goes alone; nothing is downloaded and no page is made, as before.

### Fixed

- **The command `--json merge` gives without `--transcript` keeps the page:** it shows the translation (or the corrections) with the `--page` and the versions of the page that is there, as the hints of `--json show` do, so that following it takes nothing away from the page; before, it gave `--transcript plain,dual:pl` (for corrections a bare `--transcript`) whatever the page showed.

## [0.17.0] - 2026-12-27

### Changed

- **`--json use` makes the page from the saved data alone**, in place of `--page load`: what one does with the saved data is said by `--json`, and `--page` shapes the page (`--json use --page cards:no --transcript plain`). `--page load` is now an error that lists the parameters `--page` takes; `--page ovr` with `--json use` is an error too. The hints of the program give the new commands.

### Added

- **`--json merge` with `--transcript` also makes the page** from the merged data, as `--json use` makes it, so a translation of your own is merged and shown in one command (`yt2html --json merge "Title [id].pl.own.srt" --transcript plain,dual:pl`). Several files of one video are all merged first, then its page is made once. `--page` shapes that page; without `--transcript` it is an error, and the merge alone makes no page, as before.

## [0.16.10] - 2026-12-26

### Changed

- **The index numbers chapters among chapters and videos among videos** at each level: a chapter's first subchapter is 1, also after videos (it was numbered after them, e.g. 4 after three videos).

## [0.16.9] - 2026-12-26

### Added

- **`!order: oldest` or `newest` in a list file sorts the videos of each chapter by their publication date** (the date the row shows: its `= !date:` or the page's). Notes go with their video; chapters, their notes and playlists stay where they are, and a playlist keeps its own order. Videos without a date come last in their chapter. The default, `!order: list`, keeps the order of the file.

## [0.16.8] - 2026-12-24

### Changed

- **The wait before a machine translation is a random 10 to 30 seconds** (was 50 to 70).

### Fixed

- **`--json add` with nothing missing in the saved data no longer asks YouTube for the list of formats** when the video and every audio track asked for are already next to the page; it asked for each video and paused before the next one.

## [0.16.7] - 2026-12-24

### Changed

- **The index player's speed buttons are as wide as the buttons above them,** so each speed stands under a button (they stay lower, with the smaller type). The video page's player is unchanged.

## [0.16.6] - 2026-12-23

### Added

- **Times in a video's note in a list file play the video from there:** `> Loops from 3:15, ((12:40–15:05 discussion))` after a video makes `3:15`, `12:40` and `15:05` links (times as on YouTube, within the video's duration). A click plays the video's file in the index's player from that moment; without a file in the folder the link opens the video on YouTube at that second. A backslash keeps a time as text: `\12:30`. A range of two such times is written one way, the program's own: `0:00-37:11`, `0:00 - 37:11` and `0:00 – 37:11` all show as `0:00–37:11`. Notes of chapters, playlists and the list, and subtitles, are unchanged. Make the index again (`--index-only`) for the links.

### Changed

- **When YouTube sends no video or audio formats, the page says why in YouTube's own words:** `YouTube sent no video or audio formats on 14.12.2026 with the message: Video unavailable. It was blocked due to the claimed content by SME.`, the same sentence in the *Video formats* section, the *Video file* row of *About this copy* and `--json show`; in the console `Video skipped, YouTube sent no video or audio formats with the message: …`. The reason is kept in the saved data with the day while they have no formats (`yt2html_no_formats`). Without YouTube's words: `… without a message. This usually passes, so make the page again later.` Before, the page guessed that YouTube sends none for a while, even for a video blocked by a rights holder.

## [0.16.5] - 2026-12-20

### Changed

- **`--json refresh` says when YouTube shows another thumbnail or cover** than the page had (a channel can change the picture under the same address): `Thumbnail changed on YouTube since the existing page; the page shows the new one (the one before is not kept).` The same picture: nothing is said.
- **Invisible characters:** in the list file, a line or paragraph separator (U+2028, U+2029) inside a `>` note starts a new paragraph and elsewhere is a space, and a zero-width space (U+200B) is left out; on the video pages, a line or paragraph separator in the description, the comments and the AI summary shows as a new line, as in the index. The saved data keep YouTube's text as it came.
- **Each run recorded in the saved data (`yt2html_updates`) has its moment in neutral form too:** `timestamp`, seconds since 1970 in UTC like yt-dlp's `epoch`, beside the computer's own `date` and `time`, which have no time zone. Nothing on the page changes; older entries stay as they are.
- **The folded *About this copy* line names the version of yt2html that built the page:** `About this copy · Snapshot 19.12.2026 · made with yt2html 0.16.4`, so the version shows without opening the block. A page made before gets it at its next rebuild (`--page load`).

### Fixed

- **A file server YouTube names that does not exist no longer stops the run as if the computer were offline:** when the name of the server of a video or audio file does not resolve while `www.youtube.com` does, that file fails (`Video FAILED: YouTube's file server … was not found …`, noted like any failed file) and the run goes on with the next files and videos.
- **The reason of a failed download is no longer empty on a console with colours:** `FAILED: … (ERROR: )` now gives yt-dlp's words.

## [0.16.4] - 2026-12-19

### Changed

- **Every transcript section's title ends with its version, `plain` or `timestamps`:** `English, auto-generated, plain`, `German, auto-generated, timestamps`; `dual` stays `A + B`. Before, `with timestamps` came only beside `plain` of the same transcript, so in the table of contents `English, auto-generated` was the plain one and `German, auto-generated` a timed one.
- **A title without `fixed` is always the text as YouTube gives it:** YouTube's text beside your corrections is `English, auto-generated` (before `…, as on YouTube`), and the *Transcript* row names the corrected original `Original: English, auto-generated, fixed (25.11.2026, …)` (before `fixed 25.11.2026` in the brackets).

## [0.16.3] - 2026-12-18

### Changed

- **The *Comments* tile shows YouTube's exact count** (`2 163`, before `2K`): the program reads it from the header of the comment section, with one request of its own in yt-dlp's session, at every download and `--json refresh`, also with `--page comments:no`, so it is of the same moment as the views and likes. When it cannot be read (comments turned off, a refused request), the short form of the video page stays, as before. The *Comments* row of *About this copy* and the index use the same number.

## [0.16.2] - 2026-12-17

### Added

- **Each page keeps what shaped it:** an invisible `yt2html:options` tag in its head with `--transcript` and `--page` as given, the transcript sections the page shows (each source with its kind), and the original (`--olang`, uncertain, its transcript, your corrections' date). It is a snapshot of the moment the page was made, in the words of the options. The metadata version is now 3.

### Changed

- **The hints of `--json show` keep the page as it is:** the command that asks again for a refused translation or audio track, and the one that makes the page from changed data, give the page's own `--transcript` and `--page` (the refused version added), so the page keeps its sections. Before, `--json add --transcript plain,dual:de.translated` made a page of just those two. Pages made before 0.16.2 get the hints as before.

## [0.16.1] - 2026-12-17

### Changed

- **The *Command* row of *About this copy* makes the page as it is, not as it was asked for:** a transcript version the page does not show is left out (a translation YouTube refused, captions not in the data; the *Transcript* row still says why), and a `dual` the page shows as `timed` (one side not there, lines that differ, the same source on both sides) is written as that `timed`. A refused translation is no longer asked again by the *Command*; `--json show` still gives the command that asks for it.

### Fixed

- **The *Command* row no longer says `--transcript srt` (or `toc`) when no version of the page is left in it:** alone, the parameter would mean the original. Now `--transcript` is left out, as without them.

## [0.16.0] - 2026-12-16

### Added

- **`--transcript toc`: a table of contents of the transcript sections.** Under each *Transcript* heading the titles of all sections, separated by middle dots, the others links to their sections, the section's own bold; on a phone one title per line. With one section its title stays beside the heading. It changes only the page (`--page load --transcript "…,toc"` adds it to a saved copy), and the *Command* row keeps it. With the player open on a narrow screen a section reached from the list starts below the player.

### Changed

- **The *Transcript* row of *About this copy* lists the transcripts the page is made of, each once,** not its sections, which the page shows: `Original: English, by the author (srt, ×3); Polish, auto-translated (srt, ×1); German, auto-translated: not available (HTTP 429, 16.12.2026)`. The original comes first, as the reference of the others (`Original (uncertain)`, `Original (set in the command)`, `not shown` when no section shows it); in brackets `fixed DATE` (your corrections), `srt` (its SRT file is next to the page, whoever made it, also the `.own.srt` of your translation) and `×N`, the number of sections showing it. A transcript asked for and not there: `not available (why)`, an HTTP error by its code alone; one of a `dual` whose lines differ from the other side: `not shown (lines differ from the original)`. Before, the row listed every section, the notes of resolving them, what was not available (often twice) and the SRT files apart; the console keeps its notes of resolving.
- **Each transcript section's grey note is its title, in the words of the *Transcript* row:** the original by the author says so (`English, by the author`, before `English`), your corrections are `fixed` (before `with own corrections`), YouTube's text beside them `as on YouTube` (before named like the original), the two sides of `dual` are joined with `+` (`English, auto-generated + Polish, auto-translated`, before a dot), and `timed` adds `with timestamps` only when `plain` of the same transcript is on the page (before whenever another `plain` or `timed` was). A translation the data do not name shows the name of its language, not its code. The console errors of `--json merge` name the transcript the same way.

## [0.15.10] - 2026-12-16

### Added

- **`--cookies` that signs in to nothing** (a profile not signed in to YouTube) is noted in the console: `Note: the browser's cookies have no YouTube sign-in; downloaded as a visitor.`

### Changed

- **The *Command* row no longer writes `--cookies BROWSER`:** a sign-in belongs to a browser on one computer, not to the copy, and the command reads the same anywhere. Instead the *Downloaded* row says `(signed in)` after the programs, only when the cookies did sign in to YouTube (yt-dlp's check of the session's cookies after its requests); without `--cookies`, or with cookies of a profile not signed in to YouTube, it says nothing. The saved data keep only that (`signed_in`), no longer the browser's name. Pages of older data: no `--cookies` in *Command*, no `(signed in)`.

## [0.15.9] - 2026-12-16

### Added

- **`--json show:full` lists the video formats of the saved data:** a *Formats* part, `as on YouTube on 05.11.2026 (saved data):` with the lines of `--video-formats` (qualities with their sizes, audio tracks, subtitles) as YouTube offered them the day the data got them (the download, or the last `--video`).

### Fixed

- **The *Comments* row of *About this copy* writes its counts as the rest of the page:** `1 200 threads, 1 100 replies` (before: `1200 threads, 1100 replies`).

## [0.15.8] - 2026-12-16

### Added

- **A comment that did not come in the last `--json refresh`** (left out by `--page comments:N`, or no longer on YouTube) **says which day its time counts from:** `3 days ago (relative to 15.11.2026)`, the time it first came with and that day. Before, it showed the time of that day under the note's later day, so `5 days ago` could be a month earlier than it looked.
- **Each saved comment keeps the time it first came with** (`yt2html_time`: YouTube's text, its day, the estimate) and the last day it came. A refresh no longer loses the exact estimate: `3 days ago` becomes `1 year ago` on YouTube, but the tooltip and the order keep the first date. Saved data get it at their next `--json refresh`, counted from the day of their comments.

### Changed

- **A version in another language without a kind (`plain:pl`, `timed:pl`) is a translation only,** as `dual:pl`: your own, else YouTube's. When YouTube refuses its translation, the author's subtitles or a dub's no longer take its place (they gave other words than asked for, and *About this copy* did not say so); the version is left out with its note, and the console names the subtitles of their own the video has in that language with the kind that shows them (`To show them, name the kind: plain:pl.author.`). Saved data that have them from before: the console says so at each page build. `plain:pl.author` and `timed:pl.auto-generated` work as before.

### Fixed

- **A refresh with a limit that brought only new comments** (`--json refresh --page comments:100` with 100 new ones) put them after the saved ones, so the page narrowed to the limit kept showing the old ones; the new ones now come first, threads whole.
- **`1 thread, 1 reply`** in the note above the comments (before: `1 threads`, `1 replies`).

## [0.15.7] - 2026-12-15

### Changed

- **A translation is asked for 50 to 70 seconds after the video's data** (before: 70 to 100), and as long after the one before it; the console says `Waiting 52 s (real 36 s)`: the gap YouTube sees, then how long the program still waits (also `real 0 s`), to see whether a translation comes below 60 seconds.
- **The summary of `--json show` counts each quality on its own:** `video in 53 (720p 30 fps: 48; 720p 12 fps: 1; 480p 15 fps: 1; 2 not described)` (before: `720p, 30 fps 48, 720p, 12 fps 1, …`).
- **Saved comments no longer keep `author_url`** (the commenter's handle as an address, which YouTube sends only without cookies): the page links a commenter by the channel's id, as before, and the handle stays as the name. Saved data lose it at their next write.

### Fixed

- **A connection lost while subtitles or a translation were downloaded** stops the run at once with `FAILED: no connection to YouTube (…)` also when the error says only that the connection was reset (before: first the note of a translation left out, then the stop), with the system's words in one pair of brackets.
- **`Downloading 1 avatar...`, `1 image (people, podcast, cards) from the existing page.`** (before: `1 avatars`, `1 images`).

## [0.15.6] - 2026-12-13

### Added

- **`!banner: Banner.jpg` in a list file:** an image of your own above the index's title, like a channel's banner (a file in the output folder, embedded in the index); rounded corners with `!layout: cards`, square otherwise. A file not there or no image is a note, and the index is made without it.

## [0.15.5] - 2026-12-13

### Added

- **Any two versions side by side:** `--transcript dual:LEFT+RIGHT`, e.g. `dual:de+pl` (two translations), `dual:pl.own+pl.translated` (your own beside YouTube's), `dual:en.auto-generated+en.fixed` (YouTube's text beside your corrections), `dual:de.author+pl`. Whether they fit is told by the data: the same lines at the same moments, else the left one as `timed`, with a note; one side missing, the other as `timed`; both the same, `timed`. `dual:CODE` is the original beside CODE. Swapped sides are another card.
- **`.fixed`** names the original with your own corrections; the original's own kind (`timed:en.auto-generated`) now names YouTube's text when the data have corrections, so the page can show it beside them or instead.
- **Videos made together by several channels** (YouTube's *Collaborations*): each channel is shown under the video as one alone, with its avatar, name, badge and subscribers, side by side; saved data keep them in `yt2html_collaborators`. Copies saved before get them at their next `--json refresh`.
- **The channel's avatar at full size:** the page keeps it also at the size it was uploaded (e.g. 1254×1254), and a click on the avatar under the video opens it in a new tab; it is shown small as before. A page made again takes it from the old page; pages made before get it at their next rebuild (one image more to download).

### Changed

- **A version that is not there no longer brings the original in its place:** when none of the versions asked for is in the data, the page has no transcript (before: the original as `plain`, `the original shown instead`); `dual:pl` whose translation YouTube refused shows the original as `timed`, with a note, since `dual:pl` is the original beside Polish.
- **The *Command* row keeps what YouTube gives of a dual with your work on one side:** the other side as `timed` (`dual:pl.own+pl.translated` → `timed:pl.translated`), your corrections as YouTube's text (`dual:en.auto-generated+en.fixed` → `timed`); a version that comes out twice is written once.
- **The *Transcript* row names every dual the same way:** `dual of the original and Polish (own translation)` (before: `dual with Polish (own translation)`), `dual of German (auto-translated) and Polish (own translation)`.
- **`dual:pl.author` is no longer an error:** a side may be any version; whether its lines fit the original's is told by the data.
- **`--transcript` errors only for what the words show;** everything that depends on the data is a note.
- **`--olang` no longer refuses a version in the language it sets:** `dual:pl` or `plain,plain:pl` with `--olang pl` were errors before anything was read; now, as without `--olang`, the page shows `dual:pl` as `timed` and the same version once, with the usual note (`Transcript: dual:pl: the original is Polish; shown as timed.`). With saved data whose transcript is still in another language (until `--transcript ovr`), `dual:pl` is its translation into Polish, which the error refused.
- **The page says what each column of a transcript holds** (`data-columns`, in place of `data-lang` and `data-own`), and the player takes the lines under the video and the language buttons from it; nothing changes on the page as it is (a step before pairs in `dual`). Pages made before keep working as they are.
- **`--json show` folds the runs in `Data`** as the *Downloaded* row of the page does (`updated or refreshed 15× (29.11–08.12.2026), last 08.12.2026 01:05`), instead of a line for each run; `--json show:full` still lists each run, now with its time (`updated 29.11.2026 19:42 (own translation pl)`).

### Fixed

- **The owner of a video made together** had the wrong subscriber count (161 instead of 161K: yt-dlp reads it from the words for screen readers), no avatar (a letter) and no ✓; they now come from the page's list of the channels.
- **A refusal repeated no longer makes the page again:** a translation YouTube refuses again for the same reason keeps the day of its first refusal (as the notes of images, comments and `--video` did), so `--json add` leaves the data and the page as they are, with `Nothing new for the saved data; the page stays as it is: …`; before, each refusal dated the note anew and the page was made again for that date alone. A note with another reason gets the new day.
- **No second page after `Video skipped (file exists)`:** when `--video` downloads nothing and finds the files as the saved data describe them, the page made in that run is not made again, and the day of the run that downloaded them stays.
- **The files of one video given together count once with `--page load` and `--json show`:** `yt2html * --json show` in a video's folder showed the same block for each of its files (data, page, video, tracks, SRT files: 21 blocks and `21 videos` for one video), and `--page load` made its page as many times. Files leading to the same saved data are now one source (`Ignored 20 duplicate files given on the command line.`), and the files of a video without saved data give one `FAILED`. `--json merge` still merges every SRT file given.

## [0.15.4] - 2026-12-07

### Removed

- **Reading saved data and pages of older versions.** The code that brought them to today's form is gone: saved data of 0.13.1 and before (yt-dlp's data whole; the transcript's `missing` and `yt2html_transcript_missing`; a transcript or info cards saved as `null`; `yt2html_watch_page`; comments without their note; translations of one's own kept among YouTube's) are no longer read correctly, a page without `yt2html:data` no longer counts as made from its saved data (`--json add` and `--json show` say it was not), and `--json show` no longer says `unknown` for the images of a page made by 0.13.0 or before. Data and pages written by `--json refresh`, `--json add` that added something, or `--json merge` since 0.13.2 have today's form.
- **The records of the old `--video sub:` (before 0.11.0).** Subtitle files recorded in `yt2html_video` are no longer shown (the *Video file* row, `downloaded:` in the line on machine translation, `subtitle files` in `--json show`), and `sub:` and `again` in the saved `--video` parameters are no longer left out of the *Command* row. The SRT files themselves are not touched.

### Changed

- **A page skipped with `--transcript srt` names the cheapest way first:** `SRT files are made with the page (--page load with saved data, --json add, or --page ovr)`; `--page load` asks YouTube nothing, and it was not named before. It is said also when the address did not show the video's id.
- **The *Downloaded* row folds the runs:** the runs of `--json add`, `refresh` and `merge` within 180 days of the first one of a period are one entry with their number, days and the last one, `updated or refreshed 13× (29.11–03.12.2026), last 03.12.2026 04:07`, instead of one entry each; a period of one run is shown as before, and `no longer on YouTube` and `downloaded again` stand on their own. The saved data keep every run, and `--json show` still lists them one by one. `--page load` shows the new row on pages made before.
- **One command is one run for a video:** `--json merge` with several files of one video records them in one run (before, one run each, at the same minute).
- **The guides group the `--page` parameters:** `ovr` and `load` say how the run makes the page, the others what the page holds. *About this copy* in the full guide says that the *Command* row leaves out the versions showing a translation of your own.
- **`--transcript ovr` replaces your own translations and corrections too.** It downloads the transcript again from YouTube, so your own versions are dropped even when they still fit, and YouTube's are fetched for the versions asked for (before, `dual:pl,ovr` dropped a Polish translation of yours that no longer fitted and fetched nothing in its place). One line names them and says which fit the new transcript; `--json merge` brings them back.
- **`--page load` with a version the data lack and never noted no longer fails the video:** the page is made without it, with `Note: no dual:de in the saved data; the page is made without it.`, and the *Transcript* row says `not available: dual:de (not in the saved data)`, as for a version noted only under its language (`plain:pl.author` with the Polish translation refused), which showed no reason or the translation's.
- **A page whose only versions are not available shows the original** as `plain`, with its usual note, and the *Transcript* row adds `the original shown instead` (before, the page had no transcript, though its SRT file and the player's subtitles had one).
- **A page with `dual` no longer holds a hidden copy of the original:** the player takes the original from the dual's first column, so the page is smaller.
- **`--page load` takes the video's address too**, as `--json add` does (`yt2html "https://youtu.be/ID" --page load`); before, the `?` of an address made it a file pattern without matches.
- **An address copied without `https://`** (`youtu.be/ID`, `www.youtube.com/watch?v=ID`) works in the command as it does in a list file; it was taken for a file in another folder.

### Fixed

- **`--json add --video` with nothing missing in the saved data** chose the video's sound without them: the original language set with `--olang` (and the original track the page knew) was left out, so the file could get YouTube's default, a dub.
- **On Linux and macOS:** `--video ovr` over `Title [id].MP4` (or `.M4A`) left the old file beside a new `.mp4` and recorded the old size; the new file now takes the name that was there. A page ending in `.HTML` is found for a video a playlist no longer has, so it stays in the index.
- **Notes in a list file:** a bare address keeps its `*` and `_` (`https://x.org/_a_` got italics inside it), and emphasis that crosses another one (`**a *b** c*`) stays as written instead of making broken HTML.
- **The guides:** on Linux and macOS a colon in a title also becomes `：` in file names (they said it stays `:`), and the summary of `--json show` lists qualities from the highest.
- **The `--json show` hints work where they are given:** with `-o` they have it (`yt2html ID -o "C:\Videos" --json add …`), so the command does not download everything again in the current folder, and an id starting with `-` is given as the video's address.
- **`.\Name` (what Tab gives in PowerShell) and `./Name` are in the current folder:** with `-o` another folder, such a name was looked for in that folder; now it is the usual `not in the output folder` error.
- **`--json merge` and `--video-formats` without files or videos say what to give**, not `--index FILE`, which neither takes.
- **Line numbers in list file errors match the editor** when a note holds an invisible line separator (U+2028 and the like).
- **`--json show --index` gives a playlist's note once** when the list names the playlist twice.
- **`timed:en.auto-generated` of a video whose transcript is the author's captions** shows those with a note (`the original is English (author); shown as timed`), as `dual:en` of it does; it showed them without a word.
- **The *Transcript* row no longer gives a translation's reason for subtitles of their own:** `plain:pl.author` missing, with the Polish translation refused, said `YouTube refused …`.
- **`--json refresh --page comments:N` keeps the wider comment limit in the saved data:** a smaller N adds the newest comments and keeps the rest, and the page shows N of them, but the data said `limited to N` with hundreds.
- **Videos no longer fail on odd texts and images from YouTube:** an image address without its scheme (`//yt3.ggpht.com/…`) is downloaded with `https:` (one that cannot be opened is a missing image, not a failed video), and half of a surrogate pair in a text becomes `�` in the page, the data and the SRT files.
- **`--json show` and `--page load` on a `.json` file that holds `null` or a list** say it is no saved data of yt2html (`FAILED: …`) instead of a traceback.
- **Links in texts:** an address ends at `”`, `»`, `」` and the full-width full stop and comma (they were taken into it), `@...` is no longer a link to a channel, and links of the AI summary and *People mentioned* that YouTube gives as `/t/terms` or `//…` are full addresses (they opened a file on the computer).
- **List files:** `YouTube.Rewind.2018.mp4` is a file name, not an address; a file of your own whose name has eleven characters in square brackets (`Tatry [1080p_60fps].mp4`) is no longer taken for a YouTube video when it lies in the folder and no page or saved data there has that id; a fragmented MP4 of your own shows its length (it showed `0:00`), or none when the file does not tell it.
- **`--json refresh` keeps the chapters YouTube no longer shows.** It took the timestamp lists of the day as they were, so chapters YouTube stopped showing (as it did for one video in November 2026 with an unchanged description) or that the author changed were lost for good. Now the earlier lists stay in the saved data with the day, as the earlier title and description do, also when `--page ovr --json add` starts again; the page shows YouTube's lists of the day, the *Markers* row names the earlier ones (`none; earlier, kept in the saved data: chapters (12) until 07.12.2026`), `--json show` too, and the console says when they changed.
- **`--video` at a page left as it is says what the saved data lose:** without `--json`, which YouTube formats the files came from is not kept, and a later `--json add` can record them only as found next to the page; the warning says so and how to keep it (`--json add` with `--video`, or downloading them again with `ovr`). Without saved data it no longer suggests `--json add`, which has nothing to add to.
- **"Sign in to confirm you're not a bot" is named.** When YouTube asks this, yt-dlp only warns, and the program went on as if YouTube had sent nothing for a while: `--video-formats` said `no video or audio formats in the data: YouTube sometimes sends none for a while; try again later`. Now it says `YouTube asked to confirm you're not a bot; try later or with --cookies BROWSER` (with `--cookies` given: `even with your browser's cookies; try later`), and fetching a video's data for a page or for `--json add` adds a note with the same advice.
- **No `.part` file is left behind** when writing a page, saved data, an SRT file or an index fails or is interrupted.
- **An extra audio track found next to the page** without a role (`audio:pl`) is chosen in the same order as from YouTube's list (dubbed, then auto-dubbed, then other kinds), not by the file's name; only the name in `Audio skipped (file exists)` changes.

## [0.15.3] - 2026-12-06

### Added

- **A subtitle in the list file:** a second `=` line with text, after the title, is a subtitle for the video or file below (not for a playlist), shown under the title, in its column, in a note's type and with a note's formatting, above the small line; for example the title in another language. In `cards` a row with one line of title, subtitle and line stays as tall as its thumbnail. Before, a second `=` title was an error; now a third is.

### Fixed

- **Follow reaches every transcript also while a dub plays.** Turned on during a dub with its own subtitles, *Follow* started with the dub's transcript, turned off after the last one and started with the dub's again, so the transcripts before it could not be reached while the dub played. Now it starts with the dub's transcript once after each switch of the audio; after the last one it starts with the first, as on the original audio (2, 3, off, 1, 2, 3, off).

## [0.15.2] - 2026-12-01

### Changed

- **`--json keep` is now `--page load`:** the page made again only from its saved data, as they are, without YouTube. It changes only the page, so it belongs to `--page`, beside `ovr` (the page again from YouTube); the two cannot be used together, and `load` cannot be used with `--json`. `--json` keeps the parameters that change the data (`add`, `refresh`, `merge`) and `show`. `--json keep` is an error.

### Removed

- **`--video-formats` from saved data** (`--video-formats --json keep`): the formats are listed only from YouTube.

## [0.15.1] - 2026-11-30

### Changed

- **`--json fill` is now `--json add`:** it adds to the saved data what the options ask for and they lack, and for a new video all of it, so the name says what it does in both cases ("fill" says to fill something up). `fill` is an error, like `write` and `load`. Nothing else changes.

## [0.15.0] - 2026-11-30

### Changed

- **`--json` parameters named after what happens to the saved data:** `write` is now **`fill`** (the data are filled: saved with the page for a new video, given what the options ask for and they lack where they are already there) and `load` is now **`keep`** (the data are kept as they are and the page is made again from them); `refresh`, `merge` and `show` stay. The page follows the data: made again when they change (with `keep`, always), left as it is when they do not. The old names are an error. Nothing else changes: the same behaviour, the same data files.

## [0.14.1] - 2026-11-30

### Changed

- **Transcript headings:** a `dual` transcript names both columns beside *Transcript*, like the other versions (`English, auto-generated · Polish, own translation`), instead of in a row of column headings that stood apart from it; every transcript card has the same space from its heading to the first chapter title, also under the note on an uncertain original language. Pages made before need `--json load` for this.

## [0.14.0] - 2026-11-30

### Changed

- **Language buttons under the video:** a button with two translations of one language (`pl₁`, `pl₂`) goes round them and no longer turns off with a click; holding any language button for half a second turns its translation off (a button that is off stays off), and a button turned off keeps the translation shown last. Turning *Subtitles* off takes every such button back to `pl₁`; before, it stayed on the one shown last. Pages made before need `--json load` for this.

### Fixed

- **`--json show`: the command to try a refused translation again asks for it** also when the data have your own translation into that language: it gives `dual:pl.translated`, since `dual:pl` takes yours and asks YouTube for nothing.

## [0.13.5] - 2026-11-29

### Added

- **Player: a dub's own subtitles follow its audio.** While a dub plays whose speech has YouTube's automatic subtitles on the page (`--transcript timed:de.auto-generated` with `--video audio:de`), the lines under the video and ↺ go by the dub's own sentences, *Follow* moves to its transcript (also when turned on while the dub plays; back when the original plays again), and the translation buttons are greyed out, since translations follow the original's lines. The author's subtitles in another language, which follow the original, stay as they were.

### Changed

- **Video formats: the subtitles this copy holds are yellow.** In the languages table, the subtitles the transcript was made from and the subtitles of their own in the saved data, as already the downloaded video and tracks; YouTube's translations in the data in the line under it (`saved: pl`). Before, only subtitle files of the old `--video sub:` were marked.
- **Translations are asked for one at a time with a pause:** each translation waits a random 70 to 100 seconds after the one asked for before it (sent or refused, also of the previous video in a list), not only after the video's data, as YouTube refuses translations asked for too soon. Five translations take some six to eight minutes.
- **yt-dlp 2026.11.23** in `uv.lock` (the version `uv run` uses in the repository; 2026.10.26 before).
- **Player: the buttons stay put.** The extra audio tracks' switches come right after the other rows, and the lines under the video (*Subtitles*, *Chapters*) show under the last row, so turning them on no longer moves the switches.
- **Player: Follow survives a short accidental scroll.** A scroll by hand under a second that leaves the marked sentence on the screen keeps *Follow*, and half a second later the page goes back to the sentence; a longer scroll, or one that takes the sentence off the screen, ends *Follow* and the page stays where you left it.

## [0.13.4] - 2026-11-29

### Changed

- **Player: ↺ repeats the current sentence** (the one *Follow* marks and the subtitles show) instead of going to the previous one; within the sentence's first second it goes to the previous one, so quick clicks in a row still go back sentence by sentence. `Shift+←` the same; the button's hint is *Repeat sentence*.
- **README is a short guide for everyday use; the full guide is [docs/USAGE.md](docs/USAGE.md).** README keeps what the program makes, installation, the options with their common tasks, list files, the player and the basics of saved data; every parameter, message and case in detail is in the full guide, which has what README had.

## [0.13.3] - 2026-11-27

### Added

- **Who could watch the video, on the page.** An *Access* tile after *Published*, only for a video that was not plainly public: `Unlisted`, `Private`, `Members`, `Premium`, or `Sign-in` with a red `18+` in its corner for an age-restricted video. A new *On YouTube* row in *About this copy*, right after *Downloaded*, gives the video's state in one line: who could watch it, its age restriction and whether it was broadcast live (as a stream or a premiere, which yt-dlp does not tell apart), e.g. `unlisted; no age restriction; broadcast live as a stream or a premiere`. The data keep yt-dlp's `availability`, `age_limit` and `live_status` for it; `--json refresh` takes them anew and keeps the earlier state, which the row shows: `unlisted (public until 03.12.2026)`. Data saved by 0.13.2 lack them (the row says `not recorded in the saved data`); data of 0.13.1 and before still have them, so `--json write` keeps them when it writes such data anew.

### Changed

- **Every fact tile has one size** (120 px, as the narrowest was, with a smaller inner margin). A longer text (a short count from YouTube such as a localized `1,2 tys.`, a long label of the Player tile) is cut with an ellipsis instead of widening its tile. A number of a billion or more (in practice only views) is shown in a smaller type, so up to 999 999 999 999 fits whole; before, a tile with 100 million views or more grew wider.

## [0.13.2] - 2026-11-27

### Changed

- **The saved data keep what yt2html uses, with no download addresses and no IP address.** The data file held yt-dlp's data whole: every format with its download address, every caption language in six formats with theirs, request headers, the heatmap and more. The addresses expire within hours, and they held the computer's IP address, which nobody expects in an archive. Now the file is yt2html's own format with yt-dlp's names for its fields: what the program reads (the description, counts, dates, the channel, formats without addresses, the comments, the thumbnails, the chapters), the caption languages with their names, `channel_id`, `uploader_id`, `tags` and `categories`, and all of yt2html's own keys (the transcript, its translations and one's own, the timestamp lists, cards, notes, history) whole. The kind of each audio track (original, dubbed, …), which only its address carried, is kept as `yt2html_audio_kind`. A page made from the file is the same as one made from the whole data. As a safety net, an address with an IP address in it is left out wherever it is, with a note. The file is no longer one for `yt-dlp --load-info-json`; yt2html never used it so: every download takes fresh data. Saved data of 0.13.1 and before are written anew by `--json write` even when nothing is missing, without asking YouTube for the video's data, and the page with them: `Saved data of an older form: written anew without the download addresses and the fields yt2html does not use.`, so `yt2html "*.info.json" --json write` brings a whole folder to the new form.

## [0.13.1] - 2026-11-27

### Changed

- **`--json show` lists each part of a copy with its state, at three levels.** A part *Contents* replaces *Page*, *Video* and *Not saved*: the playlist, the video page, the markers, the info cards, the transcript and each of its translations and subtitles, the comments, the video file and each extra audio track, in the order of *About this copy*, each `saved`, `partly saved` (comments interrupted, a video page read without the player data) or `not saved` with the reason and the day. *Transcript* keeps the corrections and the versions `--json load` can show. `--json show:brief` gives one line per video with only what is missing (`all saved` when nothing is), for a look over a folder; `--json show:full` also names what no command asked for (`not asked for`); `--json show:standard` is the same as `--json show`. Lines stay within 100 characters where the program's own words make them; names, commands and YouTube's texts are never broken.
- **A transcript that did not come is no longer saved as an empty value, only noted.** The saved data kept `"yt2html_transcript": null` beside the note that tells why (no captions, none in the language set with `--olang`); now only the note is there, as for the translations. Saved data of 0.13.0 and before are read as they are and written in the new form by the next run that saves them. Nothing changes on the page or in the console.
- **A video page that could not be read, and the info cards it would have given, are noted with the reason.** The saved data kept `"yt2html_watch_page": "failed"` (or `"partial"`) and `"yt2html_cards": null` without saying why; now the note `watch page` holds the error (e.g. `could not be read (Expecting value: …)`) and the day, and `cards` that they could not come. `--json show` shows both, and says that `--page ovr` reads the page anew (`--json refresh` takes from it only the chapters, as before). Saved data of 0.13.0 and before are read as they are and written in the new form by the next run that saves them. The page does not change.
- **Comments that did not all come are noted with the reason and the day:** YouTube's message when it turned them off, none at all, or `Ctrl+C`. yt-dlp's own fields stay as yt-dlp gave them; the note is beside them and goes when the comments come, e.g. when `--json refresh` gets the rest. `--json show` shows the day and what helps (`--json refresh gets the rest`). Saved data of 0.13.0 and before get the note, without a day, when they are read.
- **The images a page lacks are noted in the page itself:** the thumbnail, the cover, the channel's avatar, comment avatars or other images that could not be downloaded, each with the day, kept invisibly in the page's head (the images are there, not in the saved data). `--json show` shows them in the line `images`; a page made by 0.13.0 or before shows `unknown` until it is made again. Each build of the page tries the missing images again; the note goes when they come.
- **README describes the program as it is now:** without notes on earlier versions and the options they had, and without what applies only to pages and data of earlier versions.

### Fixed

- **A video file that fails no longer stops the extra audio tracks, and it is noted.** With `--video audio:pl`, an error in the video file ended `--video` for the video, so `pl` was not downloaded, and nothing said in the saved data that the video file was missing. Now the tracks go on, and with `--json` the video file is noted (`video`, the reason, the day); so is what `Video skipped` did not take (no ffmpeg, no formats, nothing within the quality asked for). `--json show` shows it with the command to try again; the note goes when the file is there.
- **`--page ovr --json write` names everything it replaces, and keeps the history.** The console listed only a few things only the old data had; the transcript, comments and cards the command did not ask for, the history of the comments and the notes went without a word. Now everything is named, part by part (the record of a file you deleted goes silently, as you deleted it). The earlier runs and the earlier titles and descriptions, which YouTube cannot give again, go into the new data, and the page's *Downloaded* row and `--json show` list the runs before the copy made again (`before it: …`).

## [0.13.0] - 2026-11-26

### Changed

- **What the copy lacks although a command asked for it is kept in one place in the saved data** (`yt2html_not_saved`): for now the transcript and its versions, such as a translation YouTube refused, subtitles it does not have or no captions at all, each with the reason, the day and whether the same command asks for it again. `--json show` lists it in a part of its own, *Not saved*, instead of `not available` under *Transcript*. Saved data of 0.12.3 and before are read as they are and written in the new form by the next run that saves them (`--json write` that adds something, `--json refresh`, `--json merge`). The pages do not change.

### Fixed

- **A later `--video` run no longer drops the files recorded before.** With `--json write`, `--video audio:de` after `--video audio:pl` replaced the record of the files by its own, so `pl` went from the saved data and its switch from the page; `--json refresh --video` dropped every extra track. Now the record is merged file by file: what the run downloaded or found replaces its own entry, the rest stays, also a track whose file was deleted (the page greys out its switch until the file is back). The Command row in *About this copy* names every track.
- **An extra audio track that fails no longer loses the video and the other tracks.** With `--video audio:pl,audio:de`, an error on `de` ended `--video` for the video, and the files downloaded before it (the video, `pl`) were not recorded: the next run kept them but could not tell their formats. Now the failing track is told (`Audio FAILED: …`) and the others go on; when the connection is lost after a file was downloaded, what is there is recorded in the page and the data before the run stops (`this video is saved as far as it got`). With `--json`, a track that failed, was lost to the connection or is not offered by YouTube is noted in the saved data and shown under *Not saved* in `--json show`, with the command to try again; its note goes when the track is there. `--video ovr` drops the old notes of `--video` (not those of the transcript).
- **`Ctrl+C` or a lost connection while a page's images download no longer leaves the saved data ahead of the page.** `--json write` saved the data first and downloaded the images for the page after; stopped in between, the data had the new translation and the page did not, and every later `--json write` said `Nothing missing`, so the page never got it. Now the page is made first, and the data and the page are written one right after the other. The page keeps an invisible mark of its data: when they differ (after `--json merge`, an interrupted run of an earlier version, an edit of the file), `--json write` says so and `--json show` lists `page (not made from these data)`; `--json load` makes it again. Pages made before have no mark and count as made from their data.
- **A page made again keeps its avatars and other images instead of placeholders when they cannot be downloaded,** and no longer downloads them again at all. Before, every page build downloaded every image, and without a connection (`--json load` offline, a page made again after a long `--video`) only the thumbnail and the cover survived. Now the page keeps a short key beside each image; the page made again takes the images of YouTube's servers from the old page and downloads only new ones, so `--json load` and `--json write` send hundreds of requests fewer for a video with many comments. `--page ovr` downloads everything again, and `--json refresh` the thumbnail and the cover (their address stays when the channel changes them); what cannot be downloaded is still taken from the old page. Pages made before have no keys, so their images are downloaded once more.

## [0.12.3] - 2026-11-25

### Fixed

- **`--transcript ovr` no longer loses the saved transcript when YouTube's data have no captions.** The transcript, YouTube's translations, your own translations and corrections all went, with only `No transcript: the video has no captions.` on the console. Now the saved transcript stays as it is, with a warning (nothing new came). Only when `--olang` chose another language that has no captions is it dropped, as asked, and the console names everything lost, with the SRT files of your own to merge again.
- **`--transcript dual:fr,ovr` no longer loses the saved French translation when YouTube refuses it now** (often: HTTP 429). It was replaced by a note that it was refused; now it stays as saved when it still fits the transcript downloaded again (`YouTube's translation into 'fr' did not come now (…); the saved one stays.`), and is dropped with a message when it does not. Translations the command does not ask for are not kept, as before.
- **The index never replaces a page that is not an index.** `--index index.txt` wrote `index.html` over your own page of that name, and a list named like a video's page (`Lecture 1 [ID].txt`) replaced that page, which was then taken for the index. Now such a run stops before anything is downloaded: `…\index.html is not an index made by yt2html, and the index of index.txt would replace it; rename the list file or move that page`.
- **A joining of image and sound that did not finish is no longer taken for the video.** When `Ctrl+C` or a full disk stopped ffmpeg while it joined the downloaded parts, yt-dlp left `Title [id].temp.mp4`, cut short; the next `--video` said `Video skipped (file exists)`, and the page and the index played that file. Now it counts as unfinished, like the parts `Title [id].f399.mp4`, so the same command downloads the video again (yt-dlp reuses the parts still there). The same holds for an extra audio track (`….temp.m4a`).
- **A `.own` version without a translation of your own in that language no longer fails the video.** `--transcript dual:pl.own` where the saved data have no own Polish translation (for example after `--page ovr --json write`, which had already saved the new data when the page failed) gave `FAILED: …: 'pl'` and no page; now the page is made and its *Transcript* row says `not available: dual:pl.own`. Without `--json` such a version is an error before anything is downloaded: `dual:pl.own is a translation of your own, kept only in saved data: add --json write (or --json load)`.
- **Every option is an error when given twice, as README says.** `--transcript`, `--video`, `--olang`, `-o`, `--cookies`, `--index` and `--index-only` silently kept the last value: `--video 720p --video audio:pl` downloaded 1080p, `--transcript timed --transcript dual:pl` showed only `dual`. Now each says `--video is given more than once; put all its parameters in one, comma-separated`, as `--page`, `--json` and `--take` did.

## [0.12.2] - 2026-11-25

### Fixed

- **A playlist YouTube sends only in part is no longer taken as its whole list.** When a later page of a playlist came without its videos (yt-dlp: *Incomplete data received*, after its retries), yt-dlp ended the list there with only a warning: the index showed the downloaded videos after that point as removed from the playlist, left out the others and kept the shortened list. Now the playlist counts as not read, so the index uses the list it kept, as when YouTube cannot be reached. `--channel` stops with `FAILED: URL: Incomplete data received` instead of writing a shortened list.

## [0.12.1] - 2026-11-25

### Added

- **`--json show`:** lists what the saved data hold, without YouTube and without changing anything: the download and later runs, the comments, the transcript with its translations (YouTube's and your own), corrections, other subtitles, what YouTube refused, and the `--transcript` versions `--json load` can show from them, the video files `--video` took, and the files next to the data (whether the data describe the video file). Sources as for `--json load`, or `--index FILE`; several videos end with a summary.

### Fixed

- **A lost connection stops the run** instead of failing every video after it (each after yt-dlp's six attempts): `FAILED: no connection to YouTube (…)`, the `Done:` line ends with `stopped: no connection`. The video it happened to stays as it was: a translation or subtitles that could not be downloaded for that reason are not noted as refused, and a page whose connection was lost before it was made again is not replaced (before, it lost its avatars and images to placeholders).
- After a translation that failed for another reason than `HTTP 429`, the console no longer gives the advice about `HTTP 429`.

## [0.12.0] - 2026-11-25

### Added

- **Corrections of the transcript's text:** `--json merge "Title [id].en.fixed.srt"`, the original's SRT file corrected (same lines, same times, in the transcript's language), saves the corrected text beside YouTube's; the page shows it wherever the original is shown (also in `dual` and the player), with `with own corrections` in the heading and the file in *About this copy*. The SRT file of `--transcript srt` stays YouTube's text; `--transcript ovr` keeps the corrections when they still fit.

### Changed

- **Your own translations stand beside YouTube's:** the saved data keep a translation of your own (`--json merge`) in a place of its own, so the same language can have both. `--json merge` no longer refuses a language YouTube's translation is in (YouTube's stays), `plain:pl.translated` always means YouTube's and `plain:pl.own` yours, also when both are there, and one page can show both (`dual:pl.own,dual:pl.translated`). A note that YouTube refused its translation stays after a merge (`.translated` asks for it again). Data saved before work as they are: a translation of your own among YouTube's is read as yours, and moved to its place the next time the data are saved with it (a merge, `--transcript ovr`, or YouTube's translation into that language added).
- **Without a kind, `plain:CODE` and `timed:CODE` take your own translation, else YouTube's, else the author's subtitles, else the automatic subtitles of a dub** (in 0.11.0 the author's and a dub's came first): those two are rare and have other lines and times; they are downloaded only when YouTube does not give its translation (one request, only when the video has them), and `--json write` asks for YouTube's translation again later. `dual:CODE` without a kind takes your own translation, else YouTube's.
- **Two translations of one language on a page:** the language button under the video carries a small index (`pl₁`, `pl₂`, in the order of the transcripts); a click on the active one goes to the next, after the last off; another language keeps the one shown last.

## [0.11.0] - 2026-11-24

### Changed

- **All options follow one scheme** (see *How the options work* in the README): one option for each kind of file next to the page, `--page` (the page), `--transcript` (the transcript and its SRT files), `--video` (the video and its audio tracks) and `--json` (the saved data), each given once with its parameters in one comma-separated value; files that are there are skipped and `ovr` makes them again; a video's files stay in one folder; contradictory requests are errors before anything is downloaded. The old options are gone, not kept as other names, so an old command ends with argparse's `unrecognized arguments`. The new forms of the old options:

  | Old | New |
  |---|---|
  | `--overwrite` | `--page ovr` |
  | `--max-comments N`, `--no-comments` | `--page comments:N`, `--page comments:no` (also `comments:0` and `comments:all`; the default is now 1000) |
  | `--no-snapshot`, `--no-cards`, `--no-avatars` | `--page snap:no`, `--page cards:no`, `--page avatars:no` |
  | `--theme dark` | `--page theme:dark` (the index: `!theme: dark` in the list file) |
  | `--write-json`, `--update-json` | `--json write` |
  | `--refresh-json`, `--load-json`, `--merge-json` | `--json refresh`, `--json load`, `--json merge` |
  | `--transcript timestamps`, `bilingual:CODE` | `--transcript timed`, `dual:CODE` |
  | `--video sub:CODE` | `--transcript srt` (with a version in that language, e.g. `plain:CODE,srt`) |
  | `--video again` | `--video ovr` |
  | `--cookies-from-browser BROWSER` | `--cookies BROWSER` |

  Saved data of earlier versions work as they are (`--json load`); the *Command* row of pages made before keeps their command in the old syntax.
- **The page's options are one: `--page`**, with comma-separated parameters: `ovr` (make the page again even if the video has one; was `--overwrite`), `comments:no|0|N|all` (was `--no-comments` and `--max-comments N`), `snap:yes|no` (was `--no-snapshot`), `cards:yes|no` (was `--no-cards`), `avatars:yes|no` (was `--no-avatars`) and `theme:auto|light|dark` (was `--theme`), e.g. `--page ovr,comments:200,theme:dark`. The old options are gone, not kept as other names. `--page` is given once (a second one is an error, not a silent replacement); `--page ovr` with `--json load` or `--json refresh` is an error (everything from YouTube against the saved data); `--index-only` and `--video-formats` refuse `--page`. The *Command* row of new pages writes `--page` with what differs from its defaults.
- **The saved data's options are one: `--json`**, with one parameter: `write` (was `--write-json` and `--update-json`), `refresh` (was `--refresh-json`), `load` (was `--load-json`) and `merge` (was `--merge-json`); the old options are gone. `--json write` saves the data with a new page; where page and data are there it adds only what is missing (as `--update-json` did), and with nothing missing it leaves the page and the data as they are (with `--video`, unless files are added); data without a page get the page from the data and what is missing (no longer downloaded again over the saved data). With `--page ovr` everything is downloaded again and replaces the saved data in their file, and the console names what only they had (translations of one's own, comments no longer on YouTube, YouTube's translations, the record of downloaded files). `--json merge` only merges the translation and makes no page (with `--transcript` or `--page` it is an error; the console gives the `--json load` command that shows it). Without `--json` saved data are not read at all: a page made again describes the files next to it as found there.
- **Transcript versions renamed and in any language:** `plain`, `timed` (was `timestamps`) and `dual:CODE` (was `bilingual:CODE`); every version may take a language code (`plain:pl`, `timed:de`: the translation on its own), a version without one is the original, also later in the list (`plain,timed` gives both in each video's own language on a playlist of several). A code in the original's language is the original itself: `dual:en` of an English video is shown as `timed`, and a version that turns out the same as an earlier one is shown once, both with a line in the console and in the *Transcript* row. The change of speaker (`>>`) of the original goes into every translation that lost it, in every version. The lines under the video always come from the original (a page with only translations has the original hidden for them); a language button for every translation on the page, once per language. `--transcript ovr` (with `--json write` or `--json refresh`) downloads the saved transcript again; translations of one's own that still fit it are kept, the others dropped with a message.
- **`--olang CODE`:** the video's original language, when you know it better than YouTube shows it: the transcript is in it (none, if it has no captions in it), the video's main audio and the *Languages* table follow it, and the page no longer warns that the original is uncertain; the warning itself now names `--olang`. With saved data it is recorded (a transcript in another language stays until `--transcript ovr`, with a warning); the *Command* row writes it.
- **Subtitles as SRT files come from the transcript: `--transcript srt`** (was `--video sub:CODE`, gone). Each version the page shows gives its track once, next to the page: the original (`Title [ID].en.auto-generated.srt` or `.en.author.srt`; `dual:CODE` brings it too) and YouTube's translations (`.pl.translated.srt`); a translation of one's own is not written (its `.own.srt` file is the source). The files are made with the page and from its data, so `--json load` makes them without YouTube; one already there (also renamed, by the id and its ending) is written over only when its text differs. They have the transcript's lines and times (a line break inside a line is a space). A page that is skipped makes none (the console says so); with `--json write` a missing SRT file counts as missing. The *Transcript* row names them.
- **A version in another language may come from the video's own subtitles:** `plain:pl` and `timed:pl` take the author's Polish subtitles, else the automatic ones of a Polish dub, else YouTube's translation; a kind after the code chooses one: `plain:pl.author`, `timed:pl.auto-generated`, `plain:pl.translated`, `plain:pl.own` (a translation of one's own). `dual:CODE` always puts the translation of the same lines beside the original, so it takes only `.translated` or `.own`. Subtitles of their own have other lines and times than the original: their section is headed e.g. *Polish, by the author*, they get no language button for the lines under the video, and *About this copy* names them (`timed in Polish (by the author)`). What YouTube does not have is named in the console and, with the reason, in the *Transcript* row (`not available: plain:pl.author (…)`); with `--json write` it is recorded and not asked for again. With `--transcript srt` they give their own file: `Title [ID].pl.author.srt` or `.pl.auto-generated.srt`.
- **`--video`: `ovr` instead of `again`**; only the video and its audio tracks (quality, `audio:CODE`, `ovr`). When it adds files to a page that is left as it is, the console warns that the page's *Video file* row does not list them (and the player has no switch for a new audio track) and how to add them.
- **`--take N|all`: at most 100 videos from YouTube in one run by default** (was no limit). Only videos that need YouTube count, each once with all its files (its page, transcript, video and audio); a video whose page and files are there is skipped without YouTube and does not count, a failed one does. A longer playlist is done in parts: the console ends with e.g. `--take 100: 100 of 340 videos that need YouTube were taken; run the same command again for the next ones` (with `--page ovr` or `--json refresh`, which ask YouTube for every video, it gives the `--take` that takes them all instead). With `--index` the index is made after each part, the videos not taken yet shown as not downloaded. `--video-formats` counts too; `--json load`, `--json merge` and `--index-only` refuse `--take` (they ask YouTube for nothing). `0` and `no` are errors.
- **Playlists are read first, then their videos are taken**, in the command's order (was: each playlist just before its videos).
- **Only `--cookies BROWSER[:PROFILE]`** (was also `--cookies-from-browser`, gone); the *Command* row writes `--cookies`, also on pages made again from older data. Unlike yt-dlp, whose `--cookies` takes a `cookies.txt` file.
- **A video's page, data and files stay in one folder:** a file given by its name (a page, saved data, an SRT file, a pattern) is taken in the output folder (`-o`), one given with a path elsewhere is an error before anything is read or written (it was read where it was while the page went to `-o`, so a second page could appear). Saved data are only files ending in `.json`.
- **Comments: at most 1,000 by default** (was all of them); `--page comments:all` takes all. With saved data only a limit given on purpose narrows the saved comments; `--json refresh` says when the default limit cut the refreshed ones.
- **The index keeps the videos a playlist no longer has**, when their pages are in the folder (they disappeared from the index): at the end of the playlist, in the order of their old places, each with *removed from the playlist* in its line; the playlist's notes count them apart, in grey, after its number of videos: *(+2 removed from the playlist, kept here)*. The rest of the playlist stays in YouTube's current order; a video back in the playlist is in its place again, and one the index shows elsewhere (in another playlist or on a line of its own) is shown there only. A video page knows its playlist from new metadata (`yt2html:playlist` and the video's place in it on the day of the download), so this works for pages made from now on with their playlist, and for older pages made again from data saved with it (`--json load`); a video downloaded on its own, or an older page without saved data, disappears as before.
- **The index's theme comes from the list file**, `!theme: auto|light|dark` (default auto), no longer from the command; `--page theme:` sets the video pages' theme only. Settings of a list file may also stand several on a line (`!numbers: no !layout: cards`), as the `=` details do.

### Fixed

- The podcast a video belongs to shows again when YouTube uses its newer podcast card under the description (seen since 23.11.2026) instead of the "Explore the podcast" section: the section is headed "Podcast" and shows the podcast's title, episode count and square cover, linked to its playlist; the card names no author.
- The index of a list file spaces its headings evenly: the same gap under the list's title and under every chapter, whether a note or a video comes next (a chapter's note sat nearly glued to its heading, and the first video or note to the title), and with the player open the title's top is level with the player's.

## [0.10.8] - 2026-11-23

### Added

- `--merge-json` merges a translation of your own into the saved data, for when YouTube refuses its machine translations (`HTTP 429`): translate the subtitles in the video's original language yourself and give the SRT file, named `Title [id].pl.own.srt`. It must have the transcript's lines (the same number, each at the same moment); nothing is asked of YouTube. With `--transcript plain,bilingual:pl` the page is made from the data at once and shows the translation in the second column, headed `Polish, own translation`; *About this copy* names it in the *Transcript* row, *Video formats* lists it in yellow under the languages table, and the *Command* row leaves it out. An own translation can be replaced by a corrected one; YouTube's is never replaced.

### Fixed

- Videos with YouTube's automatic dubbing: when YouTube sent no audio tracks (for example after asking to confirm you're not a bot), the transcript, the page's language and the index row took the language of a dub. The original language is now also read from the video's YouTube page, which names the original audio track; when it still cannot be told, the page says the original language is uncertain and the console warns, with the advice to make the page again later (with `--cookies` if YouTube asked to confirm you're not a bot).

## [0.10.7] - 2026-11-22

### Added

- In a list file, details of your own for the video or file below, on `=` lines like its title: `= !date: 03.08.2019` and `= !lang: pl`, also together (`= !date: 2019 !lang: pl`). They replace the publication date and language from the page and give your own files, and videos without a page, a date and a language in the index. Dates: `DD.MM.YYYY`, `DD.MM.YY`, `MM.YYYY` or `YYYY`.
- In the notes of a list file, `((text))` shows the text in grey, the grey the index uses for what the program adds; it goes with bold, italic and links.

### Changed

- In the index of a list file, a playlist's description from YouTube shows each of its lines as a paragraph, as the notes do, without its blank lines and the spaces at the ends of lines (it was one block with the blank lines kept). Make existing indexes again with `--index-only`.

### Fixed

- On Windows, with the output sent to a file or a pipe (`> log.txt`, `| Tee-Object`), a title with a character the system's code page lacks (often `｜` or `：`, which yt-dlp puts in file names for `|` and `:`) stopped the video after saving its page (`'charmap' codec can't encode …`), so `--video` was not reached. Such characters now show as `?` in the output; the files keep their names.

## [0.10.6] - 2026-11-21

### Added

- In the index of a list file, a video's publication date opens the line under its title (`03.05.2024 · pl · MP4 · YouTube`), when its page is downloaded. A new setting, `!dates: no`, leaves out the dates, in the rows and in the playlists' notes.

### Changed

- The first line of a playlist's notes in the index reads *Playlist* and its title, the number of videos, *Channel* and its name (was: title · Playlist · channel · count). After the number, in grey, the span of the videos' publication dates, oldest to newest, as the downloaded pages tell them: `(03.05.2024–12.11.2026)`, one date for one day, `(known range …)` or `(known …)` when some videos are not downloaded. Make existing indexes again with `--index-only`.

## [0.10.5] - 2026-11-21

### Fixed

- A video nobody has liked yet shows `0` likes instead of `—` (yt-dlp gives no count then; the program takes it from the video page). `—` stays for a like count the author hid (and when the video page could not be read). Pages get it when made again with a download (`--overwrite`) or after `--refresh-json`.
- In the index of a list file, videos right under the title start at the title's edge, and a chapter's videos are indented by exactly the indent (20 px); a leftover 8 px padding pushed every row to the right. Make existing indexes again with `--index-only`.

## [0.10.4] - 2026-11-20

### Changed

- Links in the notes of a list file are written in simplified Markdown, `[text](https://address)`, and `[](https://address)` shows the address itself; a bare address is now plain text. A playlist's description from YouTube keeps its addresses as links.

## [0.10.3] - 2026-11-20

### Fixed

- The cover in *Explore this course* (and other sections of that kind) is no longer cut to a square: 160 px wide, as tall as its shape (a course's 16:9, a podcast's square).
- The transcript of a video with an automatic dub could be the dub's captions instead of the original's (a Polish video got an English transcript labelled as its original language), because YouTube named the dub's captions the default for yt-dlp's English request. The audio marked as the original now decides. A page that already has the dub's transcript gets the right one when made again with the transcript downloaded again (`--overwrite --transcript`); saved data keep the transcript they hold.

### Changed

- The pinned comment stands first, as on YouTube, instead of in its place in time (often last); the rest stay oldest first. A pinned comment YouTube no longer sends (after `--refresh-json`) keeps its place in time and its mark. Pages made again (also from saved data, `--load-json`) get the new order.
- `--video` with `audio:` or `sub:` no longer asks YouTube for the list of formats, nor waits before the next video, when the page is left as it is and every file asked for is already next to it, so running the same command again to fill the gaps of a playlist asks only about what is missing. Subtitles of a kind the video got later are then not looked for (`again` or `sub:CODE.KIND` asks).

## [0.10.2] - 2026-11-19

### Changed

- The numbers in the index stand before the titles instead of in a column of their own, so an index with numbers is laid out as one without them; a long title wraps under its first letter, with the number left of it. The notes of a chapter stand at its indent (its videos and chapters one step in), and the indent is a little smaller (20 px).

## [0.10.1] - 2026-11-19

### Added

- Three layouts for the index, chosen in the list file: `!layout: plain` (the default: a video's note under its thumbnail, across the whole width), `!layout: compact` (beside the thumbnail, under the title) and `!layout: cards` (the title, its line and the note in one rounded frame beside the thumbnail, for every row). The notes of chapters and the list follow the layout: without frames in `plain` and `compact`, framed in `cards`.

### Changed

- The settings of a list file are written `!key: value`: `!numbers: no` and `!thumbnails: no` instead of `!no-numbers` and `!no-thumbnails` (both `yes` by default; any case, the space after `:` optional). An unknown setting or value stops the run and names the allowed ones; the old forms are now unknown settings.
- The row playing in the index is marked by a ring round its thumbnail and its title in the accent colour, no longer by a background over the whole row (which also lit up its notes).

## [0.10.0] - 2026-11-19

### Changed

- The links to channels go to the channel's lasting address (`/channel/UC…`), not to its handle (`/@name`): the channel under the video, the channel of a playlist in the index and the authors of comments. A handle can be changed by its owner and, 14 days later, taken by someone else, so in an old copy it could lead to another channel. Without the id (older data) the handle stays. Pages get the new links when they are made again, e.g. with `--load-json`; the ids are already in the saved data.

## [0.9.4] - 2026-11-19

### Added

- The index has its own **player**: a panel on the left, always there, built like the player of a video's page. A thumbnail (or the round button with `!no-thumbnails`) plays its file; one row of eight equal buttons (previous file, to the start, 10 s back, play/pause, 10 s forward, to the end, next file, *Autoplay*), the speeds and the title of the file playing; greyed until the first play. The previous and next file (also `Shift`+`P` / `Shift`+`N`) skip rows without a file and keep playing, or wait at the start when the player was stopped; *Autoplay* plays the next file when one ends. A row out of sight scrolls into view. A file that cannot be played says so on the screen, its thumbnail dims and it is skipped until the page is reloaded. Without JavaScript the index stays a plain list.
- A new index, made from a **list file**: `--index FILE` archives what the list names and the folder lacks, then makes the index page (`series.txt` → `series.html`, in the output folder); `--index-only FILE` only makes the index, downloading nothing. The list is plain text close to Markdown: videos (addresses, ids, page or video file names with `[VIDEO_ID]`), playlists, video files of your own (`mp4`, `webm`, `m4v`, `mkv`), a title (`# Title`), chapters on three levels (`##` to `####`), notes (`> text`, with `**bold**`, `*italic*` and links), a title of your own above a line (`= Title`), comments (`// text`) and the settings `!no-numbers` and `!no-thumbnails`. Every line is checked before anything is downloaded; a line that is not understood stops the run with its number. A playlist that is the only element of its level puts its videos in its place, next to others it becomes a chapter; it gets YouTube's title, channel, count and description as notes. The index is always built from what is in the folder (pages, only their metadata, and video files), so `--index`, `--index-only` and `--load-json` give the same result: dense rows with the thumbnail and duration, the title linking to the page, the language, the file's format and *YouTube*; what is missing is said in the row (*only the page downloaded*, *not downloaded*, *file not found*, *no longer on YouTube*) and in the console with the list's line. Playlists are read from YouTube each time (only their list); the index keeps their lists for when YouTube cannot be reached. The duration of your own files is read from their headers (no ffmpeg). The new module `yt2html_index.py` holds the index. README: *List files and their index*.
- `--refresh-json` records a video that is no longer on YouTube (removed, its account terminated, made private), instead of refreshing it: the saved data stay as they were, with YouTube's status and words added, and the page is made again from them. The *Refreshed* tile shows the day of the check in a muted red (also on the copy's day), *Downloaded* names each check (`no longer on YouTube 03.12.2026 14:05`) with YouTube's words after the last one, and the page's metadata note it for the index (`yt2html:unavailable`). When the video is back, the next refresh is an ordinary one. Other refusals (`not a bot`, `try again later`) fail the video and change nothing.
- Pages carry more metadata for the coming index, invisibly in their header: the time of the download (`yt2html:archived` now with the time, e.g. `2026-11-17T14:05`), the last refresh, the publication day, the duration in seconds, the original language and YouTube's small cover (320×180, embedded; about 15–20 KB more per page). A value that is not known is left out, never written empty; `yt2html:metadata` (`2`) marks pages with this set. A cover YouTube no longer gives is kept from the page being made again.

### Changed

- `--index` and `--index-only` take the list file (`--index FILE`) and work only with it: a URL in the same command is an error, and so is `--index-only` with an option that downloads or shapes the pages (`--video`, `--transcript`, the JSON options, `--overwrite`, `--no-comments`, `--max-comments`, `--no-cards`, `--no-avatars`, `--no-snapshot`) instead of being ignored. `--index` now works with `--load-json` (pages made again from saved data, a video without saved data skipped with a note) as with `--update-json` and `--refresh-json`.
- Removed: `-a` / `--batch-file` (a list file is archived with `--index FILE`, which always makes its index), the index of a playlist given in the command (put the playlist into a list file) and the old index with its remembered reasons (why a download failed is only in the console). In a list file `#` no longer starts a comment: comments start with `//`.

### Fixed

- A private or removed video (also in a playlist) no longer gives an empty page titled `youtube video #ID` (yt-dlp only warns about it): it fails with YouTube's words, e.g. `FAILED: ID: Video unavailable. This video is no longer available because the YouTube account associated with this video has been terminated.`, and nothing is saved. Before, `--refresh-json` of such a video would also have replaced the saved title, cleared the timestamp lists and marked all comments as no longer on YouTube.
- A page made again keeps its thumbnail when YouTube no longer gives one (its thumbnails go with a video that is gone), instead of showing *Thumbnail not available*.
- With saved comments that are limited or interrupted, the note at a rebuild says that `--refresh-json` without `--max-comments` adds the rest; it told to download again without `--load-json`, also when the command had no `--load-json`. README: more comments come with `--refresh-json`, not `--update-json`.
- The placeholder of an avatar shows the first letter or digit of the name, no longer a sign such as `(` or `@`; an unknown channel or comment author gets a placeholder without a letter.

## [0.9.3] - 2026-11-15

### Fixed

- `--update-json` or `--refresh-json` with `--no-cards` and `--video` removed the info cards from the saved data (the data are saved again after the files); `--no-cards` now leaves out the cards only on the page, like `--max-comments` and `--no-comments`, and their images are not downloaded.
- Saved data (`.info.json`) and SRT files are written like pages, through a temporary file: an interruption while saving can no longer leave a cut-off data file (with `--update-json` and `--refresh-json` the only copy) or a cut-off subtitles file that the next run would skip as existing.
- `--update-json` with saved data outside the output folder: the files already next to the page lost their download details (day, variant) in the data and the *Video file* row; they now come from the data that were read.
- `--update-json` or `--refresh-json` with `--video` and a saved data file as the source (a path or a pattern) asked yt-dlp for the formats of the file name instead of the video; the formats are now fetched by the video's id.
- `--update-json` or `--refresh-json` with saved data files as sources (also through a list file): each file now counts as its video, so the same video given also as an address or in a playlist is done once, and the index of a list file shows such a file as its video (before: "Not a video").
- After `Ctrl+C` during `--refresh-json` the message advised `--overwrite`, which would replace the saved comments; it now advises `--refresh-json` again.

## [0.9.2] - 2026-11-15

### Added

- `--refresh-json`: as `--update-json`, and also refreshes what changes over time: the counts (views, likes, subscribers, YouTube's comment count), the title, the description and the timestamp lists (the earlier title and description kept in the data), and the comments, merged with the saved ones by their id. New comments are added, the others taken as they are now (an earlier text stays in the data), and those YouTube no longer sends stay with a grey tag `not on YouTube on DD.MM.YYYY` (only after a complete download of the comments; one that comes back loses it, the data keep when it was missing). Comments turned off on YouTube after the download stay too, with a note above them (`As of 03.12.2026, comments on this video are turned off on YouTube; the ones below can no longer be seen there.`). The comments line and *About this copy* count the missing ones; *Downloaded* names each refresh (`refreshed 03.12.2026 18:40`); a grey *Refreshed* tile with the last refresh stands next to *Snapshot* when it is another day. The copy's date stays.
- `--update-json`: adds to saved data what the options ask for and they lack, without downloading them again: the transcript, translations (also those YouTube refused before; one it does not offer is not asked for again), and the files of `--video`, which are then recorded in the data (*Video file* row, yellow marks, extra audio switches). YouTube is asked only for the video's data without comments and for what is missing, nothing at all when nothing is. The comments, counts and the copy's date stay; *About this copy* adds the run to *Downloaded* (`updated 20.11.2026 10:12`; what it added shows in the other rows, the details stay in the data). The data go back into their file and the page is made again. Without saved data: a full download as with `--write-json`, or, when the page exists, a skip with a hint. It takes the same sources as `--load-json` plus addresses and playlists, and cannot be combined with `--write-json`, `--load-json` or `--overwrite`. README: *Saved data* compares the JSON options.

### Changed

- `--save-json` is now `--write-json` and `--from-json` is now `--load-json` (the old names are gone). They cannot be combined: `--load-json` only reads saved data. README has a new section, *Saved data*, on what each one does.
- The saved data keep each translation left out as `{reason, refused, date}` (before: the reason only); *About this copy* gives the day of a refusal.
- A translation that YouTube refuses to send (`HTTP 429`, frequent since mid-November 2026, also for yt-dlp alone and with cookies) or whose download fails no longer stops the video: like a translation YouTube does not offer, it is left out with a note (*About this copy*: `not available: bilingual:pl (YouTube refused to send it (HTTP 429 Too Many Requests))`), the page is made and counts as finished; `--update-json` or `--overwrite` adds it later. Only a failed transcript still saves nothing.
- Each translation is asked for once, a random 70 to 100 seconds after the video's data was fetched, without retries (before: at least 65 s, then retries after 60 and 120 s). The same for `sub:` translations; a refused subtitle file still counts as failed, and the next run with the same `--video` tries again.
- Each caption track is downloaded once per run, as json3, for the transcript and the `sub:` files alike: `--transcript bilingual:pl` with `--video sub:pl` asks YouTube for the Polish translation once, and a refusal is not asked again. The SRT files are made from it with the same cues as YouTube's own SRT (`test_online.py` compares them).

## [0.9.1] - 2026-11-13

### Changed

- Comments: when YouTube shows a message in place of the comments (read from the video page), the section gives it in YouTube's words (`Comments are turned off.`), else `Comments are unavailable.`; *About this copy* and the index say `turned off` or `unavailable` accordingly (before: `turned off or unavailable` in every case). A section with nothing to count (turned off, unavailable, no comments) has no line of numbers; when no comment came for another reason (a limit, `Ctrl+C`, comments YouTube counts but does not send), the line keeps only the numbers (`0 downloaded (YouTube shows 120)`), without the order and the dates.
- `--transcript` works like `--video`: without it the page has no transcript (none is downloaded, also none shown with `--from-json`); the option alone means `plain`; `none` is gone (like any unknown word, `'none' is not a parameter (use plain, timestamps or bilingual:CODE)`, as `--video` says `is not a parameter`). Write the address first: `--transcript URL` is an error that says so. `bilingual:CODE` in the help and README. A code that is no language code (`bilingual:jp`) stops at once, before anything is downloaded. What YouTube does not have is left out with a note and the page is made: a translation it does not offer (the message lists the languages it does; *About this copy* says `not available: bilingual:fi (…)`), a video without captions. A failed download (the transcript or a translation, e.g. after repeated `HTTP 429`) saves nothing, so the next run tries again; before, a missing translation stopped the video and a failed transcript left the page without one.
- `--video`: the parameter `overwrite` is now `again` (no mix-up with `--overwrite`, which makes the page again). Each item once: the same item twice, or a language both alone and with a role or kind (`audio:pl,audio:pl.dubbed`), is an error before anything is downloaded, as is a code that is no language code (`audio:jp`, `sub:jp`); two codes that give one track (`audio:de,audio:de-DE`) are taken once, with a message.
- *About this copy*, *Command* row: `--video` right after the address, with the parameters of the download but without `again` and without the default `1080p`, as `--transcript` alone stands for `plain` (the files belong to the copy; before, `--video` was left out).
- Player, *Other audio*: each track's file is looked for as soon as the video is found, so a track whose file is missing is greyed out at once, not only after a click.

## [0.9.0] - 2026-11-13

### Added

- `--video`: after the page, also download the video itself as an mp4 named like the page, so the page plays it (needs ffmpeg). By default the best quality up to 1080p in AV1, else H.264, with the original audio. Parameters follow `--video`, comma-separated: a quality as an upper limit (`720p`; `720p30` limits the frame rate too), `audio:CODE`, `sub:CODE` (both below) and `overwrite`. `yt2html --video URL` (the address taken as parameters) is an error that says to put the address first; not with `--from-json` or `--index-only`.
  - The order of work: the page first, then a fresh list of formats and the download, then the page again. Its *Video file* row says what was downloaded (`downloaded DD.MM.YYYY: 1080p, 30 fps av1 + en-US aac, mp4, 293 MB; extra audio m4a: pl (dubbed), 69 MB`) and *Video formats* marks it in yellow (the planned default stays blue when it differs); with `--save-json` the data gets the fresh formats and the result (`yt2html_video`).
  - A file already next to the page is kept, each on its own (`overwrite` downloads it again, into that file): the video found by the id in its name, a track or subtitles by the id and their ending (`.pl.dubbed.m4a`), so renamed files count too; for an existing page only the files are downloaded. A page made again (`--overwrite --video …`) describes the files that are there: with what the saved data (`--save-json`) of their download say about the same file (same size: the day, the variant), else only as found next to the page; the *Video file* row lists them by day of download, then `next to the page: video …; extra audio m4a: …; subtitles srt: …` (tracks and subtitles only found are yellow in *Video formats*, a video only found is not).
  - Checks before the download: ffmpeg (else the video is skipped, with the install command), Deno and the age of yt-dlp (notes). In a playlist, a pause of 5–15 seconds before each next video that needed a download.
- `audio:CODE`: an extra audio track as a separate m4a (`Title [id].pl.dubbed.m4a`). `audio:pl` takes a dub by the author first, then YouTube's automatic one; `audio:pl.auto-dubbed` exactly that version. Tracks that cannot be added are reported with the ones that can.
- `sub:CODE`: subtitles as YouTube's own SRT files (`Title [id].pl.translated.srt`). `sub:pl` takes the author's, else the auto-generated ones, else a machine translation of the transcript's subtitles; `sub:pl.author`, `.auto-generated`, `.translated` exactly that kind. Translations wait and retry like bilingual transcripts, with the same hint when YouTube keeps refusing. Subtitles need no ffmpeg.
- Player, *Other audio* (a working version): extra tracks downloaded with the page get a last row of switches (their codes, the original first and on). With a track on, the video plays muted and the track follows it: the gap is measured every 250 ms and averaged over a second; the track plays 3 % faster or slower from 80 ms until below 20 ms and is set to the video's time only when more than 1 s off, so that speed changes and jumps, which can click, are rare. Renamed tracks play too: the file with the video's id and the track's ending found when the page was made, then the page's own name with that ending, then the name the track was saved under; a track none of these finds is greyed out.

### Changed

- Player: speeds from 0.25× (language learning) to 2× (lectures, podcasts); buttons that show symbols or codes have a spoken name for screen readers and voice control (`aria-label`, invisible).
- *Video formats*: a single audio track without a language in the data takes the original language the transcript uses (the watch page's default subtitles for it), else shows as `unknown`; language names come from the audio format, else from the author's subtitles (`Portuguese (Brazil)`), else from YouTube's list.
- `--video-formats`: also prints the subtitles a download can take (`subtitles (srt):` by the author, auto-generated, or `subtitles: none`).

## [0.8.0] - 2026-11-12

### Added

- *Video formats*, a folded section above *About this copy* on every page: the formats YouTube offers for the video, with a short summary when folded (top quality, language of the original audio) and two small tables: image by quality (YouTube's name, as in its quality menu, and the frame rate; the actual size in a resolution column; with the parameter that will choose it when a download can take it, up to 1080p in AV1 or H.264, e.g. `1080p, 30 fps (1080p30)`) and codec (h264, av1, vp9, h265; HDR; formats for YouTube Premium accounts in their own columns) with approximate sizes including the audio; HLS formats (a playlist of short pieces) only named, since their declared bitrate gives no reliable size; languages: one row per audio track with code, English language name and role (original, dubbed by the author, auto-dubbed by YouTube, audio description; a single track counts as the original; aac and opus) and the subtitles in that language (by the author; auto-generated from that track's speech), subtitles without such audio in rows of their own; the original's language first, then the other languages with audio, then those without, alphabetically; a line on machine translation of subtitles (`machine-translated subtitles: possible in 155 other languages for each row with subtitles`; else `none (no subtitles to translate)`, `unknown (YouTube listed no translation languages)` or `unknown (not read from YouTube; make the page again later)`). The planned default for a later video download (the best quality up to 1080p in AV1, else H.264, with the original audio, mp4) is shown in light blue (darker blue in the light theme; yellow is kept for the choice of a later download); the table captions carry no colour legend, README explains the colours. Sizes below 1 MB show as `<1 MB` (Shorts); a track without a language in the data shows as `unknown`. Without video and audio formats in the data (YouTube sometimes sends only the storyboard images for the seek bar's preview, usually for a short while, e.g. after several requests for the same video) the section says so in one line (`no video or audio formats in the data: …; make the page again later`), and so does `--video-formats`. Works with `--from-json`, since the formats are in the saved data.
- `--video-formats`: prints, for each video, the qualities a download can take (one per line: quality, the parameter that will choose it, codec, size with the original audio, the default marked) and the audio: the track in the video and, by role, the tracks a download can add; no page is made, only the video's data is fetched (no comments), or read from saved data with `--from-json`. It cannot be combined with the options that shape a page.
- *About this copy*: a *Video file* row: a video file found next to the page (name and size), else not downloaded (the video itself is not downloaded yet; the planned default shows in *Video formats*, not here); whether a JavaScript runtime (Deno) was there at download (yes, no, or unknown for data saved by an older version) and whether the data was fetched signed in (then without HLS formats).
- The download settings in the data note whether Deno was available (`yt2html_download.deno`).
- `--cookies`: a short name for `--cookies-from-browser`, which stays (the Command row in *About this copy* keeps the full name).

### Changed

- Option values ignore the case of letters: `--transcript Plain,bilingual:PL`, `--theme Dark` (the browser in `--cookies-from-browser` already did). A language code is written the usual way, as YouTube does (`bilingual:PT-br` → `pt-BR`), so it matches YouTube's list and the Command row in *About this copy* shows it that way; before, `bilingual:PL` stopped with "no translation into 'PL'".
- Player: the tile names the video file under *Play* instead of `Player`: its quality as YouTube names it and the language of its audio (`1080p · en-US`; a code that does not fit is shortened to the language, `en`). The label never widens the tile.

### Fixed

- Making a page no longer prints yt-dlp's warning `ffmpeg not found. The downloaded format may not be the best available`: a page downloads no video, so it needs no ffmpeg.
- `--cookies-from-browser` with a profile, keyring or container (`"firefox:PROFILE_FOLDER"`, the syntax of yt-dlp's command line) failed with `unsupported browser`: the whole text went to yt-dlp as the browser name. It is now split as yt-dlp does, and a wrong browser or keyring is reported before anything is downloaded.

## [0.7.1] - 2026-11-10

### Changed
- *About this copy*: the *Chapters* row is now *Markers*, since it covers every timestamp list YouTube shows, not only chapters; each list is named, in lower case, with its count in brackets (`chapters (47), from the description; walkthroughs (11)`, `no chapters; walkthroughs (11)`).

## [0.7.0] - 2026-11-09

### Added
- Player: **↺** goes back to the start of the previous sentence of the transcript (for repeating a phrase); each further click one sentence more; 5 seconds back when that would be more than 20 seconds or there is no transcript. Keys `Shift+←` for it and `Ctrl+←` / `Ctrl+→` for the start and the end.
- Player: *Chapters* button that shows the current chapter above the subtitles, on one line with its place reserved, so the subtitles never move.

### Changed
- Player: *Subtitles* cycles through the sentence only, with one and with two sentences before and after, and off (shown as dots on the button).
- Player: *Follow* is one button: through the transcripts, then off; *Stop following* is gone.
- Player: the translation under the video has a faint touch of turquoise, so it stands out from the original lines.
- Player: no *Pop out* button; the browser's own picture-in-picture still works (right-click the video in Chrome or Edge, Firefox's own button).
- `--no-avatars` leaves out only the avatars of comment authors; the channel's avatar stays.
- Files are found by the id in square brackets anywhere in their name, whatever the rest (before: the name had to end with `[ID].html` or `[ID].info.json`): pages, indexes and saved data in the output folder, and file names given as sources, also of videos (`"Title [ID].mp4"`). Video files next to the page with the id in their name are found when the page is made, so the player plays renamed videos too. Several matching files: the first by name, with a note.
- *About this copy*: shorter states (`at download`, `none`, `video 3 of 15 in …`) and the channel avatar apart from the comment avatars.

## [0.6.0] - 2026-11-08

### Added
- A player for a downloaded copy of the video: if a video file with the page's name (or yt-dlp's original name) lies next to the page, a turquoise *Play* tile opens a player pinned on the left while the page scrolls on the right. Buttons for start (stops the video), ±10 seconds, play/pause, end, a separate window (*Pop out*) and speeds 0.5×–1.5×; keys `Space`, `←`, `→`. The video is found each time the page is opened, so it may be downloaded later.
- While the player is open, timestamps play the local copy instead of opening YouTube: in chapters and other lists, info cards, transcripts, the description, the AI summary and comments; in the continuous transcript a click on a sentence. *Subtitles* shows under the video the current chapter and the current sentence with the ones before and after it; small language buttons (one per bilingual transcript) add a translation. *Follow* marks the current sentence in a transcript on the page and keeps it in view (pressed again: the next transcript; after *Stop following* or scrolling, which end it, it starts again with the transcript used last).
- Speaker changes in YouTube's automatic captions (`>>`) are shown as a grey mark in the transcripts (a grey ` | ` in the continuous one) and left out in the lines under the video.
- The author's info cards (the "i" teasers linking to a video, playlist, channel or website) in a section after the chapters: time, image, title linking to the target, kind, details and the author's message. Link cards point to the real website instead of YouTube's one-time redirect, and show its domain. `--no-cards` leaves them out without reading or requesting anything for them.

- *About this copy*, folded at the bottom of every page instead of the footer: when the data was downloaded and with which versions, when the page was built (also later from saved data), the playlist the video came from (position and length), the command that makes an equivalent copy, whether the video page could be read, and for chapters, info cards, transcript, comments and images what is there, what was left out and what failed; then the licenses of the programs and a disclaimer. Every row is always there.
- `--from-json` also takes patterns with `*` and `?` (expanded by the program, so they work in PowerShell and cmd; square brackets count as part of the name) and video ids or page names, whose saved data is looked up in the output folder (`-o`): `yt2html --from-json VIDEO_ID -o FOLDER`. A missing file is reported with what was looked for. With `--from-json`, `--max-comments N` keeps the first N saved comments (those a download with that limit gets) and `--no-comments` leaves them out; before, both were ignored.

### Changed
- Pages contain one small built-in script (for the player); without it they work as before.
- The channel avatar is taken from the video page, so it shows also when the author has not commented under the video (before, it came only from the author's comments, which remain the fallback).

## [0.5.0] - 2026-11-06

### Added
- Playlists: a playlist URL (`/playlist?list=...`), in the command or in a list file, archives all its videos in playlist order. Videos with a page are skipped, a video in the playlist twice or also given separately is archived once, and a video that fails (e.g. private) does not stop the others.
- `--index`: an index page for each playlist and list file: every video with its position, original title linking to its page (also after renaming pages), date, link to YouTube and a line about its comments (complete, limited or interrupted), and the reason for videos without a page (unavailable, failed, not archived yet). Made at the end of every run, also after `Ctrl+C`.
- `--index-only` rebuilds the index pages from the pages in the folder without downloading anything.
- A video or playlist can also be given by the name of its page or index, with or without `.html` (`"Title [VIDEO_ID].html"`, `"Title [PLAYLIST_ID]"`), in the command and in list files.
- Video pages keep their id, original title, date and comment download status as invisible `<meta>` data, read by the index.

### Changed
- Channel URLs fail with a hint to use a playlist URL instead.
- `Ctrl+C` stops a run with several videos: the page of the current video is still made from the comments fetched so far, then the summary is shown (before, only the comments of that video were stopped and the run went on with the next video).
- The channel name next to its avatar is bold, as on YouTube.
- Comment authors, names in People mentioned and timestamps in chapters and the transcript are semibold; before, they looked like plain text on Windows, whose Segoe UI has no medium weight.

## [0.4.0] - 2026-11-06

### Added
- `-a FILE` / `--batch-file FILE` reads URLs from a text file, one per line; blank lines and lines starting with `#` are ignored. Can be given several times and combined with URLs in the command. A video listed more than once is archived once.

### Changed
- Documentation split into `README.md` (for users), `docs/DEVELOPMENT.md` (how the program works, tests, releases) and this changelog.

### Fixed
- A playlist or channel URL fails at once, without requests. Before, yt-dlp first extracted every video of the playlist, comments included, only for the URL to be rejected afterwards.

## [0.3.0] - 2026-11-06

### Added
- Videos that already have a page in the output folder are skipped, so running the same command again only archives what is missing. A page is recognised by `[VIDEO_ID].html` at the end of its file name, so pages may be renamed.
- `--overwrite` makes a page again and keeps its current file name.
- Automated tests (`uv run pytest`), including optional checks against real YouTube pages (`--online`).

### Changed
- `--from-json` always replaces the page.
- Pages are written atomically: an interrupted run never leaves a cut-off page.
- The summary after several URLs counts skipped videos: `Done: X saved, Y skipped (page exists), Z failed.`

## [0.2.0] - 2026-11-05

### Added
- Installation as the command `yt2html` (`uv tool install git+https://github.com/mwislowski/yt-video-archiver`).
- `--version` shows the program and yt-dlp versions.
- MIT license.

### Changed
- Pages are saved in the current folder by default (before: an `output` folder); `-o FOLDER` saves them elsewhere.

## [0.1.0] - 2026-11-05

First release.

- One self-contained offline HTML page per video: thumbnail, title, channel, facts with the grey Snapshot date, full description with clickable links, AI-generated video summary, chapters with their origin, Walkthroughs and other timestamp lists, People mentioned, the podcast the video belongs to, transcript, license, all comments with expanded threads (oldest first).
- Transcript versions with `--transcript`: `plain`, `timestamps`, `bilingual:LANG` (YouTube's translation in a second column), `none`.
- Themes with `--theme`: `auto` (follows the device), `dark`, `light`.
- `--save-json` and `--from-json` to keep the data and rebuild pages without downloading.

[Unreleased]: https://github.com/mwislowski/yt-video-archiver/compare/v0.18.5...HEAD
[0.18.5]: https://github.com/mwislowski/yt-video-archiver/compare/v0.18.4...v0.18.5
[0.18.4]: https://github.com/mwislowski/yt-video-archiver/compare/v0.18.3...v0.18.4
[0.18.3]: https://github.com/mwislowski/yt-video-archiver/compare/v0.18.2...v0.18.3
[0.18.2]: https://github.com/mwislowski/yt-video-archiver/compare/v0.18.1...v0.18.2
[0.18.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.18.0...v0.18.1
[0.18.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.17.5...v0.18.0
[0.17.5]: https://github.com/mwislowski/yt-video-archiver/compare/v0.17.4...v0.17.5
[0.17.4]: https://github.com/mwislowski/yt-video-archiver/compare/v0.17.3...v0.17.4
[0.17.3]: https://github.com/mwislowski/yt-video-archiver/compare/v0.17.2...v0.17.3
[0.17.2]: https://github.com/mwislowski/yt-video-archiver/compare/v0.17.1...v0.17.2
[0.17.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.17.0...v0.17.1
[0.17.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.10...v0.17.0
[0.16.10]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.9...v0.16.10
[0.16.9]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.8...v0.16.9
[0.16.8]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.7...v0.16.8
[0.16.7]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.6...v0.16.7
[0.16.6]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.5...v0.16.6
[0.16.5]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.4...v0.16.5
[0.16.4]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.3...v0.16.4
[0.16.3]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.2...v0.16.3
[0.16.2]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.1...v0.16.2
[0.16.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.16.0...v0.16.1
[0.16.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.10...v0.16.0
[0.15.10]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.9...v0.15.10
[0.15.9]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.8...v0.15.9
[0.15.8]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.7...v0.15.8
[0.15.7]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.6...v0.15.7
[0.15.6]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.5...v0.15.6
[0.15.5]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.4...v0.15.5
[0.15.4]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.3...v0.15.4
[0.15.3]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.2...v0.15.3
[0.15.2]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.1...v0.15.2
[0.15.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.14.1...v0.15.0
[0.14.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.14.0...v0.14.1
[0.14.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.13.5...v0.14.0
[0.13.5]: https://github.com/mwislowski/yt-video-archiver/compare/v0.13.4...v0.13.5
[0.13.4]: https://github.com/mwislowski/yt-video-archiver/compare/v0.13.3...v0.13.4
[0.13.3]: https://github.com/mwislowski/yt-video-archiver/compare/v0.13.2...v0.13.3
[0.13.2]: https://github.com/mwislowski/yt-video-archiver/compare/v0.13.1...v0.13.2
[0.13.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.12.3...v0.13.0
[0.12.3]: https://github.com/mwislowski/yt-video-archiver/compare/v0.12.2...v0.12.3
[0.12.2]: https://github.com/mwislowski/yt-video-archiver/compare/v0.12.1...v0.12.2
[0.12.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.12.0...v0.12.1
[0.12.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.10.8...v0.11.0
[0.10.8]: https://github.com/mwislowski/yt-video-archiver/compare/v0.10.7...v0.10.8
[0.10.7]: https://github.com/mwislowski/yt-video-archiver/compare/v0.10.6...v0.10.7
[0.10.6]: https://github.com/mwislowski/yt-video-archiver/compare/v0.10.5...v0.10.6
[0.10.5]: https://github.com/mwislowski/yt-video-archiver/compare/v0.10.4...v0.10.5
[0.10.4]: https://github.com/mwislowski/yt-video-archiver/compare/v0.10.3...v0.10.4
[0.10.3]: https://github.com/mwislowski/yt-video-archiver/compare/v0.10.2...v0.10.3
[0.10.2]: https://github.com/mwislowski/yt-video-archiver/compare/v0.10.1...v0.10.2
[0.10.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.10.0...v0.10.1
[0.10.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.9.4...v0.10.0
[0.9.4]: https://github.com/mwislowski/yt-video-archiver/compare/v0.9.3...v0.9.4
[0.9.3]: https://github.com/mwislowski/yt-video-archiver/compare/v0.9.2...v0.9.3
[0.9.2]: https://github.com/mwislowski/yt-video-archiver/compare/v0.9.1...v0.9.2
[0.9.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.7.1...v0.8.0
[0.7.1]: https://github.com/mwislowski/yt-video-archiver/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/mwislowski/yt-video-archiver/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/mwislowski/yt-video-archiver/releases/tag/v0.1.0
