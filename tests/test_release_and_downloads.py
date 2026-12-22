from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import download_tools
from downloader import save_unique
import updater


def release_with_asset(repository, tag, name, content):
    return {
        "tag_name": tag,
        "assets": [{
            "name": name,
            "state": "uploaded",
            "size": len(content),
            "digest": "sha256:" + hashlib.sha256(content).hexdigest(),
            "browser_download_url": f"https://github.com/{repository}/releases/download/{tag}/{name}",
        }],
    }


class DownloadTests(unittest.TestCase):
    def test_duplicates_keep_existing_files_and_return_saved_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            existing = folder / "clip.mp4"
            existing.write_bytes(b"original")
            sources = [folder / f"staged-{index}.mp4" for index in range(2)]
            for source in sources:
                source.write_bytes(source.name.encode())
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda source: save_unique(source, existing), sources))

            self.assertEqual(existing.read_bytes(), b"original")
            self.assertEqual({path.name for path in results}, {"clip (2).mp4", "clip (3).mp4"})
            for source, result in zip(sources, results):
                self.assertEqual(result.read_bytes(), source.name.encode())


class UpdateTests(unittest.TestCase):
    def test_installer_only_offered_for_a_newer_version(self):
        release = release_with_asset(updater.REPOSITORY, "v2.5.0", updater.INSTALLER_NAME, b"installer")
        with patch.object(updater, "latest_release", return_value=release):
            self.assertEqual(updater.find_update("2.4.0").version, "2.5.0")
            self.assertIsNone(updater.find_update("2.5.0"))

    def test_checks_only_installed_tools_and_does_not_downgrade(self):
        yt_dlp, _, deno = download_tools.TOOLS
        releases = {
            yt_dlp.repository: release_with_asset(yt_dlp.repository, "2026.12.20", yt_dlp.asset_name, b"new"),
            deno.repository: {"tag_name": "v2.9.9"},
        }
        with tempfile.TemporaryDirectory() as temporary:
            runtime = Path(temporary)
            versions = {"yt-dlp.exe": (2026, 12, 12), "deno.exe": (2, 9, 10)}
            for executable in versions:
                (runtime / executable).touch()
            with (
                patch.object(download_tools, "latest_release", side_effect=releases.__getitem__) as latest,
                patch.object(download_tools, "installed_version", side_effect=lambda path, _: versions[path.name]),
            ):
                updates, errors = download_tools.check_tool_updates(runtime)

            self.assertEqual(latest.call_count, 2)
            self.assertEqual(errors, [])
            self.assertEqual([(tool.name, asset.version) for tool, asset in updates], [("yt-dlp", "2026.12.20")])

    def test_ffmpeg_archive_is_verified_before_replacing_either_tool(self):
        _, ffmpeg, _ = download_tools.TOOLS
        archive = io.BytesIO()
        with ZipFile(archive, "w") as package:
            package.writestr("ffmpeg-release/bin/ffmpeg.exe", b"new ffmpeg")
            package.writestr("ffmpeg-release/bin/ffprobe.exe", b"new ffprobe")
        content = archive.getvalue()
        release = release_with_asset(ffmpeg.repository, "9.2", ffmpeg.asset_name.format(tag="9.2"), content)
        asset = download_tools.tool_release(ffmpeg, release)

        with tempfile.TemporaryDirectory() as temporary:
            runtime = Path(temporary)
            for name in ffmpeg.executables:
                (runtime / name).write_bytes(b"old")
            damaged = bytes([content[0] ^ 1]) + content[1:]
            with patch.object(updater, "open_release_url", return_value=io.BytesIO(damaged)):
                with self.assertRaisesRegex(RuntimeError, "checksum"):
                    download_tools.install_tool(runtime, ffmpeg, asset, lambda _: None, threading.Event())
            for name in ffmpeg.executables:
                self.assertEqual((runtime / name).read_bytes(), b"old")

            with patch.object(updater, "open_release_url", return_value=io.BytesIO(content)):
                download_tools.install_tool(runtime, ffmpeg, asset, lambda _: None, threading.Event())
            self.assertEqual((runtime / "ffmpeg.exe").read_bytes(), b"new ffmpeg")
            self.assertEqual((runtime / "ffprobe.exe").read_bytes(), b"new ffprobe")


if __name__ == "__main__":
    unittest.main()
