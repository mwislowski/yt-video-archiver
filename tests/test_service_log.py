"""The service mode (temporary and hidden; the user, 20.12.2026): with
YT2HTML_LOG naming a folder, a run's output also goes to a monthly log there."""
import datetime as dt
import io
import os
import sys

import pytest
import yt_dlp

import yt2html


def the_log(folder) -> str:
    log, = folder.glob("yt2html-*.log")
    assert log.name == f"yt2html-{dt.date.today():%Y-%m}.log"
    return log.read_bytes().decode("utf-8")


def test_a_run_is_logged_as_the_console_shows_it(monkeypatch, tmp_path, info_file, capsys):
    folder = tmp_path / "logs"   # made when missing
    monkeypatch.setenv("YT2HTML_LOG", str(folder))
    argv = ["--page", "load", str(info_file), "-o", str(info_file.parent)]
    assert yt2html.main(argv) == 0
    out = capsys.readouterr().out
    text = the_log(folder)
    heading, command, *lines, end, blank = text[:-1].split("\n")   # a blank line after a run
    assert heading.startswith(f"===== {dt.date.today().isoformat()}T")
    assert heading.endswith(f" · yt2html {yt2html.__version__} · {tmp_path.cwd()}")
    assert command.startswith("$ yt2html --page load ") and str(info_file) in command
    assert "\n".join(lines) + "\n" == out   # every line, as printed
    assert (end, blank) == ("===== exit 0", "")
    # the next run of the month: added after it
    assert yt2html.main(argv) == 0
    again = capsys.readouterr().out
    assert "Replaced page" in again
    assert the_log(folder).startswith(text + "===== ")
    assert the_log(folder).endswith(again + "===== exit 0\n\n")
    assert sys.stdout is not None and not isinstance(sys.stdout, yt2html.LoggedStream)


def test_progress_lines_colours_and_yt_dlp_writing(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("YT2HTML_LOG", str(tmp_path))

    def run(argv):
        print("[download]   1.0% of 5MiB\r[download]  50.0% of 5MiB\r"
              "[download] 100% of 5MiB in 00:01\n", end="")
        # yt-dlp writes through write_string(), to the stream's buffer when it has one
        yt_dlp.utils.write_string("\x1b[0;33mWARNING:\x1b[0m [youtube] Retrying\n", sys.stderr)
        print("a line end after a carriage return\r\n", end="")
        print("half a line", end="", flush=True)   # the run ends without a line end
        return 0

    monkeypatch.setattr(yt2html, "run_command", run)
    assert yt2html.main(["X"]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("[download]   1.0% of 5MiB\r")   # the console unchanged
    assert "\x1b[0;33mWARNING:" in captured.err
    lines = the_log(tmp_path)[:-1].split("\n")[2:-2]
    assert lines == ["[download] 100% of 5MiB in 00:01", "WARNING: [youtube] Retrying",
                     "a line end after a carriage return", "half a line"]


@pytest.mark.parametrize("stop, code", [
    (SystemExit(2), "2"),
    (KeyboardInterrupt(), "stopped (Ctrl+C)"),
    (RuntimeError("broken"), "error: broken"),
])
def test_how_a_run_ended(monkeypatch, tmp_path, stop, code):
    monkeypatch.setenv("YT2HTML_LOG", str(tmp_path))

    def run(argv):
        print("before")
        raise stop

    monkeypatch.setattr(yt2html, "run_command", run)
    with pytest.raises(type(stop)):
        yt2html.main(["X"])
    assert the_log(tmp_path).endswith(f"before\n===== exit {code}\n\n")
    assert not isinstance(sys.stdout, yt2html.LoggedStream)


def test_a_bad_option_is_logged_with_its_message(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("YT2HTML_LOG", str(tmp_path))
    with pytest.raises(SystemExit):
        yt2html.main(["X", "--json", "fill"])
    message = "argument --json: 'fill' is not a parameter"
    assert message in capsys.readouterr().err
    text = the_log(tmp_path)
    assert "$ yt2html X --json fill\n" in text and message in text
    assert text.endswith("===== exit 2\n\n")


def test_without_the_variable_nothing_is_written(monkeypatch, tmp_path, info_file):
    monkeypatch.delenv("YT2HTML_LOG", raising=False)
    monkeypatch.chdir(tmp_path)
    before = sorted(tmp_path.rglob("*"))
    assert yt2html.main(["--page", "load", str(info_file), "-o", str(info_file.parent)]) == 0
    assert not [path for path in sorted(tmp_path.rglob("*")) if path not in before
                and path.suffix == ".log"]


def test_a_log_that_cannot_be_written_does_not_stop_the_run(monkeypatch, tmp_path, info_file,
                                                            capsys):
    blocked = tmp_path / "file"
    blocked.write_text("not a folder", encoding="utf-8")
    monkeypatch.setenv("YT2HTML_LOG", str(blocked))
    assert yt2html.main(["--page", "load", str(info_file), "-o", str(info_file.parent)]) == 0
    out = capsys.readouterr().out
    assert out.startswith(f"[yt2html] Note: YT2HTML_LOG: no log can be written in {blocked} (")
    assert out.split("\n")[0].endswith("); this run is not logged.")
    assert "Replaced page" in out or "Saved page" in out


def test_the_log_stream_has_no_buffer_and_passes_the_rest_on():
    console = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n")
    stream = yt2html.LoggedStream(console, io.StringIO())
    assert not hasattr(stream, "buffer")
    assert stream.encoding == "utf-8" and stream.isatty() is False


def test_both_console_streams_take_any_character(monkeypatch):
    # without a buffer in the service mode, yt-dlp writes text, also to stderr:
    # a character the console's code page lacks must not stop the run
    for name in ("stdout", "stderr"):
        # newline="\n": on Windows a text stream would write "\r\n" for "\n"
        monkeypatch.setattr(sys, name, io.TextIOWrapper(io.BytesIO(), encoding="cp1250",
                                                        newline="\n"))
    yt2html.readable_output()
    for stream in (sys.stdout, sys.stderr):
        stream.write("Title \uff5c part \uff1a one\n")
        stream.flush()
        assert stream.buffer.getvalue() == b"Title ? part ? one\n"



def test_the_tests_leave_the_user_s_log_alone():
    """A test that does not set YT2HTML_LOG itself never writes to the log
    of the computer it runs on (run the tests with the variable set)."""
    assert yt2html.SERVICE_LOG_ENV not in os.environ
