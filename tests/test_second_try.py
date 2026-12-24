"""The second try of an import after HTTP 403 or a bot check, and how it is reported, no network:
python -m unittest discover tests"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), HERE]
import main  # noqa: E402
import no_network  # noqa: E402

no_network.install()

BLOCKED = "ERROR: [youtube] abc: Sign in to confirm you’re not a bot. Use --cookies-from-browser"
REFUSED = "ERROR: unable to download video data: HTTP Error 403: Forbidden"
NO_FORMAT = "ERROR: [youtube] abc: Requested format is not available. Use --list-formats"
APP_RULE = re.compile(r"^[a-z][a-z0-9_.-]{0,39}$")  # runner.py ERROR_CODE, sources/host.py _CAUSE_CODE
SERVER_RULE = re.compile(r"^[\w.:/-]{1,120}$")  # server/src/telemetry.ts eventFrom: the hint of a group
VIDEO = "YJfHuATJYsQ"


class Cancelled(Exception):
    """The app's (runner.py)."""


class SecondTry(unittest.TestCase):
    """main._download with `call_with` standing for yt-dlp: each call takes the next outcome (None: it works)."""

    def setUp(self):
        self.addCleanup(patch.stopall)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = folder.name
        self.addCleanup(main.setup, {"settings": {}})
        main.setup({"settings": {}, "dataDir": self.data, "locale": "en", "appVersion": "4.4.6", "version": "1.0.10",
                    "features": ["actions"]})
        self.waits, self.calls, self.said = [], [], []
        self.anonymous, self.signed = [], []
        self.ready = False
        patch.object(main, "_wait", side_effect=self.wait).start()
        patch.object(main, "_chromium", return_value=("Edge", "msedge.exe")).start()
        patch.object(main, "_has_js_runtime", return_value=True).start()
        self.update = patch.object(main, "update_yt_dlp", return_value=False).start()
        patch.object(main, "_signed_in_now", side_effect=lambda: self.ready).start()

    def wait(self, seconds, cancel):
        self.waits.append(seconds)
        if cancel:
            cancel()

    def call_with(self, account, logger):
        self.calls.append(account)
        outcome = (self.signed if account else self.anonymous).pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if outcome:
            raise RuntimeError(outcome)
        return {"account": account}

    def download(self, cancel=None):
        return main._download(self.call_with, lambda p, m: self.said.append(m), cancel, VIDEO)

    def fails(self, *anonymous, signed=(), cls=main.YouTubeError):
        self.anonymous, self.signed = list(anonymous), list(signed)
        self.calls.clear(), self.waits.clear(), self.said.clear()
        with self.assertRaises(cls) as caught:
            self.download()
        self.assertEqual((self.anonymous, self.signed), ([], []))
        code = getattr(caught.exception, "error_code", None)
        if code:
            self.assertRegex(code, APP_RULE)
        return caught.exception

    def works(self, *anonymous, signed=()):
        self.anonymous, self.signed = [*anonymous, None], list(signed)
        self.calls.clear(), self.waits.clear(), self.said.clear()
        self.assertTrue(self.download())

    # ---- when, how long, how often

    def test_a_403_is_tried_once_more_after_10_to_20_seconds(self):
        self.works(REFUSED)
        self.assertEqual(self.calls, [False, False])
        self.assertEqual(len(self.waits), 1)
        self.assertTrue(10 <= self.waits[0] <= 20)
        self.assertEqual(self.said, [f"YouTube refused to send the file; trying once more in {self.waits[0]} s…"])

    def test_two_403s_end_with_the_same_message_as_before(self):
        err = self.fails(REFUSED, REFUSED)
        self.assertEqual(str(err), str(main.readable_error("changed", RuntimeError(REFUSED))))
        self.assertEqual(self.calls, [False, False])
        self.assertEqual(err.error_code, "changed.http403.t403.v1.0.10.ok0")

    def test_a_bot_check_is_tried_once_more_before_the_sign_in_is_offered(self):
        self.works(BLOCKED)
        self.assertEqual(self.calls, [False, False])
        self.assertTrue(10 <= self.waits[0] <= 20)
        err = self.fails(BLOCKED, BLOCKED)
        self.assertEqual(err.kind, "signin-needed")
        self.assertEqual(err.action["id"], "signin")
        self.assertEqual(err.error_code, "signin-needed.tbot.v1.0.10.ok1")

    def test_the_wait_differs_and_stays_in_its_limits(self):
        for _ in range(60):
            self.anonymous = [REFUSED, None]
            self.download()
        self.assertGreater(len(set(self.waits)), 3)
        self.assertTrue(all(10 <= w <= 20 for w in self.waits))

    def test_a_failure_that_cannot_be_helped_is_not_slowed_down(self):
        for message, code in (
            ("ERROR: [youtube] abc: Private video. Sign in if you've been granted access", "private"),
            ("ERROR: [youtube] abc: Video unavailable. This video has been removed by the uploader", "unavailable"),
            ("ERROR: [youtube] abc: Sign in to confirm your age. This video may be inappropriate", "age_restricted"),
            ("ERROR: [youtube] abc: Join this channel to get access to members-only content", "members_only"),
            ("ERROR: unable to download webpage: HTTP Error 429: Too Many Requests", "rate_limited"),
            ("ERROR: unable to download webpage: <urlopen error timed out>", "network"),
            (NO_FORMAT, "changed.format"),
            ("ERROR: [youtube] abc: No video formats found! HTTP Error 403: Forbidden", "changed.format"),
        ):
            with self.subTest(code=code):
                err = self.fails(message, cls=Exception)
                self.assertEqual(err.error_code, code)
                self.assertEqual((self.calls, self.waits, self.said), ([False], [], []))
        self.assertEqual(self.counts(), {})

    def test_a_second_try_that_meets_another_reason_says_so_and_stops(self):
        cases = ((REFUSED, NO_FORMAT, "changed.format.t403"), (REFUSED, BLOCKED, "signin-needed.t403"),
                 (BLOCKED, REFUSED, "changed.http403.tbot"),
                 (REFUSED, "ERROR: [youtube] abc: Private video", "private.t403"),
                 (REFUSED, "ERROR: something nobody has seen before", "other.t403"))
        for first, then, code in cases:
            with self.subTest(code=code):
                err = self.fails(first, then, cls=Exception)
                self.assertEqual(err.error_code, code + ".v1.0.10.ok0")
                self.assertEqual((len(self.calls), len(self.waits)), (2, 1))

    def test_a_newer_yt_dlp_is_used_for_the_second_try_not_for_a_third(self):
        self.update.return_value = True
        self.fails(REFUSED, REFUSED)
        self.assertEqual((len(self.calls), len(self.waits)), (2, 1))
        self.update.assert_called_once()
        self.update.reset_mock()
        self.fails(NO_FORMAT, REFUSED)  # as before: a new yt-dlp tries a missing format again, at once
        self.assertEqual((len(self.calls), self.waits), (2, []))

    # ---- cancel

    def test_cancelling_during_the_wait_stops_at_once(self):
        patch.stopall()
        patch.object(main, "_chromium", return_value=("Edge", "msedge.exe")).start()
        patch.object(main, "update_yt_dlp", return_value=False).start()
        for reason in (REFUSED, BLOCKED):
            self.calls.clear()
            self.anonymous = [reason, None]
            started, asked = time.monotonic(), []

            def cancel():
                if self.calls:
                    asked.append(1)
                    if time.monotonic() - started > 0.3:
                        raise Cancelled("cancelled")

            with self.assertRaises(Cancelled) as caught:
                self.download(cancel)
            self.assertLess(time.monotonic() - started, 1.5)  # the app kills the call 3 s after a cancel
            self.assertGreater(len(asked), 1)
            self.assertEqual(self.calls, [False])
            self.assertFalse(hasattr(caught.exception, "error_code"))

    def test_cancelling_the_second_try_itself_is_not_a_failure(self):
        self.works(REFUSED)
        err = self.fails(REFUSED, Cancelled("cancelled"), cls=Cancelled)
        self.assertFalse(hasattr(err, "error_code"))
        self.assertEqual(self.counts(), {"403": 1})  # still there for the next report

    # ---- the sign-in

    def test_a_sign_in_that_works_is_used_at_once(self):
        self.ready = True
        self.anonymous, self.signed = [BLOCKED], [None]
        self.assertEqual(self.download(), {"account": True})
        self.assertEqual((self.calls, self.waits), ([False, True], []))
        self.assertFalse(main._blocked_before(VIDEO))  # never tried again: not remembered

    def test_signed_in_a_403_gets_the_second_try(self):
        self.ready = True
        self.anonymous, self.signed = [BLOCKED], [REFUSED, None]
        self.assertEqual(self.download(), {"account": True})
        self.assertEqual(self.calls, [False, True, True])
        self.assertTrue(10 <= self.waits[0] <= 20)
        err = self.fails(BLOCKED, signed=[REFUSED, REFUSED])
        self.assertEqual(self.calls, [False, True, True])
        self.assertEqual(err.error_code, "changed.http403.t403.v1.0.10.ok1")
        self.assertEqual(main._account_paused_until(), 0)

    def test_only_one_second_try_in_an_import_with_and_without_the_sign_in(self):
        self.ready = True
        err = self.fails(REFUSED, BLOCKED, signed=[REFUSED])
        self.assertEqual((self.calls, len(self.waits)), ([False, False, True], 1))
        self.assertEqual(err.error_code, "changed.http403.t403.v1.0.10.ok0")

    def test_a_paused_account_gets_the_second_try_first(self):
        self.ready = True
        main._pause_account("test")
        self.works(BLOCKED)
        self.assertEqual((self.calls, len(self.waits)), ([False, False], 1))
        self.assertEqual(self.fails(BLOCKED, BLOCKED).error_code, "account-paused.tbot.v1.0.10.ok1")

    def test_without_chrome_or_edge_the_three_waits_stay(self):
        main._chromium.return_value = None
        err = self.fails(BLOCKED, BLOCKED, BLOCKED, BLOCKED)
        self.assertEqual(self.waits, list(main.BLOCKED_RETRY_DELAYS_SEC))
        self.assertEqual(err.error_code, "blocked.tbot.v1.0.10.ok0")
        self.works(REFUSED)
        self.assertTrue(10 <= self.waits[0] <= 20)

    def test_a_cancel_with_the_sign_in_is_not_a_warning_sign(self):
        self.ready = True
        for warning in ("HTTP Error 429: Too Many Requests", "cookies are no longer valid"):
            def call_with(account, logger):
                self.calls.append(account)
                if len(self.calls) == 3:
                    logger.warning(warning)
                    raise Cancelled("cancelled")
                raise RuntimeError(REFUSED if account else BLOCKED)
            self.calls.clear()
            with self.assertRaises(Cancelled):
                main._download(call_with, None, None, VIDEO)
            self.assertEqual(self.calls, [False, True, True])
            self.assertEqual(main._account_paused_until(), 0)
            self.assertFalse(os.path.exists(main._refresh_marker()))

    # ---- the memory of blocked videos

    def test_asking_again_does_not_make_the_memory_longer(self):
        main._chromium.return_value = None
        self.fails(BLOCKED, BLOCKED, BLOCKED, BLOCKED)
        with open(main._blocked_file(), "w", encoding="utf-8") as f:
            json.dump({VIDEO: time.time() - 5 * 3600}, f)
        self.assertEqual(self.fails(BLOCKED).error_code, "blocked.again")
        self.assertLess(main._read_blocked()[VIDEO], time.time() - 4 * 3600)

    def test_only_a_video_blocked_twice_is_remembered(self):
        self.fails(REFUSED, REFUSED)
        self.assertFalse(main._blocked_before(VIDEO))
        self.fails(BLOCKED, BLOCKED)
        self.assertTrue(main._blocked_before(VIDEO))
        err = self.fails(BLOCKED)  # asked again: no wait, the sign-in at once
        self.assertEqual((self.waits, err.error_code), ([], "signin-needed"))
        self.works(REFUSED)  # forgotten once it works
        self.assertFalse(main._blocked_before(VIDEO))

    # ---- the report

    def counts(self):
        folder = os.path.join(self.data, "second-try")
        names = [n.split("-")[0] for n in os.listdir(folder)] if os.path.isdir(folder) else []
        return {first: names.count(first) for first in sorted(set(names))}

    def test_the_next_failure_tells_how_many_worked_once(self):
        for _ in range(3):
            self.works(REFUSED)
        self.works(BLOCKED)
        self.assertEqual(self.counts(), {"403": 3, "bot": 1})
        self.assertEqual(self.fails(REFUSED, REFUSED).error_code, "changed.http403.t403.v1.0.10.ok3")
        self.assertEqual(self.counts(), {"bot": 1})
        self.assertEqual(self.fails(REFUSED, REFUSED).error_code, "changed.http403.t403.v1.0.10.ok0")
        for _ in range(12):
            self.works(REFUSED)
        self.assertEqual(self.fails(REFUSED, REFUSED).error_code, "changed.http403.t403.v1.0.10.ok9")

    def test_nothing_about_the_video_is_kept_or_reported(self):
        self.works(REFUSED)
        name, = os.listdir(os.path.join(self.data, "second-try"))
        self.assertRegex(name, r"^403-\w{8}$")
        self.assertEqual(os.path.getsize(os.path.join(self.data, "second-try", name)), 0)
        self.assertNotIn(VIDEO.lower(), self.fails(REFUSED, REFUSED).error_code.lower())

    def test_an_unwritable_count_never_fails_an_import(self):
        path = os.path.join(self.data, "second-try")
        open(path, "wb").close()  # a file where the folder should be
        self.works(REFUSED)
        os.remove(path)
        self.assertEqual(self.fails(REFUSED, REFUSED).error_code, "changed.http403.t403.v1.0.10.ok0")
        self.works(REFUSED)
        with patch.object(main.os, "remove", side_effect=PermissionError("in use")):
            self.assertEqual(self.fails(REFUSED, REFUSED).error_code, "changed.http403.t403.v1.0.10.ok0")
        self.assertEqual(self.fails(REFUSED, REFUSED).error_code, "changed.http403.t403.v1.0.10.ok1")  # not lost
        main._context["dataDir"] = None
        self.works(REFUSED)
        self.assertEqual(self.fails(REFUSED, REFUSED).error_code, "changed.http403.t403.v1.0.10.ok0")

    def test_imports_at_the_same_time_keep_each_others_counts(self):
        for _ in range(5):
            self.works(BLOCKED)
        script = ("import sys; sys.path.insert(0, sys.argv[1]); import main\n"
                  "main._context['dataDir'] = sys.argv[2]; second = main._SecondTry(); second.first = '403'\n"
                  "for _ in range(2): second.worked()\n")
        running = [subprocess.Popen([sys.executable, "-B", "-c", script, os.path.join(HERE, ".."), self.data],
                                    stdout=subprocess.DEVNULL) for _ in range(4)]
        self.assertEqual([p.wait(60) for p in running], [0, 0, 0, 0])
        self.assertEqual(self.counts(), {"403": 8, "bot": 5})
        self.assertEqual(self.fails(REFUSED, REFUSED).error_code, "changed.http403.t403.v1.0.10.ok8")
        self.assertEqual(self.counts(), {"bot": 5})

    def test_every_code_fits_the_app_and_the_server(self):
        codes = {c + end for _, c in main._CHANGED_CODES for end in ("", ".nojs")} | {"changed", "changed.nojs", "other"}
        codes |= {c for c, _ in main._CAUSE_CODES} | {"blocked", "signin-needed", "signin-expired", "account-cap",
                  "signin-expired-import", "account-paused", "signin-closed", "signin-timeout", "signin-failed",
                  "signin-browser", "cookies"}
        for base in codes:
            for first in ("403", "bot"):
                second, exc = main._SecondTry(), RuntimeError("x")
                second.first, exc.error_code = first, base
                second.mark(exc)
                self.assertEqual(exc.error_code, f"{base}.t{first}.v1.0.10.ok0")
                self.assertRegex(exc.error_code, APP_RULE)
                self.assertRegex(f"job:progress.acquire_note:source.failed:{exc.error_code}", SERVER_RULE)

    def test_a_code_too_long_for_the_app_stays_as_it_was(self):
        main._context["version"] = "1.0.10.20261224.1"
        self.assertEqual(self.fails(REFUSED, REFUSED).error_code, "changed.http403")


