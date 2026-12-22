import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
from http.client import HTTPException
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile


USER_DATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
APP_NAME = "MuluhYouTubeDownloader"
legacy_runtime = USER_DATA / "ReelDrop"
default_runtime = legacy_runtime if (legacy_runtime / "yt-dlp.exe").is_file() else USER_DATA / APP_NAME
RUNTIME = Path(os.environ.get("REELDROP_RUNTIME", default_runtime)).resolve()
DESTINATION = Path.home() / "Downloads" / APP_NAME
YTDLP = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
FFMPEG = "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip"
FFMPEG_SHA256 = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"
DENO = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"
H264_MP4 = "h264"
VIDEO = {"mp4", "mkv", H264_MP4}
AUDIO = {"mp3", "m4a", "wav"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def youtube_url(value):
    try:
        parts = urlsplit(value.strip())
    except ValueError:
        return None
    if parts.scheme not in {"https", "http"} or parts.netloc.lower() not in {
        "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"
    }:
        return None
    segments = parts.path.strip("/").split("/")
    if parts.netloc.lower() == "youtu.be" and len(segments) == 1:
        video_id = segments[0]
    elif parts.path == "/watch":
        video_id = parse_qs(parts.query).get("v", [""])[0]
    elif len(segments) == 2 and segments[0] in {"shorts", "live", "embed", "v"}:
        video_id = segments[1]
    else:
        return None
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        return None
    return f"https://www.youtube.com/watch?v={video_id}"


def download_command(tools, url, format_name, quality, folder):
    engine, probe_dir, runtime = tools
    title = "%(title)s [%(id)s]"
    if format_name in VIDEO:
        format_label = "H.264" if format_name == H264_MP4 else format_name
        title += f" [{format_label} %(resolution|video)s]"
    elif format_name == "mp3" and quality != "best":
        title += f" [mp3 {quality}k]"
    else:
        title += f" [{format_name}]"
    partials = folder if format_name == H264_MP4 else RUNTIME / "partials" / f"{format_name}-{quality}"
    command = [
        engine, "--ignore-config", "--no-cache-dir", "--no-playlist", "--no-simulate",
        "--no-colors", "--newline", "--progress", "--encoding", "utf-8",
        "--windows-filenames", "--trim-filenames", "160", "--socket-timeout", "20",
        "--js-runtimes", runtime, "--ffmpeg-location", probe_dir,
        "--progress-template",
        "download:REEL_PROGRESS %(progress._percent_str)s\t%(progress._speed_str)s\t%(progress._eta_str)s",
        "--progress-template", "postprocess:REEL_PROCESS",
        "--print", "before_dl:REEL_TITLE %(title)j",
        "--print", "after_move:REEL_FILE %(filepath)j",
        "-P", str(folder), "-P", f"temp:{partials}", "-o", f"{title}.%(ext)s",
    ]
    if format_name in AUDIO:
        command += ["-f", "bestaudio/best", "-x", "--audio-format", format_name]
        if format_name != "wav":
            bitrate = "0" if quality == "best" else f"{quality}K"
            command += ["--audio-quality", bitrate]
    else:
        if quality != "best":
            command += ["-S", f"res:{quality}"]
        if format_name == "mp4":
            command += ["-f", "bv[ext=mp4]+ba[ext=m4a]/b[ext=mp4]", "--merge-output-format", "mp4"]
        else:
            command += ["-f", "bv+ba/b", "--merge-output-format", "mkv"]
            if format_name == "mkv":
                command += ["--remux-video", "mkv"]
    return [*command, "--", url]


def h264_command(ffmpeg_dir, source, output):
    return [
        str(Path(ffmpeg_dir) / "ffmpeg.exe"), "-nostdin", "-hide_banner", "-loglevel", "error",
        "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output),
    ]


class Canceled(Exception):
    pass


def install(source, names, report, stopped):
    RUNTIME.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIME) as scratch:
        scratch = Path(scratch)
        payload = scratch / "payload"
        with urlopen(source, timeout=30) as reply, payload.open("wb") as target:
            total = int(reply.headers.get("Content-Length", 0))
            copied = 0
            checksum = hashlib.sha256() if source == FFMPEG else None
            while chunk := reply.read(128 * 1024):
                if stopped.is_set():
                    raise Canceled()
                target.write(chunk)
                if checksum is not None:
                    checksum.update(chunk)
                copied += len(chunk)
                report(round(copied * 100 / total) if total else None)
            if total and copied != total:
                raise OSError("The download ended before the file was complete.")
            if checksum is not None and checksum.hexdigest() != FFMPEG_SHA256:
                raise RuntimeError("The FFmpeg download did not match the published checksum. Try the download again.")
        if source.endswith(".zip"):
            with ZipFile(payload) as archive:
                for name in names:
                    member = next(
                        (item for item in archive.namelist() if item.rsplit("/", 1)[-1] == name),
                        None,
                    )
                    if not member:
                        raise RuntimeError(f"The setup archive did not contain {name}.")
                    with archive.open(member) as original, (scratch / name).open("wb") as target:
                        shutil.copyfileobj(original, target)
        else:
            payload.rename(scratch / names[0])
        for name in names:
            (scratch / name).replace(RUNTIME / name)


