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
        main._path_found.clear()
        self.addCleanup(main._path_found.clear)
        self.serve(archive())

    def version(self, path):
        own = os.path.basename(os.path.dirname(path)).startswith(main.DENO_VERSION)
        return (2, 9, 8) if own else self.versions.get(os.path.basename(path), ())

    def serve(self, data, sha256=None):
        url = "https://example.invalid/deno.zip"
        patch.object(main, "DENO_DOWNLOADS", {
            ("win32", "AMD64"): (url, sha256 or hashlib.sha256(data).hexdigest())}).start()
        self.fetch = patch.object(main.urllib.request, "urlopen", side_effect=lambda *a, **k: io.BytesIO(data)).start()

    def install(self, name, version):
        (self.bin / name).write_bytes(b"x")
        self.versions[name] = version
        main._path_found.clear()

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


class Pins(unittest.TestCase):
    def test_every_download_is_a_release_with_a_checksum(self):
        self.assertEqual(set(main.DENO_DOWNLOADS), {("darwin", "arm64"), ("win32", "AMD64"), ("win32", "ARM64")})
        for url, sha256 in main.DENO_DOWNLOADS.values():
            self.assertTrue(url.startswith(f"https://github.com/denoland/deno/releases/download/v{main.DENO_VERSION}/"))
            self.assertRegex(sha256, r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