class Resolve(unittest.TestCase):
    """main.resolve with a yt-dlp that is refused first and then leaves `files`."""

    def resolve(self, files):
        self.addCleanup(patch.stopall)
        temporary = tempfile.TemporaryDirectory(prefix="song [1] ")  # brackets mean something to glob
        self.addCleanup(temporary.cleanup)
        folder, seen = os.path.join(temporary.name, "audio"), []
        os.mkdir(folder)
        self.addCleanup(main.setup, {"settings": {}})
        self.data = os.path.join(temporary.name, "data")
        main.setup({"settings": {}, "dataDir": self.data, "locale": "en", "appVersion": "4.4.6", "version": "1.0.10"})

        def leave(names):
            for name in names:
                open(os.path.join(folder, name), "wb").close()

        class YDL:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return None

            def extract_info(self, url, download):
                seen.append(sorted(os.listdir(folder)))
                if len(seen) == 1:
                    leave(["raw_audio.webm.part", "raw_audio.webm.ytdl", "raw_audio.en.vtt"])
                    raise RuntimeError(REFUSED)
                leave(files)
                return {"id": VIDEO}

        leave(["other.txt"])
        for name, value in (("_wait", None), ("update_yt_dlp", False), ("ensure_js_runtime", None), ("_chromium", None),
                            ("_has_js_runtime", True)):
            patch.object(main, name, return_value=value).start()
        patch.object(main, "_ydl", side_effect=lambda *a, **k: YDL()).start()
        try:
            return folder, main.resolve(f"https://youtu.be/{VIDEO}", folder, lambda *a: None, lambda: None)
        finally:
            self.assertEqual(seen, [["other.txt"], ["other.txt"]])  # nothing of the first try is left

    def test_the_second_try_starts_with_an_empty_folder(self):
        folder, got = self.resolve(["raw_audio.m4a", "raw_audio.ja.vtt"])
        self.assertEqual(got["audio_path"], os.path.join(folder, "raw_audio.m4a"))
        self.assertEqual([s["lang"] for s in got["subtitles"]], ["ja"])
        self.assertEqual(os.listdir(self.data), ["second-try"])

    def test_a_second_try_without_a_file_did_not_work(self):
        with self.assertRaises(main.NoAudio) as caught:
            self.resolve([])
        self.assertEqual(caught.exception.error_code, "no_audio.t403.v1.0.10.ok0")
        self.assertEqual(main.NoAudio.error_code, "no_audio")


if __name__ == "__main__":
    unittest.main()
