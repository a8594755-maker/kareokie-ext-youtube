"""The JavaScript runtime for yt-dlp, no network: python -m unittest discover tests"""

import hashlib
import io
import os
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import main  # noqa: E402

NO_FORMAT = "ERROR: [youtube] abc: Requested format is not available. Use --list-formats"
REFUSED = "ERROR: unable to download video data: HTTP Error 403: Forbidden"


class Cancelled(Exception):
    pass


def archive(name="deno.exe", body=b"runtime"):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(name, body)
    return out.getvalue()


class Runtime(unittest.TestCase):
    """As on a Windows PC, whatever this one is."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name) / "data"
        self.bin = Path(temporary.name) / "bin"
        self.bin.mkdir()
        self.addCleanup(main.setup, dict(main._context))
        main.setup({"dataDir": str(self.data), "locale": "en", "appVersion": "4.4.6"})
        self.addCleanup(patch.stopall)
        patch.object(main.sys, "platform", "win32").start()
        patch.object(main.platform, "machine", return_value="AMD64").start()
        patch.object(main, "DENO_EXE", "deno.exe").start()
        patch.object(main, "_bundled_version", return_value="2026.10.26").start()
        patch.dict(main.os.environ, {"PATH": str(self.bin)}).start()
        self.versions = {}
        patch.object(main, "_exe_version", side_effect=self.version).start()
        self.serve(archive())

    def version(self, path):
        own = os.path.basename(os.path.dirname(path)).startswith(main.DENO_VERSION)
        return (2, 9, 8) if own else self.versions.get(os.path.basename(path), ())

    def serve(self, data, sha256=None):
        url = "https://example.invalid/deno.zip"
        patch.object(main, "DENO_DOWNLOADS", {
            ("win32", "amd64"): (url, sha256 or hashlib.sha256(data).hexdigest())}).start()
        self.fetch = patch.object(main.urllib.request, "urlopen", side_effect=lambda *a, **k: io.BytesIO(data)).start()

    def install(self, name, version):
        (self.bin / name).write_bytes(b"x")
        self.versions[name] = version

    def deno(self):
        return self.data / "deno" / main.DENO_VERSION / "deno.exe"

    def test_a_pc_without_a_runtime_gets_deno_once(self):
        said = []
        path = main.ensure_js_runtime(lambda pct, text: said.append((pct, text)))
        self.assertEqual(path, str(self.deno()))
        self.assertEqual(self.deno().read_bytes(), b"runtime")
        self.assertEqual(main._js_runtimes(), {"deno": {"path": path}})
        self.assertTrue(said and all(pct is None and "deno" in text for pct, text in said))
        self.assertEqual(sorted(os.listdir(self.data / "deno")), [main.DENO_VERSION])
        self.assertEqual(main.ensure_js_runtime(), path)
        self.assertEqual(self.fetch.call_count, 1)

    def test_a_runtime_on_path_is_used_and_nothing_is_downloaded(self):
        self.install("node.exe", (24, 1, 0))
        node = str(self.bin / "node.exe")
        self.assertEqual(main.ensure_js_runtime(), node)
        self.assertEqual(main._js_runtimes(), {"node": {"path": node}})
        self.fetch.assert_not_called()

    def test_a_runtime_too_old_or_one_that_does_not_start_does_not_count(self):
        for version in ((20, 9, 0), ()):
            with self.subTest(version=version):
                self.install("node.exe", version)
                self.assertFalse(main._has_js_runtime())
        self.assertEqual(main.ensure_js_runtime(), str(self.deno()))
        self.assertNotIn("node", main._js_runtimes())

    def test_the_song_folder_is_never_searched(self):
        self.install("node.exe", (24, 0, 0))
        with patch.dict(main.os.environ, {"PATH": os.pathsep.join(["", ".", "bin"])}), \
             patch.object(main.os, "getcwd", return_value=str(self.bin)):
            self.assertFalse(main._has_js_runtime())

    def test_a_wrong_checksum_is_refused_and_the_import_goes_on(self):
        self.serve(archive(), sha256="0" * 64)
        self.assertIsNone(main.ensure_js_runtime())
        self.assertFalse(self.deno().exists())
        self.assertEqual(main.ensure_js_runtime(), None)  # not 41 MB again on every import
        self.assertEqual(self.fetch.call_count, 1)
        old = time.time() - main.RECHECK_AFTER_ERROR_SEC - 1
        os.utime(self.data / "deno" / ".failed", (old, old))
        self.serve(archive())
        self.assertEqual(main.ensure_js_runtime(), str(self.deno()))

    def test_a_deno_that_does_not_start_is_not_kept(self):
        with patch.object(main, "_exe_version", return_value=()):
            self.assertIsNone(main.ensure_js_runtime())
        self.assertFalse(self.deno().exists())

    def test_cancelling_stops_the_download(self):
        def cancel():
            raise Cancelled
        with self.assertRaises(Cancelled):
            main.ensure_js_runtime(cancel=cancel)
        self.assertEqual(os.listdir(self.data / "deno"), [])

    def test_a_slow_download_keeps_talking(self):
        said = []
        with patch.object(main, "DENO_PROGRESS_EVERY_SEC", 0):
            main.ensure_js_runtime(lambda pct, text: said.append(text))
        self.assertGreater(len(said), 1)

    def test_a_scanner_holding_the_new_file_is_waited_for(self):
        real, tries = os.replace, []

        def busy(source, dest):
            tries.append(dest)
            if len(tries) < 3:
                raise PermissionError(5, "Access is denied")
            return real(source, dest)
        with patch.object(main.os, "replace", side_effect=busy), patch.object(main.time, "sleep"):
            self.assertEqual(main.ensure_js_runtime(), str(self.deno()))

    def test_yt_dlp_never_looks_for_a_runtime_by_name(self):
        self.assertEqual(main._js_runtimes(), {})  # by name it would start in the song folder

    def test_our_deno_broken_later_is_downloaded_again(self):
        path = main.ensure_js_runtime()
        # (broken until it is fetched again)
        with patch.object(main, "_exe_version", side_effect=lambda p: (2, 9, 8) if self.fetch.call_count > 1 else ()):
            self.assertEqual(main.ensure_js_runtime(), path)
        self.assertEqual(self.fetch.call_count, 2)

    def test_our_deno_blocked_leaves_the_users_own(self):
        main.ensure_js_runtime()
        self.install("deno.exe", (2, 9, 9))
        with patch.object(main, "_exe_version", side_effect=lambda p: (2, 9, 9) if str(self.bin) in p else ()):
            self.assertEqual(main.ensure_js_runtime(), str(self.bin / "deno.exe"))

    def test_a_folder_that_cannot_be_written_never_stops_an_import(self):
        with patch.object(main.os, "makedirs", side_effect=PermissionError):
            self.assertIsNone(main.ensure_js_runtime())
        with patch.object(main, "_take_lock", return_value=None), patch.object(main, "_wait") as wait:
            self.assertIsNone(main.ensure_js_runtime())
            wait.assert_not_called()
        real = open

        def full(path, mode="r", *a, **k):
            if "w" in mode:
                raise OSError(28, "No space left on device")
            return real(path, mode, *a, **k)
        with patch("builtins.open", side_effect=full):
            self.assertIsNone(main.ensure_js_runtime())
        self.assertEqual(os.listdir(self.data / "deno"), [])

    def test_an_import_waits_for_the_one_that_downloads(self):
        root = self.data / "deno"
        root.mkdir(parents=True)
        (root / ".lock").touch()

        def other_finishes(seconds, cancel):
            (root / main.DENO_VERSION).mkdir()
            self.deno().write_bytes(b"runtime")
        said = []
        with patch.object(main, "_wait", side_effect=other_finishes):
            self.assertEqual(main.ensure_js_runtime(lambda pct, text: said.append(text)), str(self.deno()))
        self.assertEqual(len(said), 1)
        self.fetch.assert_not_called()

    def test_the_other_import_finishing_first_is_noticed(self):
        real = main._take_lock

        def just_finished(root):
            self.deno().parent.mkdir(parents=True, exist_ok=True)
            self.deno().write_bytes(b"runtime")
            return real(root)
        with patch.object(main, "_take_lock", side_effect=just_finished):
            self.assertEqual(main.ensure_js_runtime(), str(self.deno()))
        self.fetch.assert_not_called()
        self.assertEqual(os.listdir(self.data / "deno"), [main.DENO_VERSION])

    def test_an_old_failure_does_not_end_the_waiting(self):
        root = self.data / "deno"
        root.mkdir(parents=True)
        for name in (".lock", ".failed"):
            (root / name).touch()
        old = time.time() - main.RECHECK_AFTER_ERROR_SEC - 1
        os.utime(root / ".failed", (old, old))
        turns = []

        def turn(seconds, cancel):
            turns.append(1)
            if len(turns) == 3:
                self.deno().parent.mkdir()
                self.deno().write_bytes(b"runtime")
        with patch.object(main, "_wait", side_effect=turn):
            self.assertEqual(main.ensure_js_runtime(), str(self.deno()))
        self.assertEqual(len(turns), 3)

    def test_what_a_killed_download_left_goes_and_a_running_one_stays(self):
        root = self.data / "deno"
        for name in ("2.0.0", "2.9.8.1.tmp", "2.9.8.2.tmp"):
            (root / name).mkdir(parents=True)
        old = time.time() - main.LOCK_STALE_SEC - 1
        os.utime(root / "2.9.8.1.tmp", (old, old))
        main.ensure_js_runtime()
        self.assertEqual(sorted(os.listdir(root)), [main.DENO_VERSION, "2.9.8.2.tmp"])

    def test_an_endless_answer_is_cut_off(self):
        with patch.object(main, "DENO_MAX_BYTES", 10):
            self.assertIsNone(main.ensure_js_runtime())
        self.assertEqual(os.listdir(self.data / "deno"), [".failed"])

    def test_the_mac_gets_its_own_file(self):
        self.serve(archive("deno"))
        with patch.object(main.sys, "platform", "darwin"), patch.object(main.platform, "machine", return_value="arm64"), \
             patch.object(main, "DENO_EXE", "deno"), patch.object(main, "_mac_runtimes", return_value={}), \
             patch.dict(main.DENO_DOWNLOADS, {("darwin", "arm64"): main.DENO_DOWNLOADS[("win32", "amd64")]}), \
             patch.object(main, "_no_quarantine") as unmarked:
            self.assertEqual(main.ensure_js_runtime(), str(self.deno().with_name("deno")))
            unmarked.assert_called_once()

    def test_every_message_fits_the_app_and_every_code_too(self):
        for machine in ("AMD64", "x86"):
            for lang in main.MESSAGES["changed"]:
                with self.subTest(machine=machine, lang=lang), patch.object(main, "_lang", return_value=lang), \
                     patch.object(main.platform, "machine", return_value=machine):
                    err = main.readable_error("changed", RuntimeError(NO_FORMAT))
                    self.assertLess(len(str(err)), 380)
                    self.assertEqual("deno" in str(err), machine == "AMD64")
        for _, code in main._CHANGED_CODES:
            self.assertRegex(code + ".nojs", r"^[a-z][a-z0-9_.-]{0,39}$")

    def test_other_computers_are_left_alone(self):
        with patch.object(main.platform, "machine", return_value="x86"):
            self.assertIsNone(main.ensure_js_runtime())
        with patch.object(main, "_bundled_version", return_value=None):
            self.assertIsNone(main.ensure_js_runtime())
        self.fetch.assert_not_called()

    def test_errors_say_whether_the_runtime_was_there(self):
        def error(message):
            return main.readable_error("changed", RuntimeError(message))
        missing = error(NO_FORMAT)
        self.assertEqual(missing.error_code, "changed.format.nojs")
        self.assertIn("Node.js", str(missing))
        self.assertEqual(error(REFUSED).error_code, "changed.http403.nojs")
        self.install("node.exe", (24, 0, 0))
        self.assertEqual(error(NO_FORMAT).error_code, "changed.format")
        self.assertIn("yt-dlp", str(error(NO_FORMAT)))
        self.assertEqual(error(REFUSED).error_code, "changed.http403")
        for err in (missing, error(REFUSED)):
            self.assertEqual(err.kind, "changed")

    def test_a_403_reads_differently_in_every_language(self):
        self.install("node.exe", (24, 0, 0))
        for lang in main.MESSAGES["changed"]:
            with self.subTest(lang=lang), patch.object(main, "_lang", return_value=lang):
                said = str(main.readable_error("changed", RuntimeError(REFUSED)))
                self.assertIn("403", said)
                self.assertNotEqual(said, str(main.readable_error("changed", RuntimeError(NO_FORMAT))))


class Versions(unittest.TestCase):
    def test_a_program_counts_only_when_it_runs(self):
        self.assertEqual(main._exe_version(sys.executable), sys.version_info[:3])
        with tempfile.TemporaryDirectory() as folder:
            empty = os.path.join(folder, "deno.exe")
            open(empty, "wb").close()
            self.assertEqual(main._exe_version(empty), ())
            self.assertEqual(main._exe_version(os.path.join(folder, "none.exe")), ())
        main._exe_versions.clear()
        with patch.object(main.subprocess, "run", side_effect=main.subprocess.TimeoutExpired("node", 15)) as run:
            for _ in range(3):
                self.assertEqual(main._exe_version(sys.executable), ())
            self.assertEqual(run.call_count, 1)  # one that hangs costs its 15 s once
        with patch.object(main.subprocess, "run") as run:
            run.return_value.returncode, run.return_value.stdout = 1, "error 2.9.8"
            main._exe_versions.clear()
            self.assertEqual(main._exe_version(sys.executable), ())
            self.assertEqual(run.call_args.kwargs["cwd"], os.path.dirname(sys.executable))
        main._exe_versions.clear()


class Pins(unittest.TestCase):
    def test_every_download_is_a_release_with_a_checksum(self):
        self.assertEqual(set(main.DENO_DOWNLOADS), {("darwin", "arm64"), ("win32", "amd64"), ("win32", "arm64")})
        for url, sha256 in main.DENO_DOWNLOADS.values():
            self.assertTrue(url.startswith(f"https://github.com/denoland/deno/releases/download/v{main.DENO_VERSION}/"))
            self.assertRegex(sha256, r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