class Downloader:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"phase": "idle"}
        self.process = None
        self.stop = threading.Event()

    def update(self, **fields):
        with self.lock:
            if not self.stop.is_set():
                self.state.update(fields)

    def snapshot(self):
        with self.lock:
            return self.state.copy()

    def start(self, url, format_name, quality, folder):
        with self.lock:
            if self.state["phase"] in {"setup", "working", "processing", "canceling"}:
                return False
            self.stop.clear()
            self.state = {"phase": "working", "message": "Preparing download…"}
        threading.Thread(target=self.run, args=(url, format_name, quality, folder), daemon=True).start()
        return True

    def setup(self):
        def fetch(label, source, *files):
            if self.stop.is_set():
                raise Canceled()
            self.update(phase="setup", message=f"Setting up {label}…", percent=None)
            try:
                install(source, files, lambda percent: self.update(percent=percent), self.stop)
            except (OSError, HTTPException, BadZipFile) as error:
                raise RuntimeError(f"Couldn’t set up {label}. Check your internet connection and try again.\n{error}") from error

        engine = RUNTIME / "yt-dlp.exe"
        if not engine.is_file():
            fetch("yt-dlp", YTDLP, "yt-dlp.exe")
        if not all((RUNTIME / name).is_file() for name in ("ffmpeg.exe", "ffprobe.exe")):
            fetch("FFmpeg", FFMPEG, "ffmpeg.exe", "ffprobe.exe")
        deno = RUNTIME / "deno.exe"
        if not deno.is_file():
            fetch("Deno", DENO, "deno.exe")
        return str(engine), str(RUNTIME), f"deno:{deno}"

    def spawn(self, command):
        with self.lock:
            if self.stop.is_set():
                raise Canceled()
            self.process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                errors="replace", creationflags=NO_WINDOW,
            )
            return self.process

    def run(self, url, format_name, quality, folder):
        terminal = {"phase": "error", "message": "The download stopped unexpectedly."}
        process = None
        scratch = None
        conversion = None
        try:
            tools = self.setup()
            folder.mkdir(parents=True, exist_ok=True)
            download_folder = folder
            if format_name == H264_MP4:
                # Keep the source and incomplete encode away from finished files.
                scratch = tempfile.TemporaryDirectory(prefix=".muluh-", dir=folder, ignore_cleanup_errors=True)
                download_folder = Path(scratch.name)
            self.update(phase="working", message="Checking the YouTube link…", percent=None)
            process = self.spawn(download_command(tools, url, format_name, quality, download_folder))
            file_path = None
            errors = []
            with process.stdout:
                for raw in process.stdout:
                    marker, _, value = raw.strip().partition(" ")
                    if marker == "REEL_PROGRESS":
                        percent_text, _, rest = value.partition("\t")
                        speed, _, eta = rest.partition("\t")
                        match = re.search(r"(\d+(?:\.\d+)?)%", percent_text)
                        self.update(phase="working", message="Downloading stream…",
                                    percent=float(match.group(1)) if match else None,
                                    speed=speed, eta=eta)
                    elif marker == "REEL_TITLE":
                        self.update(title=json.loads(value))
                    elif marker == "REEL_PROCESS":
                        self.update(phase="processing", message="Processing media…", percent=None)
                    elif marker == "REEL_FILE":
                        file_path = Path(json.loads(value))
                    elif marker in {"ERROR:", "WARNING:"}:
                        errors.append(raw.strip())
            code = process.wait()
            if self.stop.is_set():
                raise Canceled()
            if code or file_path is None or not file_path.is_file():
                raise RuntimeError("\n".join(errors[-3:]) or "yt-dlp didn’t produce a file. Try another format or link.")
            if format_name == H264_MP4:
                self.update(phase="processing", message="Encoding H.264 and AAC…", percent=None, speed=None, eta=None)
                encoded = download_folder / "encoded.mp4"
                process = self.spawn(h264_command(tools[1], file_path, encoded))
                output, _ = process.communicate()
                if self.stop.is_set():
                    raise Canceled()
                if process.returncode or not encoded.is_file():
                    detail = "\n".join(output.strip().splitlines()[-3:])
                    raise RuntimeError(f"FFmpeg couldn’t create the H.264 MP4.\n{detail}".strip())
                file_path = folder / file_path.with_suffix(".mp4").name
                conversion = (encoded, file_path)
            terminal = {"phase": "done", "message": "Download complete",
                        "filename": file_path.name, "filepath": str(file_path), "percent": 100}
        except Canceled:
            pass
        except (OSError, ValueError, RuntimeError, TypeError) as error:
            terminal["message"] = str(error)
        finally:
            if process and process.poll() is None:
                self.terminate(process)
                process.wait()
            with self.lock:
                self.process = None
                self.state.update(percent=None, speed=None, eta=None)
                if self.stop.is_set():
                    terminal = {"phase": "canceled", "message": "Download canceled"}
                elif conversion is not None:
                    encoded, destination = conversion
                    try:
                        encoded.replace(destination)
                    except OSError as error:
                        terminal = {"phase": "error", "message": f"Couldn’t save the H.264 MP4.\n{error}"}
                if scratch is not None:
                    scratch.cleanup()
                self.state.update(terminal)

    def cancel(self):
        with self.lock:
            if self.state["phase"] not in {"setup", "working", "processing"}:
                return
            self.stop.set()
            self.state.update(phase="canceling", message="Canceling…", percent=None)
            process = self.process
            if process and process.poll() is None:
                self.terminate(process)

    @staticmethod
    def terminate(process):
        taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
        result = subprocess.run([str(taskkill), "/pid", str(process.pid), "/t", "/f"],
                                capture_output=True, creationflags=NO_WINDOW)
        if result.returncode and process.poll() is None:
            process.kill()
